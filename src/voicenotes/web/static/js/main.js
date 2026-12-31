import { api } from './api.js';
import { ambient, setRoom } from './components/ambient.js';
import { showDemo } from './components/demo.js';
import { dropzone } from './components/dropzone.js';
import { markCurrent, offlineBar, sidebar, tabbar } from './components/shell.js';
import { failure, mountToasts, toast } from './components/toast.js';
import { h } from './dom.js';
import { connect, on } from './events.js';
import { watchHands } from './hold.js';
import { faultText, noticeText, t, useLanguage } from './i18n.js';
import { listenKeys } from './keyboard.js';
import { follow, listen } from './live.js';
import { transition } from './motion.js';
import { forget } from './palette.js';
import { go, parse, paths } from './router.js';
import { forgetSeen } from './seen.js';
import { modelsReady, store } from './store.js';
import { libraryView } from './views/library/index.js';
import { noteView } from './views/note/index.js';
import { recordView } from './views/record/index.js';
import { settingsView } from './views/settings.js';
import { setupView } from './views/setup.js';
import { trashView } from './views/trash.js';
import { voicesView } from './views/voices.js';

const views = {
  library: libraryView,
  note: noteView,
  record: recordView,
  voices: voicesView,
  settings: settingsView,
  setup: setupView,
  trash: trashView,
};
const main = h('main', { class: 'sheet', id: 'main', tabindex: '-1' });
let current = null;
let turn = 0;

async function render() {
  const route = parse();
  if (current?.route.view === route.view && current.view.update?.(route, current.route)) {
    current.route = route;
    markCurrent();
    return;
  }
  const mine = ++turn;
  const controller = new AbortController();
  const from = current?.route ?? null;
  let view = null;
  await transition(async () => {
    try {
      view = await views[route.view](route, { signal: controller.signal, from });
    } catch (error) {
      if (!('status' in error)) throw error;
      controller.abort();
      if (mine !== turn) return;
      if (error.status === 404) toast(t('notFound'), { kind: 'error' });
      else failure(error);
      if (route.view !== 'library') go(paths.library, { replace: true });
      return;
    }
    if (mine !== turn) {
      controller.abort();
      return;
    }
    current?.controller.abort();
    current = { route, view, controller };
    if (route.view !== 'note' && route.view !== 'record') setRoom(null);
    main.dataset.view = route.view;
    main.replaceChildren(view.element);
    markCurrent();
  });
  if (mine !== turn || !view) return;
  document.title = view.title ? `${view.title()} · VoiceNotes` : 'VoiceNotes';
  if (from) main.focus({ preventScroll: true });
  view.entered?.();
}

function applySettings(settings, before) {
  const theme = settings.theme === 'auto' ? null : settings.theme;
  if (theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('voicenotes.theme', theme);
  } else {
    delete document.documentElement.dataset.theme;
    localStorage.removeItem('voicenotes.theme');
  }
  forget();
  dispatchEvent(new Event('themechange'));
  if (useLanguage(settings.interface_language) && before) mount();
}

async function loadLibrary() {
  const [folders, tags] = await Promise.all([api.folders(), api.tags()]);
  store.set({ folders, tags });
}

const reportedSince = (now, before) => Object.fromEntries(Object.entries(now).filter(([id, value]) => value !== before[id]));

async function loadStatus() {
  const before = store.get();
  const { version, demo, engine, models, recording, jobs } = await api.status();
  const open = (kind, value) => Object.fromEntries(jobs.filter((job) => job.kind === kind).map((job) => [job.note_id, value(job)]));
  store.set(({ work, insightWork }) => ({
    version,
    demo,
    engine,
    models,
    recording,
    online: true,
    work: { ...open('transcription', (job) => job), ...reportedSince(work, before.work) },
    insightWork: { ...open('insights', (job) => job.progress), ...reportedSince(insightWork, before.insightWork) },
  }));
  showDemo(demo);
  follow(recording);
}

function mount() {
  current?.controller.abort();
  current = null;
  document.body.replaceChildren(ambient, h('div', { class: 'shell' }, sidebar(), main), tabbar(), dropzone(), offlineBar());
  mountToasts(document.body);
  render();
}

function listenToServer() {
  let lost;
  on('stream.lost', () => {
    clearTimeout(lost);
    lost = setTimeout(() => {
      store.set({ online: false });
      api.status().catch(() => {});
    }, 1500);
  });
  on('stream.open', () => {
    clearTimeout(lost);
    Promise.all([loadStatus(), loadLibrary()]).catch(failure);
  });
  on('library.changed', () => loadLibrary().catch(failure));
  on('model.progress', (model) => {
    store.set((state) => ({ models: state.models.map((other) => (other.id === model.id ? model : other)) }));
  });
  on('note.progress', (work) => store.set((state) => ({ work: { ...state.work, [work.note_id]: work } })));
  on('note.updated', (note) => {
    if (note.status === 'processing') forgetSeen(note.id);
    store.set(({ work }) => {
      const waiting = note.status === 'processing' ? (work[note.id] ?? undefined) : null;
      return { work: { ...work, [note.id]: waiting } };
    });
  });
  on('insights.progress', ({ note_id: id, progress }) => store.set((state) => ({ insightWork: { ...state.insightWork, [id]: progress } })));
  on('insights.ready insights.failed', ({ note_id: id }) => store.set((state) => ({ insightWork: { ...state.insightWork, [id]: null } })));
  on('recording.notice', (notice) => {
    if (notice.code !== 'clear' && parse().view !== 'record') toast(noticeText(notice), { kind: 'error' });
  });
  on('recording.failed', ({ code }) => {
    toast(faultText(code, 'recordingFailed'), { kind: 'error', time: 8000 });
  });
}

async function start() {
  useLanguage('auto');
  listen();
  watchHands();
  listenToServer();
  listenKeys(() => current?.view);
  addEventListener('hashchange', render);
  addEventListener('navchange', markCurrent);
  try {
    const [settings] = await Promise.all([api.settings(), loadStatus(), loadLibrary()]);
    store.set({ settings });
    applySettings(settings);
  } catch (error) {
    if (!('status' in error)) throw error;
    store.set({ online: error.status !== 0 });
  }
  store.watch(['settings'], ({ settings }, before) => applySettings(settings, before), { now: false });
  if (!location.hash && !modelsReady()) go(paths.setup, { replace: true });
  mount();
  connect();
}

start();
