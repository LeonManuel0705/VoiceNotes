import { api } from '../../api.js';
import { button, iconButton } from '../../components/controls.js';
import { attempt } from '../../components/toast.js';
import { fill, h, setData } from '../../dom.js';
import { clock, size } from '../../format.js';
import { t } from '../../i18n.js';
import { enterAll } from '../../motion.js';
import { paths } from '../../router.js';
import { store } from '../../store.js';

const model = () => store.get().models.find((entry) => entry.role === 'insights');

export function insightsPanel(note, { signal, onchange, onvisit }) {
  const element = h('aside', { class: 'insights', 'aria-label': t('overview') });

  const progressOf = ({ insightWork }) => insightWork[note.id] ?? null;

  async function create() {
    store.set((state) => ({ insightWork: { ...state.insightWork, [note.id]: 0 } }));
    const started = await attempt(async () => {
      await api.createInsights(note.id);
      return true;
    });
    if (!started) store.set((state) => ({ insightWork: { ...state.insightWork, [note.id]: null } }));
  }

  const list = (name, items) => items.length > 0 && [h('h2', {}, t(name)), h('ul', { class: `insight-${name}` }, items.map((item) => h('li', {}, item)))];

  function task({ text, segment_id: id, start }) {
    if (id === null && start === null) return h('span', { class: 'insight-task' }, text);
    return h(
      'button',
      { type: 'button', class: 'insight-task', onclick: () => onvisit(id, start) },
      h('span', {}, text),
      start !== null && h('span', { class: 'insight-time' }, clock(start)),
    );
  }

  function render({ animate = false } = {}) {
    const progress = progressOf(store.get());
    const working = progress !== null;
    const { insights } = note;
    setData(element, 'working', working);
    element.hidden = !insights && !working;
    onchange();
    if (working) {
      if (!element.querySelector('.insight-work')) {
        fill(element, h('div', { class: 'insight-work', role: 'progressbar', 'aria-label': t('summarise') }, h('span', {}, t('summarise')), h('div', { class: 'line' }, h('i'))));
      }
      element.querySelector('.line i').style.setProperty('transform', `scaleX(${Math.max(0.03, progress)})`);
      return;
    }
    if (!insights) return;
    setData(element, 'outdated', insights.outdated);
    const renew = insights.outdated
      ? button({ label: t('renew'), glyph: 'arrow-clockwise', kind: 'soft', onclick: create })
      : iconButton({ label: t('renew'), glyph: 'arrow-clockwise', size: 14, onclick: create });
    fill(
      element,
      h('div', { class: 'insight-head' }, h('h2', {}, t('summary')), renew),
      h('p', { class: 'insight-summary' }, insights.summary),
      list('keyPoints', insights.key_points),
      list('tasks', insights.tasks.map(task)),
      insights.topics.length > 0 && [
        h('h2', {}, t('topics')),
        h('ul', { class: 'insight-topics' }, insights.topics.map((topic) => h('li', {}, h('a', { class: 'tag', href: `#${paths.search(topic)}` }, topic)))),
      ],
    );
    if (animate) enterAll(element.children, 12);
  }

  function starter() {
    const entry = model();
    if (!entry || note.insights || progressOf(store.get()) !== null || !note.segments.length) return null;
    if (entry.state === 'ready') return button({ label: t('summarise'), glyph: 'list-checks', kind: 'soft', onclick: create });
    if (entry.state === 'downloading') return button({ label: `${t('downloading')} ${Math.round(entry.progress * 100)} %`, glyph: 'download-simple', kind: 'soft', disabled: true });
    return button({
      label: t('summarise'),
      glyph: 'download-simple',
      kind: 'soft',
      title: t('loadModel', { size: size(entry.size_mb) }),
      onclick: () => attempt(() => api.downloadModel(entry.id)),
    });
  }

  store.watch(['insightWork'], (now, before) => progressOf(now) !== progressOf(before) && render(), { signal, now: false });
  return { element, render, starter };
}
