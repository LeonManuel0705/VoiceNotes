import { retranscribe } from '../../actions.js';
import { api } from '../../api.js';
import { button, iconButton } from '../../components/controls.js';
import { demoLine } from '../../components/demo.js';
import { attempt } from '../../components/toast.js';
import { h } from '../../dom.js';
import { canRetry } from '../../format.js';
import { brokeText, faultText, t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { leave } from '../../motion.js';
import { markSeen, wasSeen } from '../../seen.js';

function notice(text, { retry, dismiss }) {
  const close = async () => {
    await leave(element);
    if (await dismiss()) element.remove();
    else for (const animation of element.getAnimations()) animation.cancel();
  };
  const element = h(
    'p',
    { class: 'note-pass', role: 'status' },
    icon('warning-circle', 18),
    h('span', {}, text),
    retry && button({ label: t('retry'), kind: 'soft', onclick: retry }),
    iconButton({ label: t('dismiss'), glyph: 'x', size: 13, onclick: close }),
  );
  return element;
}

function brokeOff(note) {
  if (!note.broke_off) return null;
  return notice(brokeText(note.broke_off), { dismiss: () => attempt(() => api.updateNote(note.id, { broke_off: null })) });
}

function lastPass(note) {
  if (note.status !== 'ready' || !note.error_code || wasSeen(note.id)) return null;
  const reason = note.error_code !== 'failed' && h('span', { class: 'note-pass-reason' }, faultText(note.error_code, 'failed'));
  return notice([t('passFailed'), reason].filter(Boolean), {
    retry: canRetry(note) && (() => retranscribe(note)),
    dismiss: () => {
      markSeen(note.id);
      return true;
    },
  });
}

export const notices = (note) => [note.status !== 'failed' && !note.example && demoLine(), brokeOff(note), lastPass(note)].filter(Boolean);
