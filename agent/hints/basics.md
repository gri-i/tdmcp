# basics — how generative networks behave in TD 2025 (checked on builds 2025.33230 and 2025.32820)

- End every chain with a Null (`nullTOP`, `nullCHOP`, `nullPOP`) and point viewers, outputs and references at it: the chain can then change without breaking what depends on it.
- TD cooks lazily: an operator updates only while something pulls it (a viewer, an output, an expression, a render). A chain nobody looks at stays frozen — and a feedback loop does not grow.
- Time: `absTime.seconds` runs always; `me.time.seconds` follows the timeline and stops when it is paused. Animate with expressions such as `{"expr": "absTime.seconds*0.25"}`.
- Resolution: generators take `outputresolution: "custom"` plus the `resolution` group, e.g. `"resolution": [1920, 1080]`. **Non-Commercial TD caps textures at 1280 px a side** (warning "Resolution limited to max 1280x1280"); insert_recipe scales its default down by itself.
- Formats: `rgba8fixed` for pictures, `rgba16float` for smooth gradients and HDR glow, `rgba32float` when pixels are data (positions for instancing, signed values). Set `format` on the generator.
- Noise TOP defaults to `mono: true`, `amp: 0.5`, `offset: 0.5` (values 0..1). For colour use `mono: false`; for signed data use `offset: 0`.
- Parameter names change between builds: call describe_op_type before setting parameters on a type you have not checked. set_pars, create_op and build_network refuse wrong names and list close ones.
- TD 2025 uses POPs for geometry: a new Geometry COMP contains a `torusPOP`. SOPs still work, POPs are the GPU path.
- A Render TOP's background is transparent by default (`bgcolora: 0`); set `bgcolora: 1` for black.
- After a change: get_errors on the network, then screenshot_top on its output Null.
- Topics: feedback, noise, glsl, pops, instancing, audio. Recipes (insert_recipe) are working starting points for each.
