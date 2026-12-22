# mycoSynth

**Music and creative coding · Dylan Todd · Independent project**

How much of a melody can you trace back to a voltage recording? **Understory** turns four minutes of split-gill data into 17 editable notes. Listen for the opening A–C–D figure, the closely spaced accents in bar three, and the D–F–D ending.

[Open the MIDI](examples/split-gill.mid) · [Hear the 12-second preview](examples/split-gill.wav) · [Inspect the note CSV](examples/split-gill.notes.csv) · [View the plot](examples/split-gill.svg)

![Split-gill voltage with selected events above the resulting four-bar MIDI phrase](examples/split-gill.svg)

This is a creative interpretation. The recording supplies changes in voltage. The choice of excerpt, threshold, grid, scale and instrument shapes the music. An event here is a cue for a note. It does not establish biological signaling or translate fungal language.

## Open the phrase in Logic Pro for Mac

1. Unzip the repository. In Logic Pro, choose **File > Open** and select `examples/split-gill.mid` to start a new project with the embedded tempo.
2. Check **80 BPM** and **4/4**. Choose a software instrument with a short plucked or mallet sound. Start at bar 1. The first eighth note is a rest.
3. To use an existing project, drag the MIDI file from Finder to a software instrument track at a bar line. Use 80 BPM for the preview timing. For a four-bar loop starting at bar 1, set the cycle end to the start of bar 5.

