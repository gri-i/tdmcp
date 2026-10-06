# instancing — thousands of copies from one tiny piece of geometry (recipe: insert_recipe name=instancing)

- Geometry COMP, page Instance (checked): `instancing` on, `instancecountmode` oplength (one instance per sample/pixel/point), `instanceop` = the data operator, `instancetx/ty/tz` = channel or attribute names; rotation `instancerx..`, scale `instancesx..`, colour `instancecolorop` + `instancer/g/b`.
- A TOP as data works directly: each pixel is an instance, channels `r g b a`. Recipe: `noiseTOP pos` 32x32, format rgba32float, mono off, offset 0, amp 2.5, tz animated → geo with instanceop `$pos`, instancetx r, instancety g, instancetz b.
- The piece itself: a `boxPOP` (sizex/y/z 0.06) inside the geo with display and render flags.
- CHOP data: channels tx ty tz with N samples, e.g. `noiseCHOP` with channelname "tx ty tz", start 0, end N-1, endunit samples; POP data: point attributes (P).
- 32-bit float data is essential: 8-bit cuts values to 0..1 in steps of 1/255.
- Thousands of instances cost little; the instance geometry's own detail multiplies the cost — keep it small.
