import { retranscribe } from '../../actions.js';
import { api } from '../../api.js';
import { iconButton } from '../../components/controls.js';
import { endDrag, startDrag } from '../../components/folders.js';
import { inlineInput } from '../../components/inlineinput.js';
import { noteMenu } from '../../components/notemenu.js';
import { overall, progressVoices, stageName } from '../../components/progress.js';
import { dominant, signature } from '../../components/signature.js';
import { attempt } from '../../components/toast.js';
import { h } from '../../dom.js';
import { canRetry, clock, day, length, time, timed } from '../../format.js';
import { brokeText, faultText, t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { excerpt, marked } from '../../marks.js';
import { paths } from '../../router.js';
import { store } from '../../store.js';

const workOf = (note) => store.get().work[note.id];

function picture(note) {
  if (note.status === 'processing') {
    const progress = progressVoices(30);
    progress.set(overall(workOf(note)), stageName(workOf(note)));
    return { element: progress.element, progress };
  }
  if (note.status === 'failed') return { element: h('span', { class: 'row-failed' }, icon('warning-circle', 22)) };
  return { element: signature(note, { slices: 36 }) };
}

function secondLine(note, query) {
  if (note.status === 'processing') return h('p', { class: 'row-preview row-stage' }, stageName(workOf(note)));
  if (note.status === 'failed') return h('p', { class: 'row-preview row-error' }, faultText(note.error_code, 'failed'));
  if (query && note.matches?.length) return null;
  const broke = note.broke_off && h('span', { class: 'row-broke', title: brokeText(note.broke_off) }, icon('warning-circle', 14), t('brokeOff'));
  return h('p', { class: 'row-preview clip' }, broke, note.preview);
}

const matches = (note, query) =>
  h(
    'ul',
    { class: 'matches' },
    note.matches.map((match) =>
      h(
        'li',
        {},
        h(
          'a',
          { class: 'match', href: `#${paths.note(note.id, { segment: match.segment_id, at: match.start, find: query })}` },
          h('span', { class: 'match-time' }, timed(note) ? clock(match.start) : ''),
          h('span', { class: 'match-text' }, marked(excerpt(match.snippet, query), query)),
        ),
      ),
    ),
  );

export function noteRow(note, { query = '' } = {}) {
  const name = note.title || t('untitled');
  const { element: image, progress } = picture(note);
  const title = h('h3', { class: 'row-title clip' }, marked(name, query));
  const stage = secondLine(note, query);
  const more = iconButton({
    label: t('actions', { title: name }),
    glyph: 'dots-three',
    'aria-haspopup': 'menu',
    onclick: () => noteMenu(more, note, { rename }),
  });
  const retry =
    note.status === 'failed' &&
    canRetry(note) &&
    h('button', { type: 'button', class: 'button button-soft row-retry', onclick: () => retranscribe(note) }, t('retry'));

  function rename() {
    const input = inlineInput({
      label: t('title'),
      value: note.title,
      className: 'row-title',
      onsave: async (text) => {
        title.textContent = text;
        input.replaceWith(title);
        await attempt(() => api.updateNote(note.id, { title: text }));
      },
      oncancel: () => input.replaceWith(title),
    });
    title.replaceWith(input);
  }

  const element = h(
    'article',
    {
      class: 'row',
      draggable: 'true',
      data: { id: note.id, status: note.status, voice: dominant(note)?.color },
      ondragstart: (event) => startDrag(event, note),
      ondragend: endDrag,
    },
    h('a', { class: 'cover-link', href: `#${paths.note(note.id)}`, 'aria-label': name, draggable: 'false' }),
    h('div', { class: 'row-picture' }, image),
    h('div', { class: 'row-text' }, title, stage),
    h('div', { class: 'row-tags' }, note.tags.slice(0, 2).map((tag) => h('span', { class: 'tag tag-quiet' }, tag))),
    retry,
    h('span', { class: 'row-length' }, note.duration ? length(note.duration) : ''),
    h('span', { class: 'row-date' }, h('span', {}, day(note.created_at)), h('span', { class: 'row-time' }, time(note.created_at))),
    more,
    query && note.matches?.length ? matches(note, query) : null,
  );
  return {
    element,
    work(work) {
      progress?.set(overall(work), stageName(work));
      if (progress) stage.textContent = stageName(work);
    },
  };
}

export const nameVoices = (element, name) =>
  element?.querySelector('.signature')?.style.setProperty('view-transition-name', name);
