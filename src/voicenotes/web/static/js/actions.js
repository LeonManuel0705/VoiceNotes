import { api } from './api.js';
import { ask } from './components/ask.js';
import { attempt, failure, toast } from './components/toast.js';
import { t } from './i18n.js';
import { go, parse, paths } from './router.js';
import { folderById, modelsReady, store } from './store.js';

const LARGEST_IMPORT = 4 * 1024 ** 3;
const media = /\.(wav|mp3|m4a|aac|flac|ogg|opus|oga|webm|mp4|mov|mkv|aiff?|caf|wma|amr|3gp)$/i;

const currentFolder = () => {
  const { params } = parse();
  return params.folder ? Number(params.folder) : null;
};

export async function startRecording() {
  if (store.get().recording) {
    go(paths.record);
    return;
  }
  if (!modelsReady()) {
    go(paths.setup);
    return;
  }
  const { settings } = store.get();
  const options = { folder_id: currentFolder() };
  if (settings && settings.speech_language !== 'auto') options.language = settings.speech_language;
  const recording = await attempt(() => api.startRecording(options));
  if (!recording) return;
  store.set({ recording });
  go(paths.record);
}

async function endRecording(task, after) {
  store.set({ ending: true });
  const result = await attempt(async () => (await task()) ?? true);
  if (result) {
    store.set({ recording: null });
    after(result);
  }
  store.set({ ending: false });
}

export const stopRecording = () => endRecording(api.stopRecording, (note) => go(paths.note(note.id), { replace: true }));

export const discardRecording = () =>
  endRecording(api.discardRecording, () => {
    toast(t('discarded'));
    go(paths.library, { replace: true });
  });

export async function importFiles(files) {
  const usable = [...files].filter((file) => /^(audio|video)\//.test(file.type) || media.test(file.name));
  if (!usable.length) {
    toast(t('importNoAudio'), { kind: 'error' });
    return;
  }
  if (usable.reduce((sum, file) => sum + file.size, 0) > LARGEST_IMPORT) {
    failure({ code: usable.length > 1 ? 'too_large' : 'file_too_large' });
    return;
  }
  if (!modelsReady()) {
    go(paths.setupFor('file'));
    return;
  }
  const result = await attempt(() => api.importFiles(usable, currentFolder()));
  if (!result) return;
  const broken = result.notes.filter((note) => note.status === 'failed');
  const count = result.notes.length - broken.length;
  if (count) toast(t('importDone', { count }));
  if (broken.length) toast(t('importBroken', { title: broken[0].title, count: broken.length }), { kind: 'error' });
  if (parse().view !== 'library') go(paths.library);
}

export function pickFiles() {
  const input = document.createElement('input');
  input.type = 'file';
  input.multiple = true;
  input.accept = 'audio/*,video/*,.m4a,.mp3,.wav,.flac,.ogg,.opus,.aac,.mp4,.mov,.mkv,.webm,.caf';
  input.addEventListener('change', () => importFiles(input.files));
  input.click();
}

export async function retranscribe(note) {
  try {
    await api.retranscribe(note.id);
  } catch (error) {
    if (error.code !== 'has_edits') {
      failure(error);
      return;
    }
    const sure = await ask({ title: t('retranscribeAsk'), text: t('retranscribeLoss'), no: t('keep'), yes: t('retranscribe') });
    if (sure) await attempt(() => api.retranscribe(note.id, { discard_edits: true }));
  }
}

export async function deleteNote(note) {
  const done = await attempt(async () => {
    await api.deleteNote(note.id);
    return true;
  });
  if (!done) return;
  toast(t('deleted', { title: note.title || t('untitled') }), {
    action: t('undo'),
    onaction: () => attempt(() => api.restoreNote(note.id)),
  });
}

export async function moveNote(note, folderId) {
  const before = note.folder_id;
  if (before === folderId) return;
  const moved = await attempt(() => api.updateNote(note.id, { folder_id: folderId }));
  if (!moved) return;
  note.folder_id = folderId;
  const folder = folderById(folderId);
  toast(folder ? t('moved', { name: folder.name }) : t('movedOut'), {
    action: t('undo'),
    onaction: () => attempt(() => api.updateNote(note.id, { folder_id: before })),
  });
}

export async function deleteFolder(folder) {
  const done = await attempt(async () => {
    await api.deleteFolder(folder.id);
    return true;
  });
  if (!done) return;
  toast(t('folderDeleted', { name: folder.name }));
  if (currentFolder() === folder.id) go(paths.library);
}

export async function saveSettings(values) {
  const settings = await attempt(() => api.updateSettings(values));
  if (settings) store.set({ settings });
}
