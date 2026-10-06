"""Register tdmcp with Claude Code at user scope, for the Connect / Disconnect buttons of the component.

The claude CLI is preferred (`claude mcp add/remove --scope user`). TouchDesigner starts with a minimal PATH
(/usr/bin:/bin:... on macOS), so the CLI is also looked for where its installers put it. Without the CLI,
only the "tdmcp" entry of mcpServers in ~/.claude.json is changed, after a backup copy of the file.
"""

import glob
import json
import os
import shutil
import subprocess

NAME = "tdmcp"
POSIX_DIRS = ("~/.local/bin", "~/.claude/local", "/usr/local/bin", "/opt/homebrew/bin", "~/.npm-global/bin",
              "~/.bun/bin", "~/.volta/bin")
WINDOWS_DIRS = (r"%USERPROFILE%\.local\bin", r"%APPDATA%\npm", r"%LOCALAPPDATA%\Programs\claude")
TIMEOUT = 30


def url_for(port):
    return "http://localhost:%d/mcp" % int(port)


def search_dirs():
    dirs = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d]
    extra = WINDOWS_DIRS if os.name == "nt" else POSIX_DIRS
    dirs += [os.path.expandvars(os.path.expanduser(d)) for d in extra]
    dirs += sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin")), reverse=True)
    seen = []
    for d in dirs:
        if d not in seen:
            seen.append(d)
    return seen


def find_claude():
    return shutil.which("claude", path=os.pathsep.join(search_dirs()))


def run_cli(args, runner=None):
    """Run the claude CLI with a full PATH (an npm install needs node next to it). Returns (code, output)."""
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join(search_dirs())
    proc = (runner or subprocess.run)(args, capture_output=True, text=True, timeout=TIMEOUT, env=env)
    return proc.returncode, ((proc.stdout or "") + (proc.stderr or "")).strip()


def config_path():
    return os.path.expanduser("~/.claude.json")


def registered(config=None):
    """The URL tdmcp is registered with at user scope, or None."""
    try:
        with open(config or config_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    entry = (data.get("mcpServers") or {}).get(NAME)
    return entry.get("url") if isinstance(entry, dict) else None


def _edit_config(change, config=None):
    """Change mcpServers in ~/.claude.json and nothing else; keep a backup next to it."""
    path = config or config_path()
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        data = json.loads(text) if text.strip() else {}
    except FileNotFoundError:
        text, data = "", {}
    if not isinstance(data, dict):
        raise ValueError("%s is not a JSON object; not touching it" % path)
    if text:
        with open(path + ".tdmcp-backup", "w", encoding="utf-8") as fh:
            fh.write(text)
    servers = data.setdefault("mcpServers", {})
    change(servers)
    tmp = path + ".tdmcp-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def connect(port, runner=None, finder=find_claude, config=None):
    url = url_for(port)
    if registered(config) == url:
        return "already connected: Claude Code has tdmcp at %s" % url
    exe = finder()
    if exe:
        run_cli([exe, "mcp", "remove", NAME, "--scope", "user"], runner)  # an old URL; fine if absent
        code, out = run_cli([exe, "mcp", "add", "--transport", "http", "--scope", "user", NAME, url], runner)
        if code == 0:
            return "connected: Claude Code has tdmcp at %s (via %s); start a new Claude Code chat" % (url, exe)
        why = "claude mcp add failed (%s)" % (out.splitlines()[-1] if out else "exit %d" % code)
    else:
        why = "claude CLI not found"
    _edit_config(lambda servers: servers.__setitem__(NAME, {"type": "http", "url": url}), config)
    return "connected by editing ~/.claude.json (%s); start a new Claude Code chat" % why


def disconnect(runner=None, finder=find_claude, config=None):
    if registered(config) is None:
        return "not connected: Claude Code has no tdmcp entry"
    exe = finder()
    if exe:
        run_cli([exe, "mcp", "remove", NAME, "--scope", "user"], runner)
        if registered(config) is None:
            return "disconnected: tdmcp removed from Claude Code (via %s)" % exe
    _edit_config(lambda servers: servers.pop(NAME, None), config)
    return "disconnected by editing ~/.claude.json"


def describe(port, config=None):
    """One line for the component's status parameter."""
    url = registered(config)
    if url is None:
        return "Claude Code: not connected"
    if url == url_for(port):
        return "Claude Code: connected (%s)" % url
    return "Claude Code: registered at %s, but this server listens on %d — press Connect" % (url, int(port))
