import { api } from '../../api.js';
import { iconButton } from '../../components/controls.js';
import { openMenu } from '../../components/menu.js';
import { attempt, toast } from '../../components/toast.js';
import { waveform } from '../../components/waveform.js';
import { h, setData } from '../../dom.js';
import { clock } from '../../format.js';
import { language, t } from '../../i18n.js';
import { icon } from '../../icons.js';
import { createAudio } from './audio.js';

const speeds = [0.75, 1, 1.25, 1.5, 1.75, 2];
const KEY = 'voicenotes.speed';
const speedText = (value) => `${value.toLocaleString(language())}×`;

export function player(note, { signal, ontime, onfollow }) {
  let following = true;
  let failed = false;
  let shown = '';

  const now = h('span', { class: 'player-now' }, clock(0));
  const main = iconButton({ label: t('play'), glyph: 'play', size: 24, kind: 'voice', onclick: () => audio.toggle() });
  const speed = h('button', { type: 'button', class: 'player-speed', 'aria-haspopup': 'menu', title: t('speed') });
  const follow = iconButton({ label: t('follow'), glyph: 'crosshair-simple', size: 17, pressed: true, shortcut: 'F', onclick: () => setFollow(!following) });
  const wave = waveform(note, { signal, onseek: (time) => audio.seek(time) });
  const element = h(
    'section',
    { class: 'player', 'aria-label': t('play') },
    h(
      'div',
      { class: 'player-keys' },
      iconButton({ label: t('backTen'), glyph: 'rewind', onclick: () => audio.seek(audio.time - 10) }),
      main,
      iconButton({ label: t('forwardTen'), glyph: 'fast-forward', onclick: () => audio.seek(audio.time + 10) }),
    ),
    now,
    wave.element,
    h('span', { class: 'player-end' }, clock(note.duration)),
    h('div', { class: 'player-tools' }, speed, follow),
  );

  const audio = createAudio(note, {
    signal,
    ontime(time) {
      const text = clock(time);
      if (text !== shown) now.textContent = shown = text;
      wave.setTime(time);
      ontime(time);
    },
    onstate(playing) {
      main.replaceChildren(icon(playing ? 'pause' : 'play', 24));
      main.setAttribute('aria-label', t(playing ? 'pause' : 'play'));
      main.title = t(playing ? 'pause' : 'play');
      setData(element, 'playing', playing);
    },
    onerror() {
      if (failed) return;
      failed = true;
      toast(t('audioFailed'), { kind: 'error' });
    },
  });

  function setFollow(on) {
    following = on;
    follow.setAttribute('aria-pressed', String(on));
    if (on) onfollow();
  }

  function setSpeed(value) {
    audio.rate = value;
    localStorage.setItem(KEY, value);
    speed.textContent = speedText(value);
    speed.setAttribute('aria-label', `${t('speed')} ${speedText(value)}`);
  }

  speed.addEventListener('click', () => {
    const entries = speeds.map((value) => ({ label: speedText(value), checked: value === audio.rate, select: () => setSpeed(value) }));
    openMenu(speed, entries, t('speed'));
  });
  const saved = Number(localStorage.getItem(KEY));
  setSpeed(speeds.includes(saved) ? saved : 1);
  attempt(() => api.peaks(note.id, 600)).then((peaks) => {
    if (peaks && !signal.aborted) wave.setPeaks(peaks);
  });

  return {
    element,
    audio,
    get following() {
      return following;
    },
    setFollow,
    stepSpeed(direction) {
      const at = speeds.indexOf(audio.rate);
      setSpeed(speeds[Math.min(speeds.length - 1, Math.max(0, at + direction))]);
    },
    setVoice: (color) => setData(element, 'voice', color ?? null),
    refresh() {
      audio.refresh();
      wave.refresh();
    },
  };
}
