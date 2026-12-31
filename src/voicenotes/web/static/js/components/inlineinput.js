import { h } from '../dom.js';
import { release } from '../hold.js';

export function inlineInput({ value = '', label, placeholder = label, onsave, oncancel, className = '' }) {
  let done = false;
  const finish = (save) => {
    if (done) return;
    done = true;
    const text = input.value.trim();
    if (save && text && text !== value) onsave(text);
    else oncancel?.();
    release();
  };
  const input = h('input', {
    class: `inline-input ${className}`,
    value,
    placeholder,
    'aria-label': label,
    autocomplete: 'off',
    spellcheck: 'false',
    onblur: () => finish(true),
    onkeydown: (event) => {
      event.stopPropagation();
      if (event.key !== 'Enter' && event.key !== 'Escape') return;
      event.preventDefault();
      finish(event.key === 'Enter');
    },
  });
  queueMicrotask(() => {
    input.focus();
    input.select();
  });
  return input;
}
