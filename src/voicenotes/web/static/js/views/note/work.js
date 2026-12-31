import { retranscribe } from '../../actions.js';
import { button } from '../../components/controls.js';
import { overall, progressVoices, stageName } from '../../components/progress.js';
import { h } from '../../dom.js';
import { canRetry } from '../../format.js';
import { faultText, t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { store } from '../../store.js';
import { segmentAt } from './turns.js';

export function workPanel(note, { signal }) {
  const colors = new Map(note.speakers.map((speaker) => [speaker.id, speaker.color]));
  const progress = progressVoices(64, (share) => {
    const segment = segmentAt(note.segments, share * note.duration);
    return segment ? colors.get(segment.speaker_id) : null;
  });
  const stage = h('strong', {});
  const percent = h('span', {});
  const show = (work) => {
    const value = overall(work);
    stage.textContent = stageName(work);
    percent.textContent = work?.stage ? `${Math.round(value * 100)} %` : '';
    progress.set(value, stageName(work));
  };
  store.watch(['work'], ({ work }) => work[note.id] !== null && show(work[note.id]), { signal });
  return h('div', { class: 'note-work' }, progress.element, h('p', { class: 'note-stage', 'aria-live': 'polite' }, stage, percent));
}

export const failedPanel = (note) =>
  h(
    'div',
    { class: 'note-failed' },
    icon('warning-circle', 40),
    h('p', {}, faultText(note.error_code, 'failed')),
    canRetry(note) && button({ label: t('retry'), glyph: 'arrow-clockwise', kind: 'strong', onclick: () => retranscribe(note) }),
  );
