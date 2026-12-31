import { h } from '../dom.js';
import { icon } from '../icons.js';
import { closePopover, openPopover } from './popover.js';

const step = { ArrowDown: 1, ArrowUp: -1 };

function item(entry) {
  if (entry === '-') return h('div', { class: 'menu-line', role: 'separator' });
  if (entry.heading) return h('div', { class: 'menu-heading' }, entry.heading);
  const checkable = entry.checked !== undefined;
  const element = h(
    entry.href ? 'a' : 'button',
    {
      type: entry.href ? undefined : 'button',
      href: entry.href,
      download: entry.href ? '' : undefined,
      class: 'menu-item',
      role: checkable ? 'menuitemcheckbox' : 'menuitem',
      'aria-checked': checkable ? String(entry.checked) : undefined,
      tabindex: '-1',
      data: { voice: entry.voice, danger: entry.danger, indent: entry.indent },
      onclick: () => {
        if (entry.stay) {
          entry.select(element);
          return;
        }
        closePopover();
        entry.select?.();
      },
    },
    entry.voice !== undefined && h('span', { class: 'voice-dot' }),
    entry.glyph && icon(entry.glyph, 17),
    h('span', { class: 'menu-text clip' }, entry.label),
    entry.hint && h('span', { class: 'menu-hint' }, entry.hint),
    checkable && h('span', { class: 'menu-check' }, icon('check', 14)),
  );
  return element;
}

export function openMenu(anchor, entries, label) {
  const list = h('div', { class: 'menu scroll' }, entries.filter(Boolean).map(item));
  const panel = openPopover(anchor, list, { role: 'menu', label });
  if (!panel) return;
  const items = [...list.querySelectorAll('.menu-item')];
  items[0]?.focus({ preventScroll: true });
  panel.addEventListener('keydown', (event) => {
    const at = items.indexOf(document.activeElement);
    if (event.key in step) items[(at + step[event.key] + items.length) % items.length].focus();
    else if (event.key === 'Home') items[0].focus();
    else if (event.key === 'End') items.at(-1).focus();
    else if (event.key === 'Tab') closePopover();
    else if (event.key.length === 1 && event.key !== ' ' && !event.metaKey && !event.ctrlKey) {
      const order = [...items.slice(at + 1), ...items.slice(0, at + 1)];
      order.find((element) => element.textContent.toLowerCase().startsWith(event.key.toLowerCase()))?.focus();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  });
}
