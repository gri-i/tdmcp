# glsl — shaders in a GLSL TOP (recipe: insert_recipe name=glsl_time)

- A new `glslTOP` docks three DATs: `<name>_pixel` (pixel shader), `<name>_compute`, `<name>_info` (compile log). In build_network write the shader with `"code": {"pixeldat": "..."}`; later edit it with set_dat_text on `<name>_pixel` — it cooks the TOP and returns compile errors with line numbers at once.
- Skeleton (checked):
  ```glsl
  uniform float uTime;
  out vec4 fragColor;
  void main() {
      vec2 uv = vUV.st;                                 // 0..1
      vec4 src = texture(sTD2DInputs[0], uv);           // input 0, if wired
      fragColor = TDOutputSwizzle(vec4(uv, 0.5 + 0.5*sin(uTime), 1.0));
  }
  ```
- Built-ins: `vUV` (texture coordinate), `sTD2DInputs[i]` (inputs), `uTDOutputInfo.res` = (1/w, 1/h, w, h) — aspect is `res.z / res.w`, `TDOutputSwizzle()` around the final colour.
- Uniforms: page Vectors — `vec0name: "uTime"`, `vec0valuex: {"expr": "absTime.seconds"}`; next ones vec1name/vec1valuex... Colours: page Colors (`color0name`, `color0rgbr/g/b`). CHOP arrays: page Arrays (`array0name`, `array0chop`).
- With no input the TOP needs its size: `outputresolution: "custom"`, `resolution: [w, h]`; `format: rgba16float` for smooth gradients.
- Errors: the TOP only warns "has compile errors"; the details are in `<name>_info` — get_errors and get_op show them.
- `glslmultiTOP` takes many inputs; `glslPOP` runs shaders on point attributes.
