"""Register tdmcp with AI coding clients: Claude Code, Codex, and Antigravity.

Each client is connected via its CLI when found on PATH (or in standard install folders, since
TouchDesigner starts with a minimal PATH), with a safe config-file fallback that backs up the
existing file and edits only the `tdmcp` entry. Also installs the `td-generative` skill.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import tomllib

NAME = "tdmcp"
SKILL = "td-generative"
TIMEOUT = 30
ORDER = ("claude", "codex", "antigravity")

POSIX_DIRS = (
    "~/.local/bin",
    "~/.claude/local",
    "/usr/local/bin",
    "/opt/homebrew/bin",
    "~/.npm-global/bin",
    "~/.bun/bin",
    "~/.volta/bin",
)
WINDOWS_DIRS = (
    r"%USERPROFILE%\.local\bin",
    r"%APPDATA%\npm",
    r"%LOCALAPPDATA%\Programs\claude",
    r"%LOCALAPPDATA%\Programs\codex",
    r"%LOCALAPPDATA%\agy\bin",
    r"%ProgramData%\chocolatey\bin",
)

_TOML_HEADER_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")


def url_for(port):
    return "http://localhost:%d/mcp" % int(port)


def search_dirs():
    dirs = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d]
    extra = WINDOWS_DIRS if os.name == "nt" else POSIX_DIRS
    dirs += [os.path.expandvars(os.path.expanduser(d)) for d in extra]
    dirs += sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin")), reverse=True)
    seen = []
    for d in dirs:
        if d and d not in seen:
            seen.append(d)
    return seen


def find_cli(command):
    return shutil.which(command, path=os.pathsep.join(search_dirs()))


def run_cli(args, runner=None):
    """Run a client CLI with an expanded PATH. Returns (code, output)."""
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(search_dirs())
    extra = {"creationflags": 0x08000000} if os.name == "nt" else {}  # CREATE_NO_WINDOW
    proc = (runner or subprocess.run)(args, capture_output=True, text=True, timeout=TIMEOUT, env=env, **extra)
    return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()


# -- paths & specs ---------------------------------------------------------------------------------

def _home(home=None):
    return home or os.path.expanduser("~")


def claude_config_path(home=None):
    return os.path.join(_home(home), ".claude.json")


def codex_home_dir(home=None):
    if home is not None:
        return os.path.join(home, ".codex")
    return os.environ.get("CODEX_HOME") or os.path.join(os.path.expanduser("~"), ".codex")


def codex_config_path(home=None):
    return os.path.join(codex_home_dir(home), "config.toml")


def antigravity_config_path(home=None):
    return os.path.join(_home(home), ".gemini", "config", "mcp_config.json")


def skill_folder(client, home=None):
    base = _home(home)
    if client == "claude":
        return os.path.join(base, ".claude", "skills", SKILL)
    if client == "codex":
        return os.path.join(base, ".agents", "skills", SKILL)
    if client == "antigravity":
        return os.path.join(base, ".gemini", "config", "skills", SKILL)
    raise ValueError("unknown client: %r" % (client,))


CLIENTS = {
    "claude": {
        "label": "Claude Code",
        "cli": "claude",
        "format": "json",
        "config": claude_config_path,
        "config_display": "~/.claude.json",
        "add_args": lambda exe, url: [exe, "mcp", "add", "--transport", "http", "--scope", "user", NAME, url],
        "remove_args": lambda exe: [exe, "mcp", "remove", NAME, "--scope", "user"],
        "detect_dirs": lambda home: (os.path.join(_home(home), ".claude"),),
    },
    "codex": {
        "label": "Codex",
        "cli": "codex",
        "format": "toml",
        "config": codex_config_path,
        "config_display": "~/.codex/config.toml",
        "add_args": lambda exe, url: [exe, "mcp", "add", NAME, "--url", url],
        "remove_args": lambda exe: [exe, "mcp", "remove", NAME],
        "detect_dirs": lambda home: (codex_home_dir(home),),
    },
    "antigravity": {
        "label": "Antigravity",
        "cli": "agy",
        "format": "json_server_url",
        "config": antigravity_config_path,
        "config_display": "~/.gemini/config/mcp_config.json",
        "add_args": lambda exe, url: [exe, "mcp", "add", "--type", "http", NAME, url],
        "remove_args": lambda exe: [exe, "mcp", "remove", NAME],
        "detect_dirs": lambda home: (
            os.path.join(_home(home), ".gemini", "config"),
            os.path.join(_home(home), ".gemini", "antigravity"),
        ),
    },
}


# -- config read / edit ----------------------------------------------------------------------------

def _backup_and_replace(path, text, new_text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if text:
        with open(path + ".tdmcp-backup", "w", encoding="utf-8") as fh:
            fh.write(text)
    tmp = path + ".tdmcp-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(new_text)
    os.replace(tmp, path)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        data = json.loads(text) if text.strip() else {}
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _edit_json(path, change):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        data = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        text, data = "", {}
    if not isinstance(data, dict):
        raise ValueError("%s is not a JSON object; not touching it" % path)
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError("%s mcpServers is not a JSON object; not touching it" % path)
    change(servers)
    _backup_and_replace(path, text, json.dumps(data, indent=2, ensure_ascii=False))


def _toml_section_matches_tdmcp(header):
    parts = [p.strip().strip("\"'") for p in header.split(".")]
    return len(parts) >= 2 and parts[0] == "mcp_servers" and parts[1] == NAME


def _strip_codex_tdmcp_section(text):
    lines = text.splitlines(keepends=True)
    kept = []
    skipping = False
    for line in lines:
        match = _TOML_HEADER_RE.match(line.rstrip("\r\n"))
        if match:
            skipping = _toml_section_matches_tdmcp(match.group(1))
            if skipping:
                continue
        if not skipping:
            kept.append(line)
    return "".join(kept)


def _edit_codex_toml(path, url):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except FileNotFoundError:
        text = ""
    if text.strip():
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ValueError("%s is not valid TOML; not touching it (%s)" % (path, exc))
        if not isinstance(data, dict):
            raise ValueError("%s is not a TOML table; not touching it" % path)
    updated = _strip_codex_tdmcp_section(text)
    if url is not None:
        if updated and not updated.endswith("\n"):
            updated += "\n"
        if updated.strip():
            if not updated.endswith("\n\n"):
                updated += "\n"
        updated += '[mcp_servers.%s]\nurl = %s\n' % (NAME, json.dumps(url))
    try:
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError as exc:
        raise ValueError("refusing to write invalid TOML to %s: %s" % (path, exc))
    _backup_and_replace(path, text, updated)


def registered(client="claude", config=None, home=None):
    """The URL tdmcp is registered with for `client`, or None."""
    spec = CLIENTS[client]
    path = config or spec["config"](home)
    if spec["format"] == "toml":
        try:
            with open(path, encoding="utf-8") as fh:
                data = tomllib.loads(fh.read())
        except (OSError, tomllib.TOMLDecodeError):
            return None
        entry = (data.get("mcp_servers") or {}).get(NAME)
        if not isinstance(entry, dict) or entry.get("enabled") is False:
            return None
        return entry.get("url")
    data = _read_json(path)
    if not data:
        return None
    entry = (data.get("mcpServers") or {}).get(NAME)
    if not isinstance(entry, dict):
        return None
    if spec["format"] == "json_server_url":
        if entry.get("disabled") is True:
            return None
        return entry.get("url") or entry.get("serverUrl")
    return entry.get("url")


def is_detected(client, finder=None, home=None):
    spec = CLIENTS[client]
    find = finder or find_cli
    if find(spec["cli"]):
        return True
    if os.path.isfile(spec["config"](home)):
        return True
    return any(os.path.isdir(p) for p in spec["detect_dirs"](home))


def detected_clients(finder=None, home=None):
    found = [c for c in ORDER if is_detected(c, finder=finder, home=home)]
    return found or ["claude"]


# -- skill -----------------------------------------------------------------------------------------

def install_skill(repo, home=None, client="claude"):
    """Copy skills/td-generative/SKILL.md into the client's skills folder. Returns a note or ''."""
    source = os.path.join(repo or "", "skills", SKILL, "SKILL.md")
    if not os.path.isfile(source):
        return ""
    folder = skill_folder(client, home)
    if os.path.islink(folder):
        return ""
    target = os.path.join(folder, "SKILL.md")
    with open(source, encoding="utf-8") as fh:
        text = fh.read()
    try:
        with open(target, encoding="utf-8") as fh:
            if fh.read() == text:
                return ""
    except OSError:
        pass
    os.makedirs(folder, exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(text)
    return "; skill %s installed" % SKILL


# -- connect / disconnect / describe ---------------------------------------------------------------

def _apply_fallback(client, path, url):
    fmt = CLIENTS[client]["format"]
    if fmt == "toml":
        _edit_codex_toml(path, url)
        return
    if fmt == "json_server_url":
        entry = (lambda servers: servers.__setitem__(NAME, {"disabled": False, "serverUrl": url})) if url else (
            lambda servers: servers.pop(NAME, None)
        )
    else:
        entry = (lambda servers: servers.__setitem__(NAME, {"type": "http", "url": url})) if url else (
            lambda servers: servers.pop(NAME, None)
        )
    _edit_json(path, entry)


def connect_client(client, port, runner=None, finder=None, config=None, repo=None, home=None):
    spec = CLIENTS[client]
    label = spec["label"]
    url = url_for(port)
    path = config or spec["config"](home)
    if registered(client, config=path, home=home) == url:
        message = "already connected: %s has tdmcp at %s" % (label, url)
    else:
        exe = (finder or (lambda: find_cli(spec["cli"])))()
        if exe:
            run_cli(spec["remove_args"](exe), runner)
            code, out = run_cli(spec["add_args"](exe, url), runner)
            if code == 0:
                message = "connected: %s has tdmcp at %s (via %s); start a new %s chat" % (label, url, exe, label)
            else:
                why = "%s mcp add failed (%s)" % (spec["cli"], out.splitlines()[-1] if out else "exit %d" % code)
                _apply_fallback(client, path, url)
                message = "connected %s by editing %s (%s); start a new %s chat" % (
                    label, spec["config_display"], why, label)
        else:
            _apply_fallback(client, path, url)
            message = "connected %s by editing %s (%s CLI not found); start a new %s chat" % (
                label, spec["config_display"], spec["cli"], label)
    try:
        message += install_skill(repo, home, client=client)
    except OSError as exc:
        message += "; skill not installed: %s" % exc
    return message


def disconnect_client(client, runner=None, finder=None, config=None, home=None):
    spec = CLIENTS[client]
    label = spec["label"]
    path = config or spec["config"](home)
    if registered(client, config=path, home=home) is None:
        return "not connected: %s has no tdmcp entry" % label
    exe = (finder or (lambda: find_cli(spec["cli"])))()
    if exe:
        run_cli(spec["remove_args"](exe), runner)
        if registered(client, config=path, home=home) is None:
            return "disconnected: tdmcp removed from %s (via %s)" % (label, exe)
    _apply_fallback(client, path, None)
    return "disconnected %s by editing %s" % (label, spec["config_display"])


def describe_client(client, port, config=None, home=None):
    label = CLIENTS[client]["label"]
    url = registered(client, config=config, home=home)
    if url is None:
        return "%s: not connected" % label
    if url == url_for(port):
        return "%s: connected (%s)" % (label, url)
    return "%s: registered at %s, but this server listens on %d — press Connect" % (label, url, int(port))


def connect_all(port, repo=None, home=None):
    targets = detected_clients(home=home)
    results = []
    for client in targets:
        try:
            results.append((client, connect_client(client, port, repo=repo, home=home)))
        except Exception as exc:
            results.append((client, "%s failed: %s" % (CLIENTS[client]["label"], exc)))
    if len(results) == 1:
        return results[0][1]
    labels = [CLIENTS[c]["label"] for c, msg in results if "failed:" not in msg]
    failed = [msg for _c, msg in results if "failed:" in msg]
    summary = "connected %s at %s" % (", ".join(labels), url_for(port)) if labels else ""
    if failed:
        summary = (summary + "; " if summary else "") + "; ".join(failed)
    return summary or "no AI clients found"


def disconnect_all(home=None):
    active = [c for c in ORDER if registered(c, home=home) is not None]
    if not active:
        return "not connected: no AI client has a tdmcp entry"
    if len(active) == 1:
        return disconnect_client(active[0], home=home)
    results = []
    for client in active:
        try:
            disconnect_client(client, home=home)
            results.append(CLIENTS[client]["label"])
        except Exception as exc:
            results.append("%s (%s)" % (CLIENTS[client]["label"], exc))
    return "disconnected: " + ", ".join(results)


def describe_all(port, home=None):
    want = url_for(port)
    matching = []
    wrong = []
    for client in ORDER:
        url = registered(client, home=home)
        if url is None:
            continue
        label = CLIENTS[client]["label"]
        if url == want:
            matching.append(label)
        else:
            wrong.append((label, url))
    if wrong:
        if len(wrong) == 1 and wrong[0][0] == "Claude Code" and not matching:
            return "Claude Code: registered at %s, but this server listens on %d — press Connect" % (
                wrong[0][1], int(port))
        names = ", ".join(label for label, _ in wrong)
        return "AI: %s registered at %s, but this server listens on %d — press Connect" % (
            names, wrong[0][1], int(port))
    if matching:
        if matching == ["Claude Code"]:
            return "Claude Code: connected (%s)" % want
        return "AI: connected (%s — %s)" % (", ".join(matching), want)
    targets = detected_clients(home=home)
    if targets == ["claude"]:
        return "Claude Code: not connected"
    return "AI: not connected"


def status_rows(port, home=None):
    """[(client_id, label, detail)] for Settings in the launcher."""
    want = url_for(port)
    rows = []
    for client in ORDER:
        label = CLIENTS[client]["label"]
        url = registered(client, home=home)
        if url is None:
            detail = "not connected" if is_detected(client, home=home) else "not connected (not found)"
        elif url == want:
            detail = "connected (%s)" % url
        else:
            detail = "wrong port (%s)" % url
        rows.append((client, label, detail))
    return rows
