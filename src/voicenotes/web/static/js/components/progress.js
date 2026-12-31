import { h, setData } from '../dom.js';
import { t } from '../i18n.js';

const stages = { decode: [0, 0.05], listen: [0.05, 0.6], speakers: [0.65, 0.25], write: [0.9, 0.1] };

export const overall = (work) => {
  if (!work?.stage) return 0;
  const [from, part] = stages[work.stage];
  return from + part * work.progress;
};

export const stageName = (work) => t(work?.stage ?? 'queued');

export function progressVoices(count, voiceAt = () => null) {
  const items = Array.from({ length: count }, (_, index) =>
    h('i', { data: { voice: voiceAt(index / count) }, style: { '--h': (0.3 + 0.7 * Math.abs(Math.sin(index * 0.9) * Math.cos(index * 0.37))).toFixed(2) } }),
  );
  const element = h('div', { class: 'progress-voices', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': 100 }, items);
  return {
    element,
    set(value, label) {
      const reached = Math.round(value * count);
      items.forEach((item, index) => setData(item, 'on', index < reached));
      element.setAttribute('aria-valuenow', Math.round(value * 100));
      element.setAttribute('aria-valuetext', label);
    },
  };
}
