import { saveSettings } from '../actions.js';
import { api } from '../api.js';
import { segmented, select, toggle } from '../components/controls.js';
import { demoLine } from '../components/demo.js';
import { modelRow, offered } from '../components/models.js';
import { attempt } from '../components/toast.js';
import { h } from '../dom.js';
import { language, languageName, t } from '../i18n.js';
import { icon } from '../icons.js';
import { showShortcuts } from '../keyboard.js';
import { enterAll } from '../motion.js';
import { paths } from '../router.js';
import { store } from '../store.js';

const first = ['de', 'en'];
const others = ['bg', 'cs', 'da', 'el', 'es', 'et', 'fi', 'fr', 'hr', 'hu', 'it', 'lt', 'lv', 'mt', 'nl', 'pl', 'pt', 'ro', 'ru', 'sk', 'sl', 'sv', 'uk'];
const named = (codes) => codes.map((code) => [code, languageName(code)]).sort((a, b) => a[1].localeCompare(b[1], language()));
const row = (label, control) => h('div', { class: 'setting' }, h('span', { class: 'setting-label' }, label), control);

export async function settingsView(route, { signal }) {
  const { settings, models, version } = store.get();
  const [devices, trash] = await Promise.all([attempt(() => api.devices()), attempt(() => api.notes({ deleted: 1 }))]);
  const microphones = [...new Set([settings.device, ...(devices ?? []).map((device) => device.name)])].filter(Boolean);
  const languages = [['auto', t('auto')], ...named(first), ...named(others)];
  const element = h(
    'div',
    { class: 'page scroll' },
    h('header', { class: 'page-head' }, h('h1', { class: 'page-title' }, t('settings'))),
    h(
      'div',
      { class: 'panels' },
      h('div', { class: 'panel-stack' }, h(
        'section',
        { class: 'panel' },
        h('h2', {}, t('recording')),
        select({
          label: t('microphone'),
          value: settings.device ?? '',
          options: [['', t('systemMicrophone')], ...microphones.map((name) => [name, name])],
          onchange: (value) => saveSettings({ device: value || null }),
        }),
        select({ label: t('speechLanguage'), value: settings.speech_language, options: languages, onchange: (value) => saveSettings({ speech_language: value }) }),
        toggle({ label: t('dropHesitations'), checked: settings.drop_hesitations, onchange: (on) => saveSettings({ drop_hesitations: on }) }),
        toggle({ label: t('keepAudio'), checked: settings.keep_audio, onchange: (on) => saveSettings({ keep_audio: on }) }),
      ),
      h(
        'section',
        { class: 'panel' },
        h('h2', {}, t('app')),
        row(
          t('theme'),
          segmented({
            label: t('theme'),
            value: settings.theme,
            options: [['auto', t('auto'), 'circle-half'], ['light', t('light'), 'sun'], ['dark', t('dark'), 'moon']],
            onchange: (theme) => saveSettings({ theme }),
          }),
        ),
        row(
          t('interfaceLanguage'),
          segmented({
            label: t('interfaceLanguage'),
            value: settings.interface_language,
            options: [['auto', t('auto')], ['de', 'Deutsch'], ['en', 'English']],
            onchange: (interface_language) => saveSettings({ interface_language }),
          }),
        ),
        h('button', { type: 'button', class: 'setting setting-link', onclick: showShortcuts }, h('span', { class: 'setting-label' }, t('shortcuts')), icon('caret-right', 14)),
        h(
          'a',
          { class: 'setting setting-link', href: `#${paths.trash}` },
          h('span', { class: 'setting-label' }, t('trash')),
          h('span', { class: 'setting-count' }, trash?.length || ''),
          icon('caret-right', 14),
        ),
      )),
      h('section', { class: 'panel' }, h('h2', {}, t('models')), demoLine('demoModels'), h('ul', { class: 'models' }, offered(models).map((model) => modelRow(model.id, { signal })))),
    ),
    h('p', { class: 'version' }, t('version', { version })),
  );
  return { element, title: () => t('settings'), entered: () => enterAll(element.querySelectorAll('.panel'), 14) };
}
