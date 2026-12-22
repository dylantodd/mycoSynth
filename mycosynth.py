"""Turn one timestamped voltage channel into a monophonic MIDI phrase."""
import argparse
import csv
import hashlib
import math
import sys
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from statistics import median

import smf
import render

DATA = Path(__file__).resolve().parent / "data"
SLOT = smf.PPQ // 2
MODES = {
    "minor-pentatonic": (0, 3, 5, 7, 10),
    "major-pentatonic": (0, 2, 4, 7, 9),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "major": (0, 2, 4, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
}


@dataclass(frozen=True)
class Source:
    stem: str
    label: str
    credit: str
    first_row: int = 0


RECORDING = Source("split-gill", "Split gill / differential 1-2",
                   "Recording by Andrew Adamatzky, 2021 / 10.5281/zenodo.5790768 / CC BY 4.0 / excerpt, nominal 1 Hz", 11550)
SYNTHETIC = Source("synthetic", "Synthetic / test pulses", "Deterministic synthetic data")
CUSTOM = Source("custom", "Custom / user CSV", "User-supplied data, origin unverified")
# Identify the supplied traces by content, even if the user copies or edits one.
KNOWN = {
    "6b2e86d51d85ede2fe2cd576db5975cbb9f8f3affc4f0595be387f7b9161c5bb": RECORDING,
    "091727b893e725bb19442f954d67e97374bdb9133598e35f159d3403a675d361": SYNTHETIC,
}


@dataclass(frozen=True)
class Preset:
    tempo: float = 80
    compression: float = 15  # source seconds per quarter note
    scale: str = "D-minor-pentatonic"
    sensitivity: float = 0.030  # mV

    def __post_init__(self):
        if not 4 <= self.tempo <= 1000:
            raise ValueError("Tempo must be between 4 and 1000 BPM")
        for name, value in [("Compression", self.compression), ("Sensitivity", self.sensitivity)]:
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")
        root, _, mode = self.scale.partition("-")
        if len(root) != 1 or root not in "CDEFGAB" or mode not in MODES:
            raise ValueError("Use a root A to G and a mode, e.g. D-minor-pentatonic")

    @property
    def us_per_beat(self):
        return round(60_000_000 / self.tempo)

    def pitch(self, degree):
        root, mode = self.scale.split("-", 1)
        tonic = 60 + (0, 2, 4, 5, 7, 9, 11)["CDEFGAB".index(root)]
        octave, step = divmod(degree, len(MODES[mode]))
        return tonic + 12 * octave + MODES[mode][step]


@dataclass(frozen=True)
class Hit:
    index: int
    baseline: float
    delta: float


def load_trace(path):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    source = KNOWN.get(hashlib.sha256(raw).hexdigest(), CUSTOM)
    rows = csv.reader(raw.decode("utf-8-sig").splitlines(), strict=True)
    if next(rows, None) != ["time_s", "signal_mV"]:
        raise ValueError("Expected a time_s,signal_mV header")
    samples = []
    for line, row in enumerate(rows, start=2):
        try:
            time, value = map(float, row)
        except ValueError as exc:
            raise ValueError(f"Line {line} needs two numeric fields") from exc
        if not (math.isfinite(time) and math.isfinite(value)):
            raise ValueError(f"Nonfinite reading or timestamp on line {line}")
        if samples and time <= samples[-1][0]:
            raise ValueError(f"Timestamps must strictly increase (line {line})")
        samples.append((time, value))
    if not samples:
        raise ValueError("No samples in input")
    return source, samples


def detect(samples, threshold):
    """Use the local median and pick the peak of each signed excursion."""
    values = [v for _, v in samples]
    hits = []
    for i, value in enumerate(values):
        center = median(values[max(0, i - 10):i + 11])
        delta = round(value - center, 9)
        if not math.isfinite(delta):
            raise ValueError("Signal magnitude out of range")
        hits.append(Hit(i, center, delta))

    def side(hit):
        return 1 if hit.delta >= threshold else -1 if hit.delta <= -threshold else 0

    return [max(group, key=lambda h: abs(h.delta))
            for direction, group in groupby(hits, key=side) if direction]


def compose(samples, preset):
    start = samples[0][0]
    beats = (samples[-1][0] - start) / preset.compression
    if not math.isfinite(beats) or beats * smf.PPQ > 0x0FFFFFFF - smf.BAR:
        raise ValueError("Use a shorter excerpt or increase compression")
    slots = {}
    for hit in detect(samples, preset.sensitivity):
        elapsed = samples[hit.index][0] - start
        tick = math.floor(elapsed / preset.compression * 2 + 0.5) * SLOT
        if tick not in slots or abs(hit.delta) > abs(slots[tick].delta):
            slots[tick] = hit
    # Keep the lead-in and tail, even for silence. Reserve a slot for a late hit.
    span = max(beats * smf.PPQ, max(slots, default=0) + SLOT)
    end = math.ceil(span / smf.BAR) * smf.BAR
    notes = []
    degree = 0
    for (tick, hit), following in zip(slots.items(), list(slots)[1:] + [end]):
        strength = abs(hit.delta) / preset.sensitivity
        direction = 1 if hit.delta > 0 else -1
        degree += direction * (2 if strength >= 1.35 else 1)
        degree = max(-5, min(5, degree))
        velocity = 48 + round(68 * min(1.0, (strength - 1) / 0.75))
        gate = round(0.85 * min(following - tick, 1.5 * smf.PPQ))
        notes.append(smf.Note(tick, tick + gate, preset.pitch(degree), velocity))
    return list(slots.values()), notes, end


def write_table(path, source, samples, hits, notes, preset):
    seconds = preset.us_per_beat / (1_000_000 * smf.PPQ)
    with path.open("w", encoding="utf-8", newline="") as stream:
        out = csv.writer(stream, lineterminator="\n")
        out.writerow(["note_id", "source", "source_row", "time_s", "elapsed_s", "signal_mV",
                      "baseline_mV", "delta_mV", "direction", "start_tick", "end_tick",
                      "start_s", "duration_s", "pitch", "note", "velocity"])
        for k, (hit, note) in enumerate(zip(hits, notes), 1):
            time, value = samples[hit.index]
            out.writerow([k, source.stem, source.first_row + hit.index, time,
                          round(time - samples[0][0], 9), value, round(hit.baseline, 9),
                          hit.delta, "up" if hit.delta > 0 else "down",
                          note.start_tick, note.end_tick, f"{note.start_tick * seconds:.6f}",
                          f"{(note.end_tick - note.start_tick) * seconds:.6f}",
                          note.pitch, render.name(note.pitch), note.velocity])


def convert(path, out, preset=Preset(), audio=True):
    source, samples = load_trace(path)
    hits, notes, end = compose(samples, preset)
    out.mkdir(parents=True, exist_ok=True)
    base = out / source.stem
    for ext in [".mid", ".notes.csv", ".svg"] + ([".wav"] if audio else []):
        target = base.with_suffix(ext)
        if target.exists() and path.samefile(target):
            raise ValueError("An export would overwrite the input. Choose another --out directory.")
    title = f"Understory / {source.label}"
    credit = f"mycoSynth by Dylan Todd / {source.credit}"
    if source == RECORDING:
        credit += " / https://creativecommons.org/licenses/by/4.0/ / Sonification of rows 11550-11789 (zero-based)"
    midi = base.with_suffix(".mid")
    midi.write_bytes(smf.encode(notes, preset.us_per_beat, end, title, credit))
    played = smf.verify(midi, notes, preset.us_per_beat, end)
    write_table(base.with_suffix(".notes.csv"), source, samples, hits, played, preset)
    render.plot(base.with_suffix(".svg"), source, samples, hits, played, end, preset)
    if audio:
        render.preview(base.with_suffix(".wav"), played, end, preset.us_per_beat, title, credit)
    elif base.with_suffix(".wav").exists():
        print(f"Skipped audio. Existing {base.with_suffix('.wav')} is from an earlier run.", file=sys.stderr)
    return midi, len(played), end * preset.us_per_beat / (smf.PPQ * 1_000_000)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("input", nargs="?", default="split-gill",
                        help="split-gill, synthetic or a path to a time_s,signal_mV CSV")
    parser.add_argument("--out", type=Path, default=Path("output"), help="Directory for exports")
    parser.add_argument("--tempo", type=float, default=80, help="Quarter notes per minute")
    parser.add_argument("--compression", type=float, default=15, help="Source seconds per quarter note")
    parser.add_argument("--sensitivity", type=float, default=0.030, help="Minimum absolute deviation in mV")
    parser.add_argument("--scale", default="D-minor-pentatonic", help="A-G followed by - and one of " + ", ".join(MODES))
    parser.add_argument("--no-audio", action="store_true", help="Skip WAV synthesis")
    args = parser.parse_args()
    path = DATA / (args.input + ".csv") if args.input in ("split-gill", "synthetic") else Path(args.input)
    try:
        preset = Preset(args.tempo, args.compression, args.scale, args.sensitivity)
        midi, count, duration = convert(path, args.out, preset, not args.no_audio)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    print(f"Verified {midi} | {count} notes | {duration:.3f} s | {args.tempo:g} BPM")


if __name__ == "__main__":
    main()
