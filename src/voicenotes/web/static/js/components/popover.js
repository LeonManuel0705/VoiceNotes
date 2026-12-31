import { h } from '../dom.js';
import { release } from '../hold.js';
import { play } from '../motion.js';

let open = null;

const focusable = 'button:not(:disabled), input:not(:disabled), select, a[href], [tabindex="0"]';

function place(panel, anchor) {
  if (matchMedia('(max-width: 640px)').matches) {
    panel.dataset.sheet = '';
    return;
  }
  const box = anchor.getBoundingClientRect();
  const width = panel.offsetWidth;
  const height = panel.offsetHeight;
  const gap = 8;
  const edge = 12;
  const below = box.bottom + gap + height <= innerHeight - edge;
  const above = !below && box.top - gap - height >= edge;
  const top = below ? box.bottom + gap : above ? box.top - gap - height : Math.max(edge, innerHeight - edge - height);
  const alignRight = box.left + width > innerWidth - edge;
  const left = alignRight ? Math.max(edge, box.right - width) : box.left;
  panel.style.setProperty('left', `${left}px`);
  panel.style.setProperty('top', `${top}px`);
  panel.style.setProperty('transform-origin', `${alignRight ? 'right' : 'left'} ${above ? 'bottom' : 'top'}`);
}

function scrollsInside(panel, { target, ctrlKey }) {
  const list = target.closest?.('.scroll');
  return ctrlKey || (list && panel.contains(list) && list.scrollHeight > list.clientHeight);
}

export function closePopover({ restore = true, discard = false } = {}) {
  if (!open) return;
  const { panel, anchor, controller, onclose } = open;
  open = null;
  controller.abort();
  anchor.setAttribute('aria-expanded', 'false');
  if (restore && anchor.isConnected) anchor.focus({ preventScroll: true });
  panel.dataset.closing = '';
  onclose?.({ discard });
  release();
  const sheet = 'sheet' in panel.dataset;
  play(panel, [{ opacity: 1 }, { opacity: 0, transform: sheet ? 'translateY(40px)' : 'scale(0.96)' }], {
    duration: 130,
    easing: 'ease-in',
    fill: 'forwards',
  }).finished.finally(() => panel.remove());
}

export function openPopover(anchor, content, { role = 'dialog', label, onclose, focus = true, enterCloses = false } = {}) {
  const again = open?.anchor === anchor;
  closePopover({ restore: false });
  if (again) {
    anchor.focus({ preventScroll: true });
    return null;
  }
  const controller = new AbortController();
  const { signal } = controller;
  const panel = h('div', { class: 'popover', role, 'aria-label': label, popover: 'manual', tabindex: '-1' }, content);
  document.body.append(panel);
  panel.showPopover?.();
  place(panel, anchor);
  anchor.setAttribute('aria-expanded', 'true');
  open = { panel, anchor, controller, onclose };
  const sheet = 'sheet' in panel.dataset;
  play(panel, [{ opacity: 0, transform: sheet ? 'translateY(60%)' : 'scale(0.9) translateY(-6px)' }, { opacity: 1, transform: 'none' }], { duration: 340 });

  addEventListener(
    'pointerdown',
    (event) => {
      if (!panel.contains(event.target) && !anchor.contains(event.target)) closePopover({ restore: false });
    },
    { signal, capture: true },
  );
  addEventListener('wheel', (event) => scrollsInside(panel, event) || event.preventDefault(), { signal, passive: false });
  addEventListener('hashchange', () => closePopover({ restore: false }), { signal });
  addEventListener('resize', () => closePopover({ restore: false }), { signal });
  panel.addEventListener(
    'keydown',
    (event) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        event.stopPropagation();
        closePopover({ discard: true });
      }
      if (event.key === 'Enter' && enterCloses && !event.target.closest('button')) {
        event.preventDefault();
        closePopover();
      }
      if (event.key === 'Tab' && role !== 'menu') {
        const list = [...panel.querySelectorAll(focusable)].filter((element) => element.offsetParent);
        const edge = event.shiftKey ? list[0] : list.at(-1);
        if (document.activeElement === edge) {
          event.preventDefault();
          (event.shiftKey ? list.at(-1) : list[0]).focus();
        }
      }
    },
    { signal },
  );
  if (focus) {
    const field = panel.querySelector('[data-autofocus]');
    (field ?? panel.querySelector(focusable) ?? panel).focus({ preventScroll: true });
    field?.select();
  }
  return panel;
}
