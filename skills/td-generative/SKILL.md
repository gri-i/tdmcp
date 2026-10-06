---
name: td-generative
description: Build and tune generative visuals in a live TouchDesigner project through the tdmcp MCP server — feedback loops, noise and displace, GLSL shaders, POPs, instancing, audio-reactive patches. Use when the user asks for visuals, a look, an effect or a patch in TouchDesigner (тач), or to make something react to sound.
---

# Generative visuals in TouchDesigner with tdmcp

tdmcp is an MCP server inside the user's TouchDesigner. Its tools read and change the open project; every change is one undo step and the user's network editor follows it.

## Work in this order

1. `get_context` — project, TD build, what the user is looking at (*here, *this).
2. `get_hints` for the topic (basics, feedback, noise, glsl, pops, instancing, audio). The notes hold the real parameter names of this TD build and values that look good. Read basics once per chat.
3. Start from a recipe when one fits: `insert_recipe` without arguments lists them and their options (resolution, audio source...). Otherwise `build_network` with all nodes, wires, expressions and shader code in one call.
4. Adjust: `set_pars` (values, expressions, flags), `set_dat_text` (shaders, scripts — GLSL compile errors come back at once), `create_op` / `connect` for small additions.
5. Check yourself after every change: `get_errors` on the network, then `screenshot_top` on its output Null. Look at the picture and fix what is off before reporting back.
6. `perf_top` when the user mentions fps or stutter.

## Rules

- Never guess parameter names: get_hints, then describe_op_type for anything not covered. Tools refuse wrong names; read their suggestions.
- End chains with a Null and work against it.
- Non-Commercial TD caps textures at 1280 px a side; recipes adjust, your own builds must too.
- A feedback loop only grows while its output is being viewed or sent out.
- Plan first when the user asks for it: `build_network` or `insert_recipe` with `dry_run: true`, and change nothing until they agree.
- Mistakes: `undo_last` (it names what it undid); DAT text is not in TD's undo — `set_dat_text restore: true`.
- Talk to the user in their language; describe networks briefly: names, types, what feeds what.
