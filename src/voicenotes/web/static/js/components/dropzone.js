import { importFiles } from '../actions.js';
import { h, setData } from '../dom.js';
import { t } from '../i18n.js';
import { bars } from './controls.js';

export function dropzone() {
  const text = h('strong', {});
  const element = h('div', { class: 'dropzone', 'aria-hidden': 'true' }, bars([0.3, 0.55, 0.85, 0.6, 1, 0.7, 0.9, 0.45, 0.25], 'dropzone-bars'), text);
  let depth = 0;
  const hasFiles = (event) => event.dataTransfer?.types.includes('Files');
  const show = (on) => {
    if (on) text.textContent = t('importDrop');
    setData(element, 'on', on);
  };
  addEventListener('dragenter', (event) => {
    if (!hasFiles(event)) return;
    depth += 1;
    show(true);
  });
  addEventListener('dragleave', (event) => {
    if (!hasFiles(event)) return;
    depth = Math.max(0, depth - 1);
    if (!depth) show(false);
  });
  addEventListener('dragover', (event) => {
    if (hasFiles(event)) event.preventDefault();
  });
  addEventListener('drop', (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    depth = 0;
    show(false);
    importFiles(event.dataTransfer.files);
  });
  return element;
}
