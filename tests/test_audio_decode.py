from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest
import soundfile

from voicenotes.audio import decode
from voicenotes.audio.decode import audio_duration, load_audio
from voicenotes.errors import AudioError, DamagedAudio, NoAudio, TooLong
from voicenotes.types import SAMPLE_RATE

FORMATS = [
    ("m4a", "aac", 44_100, "stereo"),
    ("mp3", "libmp3lame", 44_100, "stereo"),
    ("mp4", "aac", 48_000, "stereo"),
    ("mov", "aac", 48_000, "mono"),
    ("webm", "libopus", 48_000, "mono"),
    ("ogg", "libopus", 48_000, "stereo"),
    ("flac", "flac", 96_000, "stereo"),
    ("wav", "pcm_s16le", 8_000, "mono"),
]


def tone(seconds: float, rate: int, frequency: float = 440.0) -> np.ndarray:
    return 0.4 * np.sin(2 * np.pi * frequency * np.arange(int(seconds * rate)) / rate).astype(np.float32)


def shape_picture(video: av.VideoStream) -> None:
    video.cctx.width, video.cctx.height, video.cctx.pix_fmt = 64, 64, "yuv420p"


def encode(path: Path, codec: str, rate: int, layout: str, seconds: float, with_video: bool = False) -> Path:
    channels = 2 if layout == "stereo" else 1
    samples = np.tile(tone(seconds, rate), (channels, 1))
    with av.open(str(path), "w") as container:
        video = container.add_stream("mpeg4", rate=10) if with_video else None
        if video is not None:
            shape_picture(video)
        stream = container.add_stream(codec, rate=rate, layout=layout)
        if video is not None:
            for _ in range(int(seconds * 10)):
                picture = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
                container.mux(video.encode(picture))
            container.mux(video.encode())
        resampler = av.AudioResampler(format=stream.cctx.format, layout=layout, rate=rate)
        frame = av.AudioFrame.from_ndarray(samples, format="fltp", layout=layout)
        frame.sample_rate = rate
        for converted in [*resampler.resample(frame), *resampler.resample(None)]:
            container.mux(stream.encode(converted))
        container.mux(stream.encode())
    return path


def dominant_frequency(audio: np.ndarray) -> float:
    spectrum = np.abs(np.fft.rfft(audio))
    return float(np.fft.rfftfreq(audio.size, 1 / SAMPLE_RATE)[spectrum.argmax()])


@pytest.mark.parametrize(("suffix", "codec", "rate", "layout"), FORMATS)
def test_every_format_becomes_mono_at_the_shared_rate(tmp_path, suffix, codec, rate, layout):
    path = encode(tmp_path / f"clip.{suffix}", codec, rate, layout, 3.0)
    audio = load_audio(path)
    assert audio.dtype == np.float32
    assert audio.ndim == 1
    assert audio.size / SAMPLE_RATE == pytest.approx(3.0, abs=0.1)
    assert dominant_frequency(audio) == pytest.approx(440, abs=2)
    middle = audio[SAMPLE_RATE : 2 * SAMPLE_RATE]
    assert np.sqrt(np.mean(middle**2)) == pytest.approx(0.4 / np.sqrt(2), rel=0.08)
    assert audio_duration(path) == pytest.approx(3.0, abs=0.1)


def test_a_video_gives_its_sound(tmp_path):
    path = encode(tmp_path / "film.mp4", "aac", 48_000, "stereo", 2.0, with_video=True)
    assert dominant_frequency(load_audio(path)) == pytest.approx(440, abs=2)


def test_a_long_file_without_declared_length_is_read_completely(tmp_path):
    path = encode(tmp_path / "live.adts.aac", "aac", 16_000, "mono", 150.0)
    assert load_audio(path).size / SAMPLE_RATE == pytest.approx(150.0, abs=0.3)


def test_a_cut_off_file_gives_everything_before_the_cut(tmp_path):
    whole = encode(tmp_path / "whole.webm", "libopus", 48_000, "mono", 10.0)
    cut = tmp_path / "cut.webm"
    cut.write_bytes(whole.read_bytes()[: int(whole.stat().st_size * 0.6)])
    assert load_audio(cut).size / SAMPLE_RATE == pytest.approx(6.0, abs=1.0)


def test_a_damaged_stretch_does_not_end_the_file(tmp_path):
    whole = encode(tmp_path / "whole.mp3", "libmp3lame", 44_100, "mono", 10.0)
    data = bytearray(whole.read_bytes())
    middle = len(data) // 2
    data[middle : middle + 2000] = bytes(2000)
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(data)
    assert load_audio(broken).size / SAMPLE_RATE > 8.5


@pytest.mark.parametrize(("first", "second"), [("mono", "stereo"), ("stereo", "mono")])
def test_a_file_that_changes_its_layout_is_read_to_the_end(tmp_path, first, second):
    parts = [
        encode(tmp_path / f"{layout}.mp3", "libmp3lame", 44_100, layout, 3.0) for layout in (first, second)
    ]
    joined = tmp_path / "joined.mp3"
    joined.write_bytes(b"".join(part.read_bytes() for part in parts))
    audio = load_audio(joined)
    assert audio.size / SAMPLE_RATE == pytest.approx(6.0, abs=0.2)
    for middle in (1.5, 4.5):
        second_around = audio[int((middle - 0.5) * SAMPLE_RATE) : int((middle + 0.5) * SAMPLE_RATE)]
        assert dominant_frequency(second_around) == pytest.approx(440, abs=2)


