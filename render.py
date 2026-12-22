"""Offline SVG plot and a small additive instrument. No sound bank required."""
import math
import struct
import sys
import wave
from array import array
from html import escape

from smf import BAR, PPQ


def name(pitch):
    return "C C# D D# E F F# G G# A A# B".split()[pitch % 12] + str(pitch // 12 - 1)


def plot(path, source, samples, hits, notes, end, preset):
    left, right = 108, 1184
    top, bottom = 192, 405
    width = right - left
    ink, muted, line = "#152f30", "#4b6463", "#d4dfd9"
    up, down = "#087662", "#b04723"
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1240" height="774" '
           'viewBox="0 0 1240 774" role="img" aria-labelledby="title desc">',
           f'<title id="title">Understory | {escape(source.label)}</title>',
           f'<desc id="desc">Voltage with {len(notes)} selected events and the '
           'resulting MIDI notes. Green is above the local median. Orange is below.</desc>',
           '<rect width="1240" height="774" fill="#fbfaf5"/>',
           '<g font-family="Arial, Helvetica, sans-serif">']

    def text(x, y, value, size=16, color=muted, anchor="start", bold=False):
        svg.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size}" fill="{color}" '
                   f'text-anchor="{anchor}" font-weight="{700 if bold else 400}">{escape(str(value))}</text>')

    def rule(x1, y1, x2, y2, color=line):
        svg.append(f'<path d="M{x1:.2f},{y1:.2f} L{x2:.2f},{y2:.2f}" stroke="{color}"/>')

    def point(x, y, color, title=""):
        svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5.8" fill="{color}" '
                   f'stroke="#fbfaf5" stroke-width="1.8"><title>{escape(title)}</title></circle>')

    def xpos(tick):
        return left + width * tick / end

    times, values = zip(*samples)
    low, high = min(values), max(values)
    pad = max((high - low) * 0.08, 0.001)
    low, high = low - pad, high + pad

    def ypos(value):
        return top + (high - value) / (high - low) * (bottom - top)

    def source_x(time):
        return xpos((time - times[0]) / preset.compression * PPQ)

    text(54, 42, "mycoSynth   /   Dylan Todd", 17, up, bold=True)
    text(52, 100, "Understory", 48, ink, bold=True)
    text(340, 96, source.label, 22, muted)
    text(right, 48, f"{preset.scale.replace('-', ' ')}    /    {preset.tempo:g} BPM    /    4/4", 19, ink, "end", True)
    seconds = end * preset.us_per_beat / (PPQ * 1_000_000)
    speed = preset.compression * preset.tempo / 60
    count = f"{len(notes)} note" + ("" if len(notes) == 1 else "s")
    text(right, 93, f"{count}    /    {seconds:.5g} s    /    {speed:.5g}× compression", 17, muted, "end")
    rule(54, 124, right, 124, ink)
    time_type = "Nominal" if source.stem == "split-gill" else "Source"
    text(54, 164, f"Voltage (mV)    /    {time_type} time (s)", 18, ink, bold=True)
    point(762, 158, up)
    text(777, 164, "Above median")
    point(927, 158, down)
    text(942, 164, "Below median")
    text(right, 164, f"±{preset.sensitivity:g} mV", 16, muted, "end")

    # Choose round voltage labels inside the padded trace bounds.
    target = (high - low) / 4
    unit = 10 ** math.floor(math.log10(target))
    step = min((unit * n for n in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10)),
               key=lambda x: abs(x - target))
    for j in range(math.ceil(low / step), math.floor(high / step) + 1):
        value = j * step
        y = ypos(value)
        rule(left, y, right, y)
        text(left - 14, y + 5, f"{value:.4g}", 15, muted, "end")
    bars = end // BAR
    stride = max(1, math.ceil(bars / 8))
    for j in range(0, bars + 1, stride):
        x = xpos(j * BAR)
        rule(x, top, x, bottom)
        rule(x, 506, x, 669)
        label = times[0] + j * 4 * preset.compression
        text(x, 433, f"{label:.9g}", 15, muted, "middle")
        if j < bars:
            text(x, 696, f"Bar {j + 1}", 15, muted, "middle", True)
    coords = " ".join(f"{source_x(t):.2f},{ypos(v):.2f}" for t, v in samples)
    svg.append(f'<polyline points="{coords}" fill="none" stroke="#365959" '
               'stroke-linejoin="round" stroke-width="2.1"/>')

    text(54, 481, "MIDI notes    /    Eighth-note grid", 18, ink, bold=True)
    text(right, 481, "Length shows duration. Darker notes play louder.", 16, muted, "end")
    if bars <= 12:
        for tick in range(PPQ // 2, end, PPQ // 2):
            if tick % BAR:
                rule(xpos(tick), 506, xpos(tick), 669, "#ebede6")
    pitches = sorted({note.pitch for note in notes}, reverse=True)
    lane = 163 / max(1, len(pitches))
    centers = {p: 506 + (i + 0.5) * lane for i, p in enumerate(pitches)}
    for p, y in centers.items():
        rule(left, y, right, y, "#dfe6df")
        text(left - 14, y + 5, name(p), 14, ink, "end")
    if not pitches:
        text((left + right) / 2, 592, "No notes at this threshold", 18, muted, "middle")
    for k, (hit, n) in enumerate(zip(hits, notes), 1):
        t, v = samples[hit.index]
        color = up if hit.delta > 0 else down
        title = f"#{k} / {t:g} s / {v:g} mV / {name(n.pitch)} / velocity {n.velocity}"
        point(source_x(t), ypos(v), color, title)
        x, y = xpos(n.start_tick), centers[n.pitch]
        w, h = xpos(n.end_tick) - x, min(22, 0.75 * lane)
        svg.append(f'<rect x="{x:.2f}" y="{y-h/2:.2f}" width="{w:.2f}" height="{h:.2f}" '
                   f'rx="3" fill="{color}" opacity="{0.18+n.velocity/145:.3f}">'
                   f'<title>{escape(title)}</title></rect>')
    rule(54, 721, right, 721, ink)
    text(54, 752, source.credit, 15)
    text(right, 752, "Creative sonification", 15, muted, "end", True)
    svg.append("</g></svg>")
    path.write_bytes(("\n".join(svg) + "\n").encode("utf-8"))


RATE = 44100


def tone(pitch, velocity, gate):
    """Plucked glass tone with a soft attack and faster decay on high partials."""
    gain = 0.43 * (velocity / 110) ** 0.8
    hz = 440 * 2 ** ((pitch - 69) / 12)
    omega = math.tau * hz
    for i in range(gate + int(0.48 * RATE)):
        t = i / RATE
        phase = omega * t
        release = max(0, (i - gate) / RATE)
        env = (1 - math.exp(-240*t)) * math.exp(-1.75*t - 13*release)
        body = 0.75 * math.sin(phase) + 0.25 * math.sin(phase * 1.002)
        attack = (0.42 * math.sin(phase * 2.003) * math.exp(-4*t)
                  + 0.18 * math.sin(phase * 3) * math.exp(-7*t)
                  + 0.12 * math.sin(phase * 4.16) * math.exp(-16*t))
        yield gain * env * (body + attack)


def riff_chunk(tag, payload):
    return tag + struct.pack("<I", len(payload)) + payload + b"\x00" * (len(payload) % 2)


def preview(path, notes, end, us_per_beat, title, credit):
    """Stream stereo PCM with two quiet reflections. Keep the exact bar length."""
    def frame(tick):
        return round(tick * RATE * us_per_beat / (1_000_000 * PPQ))

    frames = frame(end)
    if 4 * frames > 2**32 - 4096:
        raise ValueError("WAV exceeds RIFF size limit. Use --no-audio or increase compression.")
    onsets = {frame(n.start_tick): n for n in notes}
    delay_l, delay_r = round(0.107 * RATE), round(0.163 * RATE)
    ring = [0.0] * (delay_r + 1)
    active = []
    with wave.open(str(path), "wb") as wav:
        wav.setparams((2, 2, RATE, frames, "NONE", "not compressed"))
        for block in range(0, frames, 4096):
            pcm = array("h")
            for i in range(block, min(block + 4096, frames)):
                if i in onsets:
                    n = onsets[i]
                    active.append((frame(n.end_tick) + int(0.48 * RATE),
                                   tone(n.pitch, n.velocity, frame(n.end_tick) - i)))
                while active and active[0][0] <= i:
                    active.pop(0)
                sample = sum(next(voice) for _, voice in active)
                ring[i % len(ring)] = sample
                fade = min(1, (frames - 1 - i) / (RATE * 0.06))
                for delay in (delay_l, delay_r):
                    value = sample + 0.16 * ring[(i - delay) % len(ring)]
                    pcm.append(round(32767 * max(-1, min(1, fade * value))))
            if sys.byteorder == "big":
                pcm.byteswap()
            wav.writeframesraw(pcm.tobytes())
    # Keep source attribution when the preview is shared on its own.
    tags = riff_chunk(b"INAM", title.encode("ascii") + b"\0")
    tags += riff_chunk(b"ICMT", credit.encode("ascii") + b"\0")
    with path.open("r+b") as stream:
        stream.seek(0, 2)
        stream.write(riff_chunk(b"LIST", b"INFO" + tags))
        length = stream.tell()
        stream.seek(4)
        stream.write(struct.pack("<I", length - 8))
