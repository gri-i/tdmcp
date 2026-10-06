# pops — GPU geometry with POPs, rendered (recipe: insert_recipe name=pops)

- POPs live inside a `geometryCOMP`; the POP with display and render flags on is what gets drawn (`"flags": {"display": true, "render": true}`). A new Geometry COMP holds a `torusPOP`: delete it (insert_recipe does).
- Render rig (checked): `geometryCOMP geo` (material `$mat`, rx -55 to tilt) + `phongMAT mat` + `cameraCOMP cam` (tz 6) + `lightCOMP light` (tx 3, ty 4, tz 6) → `renderTOP render` (camera `$cam`, geometry `$geo`, lights `$light`, resolution, antialias aa4, bgcolora 1) → `nullTOP out`.
- Surface: `gridPOP` (surftype triangles, sizex/sizey 5, cols/rows 160) → `noisePOP` (type simplex4d, noisesize "1", combineop translatealongnormal, period 2.5, amp0 0.5, computenormals on, t4d `absTime.seconds*0.25`) → `nullPOP`.
- noisePOP with combineop add and noisesize 3 pushes points in every direction: crumpled paper, not waves. translatealongnormal + noisesize 1 gives a heightfield.
- Other useful POPs: spherePOP, boxPOP, torusPOP, linePOP, particlePOP (birthrate, life, initvelocity), trailPOP, copyPOP, mathPOP, transformPOP, glslPOP, choptoPOP/toptoPOP (data in), feedbackPOP.
- Material choices: phongMAT (lit), constantMAT (flat colour, no light), pbrMAT, lineMAT (wire), pointspriteMAT (points).
