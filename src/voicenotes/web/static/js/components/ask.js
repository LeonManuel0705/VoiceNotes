import { h } from '../dom.js';
import { play } from '../motion.js';
import { button } from './controls.js';

export function openDialog(name, title, ...content) {
  const heading = h('h2', { id: `${name}-title`, tabindex: '-1' }, title);
  const dialog = h(
    'dialog',
    {
      class: `dialog ${name}`,
      'aria-labelledby': heading.id,
      onclose: () => dialog.remove(),
      onclick: (event) => event.target === dialog && dialog.close(),
    },
    heading,
    ...content,
  );
  document.body.append(dialog);
  dialog.showModal();
  play(dialog, [{ opacity: 0, transform: 'scale(0.94)' }, { opacity: 1, transform: 'none' }], { duration: 340 });
  return dialog;
}

export function ask({ title, text, no, yes }) {
  return new Promise((resolve) => {
    const dialog = openDialog(
      'ask',
      title,
      h('p', {}, text),
      h(
        'div',
        { class: 'ask-answers' },
        button({ label: no, kind: 'soft', autofocus: '', onclick: () => dialog.close() }),
        button({ label: yes, kind: 'record', onclick: () => dialog.close('yes') }),
      ),
    );
    dialog.addEventListener('close', () => resolve(dialog.returnValue === 'yes'));
  });
}
