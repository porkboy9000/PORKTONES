# Offline benchmark review

Keep the comparison out of the live library. On each preset, reamp the same dry performances, align the ToneHub reference and NAM capture, and save both on an identical 48 kHz mono timeline. Put an entire source take and all its variants in one split only. Choose models or filter settings on validation, not the final-test takes.

Install the offline dependencies and run the reviewer on your own renders:

```powershell
python -m pip install -r requirements-benchmark.txt
python .\benchmark_review.py .\local-benchmark\manifest.json .\local-benchmark\review
```

Paths to audio are relative to the manifest directory. Offsets and lengths are sample counts, not seconds. For example:

```json
{
  "dry": "dry.wav",
  "takes": [
    {"id": "take-a", "split": "train", "start": 0, "length": 96000},
    {"id": "take-b", "split": "val", "start": 144000, "length": 96000},
    {"id": "take-c", "split": "test", "start": 288000, "length": 96000}
  ],
  "tones": {
    "example": {"reference": "tone-reference.wav", "capture": "nam-render.wav"}
  }
}
```

The reviewer checks length, format, signal, and obvious dry bypass. It does not align files or prove a plug-in path is correct. It writes per-take and pooled final-test scores plus 24-bit A/B WAVs in a **new** review directory. A/Bs play reference first with a half-second gap. Listening copies are RMS matched; reported scores use the original levels. ESR is squared waveform error divided by reference signal energy, so lower is closer. Keep audio and results out of version control.

## December 2026 experiment

Two authorized reference presets were compared on the same held-out lead performances. Constructed rhythm checks were supplemental, not independent full rhythm takes. The correction was a regularized causal filter fitted after NAM, selected on validation; it was not an extracted cab IR.

| Reference | Short run ESR | Refined NAM ESR | Refined NAM + correction ESR |
| --- | ---: | ---: | ---: |
| Skewpenstein+ | 0.3078 | 0.1411 | 0.0880 |
| 35 Bright Ideas Mix | 0.4397 | 0.4790 | 0.2960 |

Longer training helped Skewpenstein+ on waveform error but hurt Bright Ideas on that metric despite an improved spectral balance. The tested Bright Ideas reference included reverb. The correction was verified offline only. Neither capture was promoted. The same final takes were reused across stages, so confirm on fresh performances and in live REAPER before relying on the results.

Source starting points: [GuitarJam](https://huggingface.co/datasets/Julian-br/GuitarJam) (CC0), [FreePats FSBS Clean](https://github.com/freepats/electric-guitar-FSBS-clean) (CC0), [EG-IPT](https://zenodo.org/records/15205644) and [EGFxSet](https://egfxset.github.io/) (CC BY 4.0). Verify terms and record source, license, hash, and resampling for each input. Use direct recordings as dry source; the processed controls are not dry inputs.
