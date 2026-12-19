# tdmcp

MCP server that runs inside TouchDesigner, so AI coding agents (Claude Code, Codex, Antigravity) can see and edit a live project.

Version 1.3.1. macOS (Intel and Apple Silicon) and Windows; TouchDesigner 2025.32050 or newer, checked on 2025.32820 and 2025.33230.

## Tools

| Tool | What it gives the agent |
| --- | --- |
| `get_context` | project, TD build, *here (open network), *this (current op), *these (selected) |
| `list_ops` | operators of a network: type, flags, what feeds what (depth 0–3) |
| `get_op` | one or more operators: flags, inputs/outputs, resolution/channels/rows, errors, changed parameters (`all_pars` for all) |
| `describe_op_type` | real parameter names of a type in this build: style, default, menu entries, clamp range, help |
| `find_ops` | operators by name and/or type |
| `search` | text in DAT code, parameter expressions and binds, parameter values |
| `get_errors` | errors, warnings, broken expressions, grouped Python tracebacks from the console |
| `perf_top` | slowest operators (CPU/GPU ms), target and real FPS, timeline state |
| `read_dat`, `read_chop` | DAT text or table with line numbers; CHOP channels, downsampled |
| `read_textport`, `clear_textport` | tdmcp's copy of the console (print output and script errors) |
| `screenshot_top` | a TOP as PNG, 512 px on the long side by default |
| `snapshot` | any operator as a picture: a TOP's image, a CHOP's channels as a graph, a SOP's, POP's or Geometry COMP's geometry rendered from a 3/4 view, a DAT's text, a panel; several (up to 9) as one grid with numbered captions; `perform=true` adds the Perform window |
| `get_hints` | checked notes per topic: basics, feedback, noise, glsl, pops, instancing, audio |
| `create_op` | one operator in free space right of the network, optionally wired in (or into an existing wire) |
| `set_pars` | values, expressions, binds, pulses, defaults, parameter groups, flags, comment; checked before anything changes |
| `connect`, `disconnect` | wiring, including COMP connectors |
| `delete_ops` | delete operators with their docked DATs |
| `set_dat_text` | whole text, find/replace or append; GLSL compile errors come back at once; `restore` brings back the previous text |
| `navigate_to` | show an operator in the user's network editor |
| `reinit_extension` | re-initialize a COMP's extensions |
| `undo_last` | undo or redo the last TD steps, whoever made them |
| `build_network` | several operators in one call: create, set up (`$id` references, shader/script code), wire, lay out; `dry_run` returns the plan |
| `layout` | tidy operators into chains wired left to right |
| `insert_recipe` | a checked generative network in its own COMP: feedback, noise_displace, glsl_time, pops, instancing, audio (source: device, file, stream, ndi, movie, oscillator) |
| `exec_python` | Python inside TD as one undo step; `op()` resolves against *here |

Every tool that changes the project is one undo step (`tdmcp: <tool>` in Edit → Undo), and the user's network editor follows the change.

## Requirements

- TouchDesigner 2025.32050 or newer (checked: 2025.32820, 2025.33230). Non-Commercial works; textures are capped at 1280 px there.
- Claude Code (the `claude` CLI).

## Install (release)

1. Download the `.tox` from the latest GitHub release and drag it into your project (any network; `/project1` is usual).
2. On the component's **Tdmcp** page press **Connect AI clients** (or connect individual clients in Launcher → **Settings**). It registers `tdmcp` (`http://localhost:40500/mcp`) and installs the `td-generative` skill for detected clients:
   - **Claude Code**: `claude mcp add --transport http --scope user tdmcp http://localhost:40500/mcp` (or `~/.claude.json`), skill in `~/.claude/skills/td-generative`.
   - **Codex**: `codex mcp add tdmcp --url http://localhost:40500/mcp` (or `~/.codex/config.toml`), skill in `~/.agents/skills/td-generative`.
   - **Antigravity**: `agy mcp add --type http tdmcp http://localhost:40500/mcp` (or `~/.gemini/config/mcp_config.json`), skill in `~/.gemini/config/skills/td-generative`.
   Config edits keep a `.tdmcp-backup` copy.
3. Save the project. The server starts with it whenever **Server active** is on.
4. Start a **new** Claude Code chat and ask, for example: «Посмотри, что у меня в таче».

The release carries its code inside (`code` COMP) and unpacks it once into `~/.tdmcp/cache/<hash>/`; no folder next to the project is needed. The `.tox` is built in the oldest TD at hand; loading it into an older build than it was saved in makes TD ask "File load version conflict" — answer OK.

