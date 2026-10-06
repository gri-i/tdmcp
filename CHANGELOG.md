# Changelog

## 1.0.0 — 2026-10-06

First release.

- MCP server inside TouchDesigner (Streamable HTTP, port 40500, local only by default) for Claude Code.
- Read tools: get_context, list_ops, get_op, describe_op_type, find_ops, search, get_errors, perf_top, read_dat, read_chop, read_textport, clear_textport, screenshot_top.
- Write tools, one undo step each, checked before anything changes: create_op, set_pars, connect, disconnect, delete_ops, set_dat_text (GLSL errors at once, restore), navigate_to, reinit_extension, undo_last, build_network (dry_run, $id references), layout, exec_python.
- Generative layer: get_hints (basics, feedback, noise, glsl, pops, instancing, audio), insert_recipe (feedback, noise_displace, glsl_time, pops, instancing, audio from any TD source), Claude Code skill td-generative.
- Component: Connect / Disconnect Claude Code, status fields, autostart with the project.
- Launcher (hotkey): Create OP, Search OP, Search Code, Local .tox library, Copy paths, Settings.
- Release .tox with the code inside; development install keeps hot reload from a folder.
