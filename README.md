# tdmcp

MCP server that runs inside TouchDesigner, so Claude Code can see and edit a live project.

Status: 0.1.0, stage 1 of the roadmap. Read-only tools: `get_context`, `list_ops`.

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
| Allow Python execution | on | gate for the future `exec_python` tool |
| Repo folder | set by bootstrap | where the code is loaded from |

## How it works

- `td/callbacks.py` is synced into the `callbacks` Text DAT. It only bridges TD to `src/tdmcp_core`.
- On each request the bridge checks file times (at most twice a second) and reloads `tdmcp_core` when anything changed, so code edits apply without touching TD.
- `tdmcp_core` never imports `td`: TD objects arrive in an `Env`, which keeps the core testable outside TD.
- Every request is logged in the `log` Table DAT inside the component.

## Development

```sh
cd tests && python3.11 -m unittest        # or TouchDesigner's own python3.11
scripts/smoke.sh 40500                     # against a running TD
```

## Layout

```
bootstrap.py              creates the component in TD
td/callbacks.py           Web Server DAT callbacks (bridge + hot reload)
src/tdmcp_core/           protocol, registry, HTTP layer, tools
agent/instructions.md     instructions sent to the agent on initialize
tests/                    unittest with a fake TD
scripts/smoke.sh          curl checks of a live server
```