## First phrases

- «Что у меня *тут?» — the network you are looking at.
- «Почему *этот красный?» — errors of the current operator.
- «Собери фидбек с шумом и покажи результат» — a recipe, checked with get_errors and a screenshot.
- «Сделай это аудиореактивным от микрофона» — the audio recipe with source device.
- «Подними fps» — perf_top, then fixes.
- «Откати последнее» — undo_last.

## Troubleshooting

| What you see | What to do |
| --- | --- |
| Claude Code has no tdmcp tools | TouchDesigner must be running with the project open; start a new Claude Code chat; check the component's **Claude Code** field, press **Connect** again |
| `Connection refused` on 40500 | **Server active** is off, another program uses the port (change **Port**, press Connect), or the component was deleted |
| Claude Code field says another port | press **Connect Claude Code** — it re-registers the current port |
| "Resolution limited to max 1280x1280" | Non-Commercial licence; recipes already scale down, keep your own builds at 1280 or less |
| Launcher does not open | check **Launcher hotkey** (empty = alt+shift+k on macOS, ctrl+shift+space on Windows); another app may own the combination |
| A TD dialog opens with the launcher and takes the keyboard | the hotkey is also TouchDesigner's own shortcut (alt+k is Dialogs > Key Manager); the textport says which one, pick another |
| A shader edit broke something | `set_dat_text` with `restore` — TD's undo does not cover DAT text |
| Tools stopped working after TouchDesigner restarted | Claude Code does not retry a server that went away: in Claude Code run `/mcp`, pick **tdmcp**, **Reconnect** (or start a new chat) |
| `undo_last` says "stopped before …" | that step is older than tdmcp's server and may be the one that added tdmcp; undoing it from a tool call could remove the server mid-call and crash TD, so undo it in TD by hand |
| **Last error** shows a server error | the Textport has the traceback; `read_textport` shows it to the agent |

## Development install

1. Open the project in TouchDesigner.
2. In the Textport (Dialogs → Textport and DATs) run one line, with your path to this folder:

   ```python
   TDMCP_REPO = '/path/to/tdmcp'; exec(open(TDMCP_REPO + '/bootstrap.py').read())
   ```

   This creates `/project1/tdmcp` that loads its code from the folder and reloads it on every change.
3. Press **Connect Claude Code** as above. Link the skill instead of copying it: `ln -s "$PWD/skills/td-generative" ~/.claude/skills/td-generative`.

Release build, inside TouchDesigner (best the oldest supported build):

```python
TDMCP_REPO = '/path/to/tdmcp'; exec(open(TDMCP_REPO + '/scripts/build_release.py').read())
```

It writes `release/tdmcp-<version>.tox` and `release/tdmcp.tox`; the project stays as it was.

## Several TouchDesigners

