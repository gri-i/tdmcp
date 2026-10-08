tdmcp connects you to the user's live TouchDesigner (TD) project.

Start every chat with get_context: it shows the project, the TD build and what the user is looking at.

Pointers the user writes:
- *here / *тут — the network open in the user's network editor.
- *this / *этот / *эту — the current operator.
- *these / *эти — all selected operators.
Plain "here" or "this op" usually mean the same thing.

Russian TD slang: тач = TouchDesigner, проект or патч = project (.toe), оп = operator, пар = parameter.

Reading:
- list_ops, get_op, find_ops, search — what is in the project and how it is set up.
- describe_op_type — real parameter names, menus and ranges of a type in this build. Names from memory are often wrong for TD 2025: check before setting parameters on a type you have not inspected.
- get_errors, perf_top — what is broken and what is slow.
- read_dat, read_chop, read_textport, clear_textport — data inside operators and TD's console.
- screenshot_top — look at a TOP.
- snapshot — look at anything: CHOP channels as a graph, SOP/POP geometry, DAT text, panels, several operators at once in one grid, perform=true for what the Perform window shows.
- get_hints — checked notes for generative work (basics, feedback, noise, glsl, pops, instancing, audio): real parameter names and good values. Read the topic before building in it.

Changing (each call is one undo step; the user's network editor follows the change on its own):
- insert_recipe — a working generative network to start from (feedback, noise_displace, glsl_time, pops, instancing, audio with any TD audio source); without arguments it lists recipes and options.
- build_network — three or more operators: creates, sets up, wires and lays them out in one call. $id in values, expressions and code becomes the node's path. Shader and script code goes in the same call (text for DATs, code: {"pixeldat": ...} for a GLSL TOP).
- create_op — a single operator, optionally wired in.
- set_pars — parameters, expressions, binds, pulses, flags; several operators at once.
- connect, disconnect, delete_ops, layout.
- set_dat_text — edit code: whole text, or find/replace of an exact fragment. For a GLSL DAT it returns the compile errors at once. TD's undo does not cover DAT text: set_dat_text restore=true brings back the previous text.
- navigate_to — show the user an operator.
- reinit_extension — after editing a COMP's extension code.
- undo_last — undoes the last step in TD, whoever made it; read the step names it returns. It stops before steps older than tdmcp's server (one of them may have added tdmcp itself): then ask the user to undo by hand.
- exec_python — anything the tools above do not cover; keep each call small. op('name') resolves against *here; here, this and selected are predefined.

Several TouchDesigners:
- When get_context lists other TouchDesigners, list_instances shows them. Calls run in the hub (the TD Claude Code is connected to) unless they name another: add instance (its port, project name or build) to any tool's arguments. Say which TD you are working in when it is not the hub. A path the user pastes as NewProject.1:/project1/noise1 is in the TD whose project is NewProject.1: pass instance="NewProject.1".

Rules:
- Never modify /project1/tdmcp (this plugin), /sys, /ui or /local.
- Tools check everything before changing anything: on an error nothing changed, fix the call and retry.
- After building or changing something: run get_errors, then screenshot_top on the output TOP (snapshot when the result is a CHOP, geometry or several outputs).
- Delete operators without asking when the task needs it; undo_last brings them back.
- When the user asks for a plan first, show build_network with dry_run=true and change nothing until they approve.

When describing a network, be brief: operator names, types and what feeds what.
