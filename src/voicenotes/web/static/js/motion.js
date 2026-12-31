const query = matchMedia('(prefers-reduced-motion: reduce)');
export const calm = () => query.matches;

const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const spring = () => (CSS.supports('animation-timing-function', 'linear(0, 1)') ? token('--spring') : token('--out'));

export function play(element, frames, options = {}) {
  const duration = calm() ? 1 : options.duration ?? 435;
  const delay = calm() ? 0 : options.delay ?? 0;
  return element.animate(frames, { easing: spring(), fill: 'backwards', ...options, duration, delay });
}

export const enter = (element, index = 0, distance = 14) =>
  play(
    element,
    [
      { opacity: 0, transform: `translateY(${distance}px)` },
      { opacity: 1, transform: 'none' },
    ],
    { delay: Math.min(index, 12) * 28 },
  );

export const enterAll = (elements, distance) => [...elements].forEach((element, index) => enter(element, index, distance));

export function leave(element, frames = [{ opacity: 1 }, { opacity: 0, transform: 'scale(0.96)' }]) {
  return play(element, frames, { duration: 150, easing: 'cubic-bezier(0.5, 0, 0.8, 0.4)', fill: 'forwards' }).finished.catch(() => {});
}

export function shift(elements, change) {
  const before = new Map([...elements].map((element) => [element, element.getBoundingClientRect().top]));
  change();
  for (const [element, top] of before) {
    if (!element.isConnected) continue;
    const delta = top - element.getBoundingClientRect().top;
    if (Math.abs(delta) > 0.5) play(element, [{ transform: `translateY(${delta}px)` }, { transform: 'none' }]);
  }
}

export async function transition(update) {
  if (!document.startViewTransition || calm() || document.hidden) {
    await update();
    return;
  }
  const change = document.startViewTransition(update);
  change.ready.catch(() => {});
  change.finished.catch(() => {});
  await change.updateCallbackDone;
}
