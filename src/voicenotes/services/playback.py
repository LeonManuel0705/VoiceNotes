from __future__ import annotations

from pathlib import Path

import av

from ..audio.decode import CONTAINERS

PLAYABLE = {
    "flac": ({".flac"}, {"flac"}),
    "matroska,webm": ({".webm"}, {"opus", "vorbis"}),
    "mov,mp4,m4a,3gp,3g2,mj2": ({".m4a", ".mp4"}, {"aac", "mp3"}),
    "mp3": ({".mp3"}, {"mp3"}),
    "ogg": ({".oga", ".ogg", ".opus"}, {"opus", "vorbis"}),
    "wav": ({".wav"}, {"pcm_f32le", "pcm_s16le", "pcm_s24le", "pcm_u8"}),
}


def plays_in_browsers(path: Path) -> bool:
    with av.open(str(path), container_options={"format_whitelist": CONTAINERS}) as container:
        endings, codecs = PLAYABLE.get(container.format.name, (set(), set()))
        codec = container.streams.audio[0].codec_context.codec.canonical_name
    return path.suffix in endings and codec in codecs
