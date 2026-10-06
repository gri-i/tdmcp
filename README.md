# tdmcp

MCP server that runs inside TouchDesigner, so Claude Code can see and edit a live project.

Status: 0.6.0, stage 6 of the roadmap: the launcher.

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

- TouchDesigner 2025.32050 or newer (tested target: 2025.33230)
- Claude Code

## Install into a project

1. Open the project in TouchDesigner.
2. Open the Textport (Dialogs → Textport and DATs) and run one line, with your path to this folder:

   ```python
   TDMCP_REPO = '/path/to/tdmcp'; exec(open(TDMCP_REPO + '/bootstrap.py').read())
   ```

   This creates `/project1/tdmcp` with a Web Server DAT on `127.0.0.1:40500`. Save the project.
3. Connect Claude Code once: press **Connect Claude Code** on the component's Tdmcp page. It runs `claude mcp add --transport http --scope user tdmcp http://localhost:40500/mcp` (the CLI is found even though TD starts with a minimal PATH); without the CLI it adds only the `tdmcp` entry to `~/.claude.json`, keeping a `.tdmcp-backup` copy. The same by hand:

   ```sh
   claude mcp add --transport http --scope user tdmcp http://localhost:40500/mcp
   ```

4. Start a **new** Claude Code chat after TouchDesigner is running and ask: «Посмотри, что у меня в таче».

## Launcher

Press the hotkey (parameter **Launcher hotkey**, default `alt+space`) anywhere in TouchDesigner: a dark window with a green accent opens in the middle of the screen. Everything works from the keyboard: ↑↓ choose, Enter run, → deeper, ← back, Backspace on an empty line goes back, Esc closes.

| Tool | What it does |
| --- | --- |
| Create OP | pieces of a name find the type (`a de ou` → audiodeviceoutCHOP); ←/→ switch family (all, TOP, CHOP, SOP, POP, DAT, COMP, MAT); Enter creates it and you click where it goes, as in TD's own menu |
| Search OP | `name - type` in the network that was open and below; the editor follows the selection; → enters a COMP |
| Search Code | text in every DAT of /project1; the editor follows; Enter opens the DAT |
| Local | `.tox` library in `library/`: Enter inserts and you place it; `+name` saves the selected COMP; cmd/ctrl+delete twice moves a file to `library/.trash` |
| Copy paths | paths of the selected operators to the clipboard, comma-separated; also cmd/ctrl+shift+C anywhere in TD (plain cmd+C stays TD's own copy) |
| Settings | server on/off, port, local only, exec_python, hotkey (type the new value, then Enter), Connect/Disconnect Claude Code |

The window and its panel exist inside the tdmcp component (`launcher`, `launcher_win`, `keys`, `keys_launcher`) and are created on demand, also in components made before this stage. A closed window does not cook. When it opens it takes the keyboard (`setForeground`), so typing never reaches the network editor behind it; the logic lives in `src/tdmcp_core/launcher/` and is tested without TD.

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
| Repo folder | set by bootstrap | where the code is loaded from |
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
