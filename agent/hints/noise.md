# noise — noise as a picture, as motion and as a displacement map (recipe: insert_recipe name=noise_displace)

- `noiseTOP` (checked): `type` simplex3d / perlin3d / ... (also random, sparse, alligator), `period` (size; bigger = smoother), `harmon` (octaves; 1 = smooth), `rough`, `amp`, `offset`, `mono`, transform `tx ty tz`. Animate by moving through the noise: `"tz": {"expr": "absTime.seconds*0.2"}`.
- Displace: `displaceTOP` input 0 = image, input 1 = map; `displaceweightx/y` (0.03–0.06 for a gentle warp, 0.1+ shreds the image), `horzsource`/`vertsource` pick the map channels (red/green by default), `extend` hold/zero/repeat/mirror.
- For a displace map use `mono: false` (red and green move independently), `period` about 1.5, `harmon` 1.
- Sample images ship with TD: `{"expr": "app.samplesFolder + '/Map/TestPattern.jpg'"}` in a `moviefileinTOP` file parameter works on every machine.
- Noise as data: `format: rgba32float`, `offset: 0`, `amp` = range (values -amp..amp).
- CHOP noise (`noiseCHOP`) gives smooth control signals for parameters; POP noise (`noisePOP`) bends geometry (see pops).
