"""Update tdmcp from GitHub Releases (both /ui/tdmcp installs and embedded release .tox)."""

import io
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
import zipfile

from . import VERSION, boot, install

GITHUB_REPO = "gri-i/tdmcp"
API_URL = "https://api.github.com/repos/%s/releases/latest"
TIMEOUT = 15

STATE = sys.__dict__.setdefault("_tdmcp_updater", {})


class UpdateError(Exception):
    pass


def parse_version(text):
    """'v1.3.1' -> (1, 3, 1); non-numeric suffixes are ignored for base comparison."""
    cleaned = str(text or "").strip().lstrip("vV")
    parts = []
    for piece in re.split(r"[.\-+_]", cleaned):
        if piece.isdigit():
            parts.append(int(piece))
        else:
            break
    return tuple(parts) or (0,)


def is_newer(candidate, current=VERSION):
    return parse_version(candidate) > parse_version(current)


def _pick_tox_asset(assets):
    tox = [a for a in (assets or []) if str(a.get("name", "")).lower().endswith(".tox")]
    if not tox:
        return None
    preferred = next((a for a in tox if a.get("name") == "tdmcp.tox"), None)
    chosen = preferred or tox[0]
    url = chosen.get("browser_download_url")
    return (chosen["name"], url) if url else None


def _default_open(url, headers=None, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "tdmcp/" + VERSION})
    return urllib.request.urlopen(req, timeout=timeout)


def check(repo_slug=GITHUB_REPO, current=VERSION, opener=None):
    """Query GitHub latest release. Returns {version, tag, html_url, tox_asset, zipball_url, newer}."""
    url = API_URL % repo_slug
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "tdmcp/" + VERSION}
    open_fn = opener or _default_open
    try:
        with open_fn(url, headers=headers, timeout=TIMEOUT) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        code = exc.code
        try:
            exc.close()
        except Exception:
            pass
        if code == 404:
            raise UpdateError("no published GitHub release found for %s" % repo_slug)
        raise UpdateError("GitHub returned HTTP %d" % code)
    except Exception as exc:
        raise UpdateError("could not check GitHub releases: %s" % exc)

    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    version = tag.lstrip("vV")
    if not version or parse_version(version) == (0,):
        raise UpdateError("GitHub release has no valid version tag: %r" % tag)
    info = {
        "version": version,
        "tag": tag,
        "html_url": str(data.get("html_url") or ""),
        "tox_asset": _pick_tox_asset(data.get("assets")),
        "zipball_url": data.get("zipball_url") or "",
        "newer": is_newer(version, current),
    }
    STATE["latest"] = info
    return info


def cached_latest():
    return STATE.get("latest")


def _wanted_relpath(rel):
    rel = rel.replace("\\", "/").lstrip("/")
    if ".." in rel.split("/"):
        return False
    base = rel.split("/", 1)[0]
    if base not in install.CODE_PARTS:
        return False
    parts = rel.split("/")
    if any(p.startswith(".") or p == "__pycache__" for p in parts):
        return False
    if rel.endswith(".pyc"):
        return False
    return True


def _extract_zip_bytes(raw, version, where=None):
    target = install.app_code_folder(version, where)
    tmp = target + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = [n for n in zf.namelist() if not n.endswith("/")]
            prefix = ""
            for n in names:
                norm = n.replace("\\", "/")
                if norm.endswith("/bootstrap.py") and norm.count("/") == 1:
                    prefix = norm.split("/", 1)[0] + "/"
                    break
            written = 0
            for n in names:
                norm = n.replace("\\", "/")
                if prefix:
                    if not norm.startswith(prefix):
                        continue
                    rel = norm[len(prefix):]
                else:
                    rel = norm
                if not _wanted_relpath(rel):
                    continue
                dest = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(n) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                written += 1
        if not written or not os.path.isfile(os.path.join(tmp, "src", "tdmcp_core", "__init__.py")):
            raise UpdateError("release archive is missing src/tdmcp_core")
        shutil.rmtree(target, ignore_errors=True)
        os.replace(tmp, target)
        return target
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def _write_code_map(files, version, where=None):
    target = install.app_code_folder(version, where)
    tmp = target + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        for rel, text in files:
            if not _wanted_relpath(rel):
                continue
            dest = os.path.join(tmp, *rel.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(text)
        if not os.path.isfile(os.path.join(tmp, "src", "tdmcp_core", "__init__.py")):
            raise UpdateError("release .tox is missing src/tdmcp_core")
        shutil.rmtree(target, ignore_errors=True)
        os.replace(tmp, target)
        return target
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise


def _unpack_tox_in_td(tox_path, version, where=None):
    import td  # only inside TouchDesigner
    work = td.op("/").create(td.baseCOMP, "tdmcp_update_work")
    work.allowCooking = False
    try:
        loaded = work.loadTox(tox_path)
        code = loaded.op("code")
        manifest = code.op("manifest") if code is not None else None
        if manifest is None:
            raise UpdateError("release .tox has no embedded code manifest")
        files = []
        for row in manifest.rows()[1:]:
            dat = code.op(row[0].val)
            if dat is not None:
                files.append((row[1].val, dat.text))
        return _write_code_map(files, version, where=where)
    finally:
        work.destroy()


def fetch_code(release, where=None, opener=None, tox_unpacker=None):
    """Download a release (zipball or .tox asset) into ~/.tdmcp/app/<version>. Returns folder."""
    open_fn = opener or _default_open
    version = release["version"]
    zip_url = release.get("zipball_url")
    last_err = None
    if zip_url:
        try:
            with open_fn(zip_url, headers={"User-Agent": "tdmcp/" + VERSION}, timeout=60) as resp:
                return _extract_zip_bytes(resp.read(), version, where=where)
        except Exception as exc:
            last_err = exc
    asset = release.get("tox_asset")
    if asset:
        name, url = asset
        downloads = os.path.join(where or install.home(), "downloads")
        os.makedirs(downloads, exist_ok=True)
        tox_path = os.path.join(downloads, "%s-%s" % (version, name) if name == "tdmcp.tox" else name)
        try:
            with open_fn(url, headers={"User-Agent": "tdmcp/" + VERSION}, timeout=60) as resp:
                with open(tox_path + ".part", "wb") as fh:
                    fh.write(resp.read())
            os.replace(tox_path + ".part", tox_path)
            return (tox_unpacker or _unpack_tox_in_td)(tox_path, version, where=where)
        except Exception as exc:
            last_err = exc
    raise UpdateError("could not download release %s: %s" % (version, last_err or "no download URL"))


def _collect_code_files(code_dir):
    files = []
    for folder, suffixes in (("src/tdmcp_core", (".py",)), ("agent", (".md",)), ("td", (".py",)), ("skills", (".md",))):
        root = os.path.join(code_dir, *folder.split("/"))
        for dirpath, dirnames, names in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith((".", "__")))
            for name in sorted(names):
                if name.endswith(suffixes):
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as fh:
                        files.append((os.path.relpath(path, code_dir).replace(os.sep, "/"), fh.read()))
    boot_file = os.path.join(code_dir, "bootstrap.py")
    if os.path.isfile(boot_file):
        with open(boot_file, encoding="utf-8") as fh:
            files.append(("bootstrap.py", fh.read()))
    return files


