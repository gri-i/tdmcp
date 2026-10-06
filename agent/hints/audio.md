# audio — make visuals react to sound from any TD source (recipe: insert_recipe name=audio, options source=...)

Sources (checked types and parameters):
- device: `audiodeviceinCHOP` — microphone or line in; `driver` (default/asio/...), `device`, `inputselect`. macOS asks once for microphone access.
- file: `audiofileinCHOP` — `file`, `play`, `repeat` on; TD sample: `app.samplesFolder + '/Audio/SonarBlackie666.wav'`.
- stream: `audiostreaminCHOP` — `url`, `active`, `play`.
- ndi: `ndiinTOP` (pick the source) + `audiondiCHOP` with `ndiintop` = that TOP.
- movie: `moviefileinTOP` + `audiomovieCHOP` with `moviefileintop` = that TOP.
- oscillator: `audiooscillatorCHOP` — test tone without hardware (`wavetype`, `frequency`, `amp`).
- also: `audiovstCHOP` (VST instruments), `audiowebrenderCHOP` (sound of a Web Render TOP).

Loudness to a control signal (recipe): src → `analyzeCHOP` (function rmspower) → `mathCHOP` (chanop avg, gain 6) → `lagCHOP` (lag1 0.03 attack, lag2 0.35 release) → `limitCHOP` (type clamp, min 0, max 1) → `nullCHOP drive`.
- Use it in any expression: `0.15 + op('drive')[0]`. Guard sources that may have no channels yet: `(op('drive')[0] if op('drive').numChans else 0)`.
- Quiet room microphone gives about 0.04 at gain 6, music files 0.5–1: tune `gain` per source.
- Spectrum: `audiospectrumCHOP` (fftsize, frequencylog, outlength) → `choptoTOP` with `chop` = the spectrum: a texture, one row per channel, for shaders or displace maps.
- Bands: `audiofilterCHOP` / `audiobandeqCHOP` before analyze for bass/mid/high drives; `beatCHOP` for tempo pulses.
