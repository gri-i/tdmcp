"""The launcher's view of TouchDesigner, built on the same Env the MCP tools use."""

import os
import re
import shutil
import time

from .. import VERSION, updater
from .. import changes as change_log
from ..tools.common import current_network, current_pane, show, undo_block, walk
import sys

from . import assets, help_text, library, places
from . import defaults as own_defaults
from .hotkey import OFF, TOOLS as HOTKEY_TOOLS, effective as effective_hotkey, parse as parse_hotkey
from .match import FAMILIES

SAFE_NAME = re.compile(r"[^A-Za-z0-9_\-]+")
PENDING = sys.__dict__.setdefault("_tdmcp_library", {})  # {"move": (old, new)} until Enter copies it


def short_path(path, width=38):
    home = os.path.expanduser("~")
    if path.startswith(home):
        path = "~" + path[len(home):]
    return path if len(path) <= width else "…" + path[-(width - 1):]


def set_library(comp, new_setting):
    """Point Library folder at new_setting ('' = default); remember the move when the old one has .tox.
    Returns a message."""
    old = library.folder_of(comp)
    comp.par.Libraryfolder.val = new_setting
    new = library.folder_of(comp)
    os.makedirs(new, exist_ok=True)
    PENDING.pop("move", None)
    count = len(library.tox_files(old)) if os.path.normcase(old) != os.path.normcase(new) else 0
    if count:
        PENDING["move"] = (old, new)
        return "library: %s · the old one has %d .tox: Enter on Library folder again copies them here" % (
            short_path(new), count)
    return "library: %s" % short_path(new)


def pick_library(comp):
    """The folder dialog (run on a later frame, with the launcher closed so the dialog is in front)."""
    import td  # only inside TouchDesigner
    chosen = td.ui.chooseFolder(title="tdmcp library folder", start=library.folder_of(comp))
    if chosen:
        message = set_library(comp, str(chosen))
        td.ui.status = "tdmcp " + message
        print("tdmcp: " + message)


def project_label(env):
    """'NewProject.1:' in front of copied paths while several TouchDesigners run (the agent then needs to
    know which one a path is in), else nothing."""
    from .. import instances
    if len(instances.known()) < 2:
        return ""
    name = str(getattr(env.project, "name", "") or "")
    return (name[:-4] if name.endswith(".toe") else name) + ":"


