"""Sound files without Blender: read and write WAV, trim and cut, mix (loop, duck), make
effects, draw the wave.

Only the standard library, Python 3.8 or newer. Reads 8, 16, 24 and 32-bit PCM WAV, mono
or more channels; writes 16-bit PCM. MP4/MOV track lengths and a missing track come from the
container; ffmpeg reads the samples for clipping. Other formats (MP3, OGG) are not read:
convert them with ffmpeg first.
"""
import array
import math
import os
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


def _number(value, what):
    """A finite number, or SoundError with what was asked for."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise SoundError("{}: no number".format(what))
    if not math.isfinite(number):
        raise SoundError("{}: no number".format(what))
    return number


def _range(count, rate, start, end, what):
    """(first, last) samples of a range in seconds, clamped to the sound."""
    start = _number(start, what + ": --start")
    if start < 0:
        raise SoundError("{}: --start is 0 or more, not {:g}".format(what, start))
    first = min(count, int(round(start * rate)))
    if first >= count:
        raise SoundError("{}: --start {:g} s is after the sound ends ({:.2f} s)".format(
            what, start, count / float(rate)))
    if end is None:
        last = count
    else:
        end = _number(end, what + ": --end")
        if end <= start:
            raise SoundError("{}: --end must be after --start".format(what))
        last = min(count, int(round(end * rate)))
    if last <= first:
        raise SoundError("{}: the range is empty".format(what))
    return first, last


def trim(path, out_path, start=0.0, end=None):
    """Keep the part of a WAV from start to end seconds. Returns the seconds written."""
    channels, rate, frames = read(path)
    first, last = _range(len(frames[0]), rate, start, end, "trim")
    write(out_path, channels, rate, [row[first:last] for row in frames])
    return (last - first) / float(rate)


def cut(path, out_path, start=0.0, end=None):
    """Remove the part of a WAV from start to end seconds, the rest stays. Returns the seconds."""
    channels, rate, frames = read(path)
    count = len(frames[0])
    first, last = _range(count, rate, start, end, "cut")
    if first == 0 and last == count:
        raise SoundError("cut: the range is the whole sound: give --start or --end")
    kept = [row[:first] + row[last:] for row in frames]
    if not kept[0]:
        raise SoundError("cut: nothing would stay")
    write(out_path, channels, rate, kept)
    return len(kept[0]) / float(rate)


def _repeat(frames, count):
    """The channels of frames repeated until count samples, the last copy cut short."""
    length = len(frames[0])
    if length <= 0 or count <= 0:
        return [[] for _ in frames]
    out = []
    for row in frames:
        row = list(row)
        if len(row) < count:
            row = (row * (count // length + 1))[:count]
        else:
            row = row[:count]
        out.append(row)
    return out


def _duck_gains(sidechain, rate, db):
    """A gain for each sample: 1 when the sidechain is quiet, lower by db when it is loud."""
    count = len(sidechain[0])
    attack = max(1.0, 0.005 * rate)
    release = max(1.0, 0.2 * rate)
    threshold, full = 0.02, 0.2
    target = 10.0 ** (-db / 20.0)
    gains = [1.0] * count
    envelope = 0.0
    for i in range(count):
        level = max(abs(row[i]) for row in sidechain)
        coefficient = 1.0 / attack if level > envelope else 1.0 / release
        envelope += (level - envelope) * coefficient
        amount = min(1.0, max(0.0, (envelope - threshold) / (full - threshold)))
        gains[i] = 1.0 + (target - 1.0) * amount
    return gains


def mix(tracks, out_path, volume=0.95, fade=0.0, loop=None, duck=None, length=None):
    """Tracks together into out_path, normalized to volume. Returns the seconds.

    A track is a path, or (path, at_seconds, gain_db): --at starts it later, --gain makes
    it louder or quieter. The output is as long as the last thing in it, or length seconds.
    loop: paths that repeat until the mix ends. duck: {path: dB} lowered while another
    track plays.
    """
    if not tracks:
        raise SoundError("mix needs one WAV file or more")
    if not 0.0 <= volume <= 1.0:
        raise SoundError("volume is 0 to 1")
    fade = max(0.0, float(fade))
    if length is not None:
        length = _number(length, "--length")
        if length <= 0:
            raise SoundError("--length is seconds, over 0, not {:g}".format(length))
    if isinstance(loop, str):
        loop = [loop]
    loop = set(loop or ())
    duck = dict(duck or {})
    for path, db in duck.items():
        db = _number(db, "--duck")
        if not 0 <= db <= 60:
            raise SoundError("--duck is dB to lower, 0 to 60, not {:g}".format(db))
        duck[path] = db
    prepared = []
    for track in tracks:
        if isinstance(track, str):
            track = (track, 0.0, 0.0)
        if len(track) != 3:
            raise SoundError("a track is FILE, or (FILE, SECONDS, GAIN_DB)")
        path, at, gain = track
        at = max(0.0, _number(at, "--at"))
        gain = _number(gain, "--gain")
        have, have_rate, frames = read(path)
        prepared.append({"path": path, "have": have, "rate": have_rate, "frames": frames,
                         "at": at, "gain": gain, "loop": path in loop,
                         "duck": duck.get(path, 0.0)})
    known = {entry["path"] for entry in prepared}
    missing = sorted(loop - known)
    if missing:
        raise SoundError("--loop names no track: {:s}".format(", ".join(missing)))
    missing = sorted(set(duck) - known)
    if missing:
        raise SoundError("--duck names no track: {:s}".format(", ".join(missing)))
    if duck and not any(entry["duck"] <= 0 for entry in prepared):
        raise SoundError("--duck needs a track that is not ducked to follow")
    rate = max(entry["rate"] for entry in prepared)
    channels = 2 if any(entry["have"] >= 2 for entry in prepared) else 1
    placed = []
    for entry in prepared:
        frames = _to_channels(entry["frames"], entry["have"], channels)
        frames = _resample(frames, entry["rate"], rate)
        gain = 10.0 ** (entry["gain"] / 20.0)
        for row in frames:
            for i in range(len(row)):
                row[i] *= gain
        placed.append({"frames": frames, "offset": int(round(entry["at"] * rate)),
                       "loop": entry["loop"], "duck": entry["duck"]})
    count = max(entry["offset"] + len(entry["frames"][0]) for entry in placed)
    if length is not None:
        count = max(1, int(round(length * rate)))
    for entry in placed:
        need = max(0, count - entry["offset"])
        if entry["loop"]:
            entry["frames"] = _repeat(entry["frames"], need)
        elif len(entry["frames"][0]) > need:
            entry["frames"] = [row[:need] for row in entry["frames"]]
    ducked = [entry for entry in placed if entry["duck"] > 0]
    if ducked:
        sidechain = [[0.0] * count for _ in range(channels)]
        for entry in placed:
            if entry["duck"] > 0:
                continue
            for c in range(channels):
                for i, value in enumerate(entry["frames"][c]):
                    sidechain[c][entry["offset"] + i] += value
        for entry in ducked:
            gains = _duck_gains(sidechain, rate, entry["duck"])
            for c in range(channels):
                for i, value in enumerate(entry["frames"][c]):
                    entry["frames"][c][i] = value * gains[entry["offset"] + i]
    out = [[0.0] * count for _ in range(channels)]
    for entry in placed:
        for c in range(channels):
            row = entry["frames"][c]
            for i, value in enumerate(row):
                out[c][entry["offset"] + i] += value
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


def _facts(channels, rate, frames):
    """Facts about samples: seconds, rate, channels, peak_db, rms_db, problems."""
    count = len(frames[0]) if frames else 0
    if not count or rate <= 0:
        raise SoundError("no samples")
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


def analyze(path):
    """Facts about a WAV: seconds, rate, channels, peak_db, rms_db, problems.

    problems is a list of (level, text): "E" is a defect, "W" a warning.
    """
    channels, rate, frames = read(path)
    return _facts(channels, rate, frames)


# MP4 and MOV share the ISO base media format. MKV and WebM do not.
MP4_ENDINGS = (".mp4", ".mov", ".m4v", ".m4a")


def _mp4_boxes(data, start, end):
    """(kind, payload) of the boxes in data[start:end]. A broken box is an error."""
    at = start
    while at + 8 <= end:
        size = struct.unpack(">I", data[at:at + 4])[0]
        kind = data[at + 4:at + 8]
        header = 8
        if size == 1:
            if at + 16 > end:
                break
            size = struct.unpack(">Q", data[at + 8:at + 16])[0]
            header = 16
        elif size == 0:
            size = end - at
        if size < header or at + size > end:
            raise SoundError("MP4 box {:s} is broken".format(kind.decode("latin-1")))
        yield kind, data[at + header:at + size]
        at += size


def _mp4_seconds(payload):
    """Seconds from an mdhd or mvhd payload; 0 if it does not say."""
    if len(payload) < 20:
        return 0.0
    version = payload[0]
    if version == 1:
        if len(payload) < 32:
            return 0.0
        timescale = struct.unpack(">I", payload[20:24])[0]
        duration = struct.unpack(">Q", payload[24:32])[0]
    else:
        timescale = struct.unpack(">I", payload[12:16])[0]
        duration = struct.unpack(">I", payload[16:20])[0]
    if not timescale or duration in (0xffffffff, 0xffffffffffffffff):
        return 0.0
    return duration / float(timescale)


def mp4_info(path):
    """Seconds and track counts of an MP4/MOV: video, audio, movie, audio_tracks, video_tracks.

    Raises SoundError when the file has no readable moov box.
    """
    size = os.path.getsize(path)
    moov = None
    with open(path, "rb") as fh:
        at = 0
        while at + 8 <= size:
            head = fh.read(8)
            if len(head) < 8:
                break
            box_size, kind = struct.unpack(">I", head[:4])[0], head[4:]
            header = 8
            if box_size == 1:
                large = fh.read(8)
                if len(large) < 8:
                    break
                box_size, header = struct.unpack(">Q", large)[0], 16
            elif box_size == 0:
                box_size = size - at
            if box_size < header or at + box_size > size:
                raise SoundError("{}: MP4 box is broken".format(path))
            if kind == b"moov":
                if box_size > 256 * 1024 * 1024:
                    raise SoundError("{}: the MP4 moov box is too large".format(path))
                fh.seek(at + header)
                moov = fh.read(box_size - header)
            at += box_size
            fh.seek(at)
    if moov is None:
        raise SoundError("{}: no moov box, not an MP4 file".format(path))

    movie = 0.0
    audio = 0.0
    video = 0.0
    audio_tracks = 0
    video_tracks = 0
    for kind, payload in _mp4_boxes(moov, 0, len(moov)):
        if kind == b"mvhd":
            movie = _mp4_seconds(payload)
        elif kind == b"trak":
            handler = None
            seconds = 0.0
            for child, child_data in _mp4_boxes(payload, 0, len(payload)):
                if child != b"mdia":
                    continue
                for part, part_data in _mp4_boxes(child_data, 0, len(child_data)):
                    if part == b"hdlr" and len(part_data) >= 12:
                        handler = part_data[8:12]
                    elif part == b"mdhd":
                        seconds = _mp4_seconds(part_data)
            if handler == b"soun":
                audio_tracks += 1
                audio = max(audio, seconds)
            elif handler == b"vide":
                video_tracks += 1
                video = max(video, seconds)
    if video_tracks and video <= 0.0:
        video = movie
    return {"video": video, "audio": audio, "movie": movie,
            "audio_tracks": audio_tracks, "video_tracks": video_tracks}


def _ffmpeg_samples(path, rate=22050):
    """(channels, rate, frames) decoded by ffmpeg, or None when ffmpeg is missing or fails."""
    import shutil
    import subprocess
    program = shutil.which("ffmpeg")
    if program is None:
        return None
    try:
        done = subprocess.run(
            [program, "-nostdin", "-v", "error", "-i", path, "-map", "0:a:0", "-vn",
             "-ac", "2", "-ar", str(rate), "-f", "s16le", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    raw = done.stdout if done.returncode == 0 else b""
    raw = raw[:len(raw) - len(raw) % 4]
    if not raw:
        return None
    values = array.array("h")
    values.frombytes(raw)
    if sys.byteorder == "big":
        values.byteswap()
    return 2, rate, [[value / 32768.0 for value in values[0::2]],
                     [value / 32768.0 for value in values[1::2]]]


def analyze_media(path, decoder=None, video=None):
    """Facts about a WAV or the sound track of an MP4/MOV.

    A missing track is E audio-missing. A track that ends before the picture is E audio-short.
    Samples are decoded by decoder(path) or by ffmpeg; without either, clipping is not checked
    and the result has E audio-unchecked (unless the container already proves the track short).
    video is another file whose picture sets the length.
    """
    if not os.path.isfile(path):
        raise SoundError("{}: no sound file".format(path))
    if os.path.splitext(path)[1].lower() not in MP4_ENDINGS:
        return analyze(path)
    info = mp4_info(path)
    video_seconds = info["video"]
    if video:
        try:
            other = mp4_info(video)
        except (OSError, SoundError):
            other = None
        if other and (other["video"] or other["movie"]):
            video_seconds = other["video"] or other["movie"]
    seconds = info["audio"]
    facts = {
        "seconds": seconds,
        "rate": 0,
        "channels": 0,
        "peak_db": -120.0,
        "rms_db": -120.0,
        "clipped": 0.0,
        "silent": 0.0,
        "problems": [],
        "media": "mp4",
        "audio_tracks": info["audio_tracks"],
        "video_seconds": video_seconds,
    }
    if not info["audio_tracks"]:
        facts["problems"].append(("E", "audio-missing: no sound track"))
        return facts
    samples = decoder(path) if decoder else _ffmpeg_samples(path)
    if samples is None and decoder is not None:
        samples = _ffmpeg_samples(path)
    if samples:
        channels, rate, frames = samples
        decoded = _facts(channels, rate, frames)
        decoded.update({"media": "mp4", "audio_tracks": info["audio_tracks"],
                        "video_seconds": video_seconds})
        if seconds > 0.0:
            decoded["seconds"] = seconds
        facts = decoded
    else:
        # A short track is already proven by the container; otherwise the clipping is not
        # checked at all, and that is a defect of the check, not a warning.
        short = video_seconds > 0.0 and seconds > 0.0 and seconds + 0.25 < video_seconds
        if not short:
            facts["problems"].append(("E", "audio-unchecked: no ffmpeg to read the sound; "
                                           "check --audio reads it in Blender"))
    if video_seconds > 0.0 and facts["seconds"] > 0.0 and \
            facts["seconds"] + 0.25 < video_seconds:
        facts["problems"].insert(0, ("E", "audio-short: the sound ends at {:.2f} s, the video at "
                                          "{:.2f} s".format(facts["seconds"], video_seconds)))
    return facts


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
