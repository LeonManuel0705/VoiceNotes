import { h, s, setData } from '../dom.js';
import { icon } from '../icons.js';

export function button({ label, glyph, kind = 'plain', onclick, title, disabled, data, ...rest }) {
  return h(
    'button',
    { type: 'button', class: `button button-${kind}`, onclick, title, disabled, data, ...rest },
    glyph && icon(glyph, 17),
    label && h('span', { class: 'button-label' }, label),
  );
}

export function iconButton({ label, glyph, size = 18, onclick, kind = 'ghost', pressed, shortcut, ...rest }) {
  return h(
    'button',
    {
      type: 'button',
      class: `icon-button icon-button-${kind}`,
      'aria-label': label,
      title: shortcut ? `${label} (${shortcut})` : label,
      'aria-pressed': pressed === undefined ? undefined : String(pressed),
      onclick,
      ...rest,
    },
    icon(glyph, size),
  );
}

export function toggle({ label, checked, onchange }) {
  const input = h('input', { type: 'checkbox', role: 'switch', class: 'switch-input', checked, onchange: () => onchange(input.checked) });
  return h('label', { class: 'switch' }, h('span', { class: 'switch-label' }, label), input, h('span', { class: 'switch-track' }, h('span', { class: 'switch-knob' })));
}

export function select({ label, value, options, onchange }) {
  const input = h(
    'select',
    { class: 'select-input', onchange: () => onchange(input.value) },
    options.map(([key, text]) => h('option', { value: key }, text)),
  );
  input.value = value;
  return h('label', { class: 'select' }, h('span', { class: 'select-label' }, label), h('span', { class: 'select-box' }, input, icon('caret-up-down', 13)));
}

let groups = 0;

export function segmented({ label, value, options, onchange }) {
  const name = `segmented-${++groups}`;
  const thumb = h('span', { class: 'segmented-thumb' });
  const place = () => {
    const active = root.querySelector('input:checked')?.parentElement;
    if (!active || !root.isConnected) return;
    thumb.style.setProperty('--x', `${active.offsetLeft}px`);
    thumb.style.setProperty('--w', `${active.offsetWidth}px`);
    setData(root, 'placed', true);
  };
  const root = h(
    'span',
    { class: 'segmented', role: 'radiogroup', 'aria-label': label },
    thumb,
    options.map(([key, text, glyph]) =>
      h(
        'label',
        { class: 'segmented-option' },
        h('input', {
          type: 'radio',
          name,
          value: key,
          checked: key === value,
          class: 'segmented-input',
          onchange: () => {
            place();
            onchange(key);
          },
        }),
        glyph && icon(glyph, 15),
        h('span', {}, text),
      ),
    ),
  );
  new ResizeObserver(place).observe(root);
  return root;
}

const upright = (height, index) => `M${index + 0.5} ${50 - height * 50}V${50 + height * 50}`;

export function bars(heights, extra = '') {
  return s(
    'svg',
    { class: `bars ${extra}`, viewBox: `0 0 ${heights.length} 100`, preserveAspectRatio: 'none', 'aria-hidden': 'true' },
    ...heights.map((height, index) => s('path', { d: upright(height, index), 'vector-effect': 'non-scaling-stroke' })),
  );
}

export function setBars(element, heights) {
  heights.forEach((height, index) => element.children[index].setAttribute('d', upright(height, index)));
}

export const voiceBars = () => h('span', { class: 'voice-bars', 'aria-hidden': 'true' }, h('i'), h('i'), h('i'));