Two TDs with tdmcp on one computer work with one Claude Code. The first takes **Port** (40500) and is the hub: Claude Code is registered there. Each TD writes a small file about itself into `~/.tdmcp/instances`; when two claim the same port (TD's Web Server DAT shares a taken port instead of failing, and one of them then gets every request), the one that started later moves to the next free port (40501...), shown in **Listening on**. Claude sees them with `list_instances` (`get_context` mentions them too) and works in another one by adding `instance` — its port, project name or build — to any call; calls without it run in the hub. When the hub closes, the other TD takes 40500 over within a couple of seconds, so Claude Code keeps its address (if a call fails right then, `/mcp` reconnects). The frog's tooltip and Settings list the TDs and which one is the hub. An Execute DAT (`ticker`) inside the component does this every couple of seconds; components made earlier get it on the first request, server start or key press in that TD.

## Launcher

Open it with the hotkey or the **frog button** in TouchDesigner's top bar (next to the palette button, before "Pane Layout"). The frog is flat pixel art in one colour, and the colour is the state: green — server on and Claude Code connected; red — Claude Code not connected or the last request failed; grey — server off. Hover it for version, port and connection. The button lives in TD's own interface, so tdmcp puts it back every time its server starts.

Press the hotkey (parameter **Launcher hotkey**, default `alt+shift+k` on macOS, `ctrl+shift+space` on Windows) anywhere in TouchDesigner: a dark window with a green accent opens in the middle of the screen. Tools have hotkeys of their own (macOS defaults, parameters on the Tdmcp page): Create OP `alt+shift+n` and `shift+tab` (plain Tab stays TouchDesigner's own dialog), Search OP `alt+shift+f`, Search Code `alt+shift+g`, Local `alt+shift+l`, Changes none; empty means the default, `off` none. On Windows only the launcher has one until TD's Windows shortcuts are checked. A tool's hotkey also switches tools while the launcher is open. Typing on the root page searches everything at once: tools, operator types (Enter creates), operators of the project (Enter goes there), the library (Enter inserts) and Changes. **Tab** — or a right click on a row — lists what can be done with that row (operator: go to, copy path, open parameters; library file: insert, show in Finder/Explorer, delete; type: create, save or forget its default); Tab or ← goes back. A left click selects a row. Everything works from the keyboard: ↑↓ choose, Enter run, → deeper, ← back, Backspace on an empty line goes back, Esc closes. Operators are drawn in their family's colour, as in TD's OP menu (the colours of TD's theme, `ui.colors['TOP']` and so on: TOP violet, CHOP green, SOP blue, POP blue-violet, DAT pink, COMP grey, MAT yellow); the selected row is brighter, and Create OP's title takes the colour of its family filter. `?` on an empty line opens the help for the tool you are in; the very first opening of the launcher shows "Getting started" once.

| Tool | What it does |
| --- | --- |
| Create OP | pieces of a name find the type (`a de ou` → audiodeviceoutCHOP); ←/→ switch family (all, TOP, CHOP, SOP, POP, DAT, COMP, MAT); Enter creates it and you click where it goes, as in TD's own menu. Own defaults: select an operator set up the way you like, type `=` and Enter — new ones of that type come with its parameters (values, expressions, binds) and bypass/viewer/cooking flags; kept in `~/.tdmcp/defaults` for every project, marked "own default" in the list; `=` also lists them to forget, or cmd/ctrl+delete twice on the type. The agent's tools ignore them |
| Search OP | `name - type` in the network that was open and below; the editor follows the selection; → enters a COMP |
| Search Code | text in every DAT of /project1; the editor follows; Enter opens the DAT |
| Local | `.tox` library in **Library folder** (Settings or the Tdmcp page; empty = `Documents/tdmcp/library`, `library/` in the repo while developing — put it on Google Drive or Dropbox to share it between machines; after changing it, Enter again copies the old one over): Enter inserts and you place it; `+name` saves the selected COMP and copies the files its file parameters use (movies, audio, images, shaders) into `library/assets` — one shared folder, a file kept once — pointing the parameters there; inserting points such parameters at this machine's `library/assets`; cmd/ctrl+delete twice moves a file to `library/.trash` |
| Locations | views of the network editor saved by name with `+name` (network, position, zoom), kept with the project; Enter goes there; cmd/ctrl+delete twice forgets it |
| Recent Projects | tdmcp's journal in the library folder (`recent.json`: when each project was open, on which computer, in which TD build — shared by every machine using that library) plus TouchDesigner's recent files; a moved file, or one from another computer, is found by name (Spotlight); Enter opens it in this TD |
| Palette | Derivative's palette; Enter inserts, then click to place |
| Changes | operators Claude created, changed or deleted, newest first; the editor follows, Enter goes there; deleted ones are marked gone. Kept in the component, saved with the project, until you clear it: cmd/ctrl+delete twice |
| Copy paths | paths of the selected operators to the clipboard, comma-separated; with several TouchDesigners open each path starts with the project (`NewProject.1:/project1/noise1`); also cmd/ctrl+shift+C anywhere in TD (plain cmd+C stays TD's own copy) |
| Settings | **Help** (cheat sheets for every tool, searchable; also `?` on an empty line in any tool), **Help language** (Russian / English, kept in `~/.tdmcp/help.json`), server on/off, port, local only, exec_python, the hotkeys (type the new value, `off` or `default`, then Enter), Connect/Disconnect AI clients (Claude Code, Codex, Antigravity), Check for updates (GitHub Releases), Reload tdmcp (the code and the component's own scripts, e.g. after installing from an older .tox) |

The window and its panel exist inside the tdmcp component (`launcher`, `launcher_win`, `keys`, `keys_launcher`) and are created on demand, also in components made before this stage. A closed window does not cook. When it opens it takes the keyboard by itself, no click needed: its panel gets TouchDesigner's focus at once, and typing never reaches the network editor behind it (a key pressed within about 0.1 s of the hotkey may be dropped). A hotkey that is also one of TouchDesigner's menu shortcuts is reported once in the textport; the logic lives in `src/tdmcp_core/launcher/` and is tested without TD.

Also in the component: **Autosave** — every 10 minutes (parameter, `0` = off), when something changed, `/project1` is saved as a `.tox` into `Backup/` next to the project, the newest 20 kept (a `.toe` cannot be copied from inside TD without the open project becoming the copy; to bring a backup back, drop the `.tox` into a new project). **alt + mouse wheel** over a parameter in the parameter panel changes it: shift for finer, cmd/ctrl for coarser steps; numbers in constant mode only.

## Generative layer

- `agent/hints/*.md` — notes served by `get_hints`, written and checked on TD 2025.33230.
- `src/tdmcp_core/recipes/` — recipes as code (build_network steps with options); `insert_recipe` builds them into a COMP with an `out1` Out TOP. Default resolution 1920x1080; on Non-Commercial TD it is scaled to fit 1280 px.
- `skills/td-generative/SKILL.md` — skill for Claude Code: the order of work (context → hints → recipe or build → adjust → errors and screenshot). Install by linking it into `~/.claude/skills`:

  ```sh
  ln -s "$PWD/skills/td-generative" ~/.claude/skills/td-generative
  ```

## Component parameters (page Tdmcp)

| Parameter | Default | What it does |
| --- | --- | --- |
| Server active | on | starts and stops the server |
| Port | 40500 | 40404 is left free for twozero |
| Local only | on | refuses connections from other machines |
| Allow Python execution | on | switches `exec_python` on and off |
| Repo folder (development) | set by bootstrap, empty in a release | where the code is loaded from; empty = the code embedded in the component |
| Version | read-only | tdmcp version |
| Connect / Disconnect Claude Code | pulse | registers or removes tdmcp in Claude Code (user scope); the result also shows in TD's status bar |
| Claude Code | read-only | whether Claude Code knows this server and at which address |
| Last error | read-only | last failed request or button |
| Requests | read-only | tool calls served since the component was created |

The server starts with the project whenever **Server active** is on (it is saved with the .toe).

## How it works

- `td/callbacks.py` is synced into the `callbacks` Text DAT. It only bridges TD to `src/tdmcp_core`.
- On each request the bridge checks file times (at most twice a second) and reloads `tdmcp_core` when anything changed, so code edits apply without touching TD.
- TD re-runs the callbacks module every time the DAT cooks (with Sync to File, that is every request), so the bridge keeps its state on `sys._tdmcp_bridge`, not in module globals.
- The console is captured by wrapping `sys.stdout`/`sys.stderr` once per TD process (`sys._tdmcp_console`, 3000 lines). Output still reaches the Textport; other plugins that wrap the streams keep working.
- `describe_op_type` creates a probe operator inside `tdmcp/scratch` (cooking off) and destroys it at once; results are cached until the next reload. `create_op` and `build_network` use the same probes to check parameter names before they change anything.
- TD's undo does not record DAT text set from Python, so `set_dat_text` keeps up to 20 earlier texts per DAT on `sys._tdmcp_dat_history`.
- After some changes TD records its own "Move Node" steps (docked DATs settling); `undo_last` folds them into the real step.
- `tdmcp_core` never imports `td`: TD objects arrive in an `Env`, which keeps the core testable outside TD.
- Every request is logged in the `log` Table DAT inside the component.

## Development

```sh
cd tests && python3.11 -m unittest        # or TouchDesigner's own python3.11
scripts/smoke.sh 40500                     # against a running TD
scripts/mcp.py get_op '{"path": "/project1/fixtures/noise1"}'   # call any tool from the shell
echo 'op("noise1").par.amp' | scripts/mcp.py exec_python -
scripts/fps_check.py 20                    # FPS with no calls vs. while calls keep coming
```

Test fixtures live in `/project1/fixtures` of `dev.toe`: a small noise → level → null chain with a broken expression, an LFO, a failing script and a table.

## Layout

```
bootstrap.py              creates the component in TD
td/callbacks.py           Web Server DAT callbacks (bridge + hot reload)
td/parexec.py             Parameter Execute DAT: Connect / Disconnect buttons
td/keys.py                Keyboard In DAT callbacks: launcher hotkey and keys
src/tdmcp_core/           protocol, registry, HTTP layer, tools
agent/instructions.md     instructions sent to the agent on initialize
agent/hints/              notes for get_hints
skills/td-generative/     Claude Code skill
tests/                    unittest with a fake TD
scripts/smoke.sh          curl checks of a live server
scripts/mcp.py            call a tool of a live server from the shell
```
