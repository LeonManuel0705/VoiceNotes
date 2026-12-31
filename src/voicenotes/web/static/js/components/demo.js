import { h } from '../dom.js';
import { t } from '../i18n.js';
import { store } from '../store.js';

export const demoLine = (key = 'demoText') => store.get().demo && h('p', { class: 'demo-line' }, t(key));

export const showDemo = (on) => document.documentElement.toggleAttribute('data-demo', on);
