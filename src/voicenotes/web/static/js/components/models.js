import { api } from '../api.js';
import { h, setData } from '../dom.js';
import { size } from '../format.js';
import { faultText, t } from '../i18n.js';
import { icon } from '../icons.js';
import { store } from '../store.js';
import { button } from './controls.js';
import { attempt } from './toast.js';

const purpose = { speech: 'modelSpeech', voices: 'modelVoices', insights: 'modelInsights' };

export const offered = (models) => models.filter((model) => model.required || model.role === 'insights' || model.state !== 'missing');

export const download = (model) => attempt(() => api.downloadModel(model.id));

export function modelRow(id, { signal, actions = true }) {
  const name = h('strong', {});
  const optional = h('span', { class: 'model-optional' }, t('optional'));
  const detail = h('span', { class: 'model-detail' });
  const bar = h('i');
  const end = h('div', { class: 'model-end' });
  const element = h('li', { class: 'model' }, h('div', { class: 'model-text' }, h('div', { class: 'model-name' }, name, optional), detail), end, h('div', { class: 'line' }, bar));
  let state = null;

  store.watch(
    ['models'],
    ({ models }) => {
      const model = models.find((entry) => entry.id === id);
      name.textContent = t(purpose[model.role]);
      optional.hidden = model.required;
      const parts = [model.label];
      if (model.state === 'downloading') parts.push(t('of', { done: size(model.size_mb * model.progress), total: size(model.size_mb) }));
      else parts.push(size(model.size_mb));
      detail.textContent = model.state === 'error' ? faultText(model.error_code, 'fault_download_failed') : parts.join(', ');
      bar.style.setProperty('transform', `scaleX(${model.state === 'ready' ? 1 : model.progress})`);
      if (state === model.state) return;
      state = model.state;
      setData(element, 'state', state);
      const content = {
        ready: () => h('span', { class: 'model-ready' }, icon('check', 15), h('span', { class: 'silent' }, t('modelReady'))),
        downloading: () => h('span', { class: 'silent' }, t('downloading')),
        missing: () => (actions || !model.required) && button({ label: t('download'), glyph: 'download-simple', kind: 'soft', onclick: () => download(model) }),
        error: () => (actions || !model.required) && button({ label: t('retry'), glyph: 'arrow-clockwise', kind: 'soft', onclick: () => download(model) }),
      }[state]();
      end.replaceChildren(...[content].filter(Boolean));
    },
    { signal },
  );
  return element;
}
