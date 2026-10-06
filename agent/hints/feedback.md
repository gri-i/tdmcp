# feedback — trails, smears and growth with a Feedback TOP (recipe: insert_recipe name=feedback)

- A loop: source → `feedbackTOP` → changes → back into the mix. The Feedback TOP's input is only the start/reset image; its `top` parameter names the operator whose last frame it returns (usually the output Null of the loop): `"top": "$out"` in build_network.
- Classic chain (checked): `noiseTOP seed` → `levelTOP shape` (inlow 0.62, inhigh 0.72: keep only the peaks) → `feedbackTOP fb` → `transformTOP drift` (sx/sy 1.01 zoom out, rotate 0.6 degrees per frame, extend zero) → `levelTOP fade` (brightness1 0.95 = decay) → `compositeTOP mix` with operand `brightest` of shape and fade → `nullTOP out`.
- Fade with Level `brightness1`, not `opacity`: opacity only lowers alpha, the colour survives every pass and the frame fills up within seconds.
- Operand: `brightest` keeps the brightest pixel and never blows out; `add` grows to white unless the fade is strong (brightness1 about 0.8); `over` hides the trails.
- Decay = how long trails live: fade brightness1 0.9 short, 0.97 long. Zoom above 1 sends trails outward, below 1 pulls them in; rotate in degrees per frame.
- Colour drift: put an `hsvadjustTOP` (hueoffset 0.003) inside the loop after fade.
- The loop advances one step per cooked frame: if the output is not being viewed or sent out, nothing accumulates. Reset: pulse `fb.resetpulse`.
- Resolution of the loop follows its input: set it on the source (noise `resolution`).
