import { startRecording } from './actions.js';
import { openDialog } from './components/ask.js';
import { h, isTyping } from './dom.js';
import { t } from './i18n.js';
import { go, paths } from './router.js';

const groups = [
  [['/'], 'keySearch'],
  [['⇧', 'R'], 'keyRecord'],
  [['Space'], 'keyPlay'],
  [['←', '→'], 'keySkip'],
  [['↑', '↓'], 'keyTurn'],
  [['1 … 8'], 'keyVoice'],
  [['0'], 'keyAll'],
  [['F'], 'keyFollow'],
  [['E'], 'keyEdit'],
  [['<', '>'], 'keySpeed'],
  [['?'], 'keyHelp'],
];

export function showShortcuts() {
  if (document.querySelector('dialog.shortcuts')) return;
  openDialog(
    'shortcuts',
    t('shortcuts'),
    h('dl', {}, groups.map(([keys, name]) => h('div', {}, h('dt', {}, t(name)), h('dd', {}, keys.map((key) => h('kbd', {}, key)))))),
  );
}

const common = {
  R: startRecording,
  '?': showShortcuts,
};

const INPUT_METHOD_KEY = 229;
const belongsToInputMethod = (event) => event.isComposing || event.keyCode === INPUT_METHOD_KEY;

const TYPING_GOES_ON = 1200;
const oneCharacter = (key) => key.length === 1;

function watchTyping() {
  let last = -TYPING_GOES_ON;
  addEventListener(
    'keydown',
    ({ target, key }) => {
      if (isTyping(target)) last = oneCharacter(key) || key === 'Backspace' ? performance.now() : -TYPING_GOES_ON;
    },
    true,
  );
  addEventListener('pointerdown', () => { last = -TYPING_GOES_ON; }, true);
  return () => {
    const now = performance.now();
    const goesOn = now - last < TYPING_GOES_ON;
    if (goesOn) last = now;
    return goesOn;
  };
}

export function listenKeys(currentView) {
  const stillTyping = watchTyping();
  addEventListener('keydown', (event) => belongsToInputMethod(event) && event.stopImmediatePropagation(), true);
  addEventListener('keydown', (event) => {
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) {
      if ((event.metaKey || event.ctrlKey) && event.key === 'k') {
        event.preventDefault();
        focusSearch(currentView);
      }
      return;
    }
    if (isTyping(event.target) || document.querySelector('dialog[open], .popover:not([data-closing])')) return;
    if (oneCharacter(event.key) && stillTyping()) {
      event.preventDefault();
      return;
    }
    if (event.key === '/') {
      event.preventDefault();
      focusSearch(currentView);
      return;
    }
    const plain = oneCharacter(event.key) ? event.key.toLowerCase() : event.key;
    const key = plain === 'r' && event.shiftKey ? 'R' : plain;
    if (key === ' ' && event.target.matches?.('button:focus-visible, a:focus-visible')) return;
    const action = currentView()?.keys?.[key] ?? common[key];
    if (!action || (event.repeat && key === ' ')) return;
    event.preventDefault();
    action(event);
  });
}

function focusSearch(currentView) {
  const search = currentView()?.keys?.['/'];
  if (search) {
    search();
    return;
  }
  go(paths.library);
  const wait = setInterval(() => {
    const input = document.querySelector('.search-input');
    if (!input) return;
    clearInterval(wait);
    input.focus();
  }, 40);
  setTimeout(() => clearInterval(wait), 2000);
}
