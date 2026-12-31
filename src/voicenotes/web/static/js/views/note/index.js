import { api } from '../../api.js';
import { setRoom } from '../../components/ambient.js';
import { segmented } from '../../components/controls.js';
import { dominant } from '../../components/signature.js';
import { attempt, toast } from '../../components/toast.js';
import { fill, h, setData } from '../../dom.js';
import { on } from '../../events.js';
import { held } from '../../hold.js';
import { faultText, t } from '../../i18n.js';
import { play } from '../../motion.js';
import { store } from '../../store.js';
import { editor } from './editing.js';
import { noteHeader } from './header.js';
import { insightsPanel } from './insights.js';
import { notices } from './notices.js';
import { player } from './player.js';
import { transcript } from './transcript.js';
import { turnMenu } from './turnmenu.js';
import { focused, voiceBar } from './voices.js';
import { failedPanel, workPanel } from './work.js';

export async function noteView(route, { signal }) {
  const id = Number(route.params.id);
  const note = await api.note(id);
  const header = noteHeader(note);
  const scroller = h('div', { class: 'note-scroll scroll' }, header.element);
  const messages = h('div', { class: 'note-messages' });
  scroller.append(messages);
  const page = h('div', { class: 'page note' }, scroller);
  let stale = false;
  let heard = 0;
  let asked = false;
  let screen = build();

  function build() {
    const inner = new AbortController();
    signal.addEventListener('abort', () => inner.abort());
    const place = { header, scroller, signal: inner.signal };
    const parts = note.status === 'ready' ? readyNote(note, route, place) : unfinishedNote(note, place);
    const top = scroller.scrollTop;
    for (const old of [...scroller.children].slice(2)) old.remove();
    page.querySelector(':scope > .player')?.remove();
    scroller.append(...parts.content);
    if (parts.deck) page.append(parts.deck);
    page.dataset.status = note.status;
    scroller.scrollTop = top;
    header.render();
    fill(messages, notices(note));
    return { ...parts, close: () => inner.abort() };
  }

  const faults = () => `${note.broke_off} ${note.error_code}`;
  const waitsForText = () => note.status === 'processing' && note.source === 'microphone' && !note.segments.length;

  function tell({ title, tags, folder_id, preview, broke_off, error_code }) {
    const before = faults();
    Object.assign(note, { title, tags, folder_id, preview, broke_off, error_code });
    header.render();
    if (faults() !== before) fill(messages, notices(note));
  }

  async function refresh() {
    if (signal.aborted || held('note', refresh)) return;
    const known = heard;
    const next = await attempt(() => api.note(id));
    if (!next || signal.aborted || held('note', refresh)) return;
    if (known !== heard) {
      refresh();
      return;
    }
    if (!stale && next.status === note.status && !(waitsForText() && next.segments.length)) {
      screen.sync?.(next);
      tell(next);
      return;
    }
    stale = false;
    Object.assign(note, next);
    screen.close();
    screen = build();
    screen.bloom?.();
  }

  on('note.updated', (next) => {
    if (next.id !== id) return;
    heard++;
    stale ||= next.status !== note.status;
    if (!stale) tell(next);
    if (stale || waitsForText()) refresh();
  }, signal);
  on('stream.open', refresh, signal);
  store.watch(['work'], ({ work }) => {
    if (asked || !work[id] || !waitsForText()) return;
    asked = true;
    refresh();
  }, { signal });

  return {
    element: page,
    title: () => note.title || t('untitled'),
    entered: () => screen.entered?.(),
    update(next) {
      if (next.params.id !== route.params.id || next.query.q !== route.query.q) return false;
      screen.jump?.(next.query);
      return true;
    },
    get keys() {
      return screen.keys;
    },
  };
}

function unfinishedNote(note, { header, scroller, signal }) {
  setRoom(null);
  header.starter.replaceChildren();
  const content = [note.status === 'failed' ? failedPanel(note) : workPanel(note, { signal })];
  if (note.segments.length) {
    const text = transcript(note, { signal, scroller, onseek: () => {} });
    content.push(h('div', { class: 'note-body' }, text.element));
  }
  return { content, keys: {} };
}

