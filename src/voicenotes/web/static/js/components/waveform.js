import { h, setData } from '../dom.js';
import { foldedVoices } from '../folded.js';
import { clock } from '../format.js';
import { t } from '../i18n.js';
import { calm } from '../motion.js';
import { colorOf, onThemeChange } from '../palette.js';
import { speakersPerBar } from './shares.js';
import { spread } from './signature.js';

const BAR = 3;
const GAP = 2;

function resample(peaks, count) {
  return Array.from({ length: count }, (_, bar) => {
    const from = Math.floor((bar / count) * peaks.length);
    const to = Math.max(from + 1, Math.floor(((bar + 1) / count) * peaks.length));
    return Math.max(...peaks.slice(from, to));
  });
}

export function waveform(note, { signal, onseek }) {
  const back = h('canvas');
  const front = h('canvas');
  const played = h('div', { class: 'wave-played' }, front);
  const head = h('div', { class: 'wave-head' });
  const bubble = h('div', { class: 'wave-bubble' });
  const element = h(
    'div',
    {
      class: 'wave',
      role: 'slider',
      tabindex: '0',
      'aria-label': t('position'),
      'aria-valuemin': '0',
      'aria-valuemax': String(Math.round(note.duration)),
    },
    back,
    played,
    head,
    bubble,
  );
  let width = 0;
  let height = 0;
  let levels = [];
  let owners = [];
  let sizes = [];
  let time = 0;
  let peaks = [];
  let frame = 0;

  function target() {
    const folded = foldedVoices(note);
    return levels.map((level, bar) => (folded(owners[bar]) ? BAR : Math.max(BAR, level * (height - 6))));
  }

  function paint() {
    const colors = new Map(note.speakers.map((speaker) => [speaker.id, colorOf(speaker.color)]));
    const quiet = colorOf(null);
    const folded = foldedVoices(note);
    for (const canvas of [back, front]) {
      const context = canvas.getContext('2d');
      context.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
      context.clearRect(0, 0, width, height);
      sizes.forEach((size, bar) => {
        const owner = owners[bar];
        context.fillStyle = folded(owner) ? quiet : colors.get(owner) ?? quiet;
        context.beginPath();
        context.roundRect(bar * (BAR + GAP), (height - size) / 2, BAR, size, BAR / 2);
        context.fill();
      });
    }
  }

  function morph() {
    cancelAnimationFrame(frame);
    const from = sizes.length === levels.length ? sizes : levels.map(() => BAR);
    const to = target();
    if (calm() || document.hidden) {
      sizes = to;
      paint();
      return;
    }
    const began = performance.now();
    const tick = (now) => {
      const progress = Math.min(1, Math.max(0, (now - began) / 460));
      sizes = to.map((size, bar) => {
        const local = Math.min(1, Math.max(0, progress * 1.5 - (bar / to.length) * 0.5));
        return from[bar] + (size - from[bar]) * (1 - (1 - local) ** 4);
      });
      paint();
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
  }

  function arrange() {
    const count = Math.floor((width + GAP) / (BAR + GAP));
    if (count < 1) return;
    const loud = peaks.length ? resample(peaks, count) : new Array(count).fill(0);
    levels = loud.map(spread(loud));
    owners = speakersPerBar(count, note.duration, note.segments);
    morph();
  }

  function setTime(next) {
    time = next;
    const x = (note.duration ? Math.min(1, next / note.duration) : 0) * width;
    played.style.setProperty('transform', `translateX(${x - width}px)`);
    front.style.setProperty('transform', `translateX(${width - x}px)`);
    head.style.setProperty('transform', `translateX(${x}px)`);
    setData(element, 'started', next > 0);
    const second = String(Math.round(next));
    if (element.getAttribute('aria-valuenow') === second) return;
    element.setAttribute('aria-valuenow', second);
    element.setAttribute('aria-valuetext', `${clock(next)} / ${clock(note.duration)}`);
  }

  function measure() {
    const wide = element.clientWidth;
    const tall = element.clientHeight;
    if (!wide || (wide === width && tall === height)) return;
    width = wide;
    height = tall;
    for (const canvas of [back, front]) {
      canvas.width = width * devicePixelRatio;
      canvas.height = height * devicePixelRatio;
      canvas.style.setProperty('width', `${width}px`);
      canvas.style.setProperty('height', `${height}px`);
    }
    arrange();
    setTime(time);
  }

  const timeAt = (event) => {
    const box = element.getBoundingClientRect();
    return Math.min(1, Math.max(0, (event.clientX - box.left) / box.width)) * note.duration;
  };
  element.addEventListener('pointerdown', (event) => {
    if (event.button) return;
    element.setPointerCapture(event.pointerId);
    onseek(timeAt(event));
  });
  element.addEventListener('pointermove', (event) => {
    const at = timeAt(event);
    bubble.textContent = clock(at);
    bubble.style.setProperty('transform', `translateX(${(at / note.duration) * width}px) translateX(-50%)`);
    if (element.hasPointerCapture(event.pointerId)) onseek(at);
  });
  element.addEventListener('keydown', (event) => {
    const jump = { ArrowLeft: -5, ArrowRight: 5, PageDown: -30, PageUp: 30 }[event.key];
    if (jump) onseek(time + jump);
    else if (event.key === 'Home') onseek(0);
    else if (event.key === 'End') onseek(note.duration);
    else return;
    event.preventDefault();
    event.stopPropagation();
  });
  const observer = new ResizeObserver(measure);
  observer.observe(element);
  signal.addEventListener('abort', () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
  });
  onThemeChange(() => requestAnimationFrame(paint), signal);

  return {
    element,
    setTime,
    setPeaks(values) {
      peaks = values;
      arrange();
    },
    refresh: arrange,
  };
}
