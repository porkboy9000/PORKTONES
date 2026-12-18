"""Score pre-aligned local ToneHub/NAM renders; never train or install models."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import soundfile as sf

RATE = 48000
MIN_RMS = 1e-4


def load(path):
    audio, rate = sf.read(path, dtype="float64")
    if rate != RATE or audio.ndim != 1 or not audio.size or not np.isfinite(audio).all():
        raise ValueError(f"Expected finite 48 kHz mono audio: {path}")
    return audio


def component(value):
    if (not isinstance(value, str) or not value or len(value) > 100
            or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in value)):
        raise ValueError("Take IDs must be unique and use letters, digits, hyphens or underscores")
    return value


def slices(takes, length):
    seen, intervals, rows = set(), [], []
    for t in takes:
        name = component(t["id"])
        split, start, n = t["split"], t["start"], t["length"]
        if name.casefold() in seen or split not in ("train", "val", "test"):
            raise ValueError(f"Duplicate take ID or invalid split: {name}")
        if (type(start) is not int or type(n) is not int
                or start < 0 or n < 2 or start + n > length):
            raise ValueError(f"Invalid sample range: {name}")
        seen.add(name.casefold())
        intervals.append((start, start + n))
        rows.append((name, split, slice(start, start + n)))
    ordered = sorted(intervals)
    if any(b[0] < a[1] for a, b in zip(ordered, ordered[1:])):
        raise ValueError("Take ranges must not overlap")
    if not any(split == "test" for _, split, _ in rows):
        raise ValueError("At least one final-test take is required")
    return rows


def score(a, b):
    pa, pb = np.dot(a, a), np.dot(b, b)
    return np.dot(a - b, a - b) / pa, 10 * np.log10(pb / pa)


def check_signal(dry, reference, capture, label):
    for kind, signal in (("dry", dry), ("reference", reference), ("capture", capture)):
        if signal.std() <= MIN_RMS:
            raise ValueError(f"Silent or constant {kind}: {label}")
        if kind != "dry" and abs(np.corrcoef(dry, signal)[0, 1]) >= .999:
            raise ValueError(f"{kind} nearly identical to dry: {label}; check bypass")


def write_pair(path, a, b, level_db):
    audio = np.concatenate((a, np.zeros(RATE // 2), b * 10 ** (-level_db / 20)))
    sf.write(path, audio * (.9 / np.max(np.abs(audio))), RATE, subtype="PCM_24")


def review(manifest, output):
    m = json.loads(manifest.read_text(encoding="utf-8-sig"))
    root = manifest.parent
    dry = load(root / m["dry"])
    takes = slices(m["takes"], len(dry))
    if not m["tones"]:
        raise ValueError("At least one reference/capture pair is required")
    rows, pairs = [], []
    for i, (tone, data) in enumerate(m["tones"].items(), 1):
        # Spreadsheet-safe output, even when names come from a manifest.
        label = "'" + tone if tone.lstrip().startswith(("=", "+", "-", "@")) else tone
        reference, capture = [load(root / data[key]) for key in ("reference", "capture")]
        if len(reference) != len(dry) or len(capture) != len(dry):
            raise ValueError(f"Dry, reference and capture lengths differ: {tone}")
        test = []
        for take, split, sl in takes:
            a, b, c = reference[sl], capture[sl], dry[sl]
            check_signal(c, a, b, f"{tone} / {take}")
            error, level = score(a, b)
            ab = ""
            if split == "test":
                ab = f"{i:02d}-AB-{take}.wav"
                test.append((a, b, error, take))
                pairs.append((ab, a, b, level))
            rows.append((label, take, split, error, level, "", ab))
        a, b = [np.concatenate([r[j] for r in test]) for j in (0, 1)]
        worst = max(test, key=lambda r: r[2])[3]
        rows.append((label, "pooled", "test", *score(a, b), worst, ""))
    output.mkdir(parents=True, exist_ok=False)
    for name, a, b, level in pairs:
        write_pair(output / name, a, b, level)
    with (output / "scores.csv").open("x", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(("tone", "take", "split", "esr", "level_db", "worst_test_take", "ab_file"))
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, help="New output directory")
    args = parser.parse_args()
    try:
        review(args.manifest, args.output)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"PORKTONES benchmark: {exc}\n")
    print(args.output / "scores.csv")


if __name__ == "__main__":
    main()