def with_times(path: Path, *stretches: tuple[float, float]) -> Path:
    rate, size = 48_000, 960
    with av.open(str(path), "w") as container:
        picture = container.add_stream("mpeg4", rate=10)
        shape_picture(picture)
        stream = container.add_stream("libopus", rate=rate, layout="mono")
        black = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
        container.mux(picture.encode(black))
        for start, end in stretches:
            for at in range(round(start * rate), round(end * rate), size):
                frame = av.AudioFrame.from_ndarray(tone(size / rate, rate)[None], format="flt", layout="mono")
                frame.sample_rate, frame.pts, frame.time_base = rate, at, Fraction(1, rate)
                container.mux(stream.encode(frame))
        container.mux(stream.encode())
        container.mux(picture.encode())
    return path


@pytest.mark.parametrize("suffix", ["mkv", "mp4"])
def test_missing_time_becomes_silence_so_later_words_keep_their_place(tmp_path, suffix):
    audio = load_audio(with_times(tmp_path / f"film.{suffix}", (2.0, 4.0), (7.0, 9.0)))
    assert audio.size / SAMPLE_RATE == pytest.approx(9.0, abs=0.05)
    loud = [
        float(np.abs(audio[int(second * SAMPLE_RATE) :][: SAMPLE_RATE // 2]).max()) > 0.1
        for second in np.arange(0.25, 9.0, 1.0)
    ]
    assert loud == [False, False, True, True, False, False, False, True, True]


def test_an_absurd_time_stamp_does_not_fill_the_memory(tmp_path):
    path = with_times(tmp_path / "odd.mkv", (0.0, 2.0), (90_000.0, 90_001.0))
    with av.open(str(path)) as container:
        assert container.duration / av.time_base > 80_000
    assert load_audio(path).size / SAMPLE_RATE == pytest.approx(3.0, abs=0.05)


def test_a_file_may_not_grow_beyond_the_limit_whatever_its_header_says(tmp_path, monkeypatch):
    monkeypatch.setattr(decode, "LONGEST_SECONDS", 3)
    fitting, endless = tmp_path / "fitting.flac", tmp_path / "endless.flac"
    soundfile.write(fitting, np.zeros(3 * SAMPLE_RATE), SAMPLE_RATE)
    soundfile.write(endless, np.zeros(4 * SAMPLE_RATE), SAMPLE_RATE)
    assert load_audio(fitting).size == 3 * SAMPLE_RATE
    monkeypatch.setattr(decode, "_declared_duration", lambda container: 1e12)
    assert load_audio(fitting).size == 3 * SAMPLE_RATE
    with pytest.raises(TooLong, match=r"endless\.flac is longer than"):
        load_audio(endless)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("list.m3u8", "#EXTM3U\n#EXT-X-TARGETDURATION:9\n#EXTINF:9,\n{other}\n#EXT-X-ENDLIST\n"),
        ("lesson.m4a", "#EXTM3U\n#EXT-X-TARGETDURATION:9\n#EXTINF:9,\n{other}\n#EXT-X-ENDLIST\n"),
        ("list.ffconcat", "ffconcat version 1.0\nfile {other}\n"),
        ("call.sdp", "v=0\no=- 0 0 IN IP4 127.0.0.1\nc=IN IP4 127.0.0.1\nt=0 0\nm=audio 5004 RTP/AVP 0\n"),
    ],
)
def test_a_playlist_cannot_pull_in_other_files(tmp_path, name, content):
    other = encode(tmp_path / "private.mp3", "libmp3lame", 44_100, "mono", 3.0)
    playlist = tmp_path / name
    playlist.write_text(content.format(other=other.name))
    with pytest.raises(DamagedAudio, match="not an audio file"):
        load_audio(playlist)


def silent_film(path: Path) -> Path:
    with av.open(str(path), "w") as container:
        video = container.add_stream("mpeg4", rate=10)
        shape_picture(video)
        for _ in range(5):
            picture = av.VideoFrame.from_ndarray(np.zeros((64, 64, 3), dtype=np.uint8), format="rgb24")
            container.mux(video.encode(picture))
        container.mux(video.encode())
    return path


def test_unusable_files_say_what_is_wrong(tmp_path):
    empty = tmp_path / "empty.m4a"
    empty.touch()
    text = tmp_path / "notes.mp3"
    text.write_text("not audio at all " * 200)
    nothing = tmp_path / "nothing.wav"
    soundfile.write(nothing, np.zeros(0, dtype=np.float32), SAMPLE_RATE)
    cases = {
        tmp_path / "gone.wav": (AudioError, "does not exist"),
        empty: (DamagedAudio, "is empty"),
        text: (DamagedAudio, "damaged or not an audio file"),
        silent_film(tmp_path / "film.mp4"): (NoAudio, "contains no sound"),
        nothing: (NoAudio, "no readable sound"),
    }
    for path, (kind, message) in cases.items():
        with pytest.raises(kind, match=message):
            load_audio(path)
