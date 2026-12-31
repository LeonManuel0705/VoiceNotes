import { api } from '../api.js';
import { bars, button, iconButton } from '../components/controls.js';
import { closePopover, openPopover } from '../components/popover.js';
import { attempt, toast } from '../components/toast.js';
import { fill, h, setData } from '../dom.js';
import { length } from '../format.js';
import { t } from '../i18n.js';
import { icon } from '../icons.js';
import { enter, enterAll, leave, shift } from '../motion.js';
import { colorPicker } from './note/voices.js';

function voiceCard(voice, { onremove }) {
  const name = h('strong', { class: 'clip' }, voice.name);
  const edit = iconButton({
    label: t('editVoice', { name: voice.name }),
    glyph: 'pencil-simple',
    size: 15,
    'aria-haspopup': 'dialog',
    onclick: () => {
      const input = h('input', {
        class: 'field',
        value: voice.name,
        'aria-label': t('voiceName'),
        autocomplete: 'off',
        'data-autofocus': '',
      });
      const change = async (values) => {
        const next = await attempt(() => api.updateVoice(voice.id, values));
        if (!next) return;
        Object.assign(voice, next);
        name.textContent = voice.name;
        setData(element, 'voice', voice.color);
      };
      const forget = button({
        label: t('forget'),
        glyph: 'trash',
        kind: 'danger',
        onclick: () => {
          closePopover({ restore: false });
          onremove(voice, element);
        },
      });
      openPopover(edit, h('div', { class: 'voice-editor' }, input, colorPicker(voice.color, (color) => change({ color })), forget), {
        label: t('editVoice', { name: voice.name }),
        enterCloses: true,
        onclose: ({ discard }) => {
          const text = input.value.trim();
          if (!discard && text && text !== voice.name) change({ name: text });
        },
      });
    },
  });
  const element = h(
    'li',
    { class: 'voice-card', data: { voice: voice.color } },
    bars([0.35, 0.75, 1, 0.55, 0.85, 0.3], 'voice-portrait'),
    h('div', { class: 'voice-card-text' }, name, h('span', {}, t('heardFor', { time: length(voice.seconds) }))),
    edit,
  );
  return element;
}

function vocabulary(entries) {
  const list = h('ul', { class: 'words' });
  const heard = h('input', { class: 'field', placeholder: t('heard'), 'aria-label': t('heard'), autocomplete: 'off', spellcheck: 'false', required: true });
  const written = h('input', { class: 'field', placeholder: t('written'), 'aria-label': t('written'), autocomplete: 'off', spellcheck: 'false', required: true });
  const row = (entry) => {
    const element = h(
      'li',
      { class: 'word-row' },
      h('span', { class: 'word-heard' }, entry.heard),
      icon('arrow-right', 13),
      h('span', { class: 'silent' }, t('becomes')),
      h('strong', {}, entry.written),
      iconButton({
        label: t('removeWord', { word: entry.heard }),
        glyph: 'x',
        size: 13,
        onclick: async () => {
          const done = await attempt(async () => {
            await api.deleteWord(entry.id);
            return true;
          });
          if (!done) return;
          await leave(element);
          shift([...list.children].filter((child) => child !== element), () => element.remove());
        },
      }),
    );
    return element;
  };
  const form = h(
    'form',
    {
      class: 'word-form',
      onsubmit: async (event) => {
        event.preventDefault();
        if (!heard.value.trim() || !written.value.trim()) return;
        const entry = await attempt(() => api.addWord(heard.value.trim(), written.value.trim()));
        if (!entry) return;
        const element = row(entry);
        shift(list.children, () => list.prepend(element));
        enter(element);
        heard.value = '';
        written.value = '';
        heard.focus();
      },
    },
    heard,
    icon('arrow-right', 14),
    written,
    h('button', { type: 'submit', class: 'icon-button icon-button-strong', 'aria-label': t('add'), title: t('add') }, icon('plus', 16)),
  );
  fill(list, [...entries].reverse().map(row));
  return h('section', { class: 'panel' }, h('h2', {}, t('vocabulary')), form, list);
}

export async function voicesView() {
  const [voices, words] = await Promise.all([api.voices(), api.vocabulary()]);
  const list = h('ul', { class: 'voice-cards' });
  const empty = () => h('li', { class: 'voice-empty' }, t('noVoices'));

  async function remove(voice, element) {
    const done = await attempt(async () => {
      await api.deleteVoice(voice.id);
      return true;
    });
    if (!done) return;
    toast(t('voiceDeleted', { name: voice.name }));
    await leave(element);
    shift([...list.children].filter((child) => child !== element), () => element.remove());
    if (!list.children.length) fill(list, empty());
  }

  fill(list, voices.length ? voices.map((voice) => voiceCard(voice, { onremove: remove })) : empty());
  const element = h(
    'div',
    { class: 'page scroll' },
    h('header', { class: 'page-head' }, h('h1', { class: 'page-title' }, t('voices'))),
    h('div', { class: 'panels' }, h('section', { class: 'panel' }, h('h2', {}, t('knownVoices')), list), vocabulary(words)),
  );
  return { element, title: () => t('voices'), entered: () => enterAll(element.querySelectorAll('.panel'), 14) };
}
