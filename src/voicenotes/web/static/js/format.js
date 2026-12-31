import { language, t } from './i18n.js';

const pad = (value) => String(value).padStart(2, '0');

export function clock(seconds) {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  return hours ? `${hours}:${pad(minutes)}:${pad(total % 60)}` : `${minutes}:${pad(total % 60)}`;
}

export function length(seconds) {
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  return `${Math.floor(minutes / 60)} h ${pad(minutes % 60)}`;
}

export function size(megabytes) {
  const gigabytes = megabytes >= 1000;
  const value = gigabytes ? megabytes / 1000 : megabytes;
  const digits = gigabytes ? 1 : 0;
  return `${value.toLocaleString(language(), { minimumFractionDigits: digits, maximumFractionDigits: digits })} ${gigabytes ? 'GB' : 'MB'}`;
}

const dayStart = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate());
const daysAgo = (iso) => Math.round((dayStart(new Date()) - dayStart(new Date(iso))) / 86400000);
const format = (iso, options) => new Intl.DateTimeFormat(language(), options).format(new Date(iso));
const sameYear = (iso) => new Date(iso).getFullYear() === new Date().getFullYear();

export const time = (iso) => format(iso, { hour: 'numeric', minute: '2-digit' });

export function day(iso) {
  const ago = daysAgo(iso);
  if (ago === 0) return t('today');
  if (ago === 1) return t('yesterday');
  return format(iso, { weekday: 'short', day: 'numeric', month: 'short', ...(sameYear(iso) ? {} : { year: 'numeric' }) });
}

const weekday = () => (new Date().getDay() + 6) % 7;

export function group(iso) {
  const ago = daysAgo(iso);
  if (ago === 0) return t('today');
  if (ago === 1) return t('yesterday');
  if (ago <= weekday()) return t('thisWeek');
  return format(iso, { month: 'long', ...(sameYear(iso) ? {} : { year: 'numeric' }) });
}

export function share(part, whole) {
  if (!whole) return '';
  const value = part / whole;
  const text = (number) => number.toLocaleString(language(), { style: 'percent' });
  return value > 0 && value < 0.005 ? `< ${text(0.01)}` : text(value);
}

const HOPELESS = ['damaged', 'too_long'];

export const canRetry = (note) => note.has_audio && !HOPELESS.includes(note.error_code);
export const timed = (note) => note.source !== 'legacy';

export const speakerName = (speaker) => speaker?.label || (speaker ? t('voice', { number: speaker.position }) : t('unknownVoice'));
