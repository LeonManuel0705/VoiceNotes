import { setRoom } from '../../components/ambient.js';
import { on } from '../../events.js';
import { live, speakerOf } from '../../live.js';
import { calm } from '../../motion.js';
import { store } from '../../store.js';

const HOLD = 3;
const REST = 4000;

function holder() {
  let key = null;
  let held = 0;
  for (let index = live.segments.length - 1; index >= 0; index--) {
    const segment = live.segments[index];
    if (!segment.speaker) continue;
    if (segment.speaker.key !== key) held = 0;
    key = segment.speaker.key;
    held += segment.end - segment.start;
    if (held >= HOLD) return speakerOf(segment);
  }
  return null;
}

export function followRoom({ signal, paused }) {
  let shown;
  let changed = -REST;
  let timer;

  function settle() {
    clearTimeout(timer);
    const wanted = calm() || paused() ? null : holder()?.color ?? null;
    if (wanted === shown) return;
    const rest = changed + REST - performance.now();
    if (rest > 0) {
      timer = setTimeout(settle, rest);
      return;
    }
    shown = wanted;
    changed = performance.now();
    setRoom(wanted);
  }

  store.watch(['recording'], settle, { signal });
  on('live.segment', settle, signal);
  signal.addEventListener('abort', () => clearTimeout(timer));
}
