import { pickFiles, startRecording } from '../actions.js';
import { button } from '../components/controls.js';
import { download, modelRow, offered } from '../components/models.js';
import { fill, h, setData } from '../dom.js';
import { size } from '../format.js';
import { t } from '../i18n.js';
import { enterAll, play } from '../motion.js';
import { go, paths } from '../router.js';
import { modelsReady, store } from '../store.js';
import { sampleVoices } from './library/empty.js';

export async function setupView(route, { signal }) {
  const title = h('h1', { class: 'setup-title', 'aria-live': 'polite' });
  const actions = h('div', { class: 'empty-actions' });
  const fromFile = route.query.for === 'file';
  const hint = h('p', { class: 'setup-hint', hidden: !fromFile });
  const picture = sampleVoices();
  const sorted = offered(store.get().models).sort((a, b) => b.required - a.required);
  const list = h('ul', { class: 'models' }, sorted.map((model) => modelRow(model.id, { signal, actions: false })));
  const element = h('div', { class: 'page scroll setup' }, h('div', { class: 'setup-inner' }, picture, title, hint, list, actions));
  let phase = null;

  const open = () => store.get().models.filter((model) => model.required && model.state !== 'ready');

  function phaseNow() {
    if (modelsReady()) return 'ready';
    const states = new Set(open().map((model) => model.state));
    if (states.has('downloading')) return 'busy';
    return states.has('error') ? 'failed' : 'missing';
  }

  const choices = {
    ready: () => [
      fromFile && button({ label: t('emptyImport'), glyph: 'upload-simple', kind: 'strong', onclick: pickFiles }),
      button({ label: t('record'), glyph: 'microphone', kind: 'record', onclick: startRecording }),
      !fromFile && button({ label: t('allNotes'), glyph: 'notebook', kind: 'soft', onclick: () => go(paths.library) }),
    ],
    missing: () => [button({ label: t('downloadAll', { size: size(open().reduce((sum, model) => sum + model.size_mb, 0)) }), glyph: 'download-simple', kind: 'strong', onclick: loadAll })],
    failed: () => [button({ label: t('retry'), glyph: 'arrow-clockwise', kind: 'strong', onclick: loadAll })],
    busy: () => [],
  };

  async function loadAll() {
    for (const model of open()) if (model.state !== 'downloading') await download(model);
  }

  store.watch(
    ['models'],
    () => {
      const next = phaseNow();
      if (next === phase) return;
      const before = phase;
      phase = next;
      setData(element, 'phase', phase);
      title.textContent = t(phase === 'ready' ? 'setupReady' : 'setupTitle');
      hint.textContent = t(phase === 'ready' ? 'fileNow' : 'fileLater');
      fill(actions, choices[phase]());
      if (phase === 'ready' && before) {
        enterAll(actions.children);
        picture.querySelectorAll('i').forEach((bar, index) => play(bar, [{ transform: 'scaleY(0.1)' }, { transform: 'none' }], { delay: index * 28, duration: 600 }));
      }
    },
    { signal },
  );
  return { element, title: () => t('models') };
}
