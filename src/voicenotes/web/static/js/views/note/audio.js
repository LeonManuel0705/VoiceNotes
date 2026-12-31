import { api } from '../../api.js';
import { foldedVoices } from '../../folded.js';

const LEAD = 0.15;
const SHORT_PAUSE = 1;

function visibleRanges(note) {
  if (!note.speakers.some((speaker) => speaker.hidden)) return null;
  const folded = foldedVoices(note);
  const ranges = [];
  let spoken = 0;
  let skipped = null;
  for (const { speaker_id: speakerId, start, end } of note.segments) {
    const last = ranges.at(-1);
    if (folded(speakerId)) {
      if (last && skipped === null) last[1] = Math.max(spoken, Math.min(last[1], start));
      skipped = Math.max(skipped ?? 0, end);
      continue;
    }
    if (last && skipped === null && start - last[1] < SHORT_PAUSE) {
      spoken = Math.max(spoken, end);
      last[1] = spoken + LEAD;
    } else {
      ranges.push([Math.min(start, Math.max(start - LEAD, skipped ?? 0)), end + LEAD]);
      spoken = end;
    }
    skipped = null;
  }
  return ranges;
}

export function createAudio(note, { signal, ontime, onstate, onerror }) {
  const audio = new Audio();
  audio.preload = 'metadata';
  audio.src = api.audioUrl(note.id);
  let ranges = visibleRanges(note);
  let frame = 0;
  let wanted = 0;

  function skipHidden() {
    if (!ranges || audio.seeking) return;
    const at = audio.currentTime;
    if (ranges.some(([start, end]) => at >= start && at <= end)) return;
    const next = ranges.find(([start]) => start > at);
    if (next) audio.currentTime = next[0];
    else audio.pause();
  }

  function tick() {
    skipHidden();
    ontime(audio.currentTime);
    if (!audio.paused) frame = requestAnimationFrame(tick);
  }

  function changed() {
    cancelAnimationFrame(frame);
    onstate(!audio.paused);
    if (!audio.paused) frame = requestAnimationFrame(tick);
  }

  for (const name of ['play', 'pause', 'ended']) audio.addEventListener(name, changed, { signal });
  audio.addEventListener(
    'timeupdate',
    () => {
      if (!audio.paused && !document.hidden) return;
      if (!audio.paused) skipHidden();
      ontime(audio.currentTime);
    },
    { signal },
  );
  audio.addEventListener(
    'loadedmetadata',
    () => {
      if (wanted) audio.currentTime = wanted;
    },
    { signal },
  );
  audio.addEventListener('error', onerror, { signal });
  signal.addEventListener('abort', () => {
    cancelAnimationFrame(frame);
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
  });

  const player = {
    get time() {
      return audio.readyState ? audio.currentTime : wanted;
    },
    get playing() {
      return !audio.paused;
    },
    get rate() {
      return audio.playbackRate;
    },
    set rate(value) {
      audio.defaultPlaybackRate = value;
      audio.playbackRate = value;
    },
    seek(time) {
      wanted = Math.min(Math.max(0, time), Math.max(0, note.duration - 0.05));
      if (audio.readyState) audio.currentTime = wanted;
      ontime(wanted);
    },
    async play() {
      try {
        await audio.play();
      } catch (error) {
        if (error.name !== 'AbortError' && error.name !== 'NotAllowedError') onerror();
      }
    },
    pause: () => audio.pause(),
    toggle: () => (audio.paused ? player.play() : audio.pause()),
    refresh() {
      ranges = visibleRanges(note);
    },
  };
  return player;
}
