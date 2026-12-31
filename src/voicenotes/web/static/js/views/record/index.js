import { discardRecording, stopRecording } from '../../actions.js';
import { api } from '../../api.js';
import { button, iconButton, voiceBars } from '../../components/controls.js';
import { demoLine } from '../../components/demo.js';
import { ordered } from '../../components/folders.js';
import { openMenu } from '../../components/menu.js';
import { attempt } from '../../components/toast.js';
import { fill, h, setData } from '../../dom.js';
import { on } from '../../events.js';
import { clock, speakerName } from '../../format.js';
import { noticeText, t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { currentSpeaker, live } from '../../live.js';
import { enterAll, leave, play } from '../../motion.js';
import { go, paths } from '../../router.js';
import { folderById, store } from '../../store.js';
import { feed } from './feed.js';
import { ribbon } from './ribbon.js';
import { followRoom } from './room.js';

const SWITCHED_FOR = 6000;
const isPaused = () => store.get().recording?.state === 'paused';

function timer(signal) {
  const digits = h('span', { class: 'timer-digits', 'aria-hidden': 'true' });
  const element = h('div', { class: 'timer', role: 'timer', 'aria-label': t('recording') }, digits);
  let shown = '';
  const show = () => {
    const text = clock(live.elapsed);
    if (text === shown) return;
    while (digits.children.length > text.length) digits.lastElementChild.remove();
    [...text].forEach((character, index) => {
      if (shown.length === text.length && shown[index] === character) return;
      const cell = digits.children[index] ?? digits.appendChild(h('span', { class: 'digit' }));
      cell.className = character === ':' ? 'digit digit-colon' : 'digit';
      cell.textContent = character;
      if (shown && character !== ':') play(cell, [{ transform: 'translateY(-0.16em)', opacity: 0.3 }, { transform: 'none', opacity: 1 }], { duration: 260 });
    });
    shown = text;
  };
  show();
  on('live.level live.state', show, signal);
  return element;
}

function voiceList(signal) {
  const list = h('ul', { class: 'record-voices' });
  const known = new Map();
  const render = () => {
    const now = currentSpeaker()?.key;
    for (const [key, speaker] of live.speakers) {
      let item = known.get(key);
      if (!item) {
        item = h('li', { class: 'record-voice' }, voiceBars(), h('span', { class: 'clip' }));
        known.set(key, item);
        list.append(item);
        play(item, [{ opacity: 0, transform: 'scale(0.6)' }, { opacity: 1, transform: 'none' }]);
      }
      item.lastElementChild.textContent = speakerName(speaker);
      setData(item, 'voice', speaker.color);
      setData(item, 'now', key === now);
    }
  };
  render();
  on('live.segment', render, signal);
  return list;
}

function controls(signal) {
  const pause = button({ label: t('pause'), glyph: 'pause', kind: 'stage', onclick: () => attempt(() => (isPaused() ? api.resumeRecording() : api.pauseRecording())) });
  const stop = h('button', { type: 'button', class: 'stop', onclick: async () => {
    stop.disabled = true;
    await stopRecording();
    stop.disabled = false;
  } }, icon('stop', 32), h('span', {}, t('stop')));
  const discard = button({ label: t('discard'), glyph: 'trash', kind: 'stage', onclick: () => ask(true) });
  const keep = button({ label: t('keep'), kind: 'stage', onclick: () => ask(false) });
  const sure = h(
    'div',
    { class: 'record-sure', role: 'alertdialog', 'aria-label': t('discardAsk') },
    h('strong', {}, t('discardAsk')),
    keep,
    button({ label: t('discardYes'), glyph: 'trash', kind: 'record', onclick: discardRecording }),
  );
  const main = h('div', { class: 'record-keys' }, discard, stop, pause);
  const element = h('div', { class: 'record-controls' }, main);

  function ask(on) {
    fill(element, on ? sure : main);
    enterAll([...element.firstElementChild.children], 10);
    (on ? keep : discard).focus({ preventScroll: true });
  }
  sure.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    event.preventDefault();
    ask(false);
  });

  store.watch(['recording'], () => {
    pause.querySelector('.button-label').textContent = t(isPaused() ? 'resume' : 'pause');
    pause.querySelector('.icon').replaceWith(icon(isPaused() ? 'microphone' : 'pause', 17));
  }, { signal });
  return element;
}

