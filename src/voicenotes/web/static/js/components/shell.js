import { h, setData } from '../dom.js';
import { t } from '../i18n.js';
import { icon } from '../icons.js';
import { parse, paths } from '../router.js';
import { store } from '../store.js';
import { bars } from './controls.js';
import { dropTarget, folderTree, tagList } from './folders.js';
import { openPopover } from './popover.js';
import { recordButton } from './recordbutton.js';

function navLink(path, glyph, label) {
  return h('a', { class: 'nav-item', href: `#${path}`, data: { path } }, icon(glyph, 18), h('span', { class: 'clip' }, label));
}

const brandMark = () => bars([0.3, 0.72, 1, 0.58, 0.24], 'brand-mark');

export function sidebar() {
  const all = navLink(paths.library, 'notebook', t('allNotes'));
  dropTarget(all, null);
  return h(
    'nav',
    { class: 'sidebar', 'aria-label': t('mainNavigation') },
    h('a', { class: 'brand', href: '#/' }, brandMark(), h('span', {}, 'VoiceNotes')),
    recordButton(),
    h('div', { class: 'sidebar-scroll scroll' }, h('div', { class: 'nav-list' }, all), folderTree(), tagList()),
    h(
      'div',
      { class: 'nav-list sidebar-end' },
      navLink(paths.voices, 'user-sound', t('voices')),
      navLink(paths.settings, 'gear-six', t('settings')),
    ),
  );
}

export function tabbar() {
  const tab = (path, glyph, label) => h('a', { class: 'tab', href: `#${path}`, data: { path } }, icon(glyph, 22), h('span', {}, label));
  const openFolders = () => {
    const controller = new AbortController();
    openPopover(folders, h('div', { class: 'folder-sheet scroll' }, folderTree(controller), tagList(controller)), {
      label: t('folders'),
      onclose: () => controller.abort(),
    });
    markCurrent();
  };
  const folders = h(
    'button',
    { type: 'button', class: 'tab', 'aria-haspopup': 'dialog', data: { path: '/folder' }, onclick: openFolders },
    icon('folder', 22),
    h('span', {}, t('folders')),
  );
  addEventListener('folderedit', () => folders.offsetParent && folders.getAttribute('aria-expanded') !== 'true' && openFolders());
  return h(
    'nav',
    { class: 'tabbar', 'aria-label': t('mainNavigation') },
    tab(paths.library, 'notebook', t('notes')),
    folders,
    recordButton({ compact: true }),
    tab(paths.voices, 'user-sound', t('voices')),
    tab(paths.settings, 'gear-six', t('settings')),
  );
}

export function markCurrent() {
  const { path } = parse();
  for (const link of document.querySelectorAll('[data-path]')) {
    const exact = link.dataset.path === path;
    const group = link.dataset.path === '/folder' && /^\/(folder|tag)\//.test(path);
    if (exact || group) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
}

export function offlineBar() {
  const bar = h('div', { class: 'offline', role: 'alert' });
  store.watch(['online'], ({ online }) => {
    setData(bar, 'on', !online);
    bar.textContent = online ? '' : t('offline');
  });
  return bar;
}
