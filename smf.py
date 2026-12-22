"""Standard MIDI File format 0. Read back the explicit-status subset we write."""
from dataclasses import dataclass
from io import BytesIO
from struct import pack

PPQ = 480
BAR = 4 * PPQ
METER = bytes([4, 2, 24, 8])  # 4/4, 24 clocks per click, 8 thirty-seconds per quarter
HEADER = b"MThd" + pack(">IHHH", 6, 0, 1, PPQ) + b"MTrk"


@dataclass(frozen=True)
class Note:
    start_tick: int
    end_tick: int
    pitch: int
    velocity: int


def vlq(value):
    if not 0 <= value <= 0x0FFFFFFF:
        raise ValueError("MIDI delta outside the four-byte range")
    groups = [value & 127]
    while value > 127:
        value >>= 7
        groups.append(128 | (value & 127))
    return bytes(reversed(groups))


def meta(kind, data):
    return bytes([255, kind]) + vlq(len(data)) + data


def encode(notes, us_per_beat, end_tick, title, credit):
    track = bytearray()
    for kind, data in [(3, title.encode("ascii")), (1, credit.encode("ascii")),
                       (0x51, us_per_beat.to_bytes(3, "big")), (0x58, METER)]:
        track.extend(b"\x00" + meta(kind, data))
    now = 0
    for n in notes:
        track.extend(vlq(n.start_tick - now) + bytes([0x90, n.pitch, n.velocity]))
        track.extend(vlq(n.end_tick - n.start_tick) + bytes([0x80, n.pitch, 0]))
        now = n.end_tick
    track.extend(vlq(end_tick - now) + meta(0x2F, b""))
    return HEADER + pack(">I", len(track)) + track


def decode(data):
    """Parse a monophonic channel-1 file. Reject unmatched or malformed events."""
    if data[:18] != HEADER or int.from_bytes(data[18:22], "big") != len(data) - 22:
        raise ValueError("Invalid SMF 0 header, division or track length")
    stream = BytesIO(data[22:])

    def take(size):
        chunk = stream.read(size)
        if len(chunk) != size:
            raise ValueError("Truncated MIDI event")
        return chunk

    def number():
        result = 0
        for _ in range(4):
            byte = take(1)[0]
            result = (result << 7) | (byte & 127)
            if byte < 128:
                return result
        raise ValueError("Overlong MIDI variable-length quantity")

    tick = 0
    opened = None
    notes = []
    tempo = None
    meter = None
    while True:
        tick += number()
        status = take(1)[0]
        if status == 255:
            kind = take(1)[0]
            body = take(number())
            if kind == 0x2F:
                if body or stream.read(1) or opened is not None or not tempo or not meter:
                    raise ValueError("Incomplete or invalid end of track")
                return notes, tempo, tick
            if kind == 0x51:
                if tempo is not None or tick or len(body) != 3:
                    raise ValueError("Invalid tempo event")
                tempo = int.from_bytes(body, "big")
            elif kind == 0x58:
                if meter or tick or body != METER:
                    raise ValueError("Expected one initial 4/4 event")
                meter = body
            continue
        if status not in (0x80, 0x90):
            raise ValueError("Expected explicit note events on channel 1")
        pitch, velocity = take(2)
        if pitch > 127 or velocity > 127:
            raise ValueError("Invalid MIDI data byte")
        if status == 0x90:
            if not velocity or opened is not None:
                raise ValueError("Invalid or overlapping attack")
            opened = (tick, pitch, velocity)
        else:
            if opened is None or pitch != opened[1] or tick <= opened[0]:
                raise ValueError("Unmatched note-off or nonpositive duration")
            notes.append(Note(opened[0], tick, pitch, opened[2]))
            opened = None


def verify(path, notes, us_per_beat, end_tick):
    decoded, tempo, length = decode(path.read_bytes())
    if (decoded, tempo, length) != (notes, us_per_beat, end_tick):
        raise ValueError("MIDI readback differs from the score")
    return decoded
