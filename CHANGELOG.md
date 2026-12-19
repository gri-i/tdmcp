# Changelog

## 1.3.1 — 2026-11-30

- GitHub Releases updater: **Check / update tdmcp** button on the component and **Settings → Check for updates** in the launcher check `gri-i/tdmcp` releases and update both `/ui/tdmcp` installs and embedded `.tox` copies.
- AI clients: added **Codex** (`codex mcp add` / `~/.codex/config.toml`, skill in `~/.agents/skills`) and **Antigravity** (`agy mcp add` / `~/.gemini/config/mcp_config.json`, skill in `~/.gemini/config/skills`) alongside **Claude Code**. **Connect** / **Disconnect** and the frog status cover all detected clients; Launcher → **Settings** also lets you toggle each client individually.
- Windows: fixed TouchDesigner exiting on the second heartbeat (`pid_alive` now checks processes via Win32 `OpenProcess` / `GetExitCodeProcess` instead of `os.kill(pid, 0)`, which sends `CTRL_C_EVENT` on Windows); also added `faulthandler` crash log (`~/.tdmcp/fault.log`) and Windows UAC elevation for installing into `ui.tox`.
- TouchDesigner 2025.32460 compatibility: `set_pars` holds `Momentary` parameters for one frame (`pulse(frames=1)`), and `get_op` displays `?` when a POP reports `numPrims = -1`.
- Install into TouchDesigner (`ui.tox` loader, `/ui/tdmcp`, settings in `~/.tdmcp/settings.json`, project copies switched off).
- Local: **Library folder** setting (typed or picked in a dialog; Enter again copies the old library over). Recent Projects: the journal lives in the library folder, so every machine sharing it sees the same list, with time, computer and TD build; projects from another computer are marked and looked for here by name.
- Locations: no preview any more (it covered the list); the operators it used are removed from the component.
- Launcher: operators are drawn in their family's colour, as in TD's OP menu (Create OP, Search OP, Search Code, Changes, the root search); the selected row brighter; Create OP's title takes the colour of the family filter. Colours come from TD's own theme (`ui.colors['TOP']` …); COMP, nearly black there, is lifted to grey.
- Launcher help: Settings → Help lists cheat sheets for every tool, `?` on an empty line opens the one for the tool at hand, typing searches the help, Help language switches Russian / English. The very first opening of the launcher shows "Getting started" once.

## 1.3.0 — 2026-10-08

- Launcher: Locations (saved views with a live preview of their output TOP), Recent Projects (with moved files found by name), Palette (Derivative's).
- Create OP also on Shift+Tab.
- Autosave: /project1 as .tox into Backup/ every 10 minutes when something changed, newest 20 kept.
- alt + mouse wheel over a parameter changes it (shift finer, cmd/ctrl coarser).

## 1.2.0 — 2026-10-08

- Launcher: typing on the root page searches tools, operator types, operators, the library and Changes at once.
- Launcher: Tab or a right click lists a row's actions (go to, copy path, open parameters; insert, show in Finder, delete; create, save or forget a default); a left click selects a row.
- Local: saving copies the files the COMP uses into library/assets (shared, each file once) and points its parameters there; inserting relinks them on another machine.
- Copied paths start with the project name while several TouchDesigners run.
- Settings: Reload tdmcp — the code and the component's own scripts (callbacks, keys, parameter buttons, ticker).
- snapshot tool: any operator as a picture (CHOP graph, rendered SOP/POP/geometry, DAT text, panels), up to 9 in one captioned grid, the Perform window.

## 1.1.0 — 2026-10-08

- Launcher takes the keyboard as soon as it opens, no click needed; typing never reaches the network editor behind it.
- Frog button: flat pixel art in one colour per state, a little taller than the "Pane Layout" text.
- Default launcher hotkey on macOS: alt+shift+k. A hotkey that is also one of TD's menu shortcuts (alt+k is the Key Manager) is reported once.
- Hotkeys per tool: Create OP, Search OP, Search Code, Local, Changes (parameters on the Tdmcp page; `off` turns one off).
- Create OP: own defaults per type with `=`, kept in ~/.tdmcp/defaults for every project.
- Changes: what the agent created, changed or deleted, recorded by the server for every write tool, kept with the project until cleared.
- Several TouchDesigners, one Claude Code: the first TD is the hub on Port; TDs find each other through ~/.tdmcp/instances and the later one on a shared port moves to the next free one; list_instances, and an instance argument on every tool forwards the call; the next TD takes the hub's port over when it closes; the frog's tooltip and Settings list them.

## 1.0.1 — 2026-10-06

- Frog button in TD's top bar, right before "Pane Layout": click opens the launcher; green — server on and Claude Code connected, red — not connected or the last request failed, grey — server off; tooltip with version, port and connection.
- undo_last stops before steps older than tdmcp's server in this session: one of them may be the step that added tdmcp, and undoing it from inside a call removed the server mid-request (a likely cause of a TD crash on 2025.32820).
- perf_top lists operators that did not cook recently apart from the per-frame ones; their time is a one-off cook, and they no longer count in the per-frame total.
- scripts/fps_check.py: FPS with no calls vs. while calls keep coming. Scenario 10 now uses it.
- scripts/mcp.py is in the repository.
- README: reconnecting Claude Code after a TD restart.
- A wrong launcher hotkey is reported once, not on every key press.
- docs/scenarios.md: results of the 6 October run.

## 1.0.0 — 2026-10-06

First release.

- MCP server inside TouchDesigner (Streamable HTTP, port 40500, local only by default) for Claude Code.
- Read tools: get_context, list_ops, get_op, describe_op_type, find_ops, search, get_errors, perf_top, read_dat, read_chop, read_textport, clear_textport, screenshot_top.
- Write tools, one undo step each, checked before anything changes: create_op, set_pars, connect, disconnect, delete_ops, set_dat_text (GLSL errors at once, restore), navigate_to, reinit_extension, undo_last, build_network (dry_run, $id references), layout, exec_python.
- Generative layer: get_hints (basics, feedback, noise, glsl, pops, instancing, audio), insert_recipe (feedback, noise_displace, glsl_time, pops, instancing, audio from any TD source), Claude Code skill td-generative.
- Component: Connect / Disconnect Claude Code, status fields, autostart with the project.
- Launcher (hotkey): Create OP, Search OP, Search Code, Local .tox library, Copy paths, Settings.
- Release .tox with the code inside; development install keeps hot reload from a folder.
