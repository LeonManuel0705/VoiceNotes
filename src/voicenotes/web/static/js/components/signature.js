import { s } from '../dom.js';
import { foldedVoices } from '../folded.js';

const HEIGHT = 100;

export function spread(levels) {
  const spoken = levels.filter((level) => level > 0.08).sort((a, b) => a - b);
  if (spoken.length < 4) return (level) => level;
  const low = spoken[Math.floor(spoken.length * 0.04)];
  const high = spoken.at(-1);
  if (high - low < 0.02) return (level) => level;
  return (level) => (level <= 0.08 ? level : 0.24 + 0.76 * Math.max(0, (level - low) / (high - low)) ** 1.15);
}

export function signature(note, { slices = note.signature.length, className = '' } = {}) {
  const source = note.signature.length ? note.signature : Array.from({ length: 72 }, () => [null, 0.05]);
  const count = Math.min(slices || source.length, source.length);
  const step = source.length / count;
  const colors = new Map(note.speakers.map((speaker) => [speaker.id, speaker]));
  const lines = new Map();
  const stretch = spread(source.map(([, level]) => level));
  for (let index = 0; index < count; index++) {
    const part = source.slice(Math.floor(index * step), Math.max(Math.floor((index + 1) * step), Math.floor(index * step) + 1));
    const [id, level] = part.reduce((best, slice) => (slice[1] > best[1] ? slice : best), part[0]);
    const half = Math.max(1, stretch(level) * 47);
    const x = index + 0.5;
    lines.set(id, `${lines.get(id) ?? ''}M${x} ${(50 - half).toFixed(1)}V${(50 + half).toFixed(1)}`);
  }
  const svg = s('svg', {
    class: `signature ${className}`,
    viewBox: `0 0 ${count} ${HEIGHT}`,
    preserveAspectRatio: 'none',
    'aria-hidden': 'true',
  });
  const folded = foldedVoices(note);
  for (const [id, path] of lines) {
    const line = s('path', { d: path, 'vector-effect': 'non-scaling-stroke', class: 'signature-voice' });
    const speaker = colors.get(id);
    if (speaker) {
      line.dataset.voice = speaker.color;
      line.dataset.speaker = speaker.id;
    }
    if (folded(id)) line.dataset.hidden = '';
    svg.append(line);
  }
  return svg;
}

export function dominant(note) {
  const visible = note.speakers.filter((speaker) => !speaker.hidden);
  return visible.reduce((most, speaker) => (!most || speaker.seconds > most.seconds ? speaker : most), null);
}
