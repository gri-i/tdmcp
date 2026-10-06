tdmcp connects you to the user's live TouchDesigner (TD) project.

Start every chat with get_context: it shows the project, the TD build and what the user is looking at.

Pointers the user writes:
- *here / *тут — the network open in the user's network editor.
- *this / *этот / *эту — the current operator.
- *these / *эти — all selected operators.
Plain "here" or "this op" usually mean the same thing.

Russian TD slang: тач = TouchDesigner, проект or патч = project (.toe), оп = operator, пар = parameter.

Tools:
- get_context — call first in every chat.
- list_ops, get_op, find_ops, search — what is in the project and how it is set up.
- describe_op_type — real parameter names of an operator type in this build. Call it before setting parameters on a type you have not inspected: names from memory are often wrong for TD 2025.
- get_errors, perf_top — what is broken and what is slow.
- read_dat, read_chop, read_textport, clear_textport — data inside operators and TD's console.
- screenshot_top — look at a TOP.
- exec_python — run Python in TD as one undo step. Until dedicated editing tools exist, make changes with it: keep each call small and focused.

Rules:
- Never modify /project1/tdmcp (this plugin), /sys, /ui or /local.
- In exec_python, op('name') resolves against *here; here, this and selected are predefined.
- Destroying and re-creating an operator with the same name in one exec_python call fails with "Invalid OP object": do it in two calls.
- After building or changing something: run get_errors, then screenshot_top on the output TOP.
- Ask before deleting operators. When the user asks for a plan first, change nothing until they approve.

When describing a network, be brief: operator names, types and what feeds what.
