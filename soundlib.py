"""Sound files without Blender: read and write WAV, mix, make effects, draw the wave.

Only the standard library, Python 3.8 or newer. Reads 8, 16, 24 and 32-bit PCM WAV, mono
or more channels; writes 16-bit PCM. Other formats (MP3, OGG) are not read: convert them
with ffmpeg first.
"""
import array
import math
import random
import struct
import sys
import wave
import zlib

RATE = 48000
EFFECTS = ("whoosh", "impact", "pop", "click", "rain", "wind", "hum", "riser", "steps")
SILENT = 0.00316  # -50 dBFS


class SoundError(ValueError):
    """A file that is not a WAV this module reads, or a sound it cannot make."""


def read(path):
    """(channels, rate, frames): frames is one list of floats -1..1 for each channel."""
    try:
        with wave.open(path, "rb") as fh:
            channels = fh.getnchannels()
            width = fh.getsampwidth()
            rate = fh.getframerate()
            count = fh.getnframes()
            compression = fh.getcomptype()
            raw = fh.readframes(count)
    except SoundError:
        raise
    except wave.Error as ex:
        if "format: 3" in str(ex) or "format: 0x3" in str(ex).lower():
            raise SoundError("{}: a float WAV, not read; write it as 16-bit PCM".format(path))
        raise SoundError("{}: not a WAV file ({})".format(path, ex))
    except (OSError, EOFError) as ex:
        raise SoundError("{}: {}".format(path, ex))
    if compression != "NONE":
        raise SoundError("{}: a compressed WAV, not read".format(path))
    if channels < 1:
        raise SoundError("{}: no channels".format(path))
    if width == 1:
        values = [(byte - 128) / 128.0 for byte in raw]
    elif width == 2:
        values = [value / 32768.0
                  for value in struct.unpack("<{:d}h".format(len(raw) // 2), raw)]
    elif width == 3:
        values = []
        for i in range(0, len(raw) - 2, 3):
            value = raw[i] | (raw[i + 1] << 8) | (raw[i + 2] << 16)
            if value & 0x800000:
                value -= 0x1000000
            values.append(value / 8388608.0)
    elif width == 4:
        values = [value / 2147483648.0
                  for value in struct.unpack("<{:d}i".format(len(raw) // 4), raw)]
    else:
        raise SoundError("{}: {} bytes per sample, not read".format(path, width))
    if not values:
        raise SoundError("{}: no samples".format(path))
    frames = [values[c::channels] for c in range(channels)]
    return channels, rate, frames


def write(path, channels, rate, frames):
    """Write 16-bit PCM WAV. frames: one list of floats -1..1 for each channel."""
    count = len(frames[0]) if frames else 0
    samples = array.array("h")
    for i in range(count):
        for c in range(channels):
            value = frames[c][i] if i < len(frames[c]) else 0.0
            if value < -1.0:
                value = -1.0
            elif value > 1.0:
                value = 1.0
            samples.append(int(round(value * 32767.0)))
    if sys.byteorder == "big":
        samples.byteswap()
    with wave.open(path, "wb") as fh:
        fh.setnchannels(channels)
        fh.setsampwidth(2)
        fh.setframerate(int(rate))
        fh.writeframes(samples.tobytes())


def _resample(frames, rate, to_rate):
    """Linear resampling of every channel to to_rate. Short files stay short."""
    if rate == to_rate:
        return frames
    ratio = to_rate / float(rate)
    count = max(1, int(round(len(frames[0]) * ratio)))
    out = []
    for source in frames:
        last = len(source) - 1
        row = []
        for i in range(count):
            at = i / ratio
            j = int(at)
            if j >= last:
                row.append(source[last])
                continue
            part = at - j
            row.append(source[j] * (1.0 - part) + source[j + 1] * part)
        out.append(row)
    return out


def _peaks(frames):
    peak = 0.0
    for row in frames:
        for value in row:
            size = abs(value)
            if size > peak:
                peak = size
    return peak


def _to_channels(frames, have, channels):
    """The channels of frames as mono or stereo."""
    if channels == 1:
        if have == 1:
            return frames
        return [[sum(frames[c][i] for c in range(have)) / have
                 for i in range(len(frames[0]))]]
    if have == 1:
        return [frames[0], list(frames[0])]
    return frames if have == 2 else frames[:2]


def mix(tracks, out_path, volume=0.95, fade=0.0):
    """Tracks together into out_path, normalized to volume. Returns the seconds.

    A track is a path, or (path, at_seconds, gain_db): --at starts it later, --gain makes
    it louder or quieter. The output is as long as the last thing in it.
    """
    if not tracks:
        raise SoundError("mix needs one WAV file or more")
    if not 0.0 <= volume <= 1.0:
        raise SoundError("volume is 0 to 1")
    fade = max(0.0, float(fade))
    prepared = []
    for track in tracks:
        if isinstance(track, str):
            track = (track, 0.0, 0.0)
        if len(track) != 3:
            raise SoundError("a track is FILE, or (FILE, SECONDS, GAIN_DB)")
        path, at, gain = track
        at = max(0.0, float(at))
        have, have_rate, frames = read(path)
        prepared.append((have, have_rate, frames, at, float(gain)))
    rate = max(entry[1] for entry in prepared)
    channels = 2 if any(entry[0] >= 2 for entry in prepared) else 1
    placed = []
    for have, have_rate, frames, at, gain in prepared:
        frames = _to_channels(frames, have, channels)
        frames = _resample(frames, have_rate, rate)
        gain = 10.0 ** (gain / 20.0)
        for row in frames:
            for i in range(len(row)):
                row[i] *= gain
        placed.append((frames, int(round(at * rate))))
    count = max(offset + len(frames[0]) for frames, offset in placed)
    out = [[0.0] * count for _ in range(channels)]
    for frames, offset in placed:
        for c in range(channels):
            row = frames[c]
            for i, value in enumerate(row):
                out[c][offset + i] += value
    if fade > 0:
        ramp = min(int(fade * rate), count // 2)
        for c in range(channels):
            for i in range(ramp):
                out[c][i] *= i / float(ramp)
                out[c][count - 1 - i] *= i / float(ramp)
    peak = _peaks(out)
    gain = (volume / peak) if peak else 0.0
    for row in out:
        for i in range(count):
            row[i] *= gain
    write(out_path, channels, rate, out)
    return count / float(rate)


def effect(name, seconds=1.0, seed=0, rate=RATE, volume=0.9):
    """(channels, rate, frames) of a made sound. The same seed gives the same sound."""
    if name not in EFFECTS:
        raise SoundError("no effect {:s}; there are: {:s}".format(name, " ".join(EFFECTS)))
    if not 0.0 <= volume <= 1.0:
        raise SoundError("volume is 0 to 1")
    seconds = max(0.05, float(seconds))
    count = max(1, int(seconds * rate))
    rng = random.Random(seed)
    left = [0.0] * count
    right = [0.0] * count

    if name == "whoosh":
        low = 0.0
        for i in range(count):
            x = i / float(count)
            cutoff = 0.02 + 0.35 * math.sin(math.pi * x) ** 2
            low += cutoff * (rng.uniform(-1, 1) - low)
            envelope = math.sin(math.pi * x) ** 2
            left[i] = low * envelope * (1.0 - x)
            right[i] = low * envelope * x
    elif name == "impact":
        low = 0.0
        for i in range(count):
            t = i / float(rate)
            envelope = math.exp(-6.0 * t)
            thump = math.sin(2.0 * math.pi * (55.0 - 20.0 * min(t, 1.0)) * t)
            low += 0.05 * (rng.uniform(-1, 1) - low)
            value = (0.9 * thump + 0.6 * low) * envelope
            left[i] = right[i] = value
    elif name in ("pop", "click"):
        frequency = 900.0 if name == "pop" else 2400.0
        decay = 18.0 if name == "pop" else 90.0
        for i in range(count):
            t = i / float(rate)
            value = math.sin(2.0 * math.pi * frequency * t) * math.exp(-decay * t)
            left[i] = right[i] = value
    elif name == "rain":
        low = 0.0
        for i in range(count):
            low += 0.3 * (rng.uniform(-1, 1) - low)
            left[i] = low * 0.6
            right[i] = low * 0.55
    elif name == "wind":
        low = 0.0
        for i in range(count):
            t = i / float(rate)
            low += 0.02 * (rng.uniform(-1, 1) - low)
            envelope = 0.5 + 0.5 * math.sin(2.0 * math.pi * (0.3 + 0.2 * math.sin(t)) * t)
            left[i] = low * 3.0 * envelope
            right[i] = low * 2.7 * envelope
    elif name == "hum":
        for i in range(count):
            t = i / float(rate)
            value = (0.5 * math.sin(2.0 * math.pi * 50.0 * t) +
                     0.2 * math.sin(2.0 * math.pi * 100.0 * t) +
                     0.1 * math.sin(2.0 * math.pi * 150.0 * t))
            left[i] = right[i] = value * 0.6
    elif name == "riser":
        phase = 0.0
        for i in range(count):
            x = i / float(count)
            phase += 2.0 * math.pi * (180.0 + 1200.0 * x * x) / rate
            value = math.sin(phase) * (0.2 + 0.8 * x)
            left[i] = value * (1.0 - 0.3 * x)
            right[i] = value * (0.7 + 0.3 * x)
    else:  # steps
        step = max(1, int(0.5 * rate))
        for i in range(count):
            beat = i % step
            if beat < int(0.08 * rate):
                value = math.sin(2.0 * math.pi * 70.0 * beat / rate) * \
                    math.exp(-30.0 * beat / rate)
            else:
                value = 0.0
            left[i] = value * 0.8
            right[i] = value * 0.6

    peak = max(max(abs(value) for value in left), max(abs(value) for value in right)) or 1.0
    gain = volume / peak
    for i in range(count):
        left[i] *= gain
        right[i] *= gain
    return 2, rate, [left, right]


def effect_to_file(name, path, seconds=1.0, seed=0, volume=0.9):
    """Make the effect and write it. Returns the seconds written."""
    channels, rate, frames = effect(name, seconds, seed, volume=volume)
    write(path, channels, rate, frames)
    return len(frames[0]) / float(rate)


def _db(value):
    return 20.0 * math.log10(value) if value > 0.0 else -120.0


def analyze(path):
    """Facts about a WAV: seconds, rate, channels, peak_db, rms_db, problems.

    problems is a list of (level, text): "E" is a defect, "W" a warning.
    """
    channels, rate, frames = read(path)
    count = len(frames[0])
    samples = count * channels
    peak = 0.0
    total = 0.0
    clipped = 0
    for row in frames:
        for value in row:
            size = abs(value)
            if size > peak:
                peak = size
            if size >= 0.999:
                clipped += 1
            total += value * value
    rms = math.sqrt(total / samples) if samples else 0.0
    block = max(1, int(0.02 * rate))
    silent_blocks = 0
    blocks = 0
    for start in range(0, count, block):
        end = min(count, start + block)
        power = 0.0
        for row in frames:
            for i in range(start, end):
                power += row[i] * row[i]
        blocks += 1
        if math.sqrt(power / float((end - start) * channels)) < SILENT:
            silent_blocks += 1
    clipped_ratio = clipped / float(samples) if samples else 0.0
    silent_ratio = silent_blocks / float(blocks) if blocks else 0.0
    problems = []
    if clipped_ratio > 0.001:
        problems.append(("E", "clipped {:.1%} of the samples".format(clipped_ratio)))
    if peak < 0.01:
        problems.append(("E", "very quiet: peak {:.1f} dBFS".format(_db(peak))))
    if silent_ratio > 0.9:
        problems.append(("W", "silent {:.0%} of the time".format(silent_ratio)))
    return {
        "seconds": count / float(rate),
        "rate": rate,
        "channels": channels,
        "peak_db": _db(peak),
        "rms_db": _db(rms),
        "clipped": clipped_ratio,
        "silent": silent_ratio,
        "problems": problems,
    }


def _png_chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))


def waveform_png(path, out_path, width=960, height=240):
    """A grayscale PNG of the wave, one column per pixel. Returns (width, height)."""
    _channels, _rate, frames = read(path)
    mono = frames[0]
    if len(frames) > 1:
        mono = [(frames[0][i] + frames[1][i]) / 2.0 for i in range(len(frames[0]))]
    width = max(16, int(width))
    height = max(16, int(height))
    if width > 8192 or height > 8192:
        raise SoundError("waveform is at most 8192 x 8192 pixels")
    rows = [bytearray([255] * width) for _ in range(height)]
    middle = height // 2
    count = len(mono)
    for x in range(width):
        start = int(x * count / float(width))
        end = max(start + 1, int((x + 1) * count / float(width)))
        chunk = mono[start:end] or [0.0]
        low, high = min(chunk), max(chunk)
        top = int(round(middle - high * middle))
        bottom = int(round(middle - low * middle))
        top = max(0, min(height - 1, top))
        bottom = max(0, min(height - 1, bottom))
        if bottom < top:
            top, bottom = bottom, top
        for y in range(top, bottom + 1):
            rows[y][x] = 40
    for x in range(width):
        if rows[middle][x] == 255:
            rows[middle][x] = 200
    raw = b"".join(b"\x00" + bytes(row) for row in rows)
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", header) +
            _png_chunk(b"IDAT", zlib.compress(raw, 6)) + _png_chunk(b"IEND", b""))
    with open(out_path, "wb") as fh:
        fh.write(data)
    return width, height
