"""Sound without Blender: WAV read and write, mix, effects, analysis, a wave picture.

    python3 tests/test_audio.py
"""
import contextlib
import io
import math
import os
import struct
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from harness import check, finish  # noqa: E402
import clientlib  # noqa: E402
import soundlib  # noqa: E402


def tone(path, seconds=0.25, rate=8000, frequency=440.0, volume=0.5, channels=1):
    count = int(seconds * rate)
    frames = [[volume * math.sin(2.0 * math.pi * frequency * i / rate)
               for i in range(count)] for _ in range(channels)]
    soundlib.write(path, channels, rate, frames)


def _box(kind, payload):
    return struct.pack(">I", 8 + len(payload)) + kind + payload


def _track(handler, seconds, timescale=1000):
    mdhd = b"\0\0\0\0" + struct.pack(">IIII", 0, 0, timescale, int(seconds * timescale)) + \
        b"\0\0\0\0"
    hdlr = b"\0\0\0\0" + b"\0\0\0\0" + handler + b"\0" * 13
    return _box(b"trak", _box(b"mdia", _box(b"mdhd", mdhd) + _box(b"hdlr", hdlr)))


def mp4(path, audio=None, video=None, movie=None):
    """A small MP4 with the track boxes the reader needs; no pictures or sound samples."""
    movie = max(audio or 0.0, video or 0.0) if movie is None else movie
    mvhd = b"\0\0\0\0" + struct.pack(">IIII", 0, 0, 1000, int(movie * 1000))
    tracks = (_track(b"vide", video) if video is not None else b"") + \
        (_track(b"soun", audio) if audio is not None else b"")
    with open(path, "wb") as fh:
        fh.write(_box(b"ftyp", b"isom\0\0\0\0") +
                 _box(b"moov", _box(b"mvhd", mvhd + b"\0" * 80) + tracks) +
                 _box(b"mdat", b"\0" * 16))


def run(*argv, anywhere=False):
    buffer = io.StringIO()
    if anywhere:
        os.environ[clientlib.WRITE_ANYWHERE] = "1"
    try:
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = clientlib.main(list(argv))
    finally:
        os.environ.pop(clientlib.WRITE_ANYWHERE, None)
    return code, buffer.getvalue()


def test_wav():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "tone.wav")
        tone(path, seconds=0.2, rate=8000, channels=2)
        channels, rate, frames = soundlib.read(path)
        check("a written WAV reads back: channels, rate, length",
              channels == 2 and rate == 8000 and len(frames[0]) == 1600,
              "{} {} {}".format(channels, rate, len(frames[0])))
        check("the samples come back near what went in",
              abs(frames[0][20] - 0.5 * math.sin(2.0 * math.pi * 440.0 * 20 / 8000)) < 0.01,
              str(frames[0][20]))

        eight = os.path.join(folder, "eight.wav")
        with wave.open(eight, "wb") as fh:
            fh.setnchannels(1)
            fh.setsampwidth(1)
            fh.setframerate(8000)
            fh.writeframes(bytes([128] * 100))
        channels, _rate, frames = soundlib.read(eight)
        check("an 8-bit WAV reads as silence at byte 128",
              channels == 1 and max(abs(value) for value in frames[0]) < 0.01,
              str(frames[0][:3]))

        for width, raw in ((3, bytes([0, 0, 64])),
                           (4, struct.pack("<i", 1073741824))):
            path = os.path.join(folder, "w{:d}.wav".format(width))
            with wave.open(path, "wb") as fh:
                fh.setnchannels(1)
                fh.setsampwidth(width)
                fh.setframerate(8000)
                fh.writeframes(raw * 10)
            _channels, _rate, frames = soundlib.read(path)
            check("a {:d}-bit sample of 0.5 reads as 0.5".format(width * 8),
                  abs(frames[0][0] - 0.5) < 0.01, str(frames[0][0]))

        float_path = os.path.join(folder, "float.wav")
        fmt = struct.pack("<HHIIHH", 3, 1, 8000, 32000, 4, 32)
        data = struct.pack("<4f", 0.0, 0.5, -0.5, 0.0)
        chunks = (b"fmt " + struct.pack("<I", len(fmt)) + fmt +
                  b"data" + struct.pack("<I", len(data)) + data)
        with open(float_path, "wb") as fh:
            fh.write(b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks)
        try:
            soundlib.read(float_path)
            refused = False
        except soundlib.SoundError as ex:
            refused = "float" in str(ex)
        check("a float WAV is refused with a clear message", refused)

        text = os.path.join(folder, "not-a-wav.txt")
        with open(text, "w", encoding="utf-8") as fh:
            fh.write("no sound here")
        try:
            soundlib.read(text)
            refused = False
        except soundlib.SoundError:
            refused = True
        check("a file that is no WAV is refused with a short message", refused)


