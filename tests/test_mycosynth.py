"""Run from the repository root with python3 -m unittest discover -s tests -v."""
import csv
import io
import tempfile
import unittest
import wave
from contextlib import redirect_stderr
from pathlib import Path
from xml.etree import ElementTree

import mycosynth as synth
import smf

DEFAULT = synth.Preset()
REAL = synth.DATA / "split-gill.csv"
FAKE = synth.DATA / "synthetic.csv"


def pulses(events, length=60):
    return [(i, events.get(i, 0.0)) for i in range(length)]


class MappingTests(unittest.TestCase):
    def test_flat_trace_stays_silent(self):
        samples = [(i, -0.424) for i in range(60)]
        self.assertEqual(synth.compose(samples, DEFAULT), ([], [], 1920))

    def test_one_clear_event_hand_calculated(self):
        # 15 seconds = 1 beat. Double threshold jumps two degrees from D4 to G4.
        samples = pulses({15: 0.06})
        hits, notes, end = synth.compose(samples, DEFAULT)
        self.assertEqual(hits, [synth.Hit(15, 0, 0.06)])
        self.assertEqual(notes, [smf.Note(480, 1092, 67, 116)])
        self.assertEqual(end, 1920)

    def test_negative_threshold_and_velocity(self):
        samples = pulses({15: -0.03, 30: 0.04})
        hits, notes, _ = synth.compose(samples, DEFAULT)
        self.assertEqual([h.delta for h in hits], [-0.03, 0.04])
        self.assertEqual([n.pitch for n in notes], [60, 62])
        self.assertEqual([n.velocity for n in notes], [48, 78])
        self.assertEqual(synth.compose(samples, synth.Preset(sensitivity=0.05))[1], [])

    def test_signed_runs_and_grid_collisions_keep_earliest_strongest(self):
        samples = pulses({12: 0.03, 13: 0.04, 14: 0.04, 16: -0.06, 18: 0.06})
        self.assertEqual([h.index for h in synth.detect(samples, 0.03)], [13, 16, 18])
        hits, notes, _ = synth.compose(samples, DEFAULT)
        self.assertEqual([h.index for h in hits], [16])
        self.assertEqual(notes[0].pitch, 57)

    def test_actual_timestamps_and_ties(self):
        samples = [(100, 0), (101, 0), (111.25, 0.04), (112, 0), (113, 0)]
        # 11.25 s is exactly halfway between eighths one and two. Round later.
        self.assertEqual(synth.compose(samples, DEFAULT)[1][0].start_tick, 480)
        other = synth.Preset(tempo=120, compression=30, scale="C-major")
        note = synth.compose(samples, other)[1][0]
        self.assertEqual((note.start_tick, note.pitch, other.us_per_beat), (240, 62, 500000))
        self.assertEqual(synth.compose(samples, synth.Preset(tempo=60)), synth.compose(samples, DEFAULT))

    def test_final_hit_has_space(self):
        _, notes, end = synth.compose(pulses({59: 0.10}), DEFAULT)
        self.assertEqual(notes[0].start_tick, smf.BAR)
        self.assertTrue(notes[0].start_tick < notes[0].end_tick <= end)
        self.assertEqual(end, 2 * smf.BAR)

    def test_invalid_settings(self):
        for change in [dict(tempo=0), dict(tempo=float("nan")), dict(compression=-1),
                       dict(sensitivity=float("inf")), dict(scale="D-blues")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                synth.Preset(**change)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def test_bad_csv(self):
        file = self.folder / "bad.csv"
        for body in ["", "0,nan", "1,1\n1,2", "2,1\n1,2", "0,1,2", "inf,3", "t,0"]:
            file.write_text("time_s,signal_mV\n" + body, encoding="utf-8")
            with self.subTest(body=body), self.assertRaises(ValueError):
                synth.load_trace(file)
        file.write_text("time_s,signal_V\n1,0.1\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            synth.load_trace(file)

    def test_flat_export_including_silent_audio(self):
        file = self.folder / "flat.csv"
        file.write_text("time_s,signal_mV\n0,2\n1,2\n2,2\n", encoding="utf-8")
        path, count, duration = synth.convert(file, self.folder)
        self.assertEqual((count, duration), (0, 3))
        self.assertEqual(smf.decode(path.read_bytes()), ([], 750000, 1920))
        self.assertEqual(len(path.with_suffix(".notes.csv").read_text().splitlines()), 1)
        with wave.open(str(path.with_suffix(".wav"))) as wav:
            pcm = wav.readframes(wav.getnframes())
            self.assertEqual(pcm, bytes(44100 * 3 * 4))

    def test_synthetic_and_custom_labels(self):
        source, data = synth.load_trace(FAKE)
        self.assertEqual((source, len(data)), (synth.SYNTHETIC, 60))
        path, count, _ = synth.convert(FAKE, self.folder, audio=False)
        self.assertEqual(count, 7)
        self.assertIn(b"Synthetic", path.read_bytes())
        self.assertNotIn(b"Adamatzky", path.read_bytes())
        changed = self.folder / "split-gill.csv"
        changed.write_bytes(REAL.read_bytes() + b"11790,0.40\n")
        self.assertEqual(synth.load_trace(changed)[0], synth.CUSTOM)

    def test_input_is_never_overwritten_and_earlier_wav_is_flagged(self):
        path = self.folder / "custom.notes.csv"
        content = b"time_s,signal_mV\n1,1\n2,1\n3,1\n"
        path.write_bytes(content)
        with self.assertRaisesRegex(ValueError, "overwrite"):
            synth.convert(path, self.folder)
        self.assertEqual(path.read_bytes(), content)
        old = self.folder / "synthetic.wav"
        old.write_bytes(b"earlier take")
        with redirect_stderr(io.StringIO()) as warning:
            synth.convert(FAKE, self.folder, audio=False)
        self.assertIn("earlier run", warning.getvalue())
        self.assertEqual(old.read_bytes(), b"earlier take")

    def test_recorded_export_and_csv_alignment(self):
        source, samples = synth.load_trace(REAL)
        self.assertEqual(source, synth.RECORDING)
        self.assertEqual([t for t, _ in samples], list(range(11550, 11790)))
        path, count, duration = synth.convert(REAL, self.folder)
        notes, tempo, end = smf.decode(path.read_bytes())
        self.assertEqual((count, duration, tempo, end), (17, 12, 750000, 7680))
        self.assertEqual([n.pitch for n in notes],
                         [57, 60, 62, 65, 67, 62, 67, 65, 67, 65, 69, 65, 67, 65, 62, 65, 62])
        with path.with_suffix(".notes.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(len(rows), count)
        self.assertEqual(rows[0]["source_row"], "11561")
        for row, n in zip(rows, notes):
            self.assertEqual(samples[int(row["source_row"]) - 11550],
                             (float(row["time_s"]), float(row["signal_mV"])))
            self.assertEqual(tuple(int(row[k]) for k in ("start_tick", "end_tick", "pitch", "velocity")),
                             (n.start_tick, n.end_tick, n.pitch, n.velocity))
            self.assertEqual(n.start_tick, int(float(row["elapsed_s"]) / 7.5 + 0.5) * 240)
            self.assertAlmostEqual(float(row["start_s"]), n.start_tick / 640)
            self.assertAlmostEqual(float(row["duration_s"]), (n.end_tick - n.start_tick) / 640)
            self.assertTrue(0 <= n.start_tick < n.end_tick <= end)
            self.assertTrue(0 < n.velocity < 128 and 0 <= n.pitch < 128)
        svg = ElementTree.parse(path.with_suffix(".svg"))
        self.assertEqual(len(svg.findall(".//{*}circle")) - 2, count)  # exclude legend
        with wave.open(str(path.with_suffix(".wav"))) as wav:
            self.assertEqual((wav.getnchannels(), wav.getframerate(), wav.getsampwidth()), (2, 44100, 2))
            self.assertEqual(wav.getnframes(), 12 * 44100)
            self.assertTrue(any(wav.readframes(wav.getnframes())))

    def test_replay_is_byte_identical(self):
        a, b = self.folder / "a", self.folder / "b"
        for out in (a, b):
            synth.convert(FAKE, out)
        self.assertEqual(len(list(a.iterdir())), 4)
        for first in a.iterdir():
            self.assertEqual(first.read_bytes(), (b / first.name).read_bytes(), first.name)
        real, _, _ = synth.convert(REAL, a, audio=False)
        for ext in [".mid", ".notes.csv", ".svg"]:
            self.assertEqual(real.with_suffix(ext).read_bytes(),
                             (REAL.parent.parent / "examples" / real.with_suffix(ext).name).read_bytes())


class MidiTests(unittest.TestCase):
    def test_vlq_boundaries(self):
        self.assertEqual(smf.vlq(0), b"\x00")
        self.assertEqual(smf.vlq(128), b"\x81\x00")
        self.assertEqual(smf.vlq(0x0FFFFFFF), b"\xff\xff\xff\x7f")
        with self.assertRaises(ValueError):
            smf.vlq(0x10000000)

    def test_reject_wrong_pitch_missing_end_and_bad_duration(self):
        def encode(n):
            return smf.encode([n], 750000, 1920, "test", "synthetic")
        good = encode(smf.Note(0, 240, 60, 95))
        attack = bytes([0x90, 60, 95])
        off = bytes([0x80, 60, 0])
        for bad in [good[:-1], good.replace(off, bytes([0x80, 61, 0])),
                    good.replace(off, bytes([0x90, 61, 80])),
                    good.replace(attack, bytes([0x90, 128, 95])),
                    encode(smf.Note(0, 0, 60, 95))]:
            with self.assertRaises(ValueError):
                smf.decode(bad)


if __name__ == "__main__":
    unittest.main()
