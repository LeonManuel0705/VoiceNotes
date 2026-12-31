import { api } from '../api.js';
import { timed } from '../format.js';
import { t } from '../i18n.js';
import { formatEntries } from './formats.js';
import { openMenu } from './menu.js';
import { attempt, failure } from './toast.js';

const written = (note) => Boolean(note.preview) && ['ready', 'failed'].includes(note.status);

const redrawn = ({ dataset }) => document.querySelector(`[data-folder="${dataset.folder}"]`);

export async function folderExportMenu(anchor, folders) {
  const lists = await attempt(() => Promise.all(folders.map((folder) => api.notes({ folder: folder.id }))));
  if (!lists) return;
  const notes = lists.flat().filter(written);
  if (!notes.length) {
    failure({ code: 'empty_folder' });
    return;
  }
  const entries = formatEntries((format) => api.folderExportUrl(folders[0].id, format), { timed: notes.some(timed) });
  const button = anchor.isConnected ? anchor : redrawn(anchor);
  if (button) openMenu(button, entries, t('exportFolder'));
}
