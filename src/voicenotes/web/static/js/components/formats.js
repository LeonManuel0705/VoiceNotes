import { t } from '../i18n.js';

const formats = [
  ['docx', 'Word', 'file-doc'],
  ['pdf', 'PDF', 'file-pdf'],
  ['md', 'Markdown', 'file-md'],
  ['txt', 'text', 'file-txt'],
  ['srt', 'subtitles', 'closed-captioning', 'SRT'],
  ['vtt', 'subtitles', 'closed-captioning', 'VTT'],
  ['json', 'JSON', 'brackets-curly'],
];

export const formatEntries = (urlFor, { timed = true } = {}) =>
  formats
    .filter(([, name]) => timed || name !== 'subtitles')
    .map(([format, name, glyph, hint]) => ({ format, label: /^[a-z]/.test(name) ? t(name) : name, glyph, hint, href: urlFor(format) }));