def test_mix():
    with tempfile.TemporaryDirectory() as folder:
        first = os.path.join(folder, "first.wav")
        second = os.path.join(folder, "second.wav")
        out = os.path.join(folder, "mix.wav")
        tone(first, seconds=0.2, rate=8000, frequency=440.0)
        tone(second, seconds=0.4, rate=16000, frequency=660.0)
        seconds = soundlib.mix([first, second], out, volume=0.9, fade=0.05)
        channels, rate, frames = soundlib.read(out)
        peak = max(abs(value) for value in frames[0])
        check("mix takes the longest file and the highest rate",
              abs(seconds - 0.4) < 0.02 and rate == 16000 and len(frames[0]) == 6400,
              "{} {} {}".format(seconds, rate, len(frames[0])))
        check("mix normalizes and keeps the sound below full scale",
              abs(peak - 0.9) < 0.02, str(peak))
        check("mix fades in from silence", abs(frames[0][0]) < 0.001, str(frames[0][0]))
        try:
            soundlib.mix([first], out, volume=2.0)
            refused = False
        except soundlib.SoundError:
            refused = True
        check("mix refuses a volume above full scale", refused)

        first_flat = os.path.join(folder, "flat.wav")
        second_flat = os.path.join(folder, "late.wav")
        soundlib.write(first_flat, 1, 8000, [[0.5] * 800])
        soundlib.write(second_flat, 1, 8000, [[0.5] * 800])
        placed = os.path.join(folder, "placed.wav")
        seconds = soundlib.mix([(first_flat, 0, 0), (second_flat, 0.2, -6)], placed, volume=0.9)
        _channels, _rate, frames = soundlib.read(placed)
        check("mix starts a track at its second and keeps the longer length",
              abs(seconds - 0.3) < 0.01 and abs(frames[0][int(0.05 * 8000)] - 0.9) < 0.02,
              "{} {}".format(seconds, frames[0][int(0.05 * 8000)]))
        check("mix applies the gain of that track",
              abs(frames[0][int(0.25 * 8000)] - 0.45) < 0.02,
              str(frames[0][int(0.25 * 8000)]))

        tracks = clientlib.mix_tracks(["a.wav", "b.wav"], ["b.wav=1.5"], ["b.wav=-3"])
        check("--at and --gain name their file",
              tracks == [("a.wav", 0.0, 0.0), ("b.wav", 1.5, -3.0)], str(tracks))
        try:
            clientlib.mix_tracks(["a.wav"], ["1.5"], [])
            refused = False
        except soundlib.SoundError:
            refused = True
        check("--at without FILE= is refused", refused)


