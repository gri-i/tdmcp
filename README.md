# tdmcp

MCP server that runs inside TouchDesigner, so Claude Code can see and edit a live project.

Status: 0.2.0, stage 2 of the roadmap: read tools and `exec_python`.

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
| `exec_python` | Python inside TD as one undo step; `op()` resolves against *here |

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
3. Connect Claude Code once:

   ```sh
   claude mcp add --transport http --scope user tdmcp http://localhost:40500/mcp
   ```

4. Start a **new** Claude Code chat after TouchDesigner is running and ask: «Посмотри, что у меня в таче».

## Component parameters (page Tdmcp)

| Parameter | Default | What it does |
| --- | --- | --- |
| Server active | on | starts and stops the server |
| Port | 40500 | 40404 is left free for twozero |
| Local only | on | refuses connections from other machines |
| Allow Python execution | on | switches `exec_python` on and off |
| Repo folder | set by bootstrap | where the code is loaded from |

## How it works

- `td/callbacks.py` is synced into the `callbacks` Text DAT. It only bridges TD to `src/tdmcp_core`.
- On each request the bridge checks file times (at most twice a second) and reloads `tdmcp_core` when anything changed, so code edits apply without touching TD.
- TD re-runs the callbacks module every time the DAT cooks (with Sync to File, that is every request), so the bridge keeps its state on `sys._tdmcp_bridge`, not in module globals.
- The console is captured by wrapping `sys.stdout`/`sys.stderr` once per TD process (`sys._tdmcp_console`, 3000 lines). Output still reaches the Textport; other plugins that wrap the streams keep working.
- `describe_op_type` creates a probe operator inside `tdmcp/scratch` (cooking off) and destroys it at once; results are cached until the next reload.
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
src/tdmcp_core/           protocol, registry, HTTP layer, tools
agent/instructions.md     instructions sent to the agent on initialize
tests/                    unittest with a fake TD
scripts/smoke.sh          curl checks of a live server
scripts/mcp.py            call a tool of a live server from the shell
```
