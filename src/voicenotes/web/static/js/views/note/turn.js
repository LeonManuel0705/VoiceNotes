import { iconButton } from '../../components/controls.js';
import { h, setData } from '../../dom.js';
import { clock, length, speakerName } from '../../format.js';
import { t } from '../../i18n.js';
import { marked } from '../../marks.js';

export function segmentElement(segment, { find, onrevert }) {
  const element = h('span', { class: 'segment', data: { id: segment.id, edited: segment.edited } }, h('span', { class: 'segment-text' }, find ? marked(segment.text, find) : segment.text));
  if (segment.edited && onrevert) {
    element.append(iconButton({ label: t('original'), glyph: 'arrow-counter-clockwise', size: 12, kind: 'inline', onclick: () => onrevert(segment) }));
  }
  return element;
}

export function hydrate(element, segment) {
  if ('words' in element.dataset || !segment.words.length) return;
  const text = element.querySelector('.segment-text');
  if (text.isContentEditable || text.querySelector('mark')) return;
  text.replaceChildren(
    ...segment.words.flatMap(([, , word], index) => [index ? ' ' : '', h('span', { class: 'word', data: { index: String(index) } }, word.trim())]),
  );
  setData(element, 'words', true);
}

export function turnElement(turn, speaker, { find, onmenu, onrevert }) {
  const name = speakerName(speaker);
  const time = h('button', { type: 'button', class: 'turn-time', 'aria-label': t('playFrom', { time: clock(turn.start) }), data: { start: turn.start } }, clock(turn.start));
  const more =
    onmenu &&
    iconButton({
      label: t('turnActions', { name, time: clock(turn.start) }),
      glyph: 'dots-three',
      size: 16,
      'aria-haspopup': 'menu',
      onclick: () => onmenu(turn, more),
    });
  return h(
    'section',
    { class: 'turn', data: { key: turn.key, voice: speaker?.color, continued: turn.continued }, 'aria-label': `${name}, ${clock(turn.start)}` },
    time,
    h('span', { class: 'turn-rail' }, h('i')),
    h(
      'div',
      { class: 'turn-body' },
      h('h3', { class: 'turn-name' }, name),
      h('p', { class: 'turn-text' }, turn.segments.flatMap((segment) => [segmentElement(segment, { find, onrevert }), ' '])),
    ),
    more,
  );
}

export function foldElement(turns, speakers, onopen) {
  const seconds = turns.reduce((sum, turn) => sum + turn.end - turn.start, 0);
  const names = [...new Set(turns.map((turn) => speakerName(speakers.get(turn.speakerId))))].join(', ');
  return h(
    'button',
    { type: 'button', class: 'fold', data: { key: `fold-${turns[0].key}` }, 'aria-label': t('folded', { names, time: length(seconds) }), title: names, onclick: onopen },
    turns.slice(0, 24).map((turn) => h('i', { data: { voice: speakers.get(turn.speakerId)?.color }, style: { '--w': `${Math.round(6 + Math.sqrt(turn.end - turn.start) * 9)}px` } })),
    h('span', { class: 'fold-time' }, length(seconds)),
  );
}
