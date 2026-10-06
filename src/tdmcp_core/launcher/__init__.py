"""The launcher: a keyboard-only window for quick actions in TouchDesigner (stage 6).

core.Launcher is plain Python (state, matching, keys); it talks to TD only through a context object
(td_context.TDContext inside TouchDesigner, a fake one in tests)."""
