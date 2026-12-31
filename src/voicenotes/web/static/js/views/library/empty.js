import { button } from '../../components/controls.js';
import { h } from '../../dom.js';
import { t } from '../../i18n.js';
import { folderById } from '../../store.js';

const heights = [0.18, 0.3, 0.5, 0.36, 0.7, 0.92, 0.6, 0.44, 0.8, 1, 0.66, 0.38, 0.54, 0.86, 0.62, 0.3, 0.46, 0.24, 0.16];
const voices = [0, 0, 0, 0, 0, 1, 1, 1, 0, 0, 0, 2, 2, 2, 0, 0, 3, 3, 3];

export const sampleVoices = () =>
  h(
    'div',
    { class: 'sample-voices', 'aria-hidden': 'true' },
    heights.map((height, index) => h('i', { data: { voice: voices[index] }, style: { '--h': height, '--i': index } })),
  );

export function emptyLibrary(route, { onrecord, onimport }) {
  const { q } = route.query;
  if (q) return h('div', { class: 'empty' }, h('p', { class: 'empty-title' }, t('searchNothing', { query: q })));
  const folder = route.params.folder && folderById(Number(route.params.folder));
  const text = folder ? t('emptyFolder', { name: folder.name }) : route.params.tag ? t('emptyTag', { name: route.params.tag }) : t('emptyTitle');
  return h(
    'div',
    { class: 'empty' },
    sampleVoices(),
    h('p', { class: 'empty-title' }, text),
    h(
      'div',
      { class: 'empty-actions' },
      button({ label: t('record'), glyph: 'microphone', kind: 'record', onclick: onrecord }),
      button({ label: t('emptyImport'), glyph: 'upload-simple', kind: 'soft', onclick: onimport }),
    ),
  );
}
