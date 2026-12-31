const IN_USE = '.library-list .inline-input, .segment-text[contenteditable], .popover:not([data-closing]), html[data-dragging]';
const AFTER_CLICK = 50;

const waiting = new Map();
let pressed = false;

const inUse = () => pressed || document.querySelector(IN_USE) !== null;

export function held(name, task) {
  if (!inUse()) return false;
  waiting.set(name, task);
  return true;
}

export function release() {
  if (!waiting.size) return;
  setTimeout(() => {
    if (inUse()) return;
    const tasks = [...waiting.values()];
    waiting.clear();
    for (const task of tasks) task();
  }, AFTER_CLICK);
}

function press(down) {
  pressed = down;
  if (!down) release();
}

export function watchHands() {
  addEventListener('pointerdown', (event) => press(event.button === 0), true);
  for (const name of ['pointerup', 'pointercancel', 'contextmenu']) addEventListener(name, () => press(false), true);
  addEventListener('blur', () => press(false));
  addEventListener('focusout', release, true);
  addEventListener('dragend', release, true);
}
