// Lesson 3: two currents of equal size at 2,000 Hz and at the slider's frequency, and their sum, which
// swells and fades at their difference: its envelope is 2 |cos(π Δf t)|. Over the window shown the first
// has 400 cycles, too narrow to see. It is drawn with 48 and the second with as many more as it truly
// has, so the two drift apart and meet again as they do.
import { playOnce } from './play.js';
import { lines } from './spectrum.js';

const FIRST = 2000; // Hz
const WINDOW = 0.2; // s
const DRAWN = 48;
const SAMPLES = 1600;
const RESTS = 2010; // Hz
// The spectra's broken axis: [from Hz, to Hz, left, right], the places in thousandths of its width; the
// power runs from FLOOR to TOP dB, 0 being that of one current alone (learn.md has the ticks).
const PARTS = [[0, 80, 0, 470], [1980, 2060, 530, 1000]];
const [FLOOR, TOP] = [-40, 10];
const PART = 2600; // ms in which the second current leaves the first
const TONE = 330; // Hz, the lower of the two tones played on request
const LOUD = 0.05;
const EASE = 0.03; // s, the time constant of every change in loudness or pitch: no click
const LASTS = 30; // s that the tones sound at most: nothing sounds for ever

export function start(root) {
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const second = root.querySelector('[data-says="second"]');
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const line = (f) => {
    let path = '';
    for (let k = 0; k <= SAMPLES; k++) path += `${k ? 'L' : 'M'}${((k / SAMPLES) * 1000).toFixed(1)} ${(-f(k / SAMPLES) * 46).toFixed(1)}`;
    return path;
  };
  const tone = (cycles) => (t) => Math.cos(2 * Math.PI * cycles * t);
  const tall = (dB) => ((TOP - dB) / (TOP - FLOOR)) * 100;
  const grid = [0, -20].map((dB) => `<line class="spectrum__grid" x1="0" x2="1000" y1="${tall(dB)}" y2="${tall(dB)}"/>`).join('');
  const axis = PARTS.map(([, , l, r]) => `<line class="spectrum__axis" x1="${l}" x2="${r}" y1="100" y2="100"/>`).join('');
  function spectrum(name, peaks) {
    trace(name).innerHTML = grid + axis + peaks.map(([f, size]) => {
      const part = PARTS.find(([from, to]) => f >= from && f <= to);
      const dB = 20 * Math.log10(size);
      if (!part || dB <= FLOOR) return '';
      const [from, to, l, r] = part;
      const x = (l + ((f - from) / (to - from)) * (r - l)).toFixed(1);
      const kind = f < FIRST ? 'beat' : f === FIRST ? 'first' : 'second';
      return `<line class="spectrum__line spectrum__line--${kind}" x1="${x}" x2="${x}" y1="100" y2="${tall(dB).toFixed(1)}"/>`;
    }).join('');
  }
  function show(frequency) {
    const beats = (frequency - FIRST) * WINDOW;
    const [a, b] = [tone(DRAWN), tone(DRAWN + beats)];
    const swing = (t) => 2 * Math.abs(Math.cos(Math.PI * beats * t));
    trace('first').setAttribute('d', line(a));
    trace('second').setAttribute('d', line(b));
    trace('sum').setAttribute('d', line((t) => a(t) + b(t)));
    trace('envelope').setAttribute('d', line(swing) + line((t) => -swing(t)));
    const { sum, rectified } = lines(FIRST, frequency - FIRST);
    spectrum('spectrum-sum', sum);
    spectrum('spectrum-rectified', rectified);
    const d = Math.round(frequency - FIRST);
    const hertz = `${(FIRST + d).toLocaleString('en')}\u00a0Hz`;
    second.textContent = hertz;
    slider.setAttribute('aria-valuetext', hertz);
    now.textContent = d === 0
      ? '2,000 and 2,000\u00a0Hz: the sum has a constant amplitude. There is no beat.'
      : `2,000 and ${hertz}: the amplitude of the sum is modulated at ${d}\u00a0Hz. The sum has no power at ${d}\u00a0Hz; after rectification it does.`;
    sound?.high.frequency.setTargetAtTime(TONE + frequency - FIRST, sound.audio.currentTime, EASE);
  }
  // Two quiet tones as far apart as the two currents, after a press on Listen, which then reads Stop.
  // While they sound the slider retunes the second, so the beat changes under the reader's hand. They
  // fade out on Stop, when the page is hidden, when the lesson leaves the window, or after LASTS s.
  let sound = null; // { audio, high, volume, timer } while they sound
  const listen = root.querySelector('[data-listen]');
  function hush() {
    if (!sound) return;
    const { audio, volume, timer } = sound;
    sound = null;
    clearTimeout(timer);
    volume.gain.setTargetAtTime(0, audio.currentTime, EASE);
    setTimeout(() => audio.close(), 300); // once it is silent
    listen.textContent = 'Listen';
  }
  listen.addEventListener('click', () => {
    if (sound) return hush();
    const audio = new AudioContext();
    const volume = audio.createGain();
    volume.gain.value = 0;
    volume.gain.setTargetAtTime(LOUD, audio.currentTime, EASE);
    volume.connect(audio.destination);
    const [, high] = [TONE, TONE + slider.valueAsNumber - FIRST].map((f) => {
      const oscillator = audio.createOscillator();
      oscillator.frequency.value = f;
      oscillator.connect(volume);
      oscillator.start();
      return oscillator;
    });
    sound = { audio, high, volume, timer: setTimeout(hush, LASTS * 1000) };
    listen.textContent = 'Stop';
  });
  document.addEventListener('visibilitychange', () => document.hidden && hush());
  new IntersectionObserver((entries) => entries.at(-1).isIntersecting || hush()).observe(root);
  // Two equal currents first, then the second leaves the first and the beat appears.
  playOnce(root, show, (t) => FIRST + (RESTS - FIRST) * t, PART);
}
