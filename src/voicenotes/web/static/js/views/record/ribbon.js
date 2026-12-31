import { bars, setBars } from '../../components/controls.js';
import { h, setData } from '../../dom.js';
import { on } from '../../events.js';
import { live, loudness, speakerOf } from '../../live.js';
import { calm } from '../../motion.js';
import { colorOf, forget, onThemeChange } from '../../palette.js';

const SLOT = 0.25;
const LAG = 0.12;
const SPARE = 0.5;
const BAR = 8;
const PITCH = 14;
const FRAME = 1000 / 30;
const TINT = 460;
const STAGGER = 14;
const KEPT = 300;

const slotOf = (time) => Math.floor(time / SLOT);
const ease = (value) => 1 - (1 - Math.min(1, Math.max(0, value))) ** 3;

export function ribbon({ signal, paused }) {
  const canvas = h('canvas', { class: 'ribbon-wave' });
  const pen = bars([0], 'ribbon-pen');
  const track = h('div', { class: 'ribbon-track' }, canvas);
  const element = h('div', { class: 'ribbon', 'aria-hidden': 'true' }, track, pen);
  const context = canvas.getContext('2d');
  const wave = new Map();
  let width = 0;
  let height = 0;
  let newest = slotOf(live.elapsed) + 1;
  let seen = -1;
  let slide = null;
  let frame = 0;
  let last = 0;

  const oldest = () => newest - KEPT;
  const sizeOf = (level) => Math.max(BAR, level ** 1.2 * (height - 40));

  function add([elapsed, loud]) {
    const slot = slotOf(elapsed);
    const level = loudness(loud);
    const bar = wave.get(slot);
    if (bar) bar.level = Math.max(bar.level, level);
    else wave.set(slot, { level, color: null, tinted: 0 });
    return level;
  }

  function tint(segment, now) {
    const speaker = speakerOf(segment);
    if (!speaker) return;
    const from = slotOf(segment.start);
    const to = slotOf(segment.end);
    for (let slot = Math.max(from, oldest()); slot <= to; slot++) {
      if (!wave.has(slot)) wave.set(slot, { level: 0, color: null, tinted: 0 });
      const bar = wave.get(slot);
      if (bar.color === speaker.color) continue;
      bar.color = speaker.color;
      bar.tinted = now + (slot - from) * STAGGER;
    }
  }

  function draw(now) {
    const middle = height / 2;
    const quiet = colorOf(null, 'quiet');
    let moving = false;
    context.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    context.clearRect(0, 0, width, height);
    for (let slot = newest - 1, x = width - BAR; x > -PITCH; slot--, x -= PITCH) {
      const bar = wave.get(slot);
      const mixed = bar?.color != null ? ease((now - bar.tinted) / TINT) : 0;
      if (bar?.color != null && mixed < 1) moving = true;
      const pop = mixed > 0 && mixed < 1 ? 1 + 0.16 * Math.sin(mixed * Math.PI) : 1;
      const size = sizeOf(bar?.level ?? 0) * pop;
      const edge = Math.min(1, Math.max(0, x / 120));
      context.beginPath();
      context.roundRect(x, middle - size / 2, BAR, size, BAR / 2);
      if (mixed < 1) {
        context.globalAlpha = edge * (1 - mixed);
        context.fillStyle = quiet;
        context.fill();
      }
      if (mixed > 0) {
        context.globalAlpha = edge * mixed;
        context.fillStyle = colorOf(bar.color);
        context.fill();
      }
    }
    return moving;
  }

  function glide() {
    slide?.cancel();
    if (calm()) return;
    const head = (live.elapsed - LAG) / SLOT - newest;
    slide = canvas.animate(
      [{ transform: `translateX(${-head * PITCH}px)` }, { transform: `translateX(${-(1 + SPARE) * PITCH}px)` }],
      { duration: (1 + SPARE - head) * SLOT * 1000, fill: 'forwards' },
    );
  }

  function loop(now) {
    frame = 0;
    if (now - last >= FRAME - 2) {
      last = now;
      if (!draw(now)) return;
    }
    frame = requestAnimationFrame(loop);
  }

  const wake = () => {
    if (!frame && !document.hidden) frame = requestAnimationFrame(loop);
  };

  function catchUp() {
    const fresh = live.levels.slice(live.levels.findLastIndex(([elapsed]) => elapsed <= seen) + 1);
    let level = 0;
    for (const entry of fresh) level = add(entry);
    seen = fresh.at(-1)?.[0] ?? seen;
    return level;
  }

  function measure() {
    width = track.clientWidth;
    height = track.clientHeight;
    canvas.width = width * devicePixelRatio;
    canvas.height = height * devicePixelRatio;
    if (width) draw(performance.now());
  }

  catchUp();
  for (const segment of live.segments) tint(segment, 0);

  on('live.level', () => {
    if (!live.levels.length || !height) return;
    setBars(pen, [(sizeOf(catchUp()) - BAR) / height]);
    const slot = slotOf(live.elapsed);
    if (slot === newest) return;
    newest = slot;
    const first = oldest();
    for (const key of wave.keys()) if (key < first) wave.delete(key);
    draw(performance.now());
    glide();
  }, signal);
  on('live.segment', () => {
    const now = calm() ? 0 : performance.now();
    for (const segment of live.segments.slice(-40)) tint(segment, now);
    wake();
  }, signal);
  const show = () => setData(element, 'paused', paused());
  show();
  on('live.state', show, signal);
  onThemeChange(() => {
    forget();
    wake();
  }, signal);

  const observer = new ResizeObserver(measure);
  observer.observe(track);
  signal.addEventListener('abort', () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
    slide?.cancel();
  });
  return element;
}
