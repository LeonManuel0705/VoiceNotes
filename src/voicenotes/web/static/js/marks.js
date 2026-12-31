import { h } from './dom.js';

const SHORTEST_INSIDE = 3;
const LETTER = '[\\p{L}\\p{N}]';

function fold(text) {
  let letters = '';
  const places = [];
  for (let place = 0; place < text.length; place++) {
    const letter = /[ßẞ]/.test(text[place]) ? 'ss' : text[place].normalize('NFD')[0].toLowerCase();
    letters += letter;
    for (let count = letter.length; count > 0; count--) places.push(place);
  }
  return { letters, places };
}

function pattern(query) {
  const words = fold(query.normalize('NFC')).letters.match(new RegExp(`${LETTER}+`, 'gu')) ?? [];
  if (!words.length) return null;
  const parts = words.map((word, index) => {
    const plain = word.replace(/(?<![aeoq])([aou])e/g, '$1');
    const spellings = plain !== word && plain.length >= SHORTEST_INSIDE ? `(?:${word}|${plain})` : word;
    if (word.length >= SHORTEST_INSIDE) return spellings;
    return `(?<!${LETTER})${spellings}${index < words.length - 1 ? `(?!${LETTER})` : ''}`;
  });
  return new RegExp(parts.join('|'), 'gu');
}

function hits(text, query) {
  const wanted = pattern(query);
  if (!wanted) return [];
  const { letters, places } = fold(text);
  return [...letters.matchAll(wanted)].map(({ 0: hit, index }) => [places[index], places[index + hit.length - 1] + 1]);
}

export function marked(text, query) {
  const parts = [];
  let end = 0;
  for (const [from, to] of hits(text, query)) {
    if (from < end) continue;
    parts.push(text.slice(end, from), h('mark', {}, text.slice(from, to)));
    end = to;
  }
  return [...parts, text.slice(end)];
}

export function excerpt(text, query, limit = 150) {
  if (text.length <= limit) return text;
  const at = hits(text, query)[0]?.[0] ?? 0;
  const start = Math.max(0, Math.min(at - 50, text.length - limit));
  return `${start > 0 ? '… ' : ''}${text.slice(start, start + limit)}${start + limit < text.length ? ' …' : ''}`;
}
