import { timed } from '../../format.js';

const PAUSE = 3;
const LONG = 60;
const PARAGRAPH = 8;

export function groupTurns(note) {
  const full = timed(note) ? (turn, end) => end - turn.start >= LONG : (turn) => turn.segments.length >= PARAGRAPH;
  const turns = [];
  for (const segment of note.segments) {
    const last = turns.at(-1);
    const previous = last?.segments.at(-1);
    const same = last && last.speakerId === segment.speaker_id;
    const moved = Boolean(previous?.moved) !== Boolean(segment.moved);
    const unknown = segment.speaker_id === null && note.speakers.length > 0;
    const pause = previous ? segment.start - previous.end : 0;
    if (same && !moved && pause < PAUSE && !full(last, previous.end)) {
      last.segments.push(segment);
      last.end = segment.end;
      continue;
    }
    turns.push({ key: segment.id, speakerId: segment.speaker_id, start: segment.start, end: segment.end, segments: [segment], continued: Boolean(same && !moved && !unknown) });
  }
  return turns;
}

export function wordAt(segment, time) {
  const words = segment.words;
  let low = 0;
  let high = words.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (words[middle][0] <= time) low = middle;
    else high = middle - 1;
  }
  return low;
}

export function segmentAt(segments, time) {
  let low = 0;
  let high = segments.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (segments[middle].start <= time) low = middle;
    else high = middle - 1;
  }
  return segments[low] ?? null;
}
