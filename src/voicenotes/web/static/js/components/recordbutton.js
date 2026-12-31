import { startRecording } from '../actions.js';
import { h, setData } from '../dom.js';
import { on } from '../events.js';
import { clock } from '../format.js';
import { t } from '../i18n.js';
import { icon } from '../icons.js';
import { live, recentLoudness } from '../live.js';
import { store } from '../store.js';
import { bars, setBars } from './controls.js';

export function recordButton({ compact = false } = {}) {
  const meter = bars([0.02, 0.02, 0.02, 0.02], 'record-meter');
  const label = h('span', { class: 'record-label' });
  const running = h('span', { class: 'silent' });
  const face = h('span', { class: 'record-face' }, h('span', { class: 'record-dot' }), meter);
  const element = h('button', { type: 'button', class: `record ${compact ? 'record-round' : 'record-wide'}`, onclick: startRecording }, face, running, label);

  store.watch(['recording'], ({ recording }) => {
    setData(element, 'state', recording?.state ?? 'idle');
    face.querySelector('.icon')?.remove();
    if (recording?.state === 'paused') face.append(icon('pause', 16));
    label.textContent = recording ? clock(live.elapsed || recording.elapsed) : t('record');
    if (compact) element.setAttribute('aria-label', t(recording ? 'recording' : 'record'));
    else running.textContent = recording ? t('recording') : '';
    element.title = recording ? t('recording') : `${t('record')} (⇧R)`;
  });
  on('live.level', () => {
    if (!element.offsetParent) return;
    const time = clock(live.elapsed);
    if (label.textContent !== time) label.textContent = time;
    setBars(meter, recentLoudness(4));
  });
  return element;
}
