import { h, setData } from '../dom.js';

const layers = [h('i'), h('i')];
let front = 0;
let current;

export const ambient = h('div', { class: 'ambient', 'aria-hidden': 'true' }, layers);

export function setRoom(voice) {
  if (voice === current) return;
  current = voice;
  const next = layers[1 - front];
  setData(next, 'voice', voice ?? null);
  setData(next, 'on', true);
  setData(layers[front], 'on', null);
  front = 1 - front;
}
