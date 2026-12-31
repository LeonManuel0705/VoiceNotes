import { api } from '../api.js';
import { timed } from '../format.js';
import { t } from '../i18n.js';
import { formatEntries } from './formats.js';
import { openMenu } from './menu.js';
import { attempt, failure } from './toast.js';

const written = (note) => Boolean(note.preview) && ['ready', 'failed'].includes(note.status);

export async function folderExportMenu(anchor, folders) {
  const lists = await attempt(() => Promise.all(folders.map((folder) => api.notes({ folder: folder.id }))));
  if (!lists || !anchor.isConnected) return;
  const notes = lists.flat().filter(written);
  if (!notes.length) {
    failure({ code: 'empty_folder' });
    return;
  }
  const entries = formatEntries((format) => api.folderExportUrl(folders[0].id, format), { timed: notes.some(timed) });
  openMenu(anchor, entries, t('exportFolder'));
}
