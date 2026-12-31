import { api } from '../../api.js';
import { button, iconButton } from '../../components/controls.js';
import { exportable, exportMenu, moveMenu, noteMenu } from '../../components/notemenu.js';
import { attempt } from '../../components/toast.js';
import { fill, h } from '../../dom.js';
import { day, length, time } from '../../format.js';
import { t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { enter } from '../../motion.js';
import { go, paths } from '../../router.js';
import { folderById, store } from '../../store.js';

function titleField(note) {
  const field = h('h1', { class: 'note-title', contentEditable: 'plaintext-only', title: t('rename'), spellcheck: 'false' }, note.title || t('untitled'));
  field.addEventListener('keydown', (event) => {
    event.stopPropagation();
    if (event.key === 'Escape') field.textContent = note.title;
    if (event.key === 'Enter' || event.key === 'Escape') {
      event.preventDefault();
      field.blur();
    }
  });
  field.addEventListener('blur', async () => {
    const title = field.innerText.replace(/\s+/g, ' ').trim();
    field.scrollLeft = 0;
    if (!title || title === note.title) {
      field.textContent = note.title || t('untitled');
      return;
    }
    const saved = await attempt(() => api.updateNote(note.id, { title }));
    note.title = saved?.title ?? note.title;
    field.textContent = note.title;
  });
  return field;
}

function tagEditor(note) {
  const list = h('ul', { class: 'note-tags' });
  let typing = false;
  let shown = null;

  async function save(tags) {
    const saved = await attempt(() => api.updateNote(note.id, { tags }));
    if (saved) note.tags = saved.tags;
    draw();
    list.querySelector('.tag-add')?.focus({ preventScroll: true });
  }

  function type() {
    const known = store.get().tags.map((tag) => tag.name).filter((name) => !note.tags.includes(name));
    const input = h('input', {
      class: 'inline-input tag-input',
      'aria-label': t('tagName'),
      placeholder: t('addTag'),
      list: 'known-tags',
      autocomplete: 'off',
      onkeydown: (event) => {
        event.stopPropagation();
        if (event.key !== 'Enter' && event.key !== 'Escape') return;
        event.preventDefault();
        if (event.key === 'Enter') {
          commit();
          return;
        }
        typing = false;
        draw();
        list.querySelector('.tag-add').focus({ preventScroll: true });
      },
      onblur: () => commit(),
    });
    typing = true;
    const commit = () => {
      if (!typing) return;
      typing = false;
      const name = input.value.trim();
      if (name && !note.tags.includes(name)) save([...note.tags, name]);
      else draw();
    };
    list.lastElementChild.replaceWith(h('li', {}, input, h('datalist', { id: 'known-tags' }, known.map((name) => h('option', { value: name })))));
    input.focus();
  }

  function draw() {
    shown = note.tags.join('\n');
    fill(
      list,
      note.tags.map((tag) =>
        h(
          'li',
          { class: 'tag' },
          h('a', { href: `#${paths.tag(tag)}` }, tag),
          iconButton({ label: t('removeTag', { name: tag }), glyph: 'x', size: 9, kind: 'tag', onclick: () => save(note.tags.filter((other) => other !== tag)) }),
        ),
      ),
      h('li', {}, h('button', { type: 'button', class: 'tag-add', 'aria-label': t('tagName'), onclick: type }, icon('plus', 10), h('span', {}, t('addTag')))),
    );
  }

  draw();
  return { element: list, render: () => !typing && note.tags.join('\n') !== shown && draw() };
}

export function noteHeader(note) {
  const title = titleField(note);
  const tags = tagEditor(note);
  const folder = h('button', { type: 'button', class: 'note-folder', 'aria-haspopup': 'menu', onclick: () => moveMenu(folder, note) });
  const folderName = h('span', { class: 'clip' });
  const span = h('span');
  const starter = h('span', { class: 'insight-starter' });
  const actions = h('div', { class: 'note-actions' });
  const back = iconButton({ label: t('back'), glyph: 'arrow-left', onclick: () => (history.length > 1 ? history.back() : go(paths.library)) });
  const more = iconButton({
    label: t('more'),
    glyph: 'dots-three',
    'aria-haspopup': 'menu',
    onclick: () => noteMenu(more, note, { rename: () => title.focus(), removed: () => go(paths.library, { replace: true }) }),
  });
  const download = button({ label: t('export'), glyph: 'export', kind: 'soft', 'aria-haspopup': 'menu', onclick: () => exportMenu(download, note) });
  folder.append(icon('folder', 15), folderName);
  actions.append(download, more);

  function render() {
    folderName.textContent = folderById(note.folder_id)?.name ?? t('noFolder');
    if (document.activeElement !== title) title.textContent = note.title || t('untitled');
    download.hidden = !exportable(note);
    span.textContent = length(note.duration);
    span.hidden = !note.duration;
    tags.render();
  }

  render();
  return {
    element: h(
      'header',
      { class: 'note-head' },
      h('div', { class: 'note-bar' }, back, folder, starter, actions),
      title,
      h('div', { class: 'note-meta' }, h('span', {}, `${day(note.created_at)}, ${time(note.created_at)}`), span, tags.element),
    ),
    starter,
    render,
    enter: () => enter(title, 0),
  };
}
