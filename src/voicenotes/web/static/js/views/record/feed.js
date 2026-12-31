import { bars, iconButton, setBars } from '../../components/controls.js';
import { h, setData } from '../../dom.js';
import { on } from '../../events.js';
import { speakerName } from '../../format.js';
import { t } from '../../i18n.js';
import { live, recentLoudness, speakerOf } from '../../live.js';
import { play } from '../../motion.js';

const VISIBLE = 9;
const RISE = [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }];

export function feed({ signal }) {
  const list = h('div', { class: 'feed-list' });
  const latest = iconButton({ label: t('latest'), glyph: 'arrow-down', kind: 'stage', hidden: true, onclick: () => {
    const from = scroller.scrollTop;
    scroller.focus({ preventScroll: true });
    stick(true);
    toEnd();
    glide(Math.min(scroller.scrollTop - from, scroller.clientHeight));
  } });
  const hint = h('p', { class: 'feed-hint' }, t('waiting'));
  const scroller = h('div', { class: 'feed-scroll scroll', role: 'log', 'aria-live': 'off', tabindex: '0', 'aria-label': t('transcript') }, list);
  const element = h('div', { class: 'feed' }, scroller, latest);
  const pulse = bars([0.02, 0.02, 0.02], 'draft-pulse');
  const draft = h('span', { class: 'draft', 'aria-hidden': 'true' });
  const sentences = new Map();
  let turns = [];
  let words = [];
  let stuck = true;
  let touched = false;
  let last = 0;
  let tall = 0;

  function stick(on) {
    if (stuck === on) return;
    stuck = on;
    latest.hidden = on;
    setData(element, 'reading', !on);
  }

  scroller.addEventListener('scroll', () => {
    const { scrollTop, scrollHeight, clientHeight } = scroller;
    const gap = scrollHeight - scrollTop - clientHeight;
    if (scrollTop >= last && gap < 4) stick(true);
    else if (scrollTop < last && gap >= 4) stick(false);
    last = scrollTop;
  }, { signal, passive: true });
  scroller.addEventListener('wheel', ({ deltaY }) => {
    if (deltaY < 0 && scroller.scrollTop > 0) stick(false);
  }, { signal, passive: true });
  scroller.addEventListener('touchstart', () => { touched = true; }, { signal, passive: true });
  for (const name of ['touchend', 'touchcancel']) scroller.addEventListener(name, () => { touched = false; }, { signal, passive: true });

  function toEnd() {
    scroller.scrollTop = scroller.scrollHeight;
    last = scroller.scrollTop;
  }

  function glide(distance) {
    for (const turn of turns.slice(-VISIBLE)) play(turn.element, [{ transform: `translateY(${distance}px)` }, { transform: 'none' }], { duration: 480 });
  }

  function settle({ quiet = false } = {}) {
    const grown = list.offsetHeight - tall;
    tall = list.offsetHeight;
    if (!stuck || touched) return;
    toEnd();
    if (grown && !quiet) glide(Math.min(grown, scroller.clientHeight));
  }

  function newTurn(speaker) {
    const name = h('h3', { class: 'feed-name' });
    const text = h('p', { class: 'feed-text' });
    const turn = { key: speaker?.key ?? null, element: h('section', { class: 'feed-turn' }, name, text), name, text };
    turns.push(turn);
    list.append(turn.element);
    return turn;
  }

  function label(turn) {
    const speaker = live.speakers.get(turn.key);
    const name = speaker ? speakerName(speaker) : '';
    if (turn.name.textContent !== name) turn.name.textContent = name;
    setData(turn.element, 'voice', speaker ? speaker.color : null);
  }

  function arrange({ quiet = false } = {}) {
    hint.remove();
    let at = -1;
    let previous = null;
    for (const segment of live.segments) {
      const speaker = speakerOf(segment);
      const key = speaker?.key ?? previous;
      if (at < 0 || (key !== turns[at].key && turns[at].key !== null)) {
        at += 1;
        const fresh = !turns[at];
        const turn = turns[at] ?? newTurn(speaker);
        turn.key = key;
        if (fresh && !quiet) play(turn.element, RISE);
      } else if (turns[at].key === null) turns[at].key = key;
      previous = key;
      let sentence = sentences.get(segment.key);
      if (!sentence) {
        sentence = h('span', { class: 'sentence' });
        sentences.set(segment.key, sentence);
      }
      if (sentence.textContent !== `${segment.text} `) sentence.textContent = `${segment.text} `;
      const known = Boolean(speaker);
      if (known && !('known' in sentence.dataset)) {
        setData(sentence, 'known', true);
        if (!quiet) play(sentence, [{ opacity: 0.68 }, { opacity: 1 }], { duration: 420, easing: 'ease-out' });
      }
      if (sentence.parentElement !== turns[at].text) turns[at].text.append(sentence);
    }
    for (const turn of turns.splice(at + 1)) turn.element.remove();
    turns.forEach(label);
    placeDraft({ quiet });
  }

  function placeDraft({ quiet = false } = {}) {
    const text = live.draft?.text ?? '';
    const next = text.split(' ').filter(Boolean);
    if (!turns.length && !next.length) {
      if (!hint.isConnected) list.append(hint);
      return;
    }
    hint.remove();
    const home = (turns.at(-1) ?? newTurn(null)).text;
    if (draft.parentElement !== home || home.lastChild !== pulse) home.append(draft, pulse);
    let same = 0;
    while (same < next.length && words[same] === next[same]) same += 1;
    while (draft.children.length > same) draft.lastElementChild.remove();
    for (const word of next.slice(same)) {
      const span = h('span', { class: 'draft-word' }, `${word} `);
      draft.append(span);
      play(span, RISE, { duration: 320 });
    }
    words = next;
    settle({ quiet });
  }

  on('live.segment', () => arrange(), signal);
  on('live.draft', () => placeDraft(), signal);
  on('live.level', () => setBars(pulse, recentLoudness(3)), signal);

  if (live.segments.length) arrange({ quiet: true });
  else placeDraft();
  const observer = new ResizeObserver(() => settle({ quiet: true }));
  observer.observe(scroller);
  observer.observe(list);
  signal.addEventListener('abort', () => observer.disconnect());
  return element;
}
