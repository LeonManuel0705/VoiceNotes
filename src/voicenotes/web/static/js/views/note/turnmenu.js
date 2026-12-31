import { api } from '../../api.js';
import { openMenu } from '../../components/menu.js';
import { attempt, toast } from '../../components/toast.js';
import { speakerName } from '../../format.js';
import { t } from '../../i18n.js';

const UNDO_TIME = 12000;

export function turnMenu(note, turn, anchor, { edit, revert, onassigned }) {
  const text = turn.segments.map((segment) => segment.text).join(' ');
  const changed = turn.segments.filter((segment) => segment.edited);

  const ids = turn.segments.map((segment) => segment.id);

  const give = (speakerId) =>
    attempt(async () => {
      for (const id of ids) await api.updateSegment(id, { speaker_id: speakerId });
      onassigned(await api.note(note.id), ids);
      return true;
    });

  const choices = turn.speakerId === null || note.speakers.length > 1 ? note.speakers : [];

  async function assign(speaker) {
    if (!(await give(speaker.id))) return;
    toast(t('assigned', { name: speakerName(speaker) }), { action: t('undo'), onaction: () => give(turn.speakerId), time: UNDO_TIME });
  }

  openMenu(
    anchor,
    [
      { label: t('editText'), glyph: 'pencil-simple', select: () => edit(turn.segments[0]) },
      changed.length > 0 && { label: t('original'), glyph: 'arrow-counter-clockwise', select: () => changed.forEach(revert) },
      {
        label: t('copyText'),
        glyph: 'copy',
        select: async () => {
          await navigator.clipboard.writeText(text);
          toast(t('copied'));
        },
      },
      choices.length > 0 && { heading: t('assign') },
      ...choices.map((speaker) => ({
        label: speakerName(speaker),
        voice: speaker.color,
        checked: speaker.id === turn.speakerId,
        select: () => speaker.id !== turn.speakerId && assign(speaker),
      })),
    ],
    t('turnActions', { name: speakerName(note.speakers.find((speaker) => speaker.id === turn.speakerId)), time: '' }),
  );
}
