import { pickFiles, startRecording } from '../../actions.js';
import { api } from '../../api.js';
import { button, iconButton } from '../../components/controls.js';
import { attempt } from '../../components/toast.js';
import { fill, h } from '../../dom.js';
import { on } from '../../events.js';
import { group } from '../../format.js';
import { held } from '../../hold.js';
import { t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { enter, enterAll, leave, play, shift } from '../../motion.js';
import { go, paths } from '../../router.js';
import { folderById, store } from '../../store.js';
import { emptyLibrary } from './empty.js';
import { hero } from './hero.js';
import { nameVoices, noteRow } from './row.js';

const DAY = 86400000;
const isFresh = (note) =>
  note.status === 'ready' && note.signature.length > 0 && note.duration > 30 && Date.now() - new Date(note.created_at) < 1.5 * DAY;

function heading(route) {
  if (route.params.tag) return route.params.tag;
  if (route.params.folder) return folderById(Number(route.params.folder))?.name ?? t('folders');
  return t('allNotes');
}

function searchBox(value, { onsearch, ondown }) {
  let typing;
  const clear = iconButton({ label: t('searchClear'), glyph: 'x', size: 14, onclick: () => set('', true) });
  const input = h('input', {
    type: 'search',
    class: 'search-input',
    placeholder: t('search'),
    'aria-label': t('search'),
    'aria-keyshortcuts': '/',
    autocomplete: 'off',
    spellcheck: 'false',
    value,
    oninput: () => {
      clear.hidden = !input.value;
      clearTimeout(typing);
      typing = setTimeout(() => onsearch(input.value.trim()), 140);
    },
    onkeydown: (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        set('', true);
        input.blur();
      }
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        ondown();
      }
    },
  });
  const set = (text, tell) => {
    clearTimeout(typing);
    input.value = text;
    clear.hidden = !text;
    if (tell) onsearch(text);
  };
  clear.hidden = !value;
  return { element: h('div', { class: 'search', role: 'search' }, icon('magnifying-glass', 16), input, clear), input, set };
}

export async function libraryView(route, { signal, from }) {
  let current = route;
  let notes = [];
  let rows = new Map();
  let top = null;
  let pending;

  const title = h('h1', { class: 'page-title clip' });
  const list = h('div', { class: 'library-list' });
  const count = h('p', { class: 'silent', role: 'status' });
  const search = searchBox(route.query.q ?? '', {
    onsearch: (text) => go(text ? paths.search(text) : paths.library, { replace: true }),
    ondown: () => list.querySelector('a')?.focus(),
  });

  const head = h('header', { class: 'page-head' }, title, search.element, button({ label: t('import'), glyph: 'upload-simple', kind: 'soft', onclick: pickFiles }));

  function blocks() {
    const query = current.query.q ?? '';
    const first = !query && notes.find(isFresh);
    const result = [];
    let label = null;
    rows = new Map();
    top = first ? hero(first) : null;
    if (top) result.push(top.element);
    for (const note of notes) {
      if (note === first) continue;
      if (group(note.created_at) !== label) {
        label = group(note.created_at);
        result.push(h('h2', { class: 'group-title' }, label));
      }
      const row = noteRow(note, { query });
      rows.set(note.id, row);
      result.push(row.element);
    }
    return result;
  }

  function show(animate) {
    const query = current.query.q ?? '';
    title.textContent = heading(current);
    count.textContent = query ? t('searchCount', { count: notes.length }) : '';
    if (query) title.textContent = count.textContent;
    const before = new Map([...list.children].map((child) => [child.dataset.id, child.getBoundingClientRect().top]));
    fill(list, notes.length ? blocks() : emptyLibrary(current, { onrecord: startRecording, onimport: pickFiles }));
    head.dataset.bare = String(!notes.length && current.path === '/');
    if (animate) {
      if (!query) top?.enter();
      enterAll(list.children, 10);
      return;
    }
    if (!before.size) return;
    for (const child of list.querySelectorAll(':scope > [data-id]')) {
      const delta = before.has(child.dataset.id) ? before.get(child.dataset.id) - child.getBoundingClientRect().top : null;
      if (delta === null) enter(child);
      else if (Math.abs(delta) > 1) play(child, [{ transform: `translateY(${delta}px)` }, { transform: 'none' }]);
    }
  }

  async function fetchNotes() {
    const wanted = current;
    const answer = await attempt(() => api.notes({ folder: wanted.params.folder, tag: wanted.params.tag, q: wanted.query.q }));
    if (!answer || signal.aborted || wanted !== current) return false;
    notes = answer.filter((note) => note.status !== 'recording');
    return true;
  }

  async function load(animate) {
    if (await fetchNotes()) show(animate);
  }

  const inUse = () => held('library', reload);

  function reload() {
    clearTimeout(pending);
    if (signal.aborted) return;
    pending = setTimeout(async () => {
      if (inUse() || !(await fetchNotes()) || inUse()) return;
      show(false);
    }, 80);
  }

  async function removed({ note_id: id }) {
    const element = list.querySelector(`:scope > [data-id="${id}"]`);
    if (!element) return;
    await leave(element, [{ opacity: 1 }, { opacity: 0, transform: 'translateX(-24px)' }]);
    shift([...list.children].filter((child) => child !== element), () => element.remove());
    reload();
  }

  on('note.updated library.changed stream.open', reload, signal);
  on('note.deleted', removed, signal);
  store.watch(['work'], ({ work }, before) => {
    for (const [id, row] of rows) if (work[id] && work[id] !== before.work[id]) row.work(work[id]);
  }, { signal, now: false });
  store.watch(['folders'], () => { title.textContent = heading(current); }, { signal, now: false });
  signal.addEventListener('abort', () => clearTimeout(pending));

  await load(false);
  const origin = from?.view === 'note' ? list.querySelector(`[data-id="${from.params.id}"]`) : null;
  nameVoices(origin, 'voices');
  list.addEventListener('click', (event) => nameVoices(event.target.closest('a')?.closest('[data-id]'), 'voices'));

  return {
    element: h(
      'div',
      { class: 'page library scroll' },
      head,
      count,
      list,
    ),
    title: () => heading(current),
    entered() {
      nameVoices(origin, 'none');
      if (origin) return;
      top?.enter();
      enterAll(list.children, 10);
    },
    update(next) {
      const typing = Boolean(next.query.q || current.query.q);
      if (!next.query.q && document.activeElement !== search.input) search.set('');
      current = next;
      load(!typing);
      return true;
    },
    keys: { '/': () => search.input.focus() },
  };
}