function folderPicker(signal) {
  const element = h('button', { type: 'button', class: 'note-folder', 'aria-haspopup': 'menu', onclick: () => {
    const { recording, folders } = store.get();
    const choose = async (id) => {
      const saved = await attempt(() => api.updateNote(recording.note_id, { folder_id: id }));
      if (saved) store.set({ recording: { ...store.get().recording, folder_id: id } });
    };
    openMenu(element, [
      { label: t('noFolder'), glyph: 'notebook', checked: !recording.folder_id, select: () => choose(null) },
      ...ordered(folders).map((folder) => ({
        label: folder.name,
        glyph: 'folder',
        indent: folder.depth || undefined,
        checked: folder.id === recording.folder_id,
        select: () => choose(folder.id),
      })),
    ], t('move'));
  } });
  store.watch(['recording', 'folders'], ({ recording }) => {
    fill(element, icon('folder', 15), h('span', { class: 'clip' }, folderById(recording?.folder_id)?.name ?? t('noFolder')));
  }, { signal });
  return element;
}

export async function recordView(route, { signal }) {
  const { recording } = store.get();
  if (!recording) {
    queueMicrotask(() => go(paths.library, { replace: true }));
    return { element: h('div') };
  }
  const state = h('span', { class: 'record-state', role: 'status' });
  let hiding;
  let over = false;
  let told = '';
  async function tell(recording) {
    const notice = isPaused() ? null : recording?.notice;
    const text = isPaused() ? t('paused') : noticeText(notice);
    if (text === told) return;
    told = text;
    clearTimeout(hiding);
    setData(element, 'notice', notice ? notice.code : null);
    if (!text) {
      await leave(state);
      if (!told) state.replaceChildren();
    } else {
      fill(state, notice && notice.code !== 'switched' && icon('warning-circle', 24), text);
      for (const animation of state.getAnimations()) animation.cancel();
      play(state, [{ opacity: 0, transform: 'translateY(6px)' }, { opacity: 1, transform: 'none' }]);
    }
    if (notice?.code === 'switched') hiding = setTimeout(() => store.set({ recording: { ...store.get().recording, notice: null } }), SWITCHED_FOR);
  }
  signal.addEventListener('abort', () => clearTimeout(hiding));

  let deleted = false;
  on('note.deleted', ({ note_id: id }) => { deleted ||= id === recording.note_id; }, signal);

  async function endedElsewhere() {
    await null;
    const target = deleted ? paths.library : await api.note(recording.note_id).then((note) => paths.note(note.id), () => paths.library);
    if (!signal.aborted) go(target, { replace: true });
  }

  const element = h(
    'div',
    { class: 'page recording' },
    h(
      'header',
      { class: 'record-head' },
      h('div', { class: 'record-bar' }, iconButton({ label: t('back'), glyph: 'arrow-left', onclick: () => go(paths.library) }), folderPicker(signal), demoLine()),
      h('div', { class: 'record-now' }, timer(signal), state, voiceList(signal)),
    ),
    ribbon({ signal, paused: isPaused }),
    feed({ signal }),
    controls(signal),
  );
  store.watch(['recording'], ({ recording: now }) => {
    setData(element, 'state', now?.state);
    tell(now);
    if (now || over) return;
    over = true;
    if (!store.get().ending) endedElsewhere();
  }, { signal });
  followRoom({ signal, paused: isPaused });
  return { element, title: () => t('recording'), keys: { ' ': () => attempt(() => (isPaused() ? api.resumeRecording() : api.pauseRecording())) } };
}
