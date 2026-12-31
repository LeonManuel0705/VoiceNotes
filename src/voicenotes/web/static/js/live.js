import { emit, on } from './events.js';
import { store } from './store.js';

const KEY = 'voicenotes.levels';
const LIMIT = 900;
const MISSED = 2;

export const live = { noteId: null, elapsed: 0, level: 0, levels: [], segments: [], speakers: new Map(), draft: null };

function reset(recording) {
  live.noteId = recording?.note_id ?? null;
  live.elapsed = recording?.elapsed ?? 0;
  live.level = 0;
  live.levels = [];
  live.segments = [];
  live.speakers = new Map();
  live.draft = null;
  if (!recording) {
    sessionStorage.removeItem(KEY);
    return;
  }
  for (const segment of recording.segments ?? []) place(segment);
  const saved = JSON.parse(sessionStorage.getItem(KEY) ?? 'null');
  if (saved?.note === live.noteId) live.levels = saved.levels;
}

function place(segment) {
  if (segment.speaker) live.speakers.set(segment.speaker.key, segment.speaker);
  const at = live.segments.findIndex((other) => other.key === segment.key);
  if (at < 0) live.segments.push(segment);
  else live.segments[at] = segment;
}

const QUIET = 0.35;
let gain = QUIET;

export function loudness(level) {
  gain = Math.max(QUIET, level, gain * 0.9995);
  return Math.max(0.02, level / gain);
}

export const recentLoudness = (count) => {
  const recent = live.levels.slice(-count).map(([, level]) => loudness(level));
  return [...new Array(count - recent.length).fill(0.02), ...recent];
};

export const speakerOf = (segment) => (segment.speaker ? live.speakers.get(segment.speaker.key) : null);

export const currentSpeaker = () => {
  const last = live.segments.findLast((segment) => segment.speaker);
  return last ? speakerOf(last) : null;
};

export function follow(recording) {
  if (recording?.note_id === live.noteId && recording) {
    for (const segment of recording.segments ?? []) place(segment);
    if (recording.elapsed - live.elapsed > MISSED) live.draft = null;
    live.elapsed = recording.elapsed;
    for (const name of ['live.segment', 'live.draft', 'live.level', 'live.state']) emit(name);
    return;
  }
  reset(recording);
}

export function listen() {
  on('recording.started recording.paused recording.resumed', (recording) => {
    follow(recording);
    store.set({ recording });
    emit('live.state', recording);
  });
  on('recording.level', ({ level, elapsed, speech }) => {
    live.level = level;
    live.elapsed = elapsed;
    live.levels.push([elapsed, speech ? level : Math.min(level, 0.06)]);
    if (live.levels.length > LIMIT) live.levels.splice(0, live.levels.length - LIMIT);
    if (live.levels.length % 20 === 0) {
      sessionStorage.setItem(KEY, JSON.stringify({ note: live.noteId, levels: live.levels }));
    }
    emit('live.level');
  });
  on('recording.notice', ({ code, device }) => {
    const { recording } = store.get();
    if (recording) store.set({ recording: { ...recording, notice: code === 'clear' ? null : { code, device } } });
  });
  on('recording.draft', (draft) => {
    live.draft = draft;
    emit('live.draft');
  });
  on('recording.segment', (segment) => {
    if (live.draft && live.draft.start <= segment.start + 0.05) live.draft = null;
    place(segment);
    emit('live.segment');
  });
  const end = () => {
    store.set({ recording: null });
    reset(null);
  };
  on('recording.stopped recording.failed', end);
  on('note.deleted', ({ note_id: id }) => id === live.noteId && end());
}
