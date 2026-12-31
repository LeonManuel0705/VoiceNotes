import { h } from './dom.js';

export const COLORS = 8;
const probe = h('span', { class: 'silent probe', 'aria-hidden': 'true' });
let cache = new Map();

export const forget = () => {
  cache = new Map();
};

const dark = matchMedia('(prefers-color-scheme: dark)');
dark.addEventListener('change', forget);

export function colorOf(voice, tone = 'solid') {
  const key = `${voice}/${tone}`;
  if (cache.has(key)) return cache.get(key);
  if (!probe.isConnected) document.body.append(probe);
  if (voice === null || voice === undefined) delete probe.dataset.voice;
  else probe.dataset.voice = voice;
  probe.dataset.tone = tone;
  const color = getComputedStyle(probe).color;
  cache.set(key, color);
  return color;
}

export function onThemeChange(callback, signal) {
  dark.addEventListener('change', callback, { signal });
  addEventListener('themechange', callback, { signal });
}