def test_effects():
    left = soundlib.effect("whoosh", 0.1, seed=3)[2][0]
    again = soundlib.effect("whoosh", 0.1, seed=3)[2][0]
    other = soundlib.effect("whoosh", 0.1, seed=4)[2][0]
    check("an effect is non-silent", max(abs(value) for value in left) > 0.05,
          str(max(abs(value) for value in left)))
    check("the same seed gives the same effect", left == again)
    check("another seed gives another effect", left != other)
    try:
        soundlib.effect("pop", 0.1, volume=-1.0)
        refused = False
    except soundlib.SoundError:
        refused = True
    check("an effect refuses a negative volume", refused)
    with tempfile.TemporaryDirectory() as folder:
        out = os.path.join(folder, "pop.wav")
        seconds = soundlib.effect_to_file("pop", out, 0.1, seed=1)
        channels, rate, frames = soundlib.read(out)
        check("sfx writes a stereo 48 kHz WAV",
              channels == 2 and rate == 48000 and abs(seconds - 0.1) < 0.01,
              "{} {} {}".format(channels, rate, seconds))


def test_waveform():
    with tempfile.TemporaryDirectory() as folder:
        source = os.path.join(folder, "tone.wav")
        out = os.path.join(folder, "wave.png")
        tone(source, seconds=0.2)
        width, height = soundlib.waveform_png(source, out, width=64, height=32)
        with open(out, "rb") as fh:
            data = fh.read()
        check("waveform writes a PNG", data.startswith(b"\x89PNG\r\n\x1a\n"), data[:8])
        check("the PNG has the asked size",
              data[16:24] == struct.pack(">II", width, height) and width == 64 and height == 32,
              str(data[16:24]))
        try:
            soundlib.waveform_png(source, out, 9000, 40)
            refused = False
        except soundlib.SoundError:
            refused = True
        check("waveform refuses more than 8192 pixels a side", refused)


def test_analysis():
    with tempfile.TemporaryDirectory() as folder:
        tone_path = os.path.join(folder, "tone.wav")
        tone(tone_path, seconds=0.3, volume=0.5)
        facts = soundlib.analyze(tone_path)
        check("a clean tone has no error",
              facts["problems"] == [] and abs(facts["seconds"] - 0.3) < 0.01,
              str(facts))
        check("peak and RMS are dBFS",
              -7.0 < facts["peak_db"] < -5.0 and -12.0 < facts["rms_db"] < -5.0,
              "{} {}".format(facts["peak_db"], facts["rms_db"]))

        loud = os.path.join(folder, "loud.wav")
        soundlib.write(loud, 1, 8000, [[1.0] * 800])
        facts = soundlib.analyze(loud)
        check("a clipped sound is an error",
              any(level == "E" and "clipped" in text for level, text in facts["problems"]),
              str(facts["problems"]))

        silent = os.path.join(folder, "silent.wav")
        soundlib.write(silent, 1, 8000, [[0.0] * 800])
        facts = soundlib.analyze(silent)
        check("a silent file is an error and a warning",
              any(level == "E" and "quiet" in text for level, text in facts["problems"]) and
              any(level == "W" and "silent" in text for level, text in facts["problems"]),
              str(facts["problems"]))