def apply_embedded(comp, code_dir, version, run=None):
    """Update an embedded-code component's `code` COMP and scripts on the next frame."""
    files = _collect_code_files(code_dir)
    script_map = {
        "callbacks": "td/callbacks.py",
        "keys_callbacks": "td/keys.py",
        "parexec": "td/parexec.py",
        "ticker": "td/ticker.py",
    }

    def _finish():
        import td
        code_comp = comp.op("code")
        if code_comp is not None:
            for child in list(code_comp.children):
                child.destroy()
            manifest = code_comp.create(td.tableDAT, "manifest")
            manifest.clear()
            manifest.appendRow(["dat", "path"])
            for index, (rel, text) in enumerate(files):
                dat = code_comp.create(td.textDAT, "f%03d" % index)
                dat.text = text
                dat.nodeX, dat.nodeY = (index % 10) * 160, -(index // 10) * 120
                manifest.appendRow([dat.name, rel])
        for dat_name, rel in script_map.items():
            dat = comp.op(dat_name)
            path = os.path.join(code_dir, *rel.split("/"))
            if dat is not None and os.path.isfile(path):
                with open(path, encoding="utf-8") as fh:
                    dat.text = fh.read()
        if hasattr(comp.par, "Version"):
            comp.par.Version = version
        bridge = sys.__dict__.get("_tdmcp_bridge")
        if isinstance(bridge, dict):
            bridge["server"] = None
            bridge["stamp"] = None
            bridge["unpacked"] = None

    if run is not None:
        run(_finish)
        return
    import td
    sys.__dict__["_tdmcp_update_job"] = _finish
    td.run("job = sys.__dict__.pop('_tdmcp_update_job', None)\nif job: job()", delayFrames=1)


def apply_release(comp, release, repo=None, where=None, opener=None, tox_unpacker=None, run=None, build=None):
    """Apply a fetched release to `/ui/tdmcp` or an embedded `.tox` component."""
    if not release.get("newer"):
        return "tdmcp %s is up to date" % VERSION
    effective_repo = repo if repo is not None else (comp.par.Repo.eval() if hasattr(comp.par, "Repo") else "")
    if install.is_dev_repo(effective_repo, where=where):
        return "dev install (%s): pull git to update to %s" % (effective_repo, release["version"])

    new_code = fetch_code(release, where=where, opener=opener, tox_unpacker=tox_unpacker)
    version = release["version"]
    if boot.is_app_level(comp):
        import td
        install.remember(td.app.build, new_code, version, False, where=where)
        bridge = sys.__dict__.get("_tdmcp_bridge")
        if isinstance(bridge, dict):
            bridge["server"] = None
            bridge["stamp"] = None
        if run is not None:
            run(lambda: (build or boot.build)(new_code))
        else:
            td.run("import tdmcp_core.boot as b; b.build(%r)" % new_code, delayFrames=1)
        return "updated tdmcp to %s (installed in %s; reloading)" % (version, comp.path)

    apply_embedded(comp, new_code, version, run=run)
    return "updated tdmcp to %s (embedded in %s; reloading)" % (version, comp.path)


def pulse_update(comp, repo=None):
    """Triggered by the component's Update pulse button."""
    try:
        release = check()
    except UpdateError as exc:
        return str(exc)
    if not release["newer"]:
        return "tdmcp %s is up to date (latest: %s)" % (VERSION, release["version"])
    if install.is_dev_repo(repo or ""):
        return "dev install: pull git to update to %s" % release["version"]
    try:
        import td
        choice = td.ui.messageBox(
            "tdmcp update",
            "Update tdmcp %s -> %s from GitHub?" % (VERSION, release["version"]),
            buttons=["Not now", "Update"],
        )
        if choice != 1:
            return "update %s cancelled" % release["version"]
    except Exception:
        pass
    try:
        return apply_release(comp, release, repo=repo)
    except UpdateError as exc:
        return "update failed: %s" % exc
