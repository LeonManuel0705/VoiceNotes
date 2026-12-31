import { deleteNote, moveNote, retranscribe } from '../actions.js';
import { api } from '../api.js';
import { timed } from '../format.js';
import { t } from '../i18n.js';
import { store } from '../store.js';
import { ordered } from './folders.js';
import { formatEntries } from './formats.js';
import { openMenu } from './menu.js';

export const exportable = (note) => note.status === 'ready' && Boolean(note.preview || note.speakers.length);

export function exportMenu(anchor, note) {
  const folded = note.speakers.some((speaker) => speaker.hidden);
  const entries = formatEntries((format) => api.exportUrl(note.id, format), { timed: timed(note) });
  if (!folded) {
    openMenu(anchor, entries, t('export'));
    return;
  }
  let all = false;
  openMenu(
    anchor,
    [
      ...entries,
      '-',
      {
        label: t('exportAll'),
        checked: false,
        stay: true,
        select: (element) => {
          all = !all;
          element.setAttribute('aria-checked', String(all));
          element.parentElement.querySelectorAll('a').forEach((link, index) => {
            link.href = api.exportUrl(note.id, entries[index].format, all);
          });
        },
      },
    ],
    t('export'),
  );
}

export function moveMenu(anchor, note) {
  openMenu(
    anchor,
    [
      { label: t('noFolder'), glyph: 'notebook', checked: note.folder_id === null, select: () => moveNote(note, null) },
      ...ordered(store.get().folders).map((folder) => ({
        label: folder.name,
        glyph: 'folder',
        indent: folder.depth || undefined,
        checked: note.folder_id === folder.id,
        select: () => moveNote(note, folder.id),
      })),
    ],
    t('move'),
  );
}

export function noteMenu(anchor, note, { rename, removed } = {}) {
  openMenu(
    anchor,
    [
      rename && { label: t('rename'), glyph: 'pencil-simple', select: rename },
      { label: t('move'), glyph: 'folder', select: () => moveMenu(anchor, note) },
      exportable(note) && { label: t('export'), glyph: 'export', select: () => exportMenu(anchor, note) },
      note.has_audio && note.status !== 'processing' && {
        label: t('retranscribe'),
        glyph: 'arrow-clockwise',
        select: () => retranscribe(note),
      },
      '-',
      {
        label: t('delete'),
        glyph: 'trash',
        danger: true,
        select: async () => {
          await deleteNote(note);
          removed?.();
        },
      },
    ],
    t('actions', { title: note.title || t('untitled') }),
  );
}
