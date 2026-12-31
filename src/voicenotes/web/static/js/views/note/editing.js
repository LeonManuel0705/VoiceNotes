import { api } from '../../api.js';
import { attempt, toast } from '../../components/toast.js';
import { release } from '../../hold.js';
import { t } from '../../i18n.js';

export function editor(note, text, onchange) {
  let open = null;

  function store(next) {
    const segment = text.segment(next.id);
    if (!segment) return;
    Object.assign(segment, next);
    text.replaceSegment(segment);
    onchange();
  }

  async function save(segment, value) {
    const before = segment.text;
    const next = await attempt(() => api.updateSegment(segment.id, { text: value }));
    if (!next) {
      text.replaceSegment(segment);
      return;
    }
    store(next);
    toast(t('edited'), {
      action: t('undo'),
      onaction: async () => {
        const undone = await attempt(() => (before === segment.original ? api.revertSegment(segment.id) : api.updateSegment(segment.id, { text: before })));
        if (undone) store(undone);
      },
    });
  }

  function finish(keep) {
    if (!open) return;
    const { segment, field } = open;
    open = null;
    const value = field.innerText.replace(/\s+/g, ' ').trim();
    if (keep && value && value !== segment.text) save(segment, value);
    else text.replaceSegment(segment);
    release();
  }

  function edit(segment) {
    finish(true);
    const part = text.part(segment.id);
    const field = part.querySelector('.segment-text');
    field.textContent = segment.text;
    delete part.dataset.words;
    field.contentEditable = 'plaintext-only';
    field.setAttribute('role', 'textbox');
    field.setAttribute('aria-label', t('editText'));
    field.title = t('editHint');
    open = { segment, field };
    field.focus();
    getSelection().selectAllChildren(field);
    getSelection().collapseToEnd();
    field.addEventListener('blur', () => open?.field === field && finish(true));
    field.addEventListener('keydown', (event) => {
      event.stopPropagation();
      if (event.key === 'Enter') {
        event.preventDefault();
        finish(true);
      }
      if (event.key === 'Escape') {
        event.preventDefault();
        finish(false);
      }
      if (event.key === 'Tab') {
        const siblings = text.turnOf(segment).segments;
        const next = siblings[siblings.indexOf(segment) + (event.shiftKey ? -1 : 1)];
        if (!next) return;
        event.preventDefault();
        edit(next);
      }
    });
  }

  return {
    edit,
    async revert(segment) {
      const next = await attempt(() => api.revertSegment(segment.id));
      if (!next) return;
      store(next);
      toast(t('restored'));
    },
  };
}
