const names = [
  'recording.started', 'recording.paused', 'recording.resumed', 'recording.level', 'recording.draft',
  'recording.segment', 'recording.notice', 'recording.stopped', 'recording.failed', 'note.progress', 'note.updated', 'note.deleted',
  'insights.progress', 'insights.ready', 'insights.failed', 'model.progress', 'library.changed',
];

const bus = new EventTarget();
let source = null;
let retry = 0;
let waiting;

export function on(name, callback, signal) {
  for (const single of name.split(' ')) {
    bus.addEventListener(single, (event) => callback(event.detail, single), { signal });
  }
}

export const emit = (name, detail) => bus.dispatchEvent(new CustomEvent(name, { detail }));

function open() {
  clearTimeout(waiting);
  source?.close();
  if (document.hidden) return;
  source = new EventSource('/api/events');
  source.onopen = () => {
    retry = 0;
    emit('stream.open');
  };
  source.onerror = () => {
    emit('stream.lost');
    if (source.readyState !== EventSource.CLOSED) return;
    retry = Math.min(retry + 1, 5);
    waiting = setTimeout(open, retry * 1000);
  };
  for (const name of names) {
    source.addEventListener(name, (event) => emit(name, JSON.parse(event.data)));
  }
}

export function connect() {
  document.addEventListener('visibilitychange', open);
  addEventListener('pagehide', () => source?.close());
  addEventListener('pageshow', (event) => event.persisted && open());
  open();
}