class TDContext:
    def __init__(self, env, link=None):
        self.env = env
        self.comp = env.root
        self.link = link  # tdmcp_core.claude_link, for Connect / Disconnect in Settings
        self._types = None
        self._palette = None

    # -- operators ---------------------------------------------------------------------

    def op_types(self):
        if self._types is None:
            names = set()
            for members in (self.env.families or {}).values():
                names.update(getattr(cls, "__name__", str(cls)) for cls in members)
            if not names:
                names = {k for k in self.env.td_globals if k.endswith(FAMILIES) and k[:1].islower()}
            self._types = sorted(names)
        return self._types

    def network(self):
        return current_network(self.env) or self.env.op("/project1") or self.env.op("/")

    def project_root(self):
        return self.env.op("/project1") or self.env.op("/")

    def walk(self, root):
        return walk(self.env, root)

    def selected(self):
        net = self.network()
        chosen = list(getattr(net, "selectedChildren", []) or [])
        return chosen[0] if chosen else getattr(net, "currentChild", None)

    def navigate(self, operator):
        if operator is not None:
            show(self.env, [operator])

    def _place(self, operators, undo_name):
        pane = current_pane(self.env)
        if pane is not None and hasattr(pane, "placeOPs"):
            pane.placeOPs(operators, undoName=undo_name)  # the user clicks where it goes, as in TD's own menu

    def create(self, type_name):
        """A new operator, with the type's own default when one is saved; returns a note or ''."""
        net = self.network()
        saved = own_defaults.load(type_name)
        failed = []
        with undo_block(self.env, "launcher create"):
            made = net.create(self.env.optype(type_name))
            if saved:
                failed = own_defaults.apply(self.env, made, saved)
        self._place([made], "tdmcp: place %s" % made.name)
        if failed:
            note = "%s: own default, not applied: %s" % (made.name, ", ".join(failed))
            print("tdmcp: " + note)
            return note
        return ""

    # -- locations, recent projects, palette -------------------------------------------------

    def locations(self):
        return places.load_locations(self.comp)

    def save_location(self, name):
        pane = current_pane(self.env)
        if pane is None:
            return "no network editor is open"
        rows = places.add_location(places.load_locations(self.comp), name, pane.owner.path,
                                   float(pane.x), float(pane.y), float(pane.zoom))
        places.save_locations(self.comp, rows)
        return "saved %s: %s" % (name, pane.owner.path)

    def go_location(self, row):
        pane = current_pane(self.env)
        network = self.env.op(row["network"])
        if pane is None:
            return "no network editor is open"
        if network is None:
            return "%s is gone (renamed or deleted)" % row["network"]
        pane.owner = network
        pane.x, pane.y, pane.zoom = row["x"], row["y"], row["zoom"]
        return ""

    def delete_location(self, name):
        places.save_locations(self.comp, [r for r in places.load_locations(self.comp) if r["name"] != name])
        return "forgot %s" % name

    def recent(self):
        """Projects from the library's journal (every computer that uses this library) and TD's own list,
        newest first, each path once."""
        here = library.machine_name()
        journal = os.path.join(self.library_dir(), library.JOURNAL)
        library.migrate(places.recent_file(), journal, here)
        entries = library.read(journal)
        known = {e["path"] for e in entries}
        for path in getattr(self.env.app, "recentFiles", []) or []:
            if path and path not in known:
                entries.append({"path": path, "machine": here, "build": "", "time": 0})
                known.add(path)
        rows, seen, looked = [], set(), 0
        for entry in entries:
            path = entry["path"]
            if path in seen:
                continue
            seen.add(path)
            exists = os.path.isfile(path)
            moved = None
            if not exists and looked < 5:  # Spotlight takes a moment per file
                looked += 1
                found = places.find_moved(path)
                moved = found[0] if found else None
            rows.append({"path": path, "exists": exists, "moved": moved,
                         "other": bool(entry["machine"]) and entry["machine"] != here,
                         "machine": entry["machine"], "detail": library.detail(entry)})
            if len(rows) >= library.LIMIT:
                break
        return rows

    def open_project(self, path):
        import td  # only inside TouchDesigner
        td.run("project.load(%r)" % path, delayFrames=2)  # not from inside the key callback

    def palette(self):
        if self._palette is None:
            self._palette = places.palette_items(getattr(self.env.app, "paletteFolder", "") or "")
        return self._palette

    def load_palette(self, path):
        net = self.network()
        with undo_block(self.env, "launcher palette"):
            made = net.loadTox(path)
        self._place([made], "tdmcp: place %s" % made.name)
        return made

    # -- own defaults (Create OP, '=') ------------------------------------------------------

    def default_types(self):
        return own_defaults.saved_types()

    def save_default(self, operator):
        data = own_defaults.save(operator)
        return "saved the default for %s from %s: %d parameter(s), flags %s" % (
            data["type"], operator.path, len(data["pars"]),
            ", ".join("%s %s" % (k, "on" if v else "off") for k, v in data["flags"].items()) or "-")

    def forget_default(self, type_name):
        if own_defaults.forget(type_name):
            return "forgot the default for %s: new ones are TouchDesigner's own again" % type_name
        return "no default saved for %s" % type_name

    # -- changes made by the agent -----------------------------------------------------------

    def changes(self):
        """Newest first: {path, action, time, type, tool, op (None when it is gone)}."""
        rows = []
        for row in reversed(change_log.load(self.env)):
            operator = self.env.op(row["path"])
            row["op"] = operator if operator is not None and row["action"] != "deleted" else None
            rows.append(row)
        return rows

    def clear_changes(self):
        count = change_log.clear(self.env)
        return "cleared %d change(s)" % count

    def open_dat(self, dat, line=None):
        self.navigate(dat)
        if hasattr(dat, "openViewer"):
            dat.openViewer()

    def copy_paths(self):
        net = self.network()
        chosen = list(getattr(net, "selectedChildren", []) or [])
        if not chosen and getattr(net, "currentChild", None) is not None:
            chosen = [net.currentChild]
        if not chosen:
            return "nothing selected"
        label = project_label(self.env)
        self.env.ui.clipboard = ", ".join(label + o.path for o in chosen)
        return "copied %d path(s): %s" % (len(chosen), ", ".join(o.name for o in chosen))

    def copy_text(self, text):
        label = project_label(self.env)
        self.env.ui.clipboard = label + text
        return "copied %s" % (label + text)

    def open_params(self, operator):
        if hasattr(operator, "openParameters"):
            operator.openParameters()

    def reveal(self, path):
        import subprocess
        try:
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            else:
                subprocess.Popen(["open", "-R", path])
        except OSError as exc:
            return "could not show %s: %s" % (os.path.basename(path), exc)
        return "showing %s" % os.path.basename(path)

    # -- library -------------------------------------------------------------------------

    def library_dir(self):
        """The Library folder parameter; empty: library/ in the repo while developing, else
        Documents/tdmcp/library."""
        folder = library.folder_of(self.comp)
        os.makedirs(folder, exist_ok=True)
        return folder

    def library_pending(self):
        move = PENDING.get("move")
        return bool(move) and os.path.normcase(move[1]) == os.path.normcase(self.library_dir())

    def choose_library(self):
        import td  # only inside TouchDesigner
        td.run("import tdmcp_core.launcher.td_context as t; t.pick_library(op(%r))" % self.comp.path,
               delayFrames=3)

    def library(self):
        folder = self.library_dir()
        return sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".tox"))

    def save_tox(self, name):
        chosen = self.selected()
        if chosen is None or not getattr(chosen, "isCOMP", False):
            return "only a COMP can be saved as .tox: select one (put a chain into a Base COMP first)"
        name = SAFE_NAME.sub("_", name).strip("_") or chosen.name
        path = os.path.join(self.library_dir(), name + ".tox")
        with undo_block(self.env, "launcher: library files"):
            copied, skipped = assets.collect(chosen, os.path.join(self.library_dir(), "assets"))
        if os.path.exists(path):
            self._trash(path)
        chosen.save(path)
        note = ""
        if copied:
            note += "; %d file(s) copied to library/assets" % len(copied)
        if skipped:
            note += "; not copied: %s" % ", ".join("%s.%s (%s)" % (p.rsplit("/", 1)[-1], n, why)
                                                  for p, n, why in skipped[:3])
            print("tdmcp: files not copied into the library:\n" + "\n".join(
                "  %s %s: %s" % row for row in skipped))
        return "saved %s as %s.tox%s" % (chosen.path, name, note)

    def load_tox(self, path):
        net = self.network()
        with undo_block(self.env, "launcher insert"):
            made = net.loadTox(path)
            assets.relink(made, os.path.join(self.library_dir(), "assets"))
        self._place([made], "tdmcp: place %s" % made.name)
        return made

    def _trash(self, path):
        trash = os.path.join(self.library_dir(), ".trash")
        os.makedirs(trash, exist_ok=True)
        base = os.path.splitext(os.path.basename(path))[0]
        target = os.path.join(trash, "%s-%s.tox" % (base, time.strftime("%Y%m%d-%H%M%S")))
        shutil.move(path, target)
        return target

    def delete_tox(self, path):
        target = self._trash(path)
        return "deleted %s (kept in library/.trash as %s)" % (os.path.basename(path), os.path.basename(target))

    # -- settings ------------------------------------------------------------------------

    def settings(self):
        par = self.comp.par
        onoff = lambda p: "on" if p.eval() else "off"  # noqa: E731
        rows = [
            ("Active", "Server", onoff(par.Active)),
            ("Port", "Port", str(par.Port.eval())),
            ("Localonly", "Only this computer can connect", onoff(par.Localonly)),
            ("Execpython", "Allow exec_python", onoff(par.Execpython)),
        ]
        for name, _mode, label, _mac, _win in HOTKEY_TOOLS:
            value = getattr(par, name).eval() if hasattr(par, name) else ""
            rows.append((name, "%s hotkey" % label, effective_hotkey(value, name)))
        from .. import instances
        found = instances.known()
        if len(found) > 1:
            here = next((i for i in found if i["me"]), None)
            rows.append(("Instances", "TouchDesigners with tdmcp", "%d, this one %s on %s" % (
                len(found), "the hub" if here and here["hub"] else "not the hub",
                here["port"] if here else instances.listen_port(self.comp))))
        status = par.Claudecode.eval() if hasattr(par, "Claudecode") else ""
        rows.append(("Connect", "Connect AI clients", status))
        if self.link is not None and hasattr(self.link, "status_rows"):
            port = int(par.Port.eval())
            for cid, label, detail in self.link.status_rows(port):
                rows.append(("Client:" + cid, "  " + label, detail))
        rows.append(("Disconnect", "Disconnect AI clients", ""))
        minutes = int(par.Autosave.eval()) if hasattr(par, "Autosave") else 10
        rows.append(("Autosave", "Autosave /project1 to Backup", "every %d min" % minutes if minutes else "off"))
        rows.append(("Libraryfolder", "Library folder", short_path(self.library_dir())))
        rows.append(self._install_row())
        rows.append(("Update", "Check for updates", self._update_detail()))
        rows.append(("Reload", "Reload tdmcp", "code and the component's scripts"))
        return rows

    def help_lang(self):
        return help_text.lang_of(help_text.load_prefs().get("lang", ""))

    def set_help_lang(self, lang):
        help_text.save_prefs({"lang": help_text.lang_of(lang)})
        return "help language: %s" % help_text.LANG_NAMES[help_text.lang_of(lang)]

    def first_open(self):
        try:
            return help_text.first_time()
        except OSError:
            return False

    def _update_detail(self):
        latest = updater.cached_latest()
        if latest and latest.get("newer"):
            return "%s available (current %s)" % (latest["version"], VERSION)
        return "current %s (GitHub)" % VERSION

    def _install_row(self):
        from .. import boot, install
        build = str(getattr(self.env.app, "build", "") or "")
        if boot.is_app_level(self.comp):
            return ("Uninstall", "Uninstall from TouchDesigner %s" % build, "Enter twice")
        if install.entry(build) is not None:
            return ("Installed", "Installed in TouchDesigner %s" % build, "starts with the next TD start")
        return ("Install", "Install into TouchDesigner %s" % build, "every project, nothing in the .toe")

    def change_setting(self, key, typed):
        par = self.comp.par
        typed = (typed or "").strip()
        if key in ("Active", "Localonly", "Execpython"):
            target = getattr(par, key)
            target.val = not target.eval()
            return "%s %s" % (key, "on" if target.eval() else "off")
        if key == "Port":
            if not typed.isdigit() or not 1024 <= int(typed) <= 65535:
                return "type a port number 1024..65535, then Enter"
            par.Port.val = int(typed)
            return "port %s" % typed
        if key.startswith("Hotkey") and hasattr(par, key):
            value = typed.lower().replace(" ", "")
            if value == "default":
                value = ""
            elif value != OFF:
                try:
                    parse_hotkey(value)
                except ValueError as exc:
                    return str(exc)
            getattr(par, key).val = value
            return "%s: %s" % (key, effective_hotkey(value, key))
        if key == "Autosave" and hasattr(par, "Autosave"):
            if not typed.isdigit():
                return "type the minutes between backups (0 = off), then Enter"
            par.Autosave.val = min(600, int(typed))
            return "autosave %s" % ("every %s min" % typed if int(typed) else "off")
        if key == "Libraryfolder" and hasattr(par, "Libraryfolder"):
            if typed:
                return set_library(self.comp, "" if typed.lower() == "default" else typed)
            move = PENDING.pop("move", None)
            if move:
                tox, files, conflicts = library.copy_library(*move)
                note = "; kept %d of the new folder's own (same name, other file): %s" % (
                    len(conflicts), ", ".join(conflicts[:3])) if conflicts else ""
                return "copied %d .tox and %d asset file(s) into %s%s" % (tox, files, short_path(move[1]), note)
            return ""
        if key == "Install":
            from .. import install
            return install.install_from(self.comp, self.env.config.get("repo") or "").splitlines()[0]
        if key == "Uninstall":
            if PENDING.get("uninstall") != self.comp.path:
                PENDING["uninstall"] = self.comp.path
                return "press Enter again to remove tdmcp from this TouchDesigner (TD's own ui.tox comes back)"
            PENDING.pop("uninstall", None)
            from .. import install
            return install.uninstall_here()
        if key == "Installed":
            return "tdmcp is installed in this TouchDesigner; this project's copy is switched off at the next start"
        if key == "Reload":
            from .. import maintenance
            return maintenance.reload(self.env)
        if key == "Update":
            pending = PENDING.get("update")
            if pending and pending.get("newer") and updater.is_newer(pending["version"], VERSION):
                PENDING.pop("update", None)
                try:
                    return updater.apply_release(self.comp, pending, repo=self.env.config.get("repo"))
                except updater.UpdateError as exc:
                    return str(exc)
            try:
                release = updater.check()
            except updater.UpdateError as exc:
                return str(exc)
            if not release["newer"]:
                return "tdmcp %s is up to date (latest: %s)" % (VERSION, release["version"])
            PENDING["update"] = release
            return "update %s available (current %s) — Enter again to install" % (release["version"], VERSION)
        if key in ("Connect", "Disconnect") and self.link is not None:
            port = int(par.Port.eval())
            message = (self.link.connect(port, repo=self.env.config.get("repo"))
                       if key == "Connect" else self.link.disconnect())
            return self._finish_link_change(port, message)
        if key.startswith("Client:") and self.link is not None and hasattr(self.link, "connect_client"):
            cid = key.split(":", 1)[1]
            port = int(par.Port.eval())
            current = self.link.describe_client(cid, port)
            if current.startswith(self.link.CLIENTS[cid]["label"] + ": connected"):
                message = self.link.disconnect_client(cid)
            else:
                message = self.link.connect_client(cid, port, repo=self.env.config.get("repo"))
            return self._finish_link_change(port, message)
        return ""

    def _finish_link_change(self, port, message):
        par = self.comp.par
        if hasattr(par, "Claudecode"):
            par.Claudecode.val = self.link.describe(port)
        try:
            from .. import instances
            instances.refresh_frog(self.comp)
        except Exception:
            pass
        return message
