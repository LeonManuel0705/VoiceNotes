import { h } from '../dom.js';
import { faultText } from '../i18n.js';
import { icon } from '../icons.js';
import { leave, play, shift } from '../motion.js';

const region = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' });

export const mountToasts = (parent) => parent.append(region);

export function toast(text, { action, onaction, kind = 'plain', time = action ? 7000 : 3200 } = {}) {
  const close = async () => {
    clearTimeout(timer);
    if (!element.isConnected || element.dataset.leaving) return;
    element.dataset.leaving = 'true';
    await leave(element);
    shift([...region.children].filter((child) => child !== element), () => element.remove());
  };
  const element = h(
    'div',
    { class: 'toast', data: { kind } },
    kind === 'error' && icon('warning-circle', 18),
    h('span', { class: 'toast-text' }, text),
    action &&
      h(
        'button',
        {
          type: 'button',
          class: 'toast-action',
          onclick: () => {
            close();
            onaction();
          },
        },
        action,
      ),
  );
  while (region.children.length > 2) region.firstElementChild.remove();
  shift(region.children, () => region.append(element));
  play(element, [{ opacity: 0, transform: 'translateY(24px) scale(0.94)' }, { opacity: 1, transform: 'none' }]);
  let timer = setTimeout(close, time);
  element.addEventListener('pointerenter', () => clearTimeout(timer));
  element.addEventListener('pointerleave', () => {
    timer = setTimeout(close, 2500);
  });
  return close;
}

export function failure(error) {
  toast(faultText(error?.code), { kind: 'error', time: 5000 });
}

export async function attempt(task) {
  try {
    return await task();
  } catch (error) {
    if (!('status' in error)) throw error;
    failure(error);
    return undefined;
  }
}
