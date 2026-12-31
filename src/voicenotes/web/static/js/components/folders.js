import { deleteFolder, moveNote } from '../actions.js';
import { api } from '../api.js';
import { h, setData } from '../dom.js';
import { t } from '../i18n.js';
import { icon } from '../icons.js';
import { enter } from '../motion.js';
import { go, paths } from '../router.js';
import { store } from '../store.js';
import { iconButton } from './controls.js';
import { folderExportMenu } from './folderexport.js';
import { inlineInput } from './inlineinput.js';
import { openMenu } from './menu.js';
import { attempt } from './toast.js';

const DRAG = 'application/x-voicenotes-note';
let dragged = null;
let editing = null;

export function startDrag(event, note) {
  dragged = note;
  event.dataTransfer.setData(DRAG, String(note.id));
  event.dataTransfer.effectAllowed = 'move';
  document.documentElement.dataset.dragging = '';
}

export function endDrag() {
  dragged = null;
  delete document.documentElement.dataset.dragging;
}

export function dropTarget(element, folderId) {
  const accepts = (event) => dragged && event.dataTransfer.types.includes(DRAG);
  element.addEventListener('dragover', (event) => {
    if (!accepts(event)) return;
    event.preventDefault();
    setData(element, 'over', true);
  });
  element.addEventListener('dragleave', () => setData(element, 'over', null));
  element.addEventListener('drop', (event) => {
    setData(element, 'over', null);
    if (!accepts(event)) return;
    event.preventDefault();
    moveNote(dragged, folderId);
  });
}

const edit = (next, change = (folders) => folders) => {
  editing = next;
  store.set((state) => ({ folders: [...change(state.folders)] }));
  if (editing) dispatchEvent(new Event('folderedit'));
};

export function ordered(folders, parent = null, depth = 0) {
  return folders
    .filter((folder) => (folder.parent_id ?? null) === parent)
    .sort((a, b) => a.name.localeCompare(b.name))
    .flatMap((folder) => [{ ...folder, depth }, ...ordered(folders, folder.id, depth + 1)]);
}

const create = (parentId) =>
  inlineInput({
    label: t('folderName'),
    placeholder: t('newFolder'),
    onsave: async (name) => {
      const folder = await attempt(() => api.createFolder(name, parentId));
      edit(null, (folders) => (folder ? [...folders.filter((other) => other.id !== folder.id), folder] : folders));
      if (folder) go(paths.folder(folder.id));
    },
    oncancel: () => edit(null),
  });

const family = (folder) => [folder, ...ordered(store.get().folders, folder.id)];

function row(folder) {
  if (editing?.rename === folder.id) {
    return h(
      'li',
      { style: { '--depth': folder.depth } },
      h(
        'span',
        { class: 'nav-item nav-edit' },
        icon('folder', 18),
        inlineInput({
          label: t('folderName'),
          value: folder.name,
          onsave: async (name) => {
            const saved = await attempt(() => api.updateFolder(folder.id, { name }));
            edit(null, (folders) => folders.map((other) => (saved && other.id === folder.id ? { ...other, name } : other)));
          },
          oncancel: () => edit(null),
        }),
      ),
    );
  }
  const link = h(
    'a',
    { class: 'nav-item', href: `#${paths.folder(folder.id)}`, data: { path: paths.folder(folder.id) } },
    icon('folder', 18),
    h('span', { class: 'clip' }, folder.name),
    h('span', { class: 'nav-count' }, folder.notes || ''),
  );
  dropTarget(link, folder.id);
  const more = iconButton({
    label: t('actions', { title: folder.name }),
    glyph: 'dots-three',
    size: 16,
    'aria-haspopup': 'menu',
    data: { folder: folder.id },
    onclick: () =>
      openMenu(more, [
        { label: t('rename'), glyph: 'pencil-simple', select: () => edit({ rename: folder.id }) },
        folder.depth < 2 && { label: t('newSubfolder'), glyph: 'folder-plus', select: () => edit({ parent: folder.id }) },
        family(folder).some(({ notes }) => notes > 0) && { label: t('exportFolder'), glyph: 'file-zip', select: () => folderExportMenu(more, family(folder)) },
        '-',
        { label: t('delete'), glyph: 'trash', danger: true, select: () => deleteFolder(folder) },
      ]),
  });
  return h('li', { class: 'nav-row', style: { '--depth': folder.depth } }, link, more);
}

const creator = (parentId, depth) =>
  h('li', { style: { '--depth': depth } }, h('span', { class: 'nav-item nav-edit' }, icon('folder-plus', 18), create(parentId)));

export function folderTree({ signal } = {}) {
  const list = h('ul', { class: 'nav-list' });
  const add = iconButton({ label: t('newFolder'), glyph: 'plus', size: 15, onclick: () => edit({ parent: null }) });
  let known = null;
  let drawn = null;
  store.watch(
    ['folders'],
    ({ folders }) => {
      if (editing && editing === drawn) return;
      drawn = editing;
      const items = [];
      for (const folder of ordered(folders)) {
        const element = row(folder);
        items.push(element);
        if (known && !known.has(folder.id)) enter(element);
        if (editing?.parent === folder.id) items.push(creator(folder.id, folder.depth + 1));
      }
      if (editing && editing.parent === null) items.push(creator(null, 0));
      list.replaceChildren(...items);
      known = new Set(folders.map((folder) => folder.id));
      dispatchEvent(new Event('navchange'));
    },
    { signal },
  );
  return h('section', { class: 'nav-section', 'aria-label': t('folders') }, h('div', { class: 'nav-head' }, h('h2', {}, t('folders')), add), list);
}

export function tagList({ signal } = {}) {
  const list = h('ul', { class: 'nav-tags' });
  const section = h('section', { class: 'nav-section', 'aria-label': t('tags') }, h('div', { class: 'nav-head' }, h('h2', {}, t('tags'))), list);
  store.watch(
    ['tags'],
    ({ tags }) => {
      section.hidden = !tags.length;
      list.replaceChildren(
        ...tags.map((tag) =>
          h('li', {}, h('a', { class: 'tag', href: `#${paths.tag(tag.name)}`, data: { path: paths.tag(tag.name) } }, tag.name)),
        ),
      );
      dispatchEvent(new Event('navchange'));
    },
    { signal },
  );
  return section;
}
