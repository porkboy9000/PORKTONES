# PORKTONES patch notes

## 2026-12-18 — Training blocks and benchmark review

- Added a Windows CLI to plan or run time-boxed, review-only training blocks across explicit ToneHub presets. It can write a one-time Task Scheduler XML file; it never registers a task.
- Added an offline benchmark reviewer for aligned 48 kHz mono renders. It reports error and level by performance and produces level-matched reference/NAM A/Bs without importing any model into the live library.
- Documented the whole-performance benchmark and the optional post-NAM correction experiment. Extra training improved one of the two tested captures on waveform error and worsened the other; the correction provided the closest offline match for both.
- The existing desktop training workflow and fixed stimulus are unchanged. The longer-training and correction experiments are findings, not new desktop features. Live REAPER playback with the correction was not verified.
- No recordings, A/B WAVs, presets, plug-in state, impulse responses, model files, or binaries are distributed in this update.