def test_mp4_audio():
    with tempfile.TemporaryDirectory() as folder:
        clean = os.path.join(folder, "clean.mp4")
        mp4(clean, audio=2.0, video=2.0)
        info = soundlib.mp4_info(clean)
        check("an MP4 with picture and sound reports both lengths",
              abs(info["audio"] - 2.0) < 0.01 and abs(info["video"] - 2.0) < 0.01 and
              info["audio_tracks"] == 1 and info["video_tracks"] == 1, str(info))

        silent = os.path.join(folder, "silent.mp4")
        mp4(silent, video=2.0)
        facts = soundlib.analyze_media(silent)
        check("an MP4 without a sound track is E audio-missing",
              facts["problems"] == [("E", "audio-missing: no sound track")], str(facts))
        code, text = run("audio", silent)
        check("client.py audio fails an MP4 without a sound track",
              code == 1 and "E audio-missing" in text and "no sound track" in text,
              text.strip())

        short = os.path.join(folder, "short.mp4")
        mp4(short, audio=1.0, video=2.0)
        facts = soundlib.analyze_media(
            short, decoder=lambda path: (1, 8000, [[0.5] * 8000]))
        check("a sound track that ends before the picture is E audio-short",
              any(level == "E" and "audio-short" in text for level, text in facts["problems"]) and
              abs(facts["seconds"] - 1.0) < 0.01, str(facts["problems"]))

        zero = os.path.join(folder, "zero.mp4")
        mp4(zero, audio=0.0, video=2.0)
        facts = soundlib.analyze_media(zero, decoder=lambda path: (1, 8000,
                                                                  [[0.5] * 8000]))
        check("a zero track duration uses the decoded length and is short",
              abs(facts["seconds"] - 1.0) < 0.01 and
              any(level == "E" and "audio-short" in text for level, text in
                  facts["problems"]), str(facts))

        original = soundlib._ffmpeg_samples
        soundlib._ffmpeg_samples = lambda path: None
        try:
            facts = soundlib.analyze_media(clean)
        finally:
            soundlib._ffmpeg_samples = original
        check("an MP4 that cannot be decoded is E audio-unchecked, not a pass",
              any(level == "E" and "audio-unchecked" in text for level, text in
                  facts["problems"]), str(facts["problems"]))

        clipped = os.path.join(folder, "clipped.mp4")
        mp4(clipped, audio=2.0, video=2.0)
        facts = soundlib.analyze_media(
            clipped, decoder=lambda path: (1, 8000, [[1.0] * 8000]))
        check("a clipped MP4 sound track is E clipped",
              any(level == "E" and "clipped" in text for level, text in facts["problems"]),
              str(facts["problems"]))

        original = soundlib._ffmpeg_samples
        soundlib._ffmpeg_samples = lambda path: (1, 8000, [[1.0] * 8000])
        try:
            code, text = run("audio", clipped)
        finally:
            soundlib._ffmpeg_samples = original
        check("client.py audio fails a clipped MP4",
              code == 1 and "E clipped" in text, text.strip())

        soundlib._ffmpeg_samples = lambda path: (1, 8000, [[0.5] * 8000])
        try:
            code, text = run("audio", short)
        finally:
            soundlib._ffmpeg_samples = original
        check("client.py audio fails a too short MP4 track",
              code == 1 and "E audio-short" in text, text.strip())


def test_commands():
    with tempfile.TemporaryDirectory() as folder:
        pop = os.path.join(folder, "pop.wav")
        code, text = run("sfx", "pop", pop, "--seconds", "0.1", anywhere=True)
        check("client.py sfx writes the file", code == 0 and os.path.exists(pop), text.strip())
        code, text = run("sfx", "pop", pop)
        check("client.py sfx refuses to write outside the folder", code == 2, text.strip())

        tone_path = os.path.join(folder, "tone.wav")
        tone(tone_path, seconds=0.2, volume=0.5)
        code, text = run("audio", tone_path)
        check("client.py audio prints the facts and passes a clean tone",
              code == 0 and "peak" in text and "W " not in text, text.strip())

        loud = os.path.join(folder, "loud.wav")
        soundlib.write(loud, 1, 8000, [[1.0] * 800])
        code, text = run("audio", loud)
        check("client.py audio fails a clipped file", code == 1 and "E clipped" in text,
              text.strip())

        code, text = run("audio", tone_path, "--expect", "1.0")
        check("audio --expect warns about another length", code == 0 and "W length" in text,
              text.strip())

        wave_out = os.path.join(folder, "wave.png")
        code, text = run("waveform", tone_path, wave_out, "--width", "80", "--height", "40",
                         anywhere=True)
        check("client.py waveform writes the picture",
              code == 0 and os.path.exists(wave_out), text.strip())

        mixed = os.path.join(folder, "mixed.wav")
        code, text = run("mix", mixed, tone_path, pop, "--at", pop + "=0.1",
                         "--gain", pop + "=-6", "--fade", "0.02", anywhere=True)
        check("client.py mix writes the sound",
              code == 0 and os.path.exists(mixed), text.strip())


def main():
    test_wav()
    test_mix()
    test_effects()
    test_waveform()
    test_analysis()
    test_mp4_audio()
    test_commands()
    return finish()


if __name__ == "__main__":
    sys.exit(main())