function readyNote(note, route, { header, scroller, signal }) {
  const silent = !note.segments.length;

  const text = transcript(note, {
    signal,
    scroller,
    find: route.query.q,
    onseek(time, start) {
      if (!deck) return;
      deck.audio.seek(time);
      if (start) deck.audio.play();
    },
    onmenu: (turn, anchor) => turnMenu(note, turn, anchor, { edit: edits.edit, revert: edits.revert, onassigned: reassign }),
    onrevert: (segment) => edits.revert(segment),
  });
  const edits = editor(note, text, checkInsights);

  let turn = null;
  const deck = note.has_audio
    ? player(note, {
        signal,
        ontime() {
          const active = text.setTime(deck?.audio.time ?? 0);
          if (!active || active.turn === turn) {
            if (active?.word && deck.audio.playing && deck.following) text.reveal(active.word);
            return;
          }
          turn = active.turn;
          deck.setVoice(note.speakers.find((speaker) => speaker.id === active.segment.speaker_id)?.color);
          if (deck.audio.playing && deck.following) text.reveal(active.word ?? turn);
        },
        onfollow: () => text.reveal(text.active?.turn),
      })
    : null;

  const voices = voiceBar(note, { onspeakers: applySpeakers, onnote: replace });
  const insights = insightsPanel(note, { signal, onchange: placeInsights, onvisit: visit });
  const tabs = h('div', { class: 'note-tabs' });
  voices.element.append(tabs);
  const body = h(
    'div',
    { class: 'note-body', data: { tab: 'transcript' } },
    h('h2', { class: 'silent' }, t('transcript')),
    silent ? h('p', { class: 'note-silent' }, t('noSpeech')) : text.element,
    h('div', { class: 'note-side' }, voices.element, insights.element),
  );
  tabs.append(
    segmented({
      label: t('overview'),
      value: 'transcript',
      options: [['transcript', t('transcript')], ['overview', t('overview')]],
      onchange: (value) => setData(body, 'tab', value),
    }),
  );
  insights.render();

  function placeInsights() {
    header.starter.replaceChildren(...[insights.starter()].filter(Boolean));
    tabs.hidden = insights.element.hidden;
    if (insights.element.hidden) setData(body, 'tab', 'transcript');
  }

  let checking;
  function checkInsights() {
    if (!note.insights) return;
    clearTimeout(checking);
    checking = setTimeout(async () => {
      const next = await attempt(() => api.note(note.id));
      if (!next || signal.aborted || next.insights?.outdated === note.insights?.outdated) return;
      note.insights = next.insights;
      insights.render();
    }, 400);
  }

  const room = () => setRoom((focused(note) ?? dominant(note))?.color ?? null);

  function applySpeakers(speakers) {
    const recolored = speakers.some((next) => {
      const now = note.speakers.find((speaker) => speaker.id === next.id);
      return now && (now.color !== next.color || now.label !== next.label);
    });
    note.speakers = speakers;
    voices.render();
    if (recolored) text.refresh();
    else text.reset();
    deck?.refresh();
    deck?.setVoice(focused(note)?.color ?? dominant(note)?.color);
    room();
    checkInsights();
  }

  function replace(next) {
    Object.assign(note, next);
    voices.render();
    text.refresh();
    deck?.refresh();
    insights.render();
    room();
  }

  function reassign(next, ids) {
    replace(next);
    for (const id of ids) if (text.part(id)) text.flash(id);
  }

  function sync(next) {
    const state = ({ segments, speakers, insights: summary }) => JSON.stringify([segments, speakers, summary]);
    if (state(next) !== state(note)) replace(next);
  }

  function visit(id, start, options) {
    if (body.dataset.tab === 'overview') tabs.querySelector('[value="transcript"]').click();
    const segment = text.expose(id, start);
    if (!segment) return;
    deck?.audio.seek(segment.id === id ? segment.start : start);
    text.activate(segment);
    text.reveal(text.part(segment.id), { ...options, force: true });
    text.flash(segment.id);
  }

  function jump(query) {
    if (query.s !== undefined || query.t !== undefined) visit(Number(query.s), Number(query.t), { smooth: false });
  }

  on('insights.ready', ({ note_id: id, insights: result }) => {
    if (id !== note.id) return;
    note.insights = result;
    insights.render({ animate: true });
  }, signal);
  on('insights.failed', ({ note_id: id, code }) => {
    if (id !== note.id) return;
    insights.render();
    toast(faultText(code, 'insightsFailed'), { kind: 'error' });
  }, signal);
  store.watch(['models'], placeInsights, { signal, now: false });

  const released = () => {
    if (deck?.audio.playing && deck.following) deck.setFollow(false);
  };
  scroller.addEventListener('wheel', released, { signal, passive: true });
  scroller.addEventListener('touchmove', released, { signal, passive: true });
  text.element.addEventListener(
    'dblclick',
    (event) => {
      const part = event.target.closest('.segment');
      if (part && !event.target.closest('button')) edits.edit(text.segment(Number(part.dataset.id)));
    },
    { signal },
  );

  room();
  deck?.setVoice(dominant(note)?.color);

  const turnTo = (direction) => {
    const segment = text.neighbour(direction);
    if (!segment) return;
    deck?.audio.seek(segment.start);
    text.activate(segment);
    text.reveal(text.active?.turn, { force: true });
  };
  const ranked = () => [...note.speakers].sort((a, b) => b.seconds - a.seconds);
  const keys = {
    ArrowDown: () => turnTo(1),
    ArrowUp: () => turnTo(-1),
    e: () => {
      const segment = text.active?.segment ?? text.shownSegments()[0];
      if (segment) edits.edit(segment);
    },
    0: voices.showAll,
    ...Object.fromEntries(Array.from({ length: 8 }, (_, index) => [String(index + 1), () => ranked()[index] && voices.focus(ranked()[index])])),
    ...(deck && {
      ' ': () => deck.audio.toggle(),
      ArrowLeft: () => deck.audio.seek(deck.audio.time - 5),
      ArrowRight: () => deck.audio.seek(deck.audio.time + 5),
      f: () => deck.setFollow(!deck.following),
      '<': () => deck.stepSpeed(-1),
      '>': () => deck.stepSpeed(1),
    }),
  };

  return {
    content: [body],
    deck: deck?.element,
    keys,
    jump,
    sync,
    entered() {
      jump(route.query);
      if (route.query.play) deck?.audio.play();
    },
    bloom() {
      if (deck) play(deck.element, [{ opacity: 0, transform: 'translateY(40px)' }, { opacity: 1, transform: 'none' }], { duration: 520 });
    },
  };
}
