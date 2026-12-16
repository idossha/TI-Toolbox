// Lesson 3: two currents of equal size at 2,000 Hz and at the slider's frequency, and their sum, which
// swells and fades at their difference: its envelope is 2 |cos(π Δf t)|. Over the window shown the first
// has 400 cycles, too narrow to see. It is drawn with 48 and the second with as many more as it truly
// has, so the two drift apart and meet again as they do (the page says so).
import { playOnce } from './play.js';

const FIRST = 2000; // Hz
const WINDOW = 0.2; // s
const DRAWN = 48;
const SAMPLES = 1600;
const RESTS = 2010; // Hz
const PART = 2600; // ms in which the second current leaves the first
const TONE = 330; // Hz, the lower of the two tones played on request
const LOUD = 0.05;
const PLAYS = 3; // s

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
  function show(frequency) {
    const beats = (frequency - FIRST) * WINDOW;
    const [a, b] = [tone(DRAWN), tone(DRAWN + beats)];
    const swing = (t) => 2 * Math.abs(Math.cos(Math.PI * beats * t));
    trace('first').setAttribute('d', line(a));
    trace('second').setAttribute('d', line(b));
    trace('sum').setAttribute('d', line((t) => a(t) + b(t)));
    trace('envelope').setAttribute('d', line(swing) + line((t) => -swing(t)));
    const d = Math.round(frequency - FIRST);
    const hertz = `${(FIRST + d).toLocaleString('en')} Hz`;
    second.textContent = hertz;
    slider.setAttribute('aria-valuetext', hertz);
    now.textContent = d === 0
      ? '2,000 and 2,000 Hz: the two add up to one current that never swells or fades. There is no beat.'
      : `2,000 and ${hertz}: the sum swells and fades ${d} time${d === 1 ? '' : 's'} a second. Shown: 0.2 seconds, with about one fast cycle in eight, so that you can see them.`;
  }
  // Two equal currents first, then the second leaves the first and the beat appears.
  playOnce(root, show, (t) => FIRST + (RESTS - FIRST) * t, PART);

  // Two quiet tones as far apart as the two currents, after a press, for three seconds. Pressing again
  // starts them anew; moving the slider or leaving the page ends them.
  let audio = null;
  function hush() {
    audio?.close();
    audio = null;
    delete root.dataset.sounding;
  }
  root.querySelector('[data-listen]').addEventListener('click', () => {
    hush();
    const mine = (audio = new AudioContext());
    const d = Math.round(slider.valueAsNumber) - FIRST;
    const end = mine.currentTime + PLAYS;
    const volume = mine.createGain();
    volume.gain.setValueAtTime(0, mine.currentTime);
    volume.gain.linearRampToValueAtTime(LOUD, mine.currentTime + 0.1);
    volume.gain.setValueAtTime(LOUD, end - 0.3);
    volume.gain.linearRampToValueAtTime(0, end);
    volume.connect(mine.destination);
    for (const f of [TONE, TONE + d]) {
      const sound = mine.createOscillator();
      sound.frequency.value = f;
      sound.connect(volume);
      sound.start();
      sound.stop(end);
      sound.onended = () => audio === mine && hush();
    }
    root.dataset.sounding = String(d);
  });
  slider.addEventListener('input', hush);
  document.addEventListener('visibilitychange', hush);
}
