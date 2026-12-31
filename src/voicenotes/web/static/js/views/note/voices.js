import { api } from '../../api.js';
import { button, iconButton, voiceBars } from '../../components/controls.js';
import { closePopover, openPopover } from '../../components/popover.js';
import { attempt, toast } from '../../components/toast.js';
import { overlaps } from '../../components/shares.js';
import { fill, h, s } from '../../dom.js';
import { share, speakerName } from '../../format.js';
import { t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { play } from '../../motion.js';
import { COLORS } from '../../palette.js';

export const focused = (note) => {
  const visible = note.speakers.filter((speaker) => !speaker.hidden);
  return note.speakers.length > 1 && visible.length === 1 ? visible[0] : null;
};

export function colorPicker(value, onpick) {
  const group = h(
    'div',
    { class: 'swatches', role: 'radiogroup', 'aria-label': t('voiceColor') },
    Array.from({ length: COLORS }, (_, color) =>
      h('input', {
        type: 'radio',
        name: 'voice-color',
        class: 'swatch',
        data: { voice: color },
        'aria-label': t(`color${color}`),
        title: t(`color${color}`),
        checked: color === value,
        onchange: () => onpick(color),
      }),
    ),
  );
  return group;
}

const SLOTS = 56;

function lane(bars, slot) {
  let line = '';
  let rest = '';
  for (let index = 0; index < SLOTS; index++) {
    const half = Math.sqrt(Math.min(1, (bars?.[index] ?? 0) / slot)) * 50;
    if (half > 0.5) line += `M${index + 0.5} ${50 - half}V${50 + half}`;
    else rest += `M${index + 0.5} 50V50.1`;
  }
  return s(
    'svg',
    { class: 'lane', viewBox: `0 0 ${SLOTS} 100`, preserveAspectRatio: 'none', 'aria-hidden': 'true' },
    s('path', { d: rest, class: 'lane-rest', 'vector-effect': 'non-scaling-stroke' }),
    s('path', { d: line, class: 'lane-talk', 'vector-effect': 'non-scaling-stroke' }),
  );
}

function mergeChoice(speaker, others, onmerge) {
  const element = h('div', { class: 'voice-merge' });

  function list() {
    const entries = others.map((other) =>
      h(
        'li',
        {},
        h(
          'button',
          { type: 'button', class: 'menu-item', data: { voice: other.color }, onclick: () => question(other) },
          h('span', { class: 'voice-dot' }),
          h('span', { class: 'menu-text clip' }, speakerName(other)),
        ),
      ),
    );
    fill(element, h('h3', { class: 'menu-heading' }, t('mergeWith')), h('ul', { class: 'merge-list scroll' }, entries));
  }

  function question(other) {
    const back = button({
      label: t('back'),
      kind: 'soft',
      onclick: () => {
        list();
        element.querySelector('button').focus();
      },
    });
    fill(
      element,
      h('p', { class: 'merge-ask', role: 'status' }, t('mergeAsk', { from: speakerName(speaker), into: speakerName(other) })),
      h('div', { class: 'merge-answers' }, back, button({ label: t('merge'), kind: 'strong', onclick: () => onmerge(other) })),
    );
    back.focus();
  }

  list();
  return element;
}

export function voiceBar(note, { onspeakers, onnote }) {
  const list = h('ul', { class: 'voice-list' });
  const all = button({ label: t('allVoices'), kind: 'quiet', onclick: () => showAll() });
  const element = h('div', { class: 'voices' }, h('div', { class: 'voices-head' }, h('h2', {}, t('voices')), all), list);

  async function focus(speaker) {
    const on = focused(note)?.id !== speaker.id;
    const speakers = await attempt(() => api.focusSpeaker(note.id, speaker.id, on));
    if (speakers) onspeakers(speakers);
  }

  async function showAll() {
    const only = focused(note) ?? note.speakers.find((speaker) => !speaker.hidden) ?? note.speakers[0];
    const speakers = await attempt(() => api.focusSpeaker(note.id, only.id, false));
    if (speakers) onspeakers(speakers);
  }

  async function change(speaker, values) {
    const speakers = await attempt(() => api.updateSpeaker(note.id, speaker.id, values));
    if (speakers) onspeakers(speakers);
  }

  async function merge(speaker, into) {
    const next = await attempt(() => api.mergeSpeaker(note.id, speaker.id, into.id));
    if (!next) return;
    toast(t('merged', { from: speakerName(speaker), into: speakerName(into) }));
    onnote(next);
  }

  function openEditor(speaker, anchor) {
    const others = note.speakers.filter((other) => other.id !== speaker.id);
    const name = h('input', {
      class: 'field',
      value: speaker.label ?? '',
      placeholder: speakerName(speaker),
      'aria-label': t('voiceName'),
      autocomplete: 'off',
      spellcheck: 'false',
      'data-autofocus': '',
    });
    let saved = speaker.label;
    const typed = () => name.value.trim() || null;
    const rename = async () => {
      const label = typed();
      if (label === saved) return;
      saved = label;
      await change(speaker, { label });
    };
    const remember = button({
      label: t('remember'),
      glyph: 'bookmark-simple',
      kind: 'soft',
      onclick: async () => {
        const label = typed();
        if (!label) {
          name.placeholder = t('rememberName');
          name.focus();
          play(name, [{ transform: 'none' }, { transform: 'translateX(-6px)' }, { transform: 'translateX(5px)' }, { transform: 'none' }], { duration: 260, easing: 'ease-out' });
          return;
        }
        const voice = await attempt(() => api.rememberSpeaker(note.id, speaker.id, label));
        if (!voice) return;
        saved = label;
        onspeakers(note.speakers.map((other) => (other.id === speaker.id ? { ...other, label, voice_id: voice.id } : other)));
        closePopover();
        toast(t('remembered', { name: label }));
      },
    });
    const known = h('p', { class: 'voice-known' }, icon('bookmark-simple', 15), t('rememberedState'));
    const showKnown = () => {
      known.hidden = speaker.voice_id === null || typed() !== speaker.label;
      remember.hidden = !known.hidden;
    };
    name.addEventListener('input', showKnown);
    showKnown();
    openPopover(
      anchor,
      h(
        'div',
        { class: 'voice-editor' },
        name,
        colorPicker(speaker.color, (color) => change(speaker, { color })),
        remember,
        known,
        others.length > 0 && mergeChoice(speaker, others, async (other) => {
          await rename();
          closePopover({ restore: false });
          await merge(speaker, other);
        }),
      ),
      { label: t('editVoice', { name: speakerName(speaker) }), enterCloses: true, onclose: ({ discard }) => !discard && rename() },
    );
  }

  function pill(speaker, total, spoken) {
    const name = speakerName(speaker);
    const only = focused(note)?.id === speaker.id;
    const alone = note.speakers.length === 1;
    const edit = iconButton({
      label: t('editVoice', { name }),
      glyph: 'caret-down',
      size: 12,
      kind: 'pill',
      'aria-haspopup': 'dialog',
      onclick: () => openEditor(speaker, list.querySelector(`[data-id="${speaker.id}"] .icon-button`)),
    });
    return h(
      'li',
      { class: 'voice', data: { voice: speaker.color, id: speaker.id, hidden: speaker.hidden, only } },
      h(
        alone ? 'div' : 'button',
        alone
          ? { class: 'voice-main' }
          : { type: 'button', class: 'voice-main', 'aria-pressed': String(only), title: only ? t('allVoices') : t('onlyVoice', { name }), onclick: () => focus(speaker) },
        voiceBars(),
        h('span', { class: 'voice-name clip' }, name),
        h('span', { class: 'voice-share' }, share(speaker.seconds, total)),
        lane(spoken.get(speaker.id)?.bars, note.duration / SLOTS),
      ),
      edit,
    );
  }

  function render() {
    const kept = document.activeElement?.closest?.('.voice')?.dataset.id;
    const inEdit = document.activeElement?.matches?.('.voice .icon-button');
    const total = note.speakers.reduce((sum, speaker) => sum + speaker.seconds, 0);
    const order = [...note.speakers].sort((a, b) => b.seconds - a.seconds);
    const spoken = overlaps(SLOTS, note.duration, note.segments);
    all.hidden = !note.speakers.some((speaker) => speaker.hidden);
    element.hidden = !note.speakers.length;
    fill(list, order.map((speaker) => pill(speaker, total, spoken)));
    if (kept) list.querySelector(`[data-id="${kept}"] ${inEdit ? '.icon-button' : '.voice-main'}`)?.focus({ preventScroll: true });
  }

  render();
  return { element, render, focus, showAll };
}
