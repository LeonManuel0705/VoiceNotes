import { iconButton } from '../../components/controls.js';
import { noteMenu } from '../../components/notemenu.js';
import { dominant, signature } from '../../components/signature.js';
import { h, setData } from '../../dom.js';
import { day, length, share, speakerName, time } from '../../format.js';
import { t } from '../../i18n.js';
import { play } from '../../motion.js';
import { go, paths } from '../../router.js';

export function hero(note) {
  const name = note.title || t('untitled');
  const picture = signature(note, { className: 'hero-signature' });
  const total = note.speakers.reduce((sum, speaker) => sum + speaker.seconds, 0);
  const loudest = [...note.speakers].sort((a, b) => b.seconds - a.seconds).slice(0, 5);
  const focus = (id) => {
    for (const line of picture.querySelectorAll('path')) setData(line, 'dim', id !== null && line.dataset.speaker !== String(id));
  };
  const more = iconButton({
    label: t('actions', { title: name }),
    glyph: 'dots-three',
    'aria-haspopup': 'menu',
    onclick: () => noteMenu(more, note),
  });
  const start = iconButton({ label: t('play'), glyph: 'play', size: 22, kind: 'voice', onclick: () => go(`${paths.note(note.id)}?play=1`) });
  const element = h(
    'article',
    { class: 'hero', data: { voice: dominant(note)?.color, id: note.id } },
    h('a', { class: 'cover-link', href: `#${paths.note(note.id)}`, 'aria-label': name }),
    h(
      'header',
      { class: 'hero-head' },
      note.has_audio && start,
      h(
        'div',
        { class: 'hero-text' },
        h('h2', { class: 'hero-title' }, name),
        h('p', { class: 'hero-meta' }, h('span', {}, `${day(note.created_at)}, ${time(note.created_at)}`), h('span', {}, length(note.duration))),
      ),
      more,
    ),
    picture,
    h(
      'ul',
      { class: 'hero-voices' },
      loudest.map((speaker) =>
        h(
          'li',
          { class: 'hero-voice', data: { voice: speaker.color }, onpointerenter: () => focus(speaker.id), onpointerleave: () => focus(null) },
          h('span', { class: 'voice-dot' }),
          h('span', { class: 'clip' }, speakerName(speaker)),
          h('span', { class: 'hero-share' }, share(speaker.seconds, total)),
        ),
      ),
    ),
  );
  return {
    element,
    enter() {
      picture.querySelectorAll('path').forEach((line, index) => {
        play(line, [{ transform: 'scaleY(0.08)', opacity: 0.2 }, { transform: 'none', opacity: 1 }], { duration: 640, delay: 90 + index * 90 });
      });
    },
  };
}
