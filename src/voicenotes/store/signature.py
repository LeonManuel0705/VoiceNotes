from __future__ import annotations

from collections.abc import Sequence

SLICES = 72

Span = tuple[float, float, int | None]


def draw_signature(levels: Sequence[float], duration: float, spans: Sequence[Span]) -> list[list]:
    if not levels or duration <= 0:
        return []
    talking = seconds_per_slice(len(levels), duration, spans)
    owners = share_out(talking)
    return [[owners.get(place), level] for place, level in enumerate(levels)]


def seconds_per_slice(count: int, duration: float, spans: Sequence[Span]) -> list[dict[int, float]]:
    width = duration / count
    talking: list[dict[int, float]] = [{} for _ in range(count)]
    for start, end, speaker_id in spans:
        if speaker_id is None:
            continue
        first = max(0, int(start / width))
        last = min(count - 1, int(end / width))
        for place in range(first, last + 1):
            seconds = min(end, (place + 1) * width) - max(start, place * width)
            if seconds > 0:
                talking[place][speaker_id] = talking[place].get(speaker_id, 0.0) + seconds
    return talking


def share_out(talking: Sequence[dict[int, float]]) -> dict[int, int]:
    totals: dict[int, float] = {}
    for speakers in talking:
        for speaker_id, seconds in speakers.items():
            totals[speaker_id] = totals.get(speaker_id, 0.0) + seconds
    if not totals:
        return {}
    free = {place for place, speakers in enumerate(talking) if speakers}
    spoken = len(free)
    everything = sum(totals.values())
    owners: dict[int, int] = {}
    *others, main = sorted(totals, key=lambda speaker_id: (totals[speaker_id], -speaker_id))
    for speaker_id in others:
        wanted = max(1, round(totals[speaker_id] / everything * spoken))
        places = [place for place in free if speaker_id in talking[place]]
        places.sort(key=lambda place: (-talking[place][speaker_id], place))
        for place in places[:wanted]:
            owners[place] = speaker_id
            free.remove(place)
    for place in free:
        speakers = talking[place]
        owners[place] = main if main in speakers else max(speakers, key=speakers.__getitem__)
    return owners