The MIDI contains notes and timing. The WAV demonstrates an original synthesized sound. Your instrument in Logic will change the timbre. [Apple's Standard MIDI file guide](https://support.apple.com/guide/logicpro/lgcpdf6a3851/mac) covers both workflows. **File checks passed. Import and playback in Logic Pro have not been tested.**

## Run locally

The example files are ready to use. To regenerate them, open a terminal in this folder with Python 3.10 or newer. The converter uses only the standard library. No package installation, network access, audio device or other project is required. On Windows, substitute `py -3` for `python3`.

```sh
python3 mycosynth.py
python3 mycosynth.py synthetic
python3 -m unittest discover -s tests -v
```

The first command reads the included recording excerpt. The second reads 60 deterministic synthetic samples with seven hand-placed pulses. Both write to `output/` under separate names. The checked-in `examples/` folder holds the recording-based result.

For a variation, use a new output directory to keep both takes.

```sh
python3 mycosynth.py --tempo 96 --compression 12 --scale D-dorian --sensitivity 0.035 --out output/variation
```

| Control | Default | Musical effect |
| --- | --- | --- |
| `--tempo` | 80 BPM | Changes playback speed while keeping beat positions fixed. |
| `--compression` | 15 source seconds per beat | Higher values pack more source time into each beat. At 80 BPM, 15 seconds becomes 0.75 seconds, a 20× speedup. |
| `--scale` | `D-minor-pentatonic` | Use a natural root A through G and one of `minor-pentatonic`, `major-pentatonic`, `minor`, `major` or `dorian`. |
| `--sensitivity` | 0.030 mV | Minimum absolute change from the local median. Lower values admit smaller excursions. |
| `--no-audio` | Off | Skips WAV synthesis and leaves any existing WAV unchanged. |

### Bring your own signal

Run `python3 mycosynth.py my-trace.csv --out output/my-trace`. Use a UTF-8 CSV with exactly two columns. This format example is synthetic.

```csv
time_s,signal_mV
0,0.000
1,0.000
2,0.045
3,0.000
4,0.000
```

Use strictly increasing numeric seconds and finite millivolt readings. The first timestamp is the musical origin. The converter keeps timestamp spacing and never fills missing rows. The median window counts samples, so split large gaps into separate files before converting. Blank fields, duplicate timestamps, NaNs and infinities are rejected. Custom files share the stem `custom`. Give each take its own directory to avoid overwriting earlier exports.

## A score you can inspect

Understory uses one voice. The pentatonic scale makes room for two-step jumps, and short releases leave space between attacks.

1. **Detect a change.** Subtract the median of the sample and up to ten neighbors on each side. The window shrinks at the ends. This offline step can see future samples. Round the difference to nine decimal places in mV. Keep the strongest absolute change in each consecutive run of the same sign at or above threshold.
2. **Set the rhythm.** Divide elapsed seconds by the compression setting. Round to the nearest eighth note, with halfway cases going later. Keep the strongest event per slot. Equal magnitudes favor the earlier reading in both steps.
3. **Move through the scale.** Start from an unplayed D4 reference in the default scale. Above the median moves up, below moves down. Move one scale degree, or two when the magnitude reaches 1.35 times the threshold. Limit the position to five degrees on either side of the starting root.
4. **Shape the attack.** Velocity rises linearly from 48 at threshold to 116 at 1.75 times threshold, then stays at 116. Take the shorter of 1.5 beats and the time until the next note or track end. Hold the note for 85% of that interval. Round the track end up to a full bar, allowing at least one eighth for the last attack. A flat input produces silence.

For example, the selected reading at nominal second 11561 is 0.425 mV, about 0.044 mV below the median. That moves down two pentatonic steps to A3, MIDI 57, at velocity 90. Its 11-second offset rounds to tick 240, or 0.375 seconds into playback.

| Output | Contents |
| --- | --- |
| `.mid` | Standard MIDI File format 0, one track, channel 1, 480 ticks per quarter, 4/4 and explicit note endings. No fixed instrument patch. |
| `.notes.csv` | One row per sounded note with source ID, zero-based data row, source and elapsed seconds, mV, baseline, signed change, direction, start and end ticks, playback seconds, pitch and velocity. Middle C is MIDI 60, labeled C4 here. |
| `.svg` | Markers show the selected sample times. The lower panel shows the snapped notes. Hover a marker in a browser to see its note ID and values. |
| `.wav` | Stereo 44.1 kHz, 16-bit PCM rendered from the MIDI readback. A slightly detuned pair of sine waves, short upper partials and two quiet reflections create the plucked sound. |

## Sources and credits

**Project, mapping and original preview sound** · Dylan Todd.

**Recording** · Andrew Adamatzky (2021), [Recordings of electrical activity of four species of fungi](https://zenodo.org/records/5790768), Zenodo, [doi:10.5281/zenodo.5790768](https://doi.org/10.5281/zenodo.5790768), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Keep the recording credit, license link and description of changes with the excerpt and its adaptations.

- [Recorded excerpt](data/split-gill.csv) · Split gill, *Schizophyllum commune*. The archive is `Schizophyllum commune.txt.zip`. The text member has the same name without `.zip`. Only the first column, `Differential 1 - 2 Ave. (mV)`, is used. The header confirms the units.
- **Changes** · Select zero-based data rows 11550 through 11789 inclusive, excluding the header. Copy the original decimal values and repeated readings unchanged into CSV, add nominal seconds and apply the musical mapping above. The 240 selected samples have no missing readings. This window was chosen for its musical contour.
- **Timing limit** · Zenodo reports one saved average per second. The source text has no time column. `time_s` equals the original data-row index × 1 second. The full file's 263,959 rows would span about 3.06 days at 1 Hz, longer than the roughly 1.5 days in the description. Absolute time, actual cadence and recording continuity cannot be confirmed from the file. The four-minute source duration is nominal.
- [Synthetic fixture](data/synthetic.csv) · Invented one-second test values in mV. This file contains no recordings. The converter recognizes both included datasets by their contents and labels changed or unfamiliar files as custom.
- **Scientific context** · [Buffi et al. (2025), Electrical signaling in fungi: past and present challenges](https://doi.org/10.1093/femsre/fuaf009) discusses measurement and interpretation limits. It supplies no samples for the music.

### Optional source check

Download just the split-gill archive from Zenodo. Leave it zipped. This command checks its SHA-256, channel header and the bundled CSV byte for byte. Add `--out new-excerpt.csv` to extract a fresh copy instead.

```sh
python3 tools/excerpt.py "Schizophyllum commune.txt.zip"
```

The original download matched Zenodo's published MD5, `bc071c0b6bb59d18833114a4621f6a30`. The full archive is unnecessary for running the converter or tests.

## Validation

Every export reads the MIDI back from disk and compares the parsed tempo, track end, note starts, note ends, pitches and velocities to the intended score. The reader checks the specific format this converter writes. Tests cover silence, a hand-calculated event, timing, ties, collisions, scale choices, malformed input, invalid endings, CSV alignment and deterministic replay.

The supplied recording produced 20 excursions and 17 occupied eighth-note slots. Java Sound independently parsed the file and matched all 17 notes to the CSV. The range was A3 to A4 (57–69), with 7,680 ticks over four bars. Java is unnecessary for running the project.

## Listening experiment

Duplicate the region in Logic and shuffle the gaps between attacks in the copy. Keep pitch order, velocity, tempo and phrase length fixed. Listen for how the spaces before bars two and three change the feel of the melody.
