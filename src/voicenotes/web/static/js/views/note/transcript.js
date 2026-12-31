import { fill, h, setData } from '../../dom.js';
import { foldedVoices } from '../../folded.js';
import { timed } from '../../format.js';
import { calm, play } from '../../motion.js';
import { foldElement, hydrate, segmentElement, turnElement } from './turn.js';
import { groupTurns, segmentAt, wordAt } from './turns.js';
import { focused } from './voices.js';

const NEAR = 200;
const SAME_MOMENT = 0.03;
const RESIZE_IS_OVER = 100;

export function transcript(note, { signal, scroller, onseek, onmenu, onrevert, find }) {
  const element = h('div', { class: 'transcript', data: { plain: !timed(note) } });
  let turns = [];
  let shown = [];
  let peeked = new Set();
  let active = {};
  const segments = new Map();
  const elements = new Map();
  const blocks = new Map();
  const speakers = () => new Map(note.speakers.map((speaker) => [speaker.id, speaker]));

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        observer.unobserve(entry.target);
        for (const part of entry.target.querySelectorAll('.segment')) hydrate(part, segments.get(Number(part.dataset.id)));
      }
    },
    { root: scroller, rootMargin: '600px 0px' },
  );
  const resizes = new ResizeObserver(resized);
  let width = 0;
  let resizing;
  resizes.observe(scroller);
  signal.addEventListener('abort', () => {
    observer.disconnect();
    resizes.disconnect();
    clearTimeout(resizing);
  });

  function resized() {
    const before = width;
    width = scroller.clientWidth;
    if (!before || !width || before === width) return;
    clearTimeout(resizing);
    resizing = setTimeout(forgetOldHeights, RESIZE_IS_OVER);
  }

  function forgetOldHeights() {
    const near = nearby();
    const seen = [...element.children].filter((child) => near(child.getBoundingClientRect()));
    for (const child of seen) child.style.setProperty('content-visibility', 'visible');
    requestAnimationFrame(() => seen.forEach((child) => child.style.removeProperty('content-visibility')));
  }

  function nearby() {
    const frame = scroller.getBoundingClientRect();
    return (box) => box.bottom > frame.top - NEAR && box.top < frame.bottom + NEAR;
  }

  function block(turn, voices) {
    if (!blocks.has(turn.key)) {
      const section = turnElement(turn, voices.get(turn.speakerId), { find, onmenu, onrevert });
      for (const part of section.querySelectorAll('.segment')) elements.set(Number(part.dataset.id), part);
      observer.observe(section);
      blocks.set(turn.key, section);
    }
    return blocks.get(turn.key);
  }

  function arrange() {
    const voices = speakers();
    const folded = foldedVoices(note);
    const children = [];
    let run = [];
    const flush = () => {
      if (!run.length) return;
      const together = run;
      children.push(
        foldElement(together, voices, () => {
          for (const turn of together) peeked.add(turn.key);
          relayout();
        }),
      );
      run = [];
    };
    shown = [];
    for (const turn of turns) {
      if (folded(turn.speakerId) && !peeked.has(turn.key)) {
        run.push(turn);
        continue;
      }
      flush();
      shown.push(...turn.segments);
      const section = block(turn, voices);
      setData(section, 'opened', folded(turn.speakerId));
      children.push(section);
    }
    flush();
    fill(element, children);
    setData(element, 'solo', focused(note) !== null);
  }

  function relayout() {
    const frame = scroller.getBoundingClientRect();
    const near = nearby();
    const before = new Map([...element.children].map((child) => [child.dataset.key, { child, box: child.getBoundingClientRect() }]));
    const origin = element.getBoundingClientRect();
    arrange();
    const after = new Set([...element.children].map((child) => child.dataset.key));
    const anchor = [...before].find(([key, { box }]) => after.has(key) && box.bottom > frame.top + 80)?.[0];
    if (anchor) {
      const now = element.querySelector(`[data-key="${anchor}"]`).getBoundingClientRect().top;
      scroller.scrollTop += now - before.get(anchor).box.top;
    }
    const gone = [...before].filter(([key, { box }]) => !after.has(key) && near(box));
    const current = element.getBoundingClientRect();
    for (const [, { child, box }] of gone.slice(0, 30)) {
      const ghost = child.cloneNode(true);
      ghost.classList.add('ghost');
      ghost.setAttribute('aria-hidden', 'true');
      ghost.inert = true;
      ghost.style.setProperty('top', `${box.top - current.top}px`);
      ghost.style.setProperty('left', `${box.left - origin.left}px`);
      ghost.style.setProperty('width', `${box.width}px`);
      element.append(ghost);
      play(ghost, [{ opacity: 0.7 }, { opacity: 0 }], { duration: 130, easing: 'ease-out', fill: 'forwards' }).finished.finally(() => ghost.remove());
    }
    for (const child of element.querySelectorAll(':scope > :not(.ghost)')) {
      const box = child.getBoundingClientRect();
      const old = before.get(child.dataset.key)?.box;
      if (old && (near(box) || near(old))) {
        const delta = old.top - box.top;
        if (Math.abs(delta) > 1) play(child, [{ transform: `translateY(${delta}px)` }, { transform: 'none' }]);
      } else if (!old && near(box)) play(child, [{ opacity: 0, transform: 'scaleY(0.7)' }, { opacity: 1, transform: 'none' }], { delay: 60 });
    }
  }

  function rebuild() {
    turns = groupTurns(note);
    segments.clear();
    elements.clear();
    blocks.clear();
    observer.disconnect();
    active = {};
    for (const segment of note.segments) segments.set(segment.id, segment);
  }

  function clear() {
    active.word?.removeAttribute('data-now');
    active.turn?.removeAttribute('data-now');
    active = {};
  }

  function setTime(time) {
    const segment = timed(note) ? segmentAt(shown, time + SAME_MOMENT) : null;
    if (!segment || time < segment.start - 0.3) {
      clear();
      return null;
    }
    return activate(segment, time);
  }

  function activate(segment, time = segment.start) {
    const part = elements.get(segment.id);
    const turn = part.closest('.turn');
    hydrate(part, segment);
    const word = time <= segment.end + 0.4 ? part.querySelectorAll('.word')[wordAt(segment, time)] : null;
    if (turn !== active.turn) {
      active.turn?.removeAttribute('data-now');
      setData(turn, 'now', true);
    }
    if (word !== active.word) {
      active.word?.removeAttribute('data-now');
      if (word) setData(word, 'now', true);
    }
    const own = turns.find((other) => String(other.key) === turn.dataset.key);
    const share = Math.min(1, Math.max(0, (time - own.start) / (own.end - own.start || 1)));
    turn.querySelector('.turn-rail i').style.setProperty('transform', `scaleY(${share})`);
    active = { segment, turn, word };
    return active;
  }

  function reveal(target, { smooth = true, force = false } = {}) {
    if (!target) return;
    const frame = scroller.getBoundingClientRect();
    const distance = () => target.getBoundingClientRect().top - frame.top - frame.height * 0.3;
    const at = distance() / frame.height + 0.3;
    if (!force && at > 0.12 && at < 0.62) return;
    const gentle = smooth && !calm() && Math.abs(at) < 3;
    scroller.scrollBy({ top: distance(), behavior: gentle ? 'smooth' : 'instant' });
    if (!gentle) requestAnimationFrame(() => scroller.scrollBy({ top: distance(), behavior: 'instant' }));
  }

  function expose(id, time) {
    const segment = segments.get(id) ?? (Number.isFinite(time) ? segmentAt(note.segments, time) : null);
    if (!segment || shown.includes(segment)) return segment;
    peeked.add(turns.find((turn) => turn.segments.includes(segment)).key);
    relayout();
    return segment;
  }

  function flash(id) {
    const part = elements.get(id);
    part.removeAttribute('data-found');
    part.getBoundingClientRect();
    setData(part, 'found', true);
    part.addEventListener('animationend', () => setData(part, 'found', null), { once: true });
  }

  element.addEventListener('click', (event) => {
    if (event.target.closest('[contenteditable], .icon-button, .fold')) return;
    const time = event.target.closest('.turn-time');
    if (time) {
      onseek(Number(time.dataset.start), true);
      return;
    }
    const part = event.target.closest('.segment');
    if (!part || !getSelection().isCollapsed) return;
    const segment = segments.get(Number(part.dataset.id));
    const word = event.target.closest('.word');
    onseek(word ? segment.words[Number(word.dataset.index)][0] : segment.start);
  });

  rebuild();
  arrange();

  return {
    element,
    setTime,
    activate,
    reveal,
    expose,
    flash,
    relayout,
    get active() {
      return active;
    },
    turnOf: (segment) => turns.find((turn) => turn.segments.includes(segment)),
    segment: (id) => segments.get(id),
    part: (id) => elements.get(id),
    shownSegments: () => shown,
    reset() {
      peeked = new Set();
      relayout();
    },
    refresh() {
      rebuild();
      arrange();
    },
    neighbour(direction) {
      const now = active.turn ?? element.querySelector('.turn');
      let next = now;
      do next = direction > 0 ? next.nextElementSibling : next.previousElementSibling;
      while (next && !next.matches('.turn'));
      return next ? segments.get(Number(next.dataset.key)) : null;
    },
    replaceSegment(segment) {
      const old = elements.get(segment.id);
      if (!old) return;
      const next = segmentElement(segment, { onrevert });
      elements.set(segment.id, next);
      old.replaceWith(next);
      hydrate(next, segment);
    },
  };
}
