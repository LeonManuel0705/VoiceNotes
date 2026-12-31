import de from './locales/de.js';
import en from './locales/en.js';

const languages = { de, en };
let current = 'en';

const detect = () => (navigator.languages ?? [navigator.language]).map((tag) => tag.slice(0, 2)).find((tag) => tag in languages) ?? 'en';

export function useLanguage(setting) {
  const next = setting in languages ? setting : detect();
  const changed = next !== current;
  current = next;
  document.documentElement.lang = next;
  return changed;
}

export const language = () => current;

export function t(key, values = {}) {
  let text = languages[current][key];
  if (typeof text === 'object') text = text[new Intl.PluralRules(current).select(values.count)] ?? text.other;
  return text.replace(/\{(\w+)\}/g, (_, name) => values[name]);
}

export const noticeText = (notice) => (notice ? t(`notice_${notice.code}`, { device: notice.device }) : '');
export const brokeText = (code) => languages[current][`broke_${code}`] ?? t('broke_failed');
export const faultText = (code, fallback = 'error') => languages[current][`fault_${code}`] ?? t(fallback);

export const languageName = (code) => new Intl.DisplayNames([current], { type: 'language' }).of(code);
