import { api } from '../api.js';
import { button, iconButton } from '../components/controls.js';
import { signature } from '../components/signature.js';
import { attempt, toast } from '../components/toast.js';
import { fill, h } from '../dom.js';
import { day, length } from '../format.js';
import { t } from '../i18n.js';
import { enterAll, leave, shift } from '../motion.js';
import { go, paths } from '../router.js';

export async function trashView() {
  const list = h('div', { class: 'library-list' });
  const empty = () => h('div', { class: 'empty' }, h('p', { class: 'empty-title' }, t('trashEmpty')));

  function row(note) {
    const name = note.title || t('untitled');
    const element = h(
      'article',
      { class: 'row row-plain' },
      h('div', { class: 'row-picture' }, signature(note, { slices: 36 })),
      h('div', { class: 'row-text' }, h('h3', { class: 'row-title clip' }, name), h('p', { class: 'row-preview clip' }, `${day(note.created_at)}, ${length(note.duration)}`)),
      button({
        label: t('restore'),
        glyph: 'arrow-counter-clockwise',
        kind: 'soft',
        onclick: async () => {
          if (!(await attempt(() => api.restoreNote(note.id)))) return;
          toast(t('noteRestored', { title: name }), { action: t('open'), onaction: () => go(paths.note(note.id)) });
          await leave(element);
          shift([...list.children].filter((child) => child !== element), () => element.remove());
          if (!list.children.length) fill(list, empty());
        },
      }),
    );
    return element;
  }

  const notes = await api.notes({ deleted: 1 });
  fill(list, notes.length ? notes.map(row) : empty());
  return {
    element: h(
      'div',
      { class: 'page scroll' },
      h(
        'header',
        { class: 'page-head' },
        iconButton({ label: t('back'), glyph: 'arrow-left', onclick: () => go(paths.settings) }),
        h('h1', { class: 'page-title' }, t('trash')),
      ),
      list,
    ),
    title: () => t('trash'),
    entered: () => enterAll(list.children, 10),
  };
}
