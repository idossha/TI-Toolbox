// Lesson 3: the opening's cut, a point on it to move, and both pairs' fields at that point: 2,000 Hz,
// the slider's frequency, their sum with its envelope, and the sum's spectrum before and after
// rectification. Every wave is the field along n*, the direction in which the envelope swings most:
// a = E1·n* and b = E2·n*, signed, with n* turned so that a > 0, and both currents in phase at t = 0. So
// the envelope runs between ||a| - |b|| and |a| + |b|, and its swing, 2 min(|a|, |b|), is TI_max, the
// map's value at the point. hf_peak, the largest |E(t)| in any direction, can be higher than the peak
// shown. Over the window the first field has 400 cycles, too narrow to see. It is drawn with 48 and the
// second with as many more as it truly has, so the two drift apart and meet again as they do.
import { LOW, alongBeat, envelope } from '../home/field.js';
import { cutSlice, loadCut } from './cut.js';
import { playOnce } from './play.js';
import { lines } from './spectrum.js';

const FIRST = 2000; // Hz
const WINDOW = 0.2; // s
const DRAWN = 48;
const SAMPLES = 1600;
const RESTS = 2010; // Hz
// One scale at every point, so that a weaker field is drawn smaller. Beside the skull the sum peaks at up
// to 0.34 V/m and stands a little out of its plot.
const FULL = 0.3; // V/m at the top of a trace
const LEVEL = 0.1; // V/m at 0 dB
// The spectra's broken axis: [from Hz, to Hz, left, right], the places in thousandths of its width; the
// power runs from FLOOR to TOP dB, 0 being that of a field of LEVEL (learn.md has the ticks).
const PARTS = [[0, 80, 0, 470], [1980, 2060, 530, 1000]];
const [FLOOR, TOP] = [-40, 10];
const PART = 2600; // ms in which the second frequency leaves the first
const TONE = 330; // Hz, the lower of the two tones played on request
const LOUD = 0.05;
const EASE = 0.03; // s, the time constant of every change in loudness or pitch: no click
const LASTS = 30; // s that the tones sound at most: nothing sounds for ever
// Three decimals: two would show fields of 0.0849 and 0.0856 V/m as 0.08 and 0.09.
const volts = (v) => `${v.toFixed(3)}\u00a0V/m`;
const signed = (v) => `${v < 0 ? '\u2212' : ''}${Math.abs(v).toFixed(3)}\u00a0V/m`;

export async function start(root) {
  const cut = await loadCut(root.dataset.file);
  const { head, data, n, aa, bb, ab } = cut;
  const values = new Float32Array(n);
  let strongest = 0;
  let middle = [0, 0, 0];
  for (let i = 0; i < n; i++) {
    if (!data.inside[i]) continue;
    values[i] = envelope(aa[i], bb[i], ab[i]);
    if (values[i] > values[strongest]) strongest = i;
    middle = middle.map((m, k) => m + [...cut.at(i), 1][k]);
  }
  middle = [middle[0] / middle[2], middle[1] / middle[2]];
  const { slice, paint } = cutSlice(root, cut, [LOW, head.top]);
  paint(values);

  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const says = (name) => root.querySelector(`[data-says="${name}"]`);
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const line = (f) => {
    let path = '';
    for (let k = 0; k <= SAMPLES; k++) path += `${k ? 'L' : 'M'}${((k / SAMPLES) * 1000).toFixed(1)} ${(-f(k / SAMPLES) * 100).toFixed(1)}`;
    return path;
  };
  const tone = (size, cycles) => (t) => size * Math.cos(2 * Math.PI * cycles * t);
  const tall = (dB) => ((TOP - dB) / (TOP - FLOOR)) * 100;
  const grid = [0, -20].map((dB) => `<line class="spectrum__grid" x1="0" x2="1000" y1="${tall(dB)}" y2="${tall(dB)}"/>`).join('');
  const axis = PARTS.map(([, , l, r]) => `<line class="spectrum__axis" x1="${l}" x2="${r}" y1="100" y2="100"/>`).join('');
  function spectrum(name, peaks) {
    trace(name).innerHTML = grid + axis + peaks.map(([f, size]) => {
      const part = PARTS.find(([from, to]) => f >= from && f <= to);
      const dB = 20 * Math.log10(size);
      if (!part || !(dB > FLOOR)) return '';
      const [from, to, l, r] = part;
      const x = (l + ((f - from) / (to - from)) * (r - l)).toFixed(1);
      const kind = f < FIRST ? 'beat' : f === FIRST ? 'first' : 'second';
      return `<line class="spectrum__line spectrum__line--${kind}" x1="${x}" x2="${x}" y1="100" y2="${tall(dB).toFixed(1)}"/>`;
    }).join('');
  }

  let here = strongest;
  let frequency = FIRST;
  /** [a, b]: both fields along n*, b negative where E1 and E2 point more than 90 degrees apart. */
  const fields = () => {
    const [a, b] = alongBeat(aa[here], bb[here], ab[here]);
    return [a, ab[here] < 0 ? -b : b];
  };
  /** Both fields as parts of the stronger one. */
  const parts = () => fields().map((v, _, both) => Math.abs(v) / Math.max(...both.map(Math.abs)));
  function draw() {
    const beats = (frequency - FIRST) * WINDOW;
    const [a, b] = fields();
    const d = Math.round(frequency - FIRST);
    // With a beat the envelope runs from the trough to the peak; at one frequency, in phase, it stays at |a + b|.
    const [peak, trough] = d === 0 ? [Math.abs(a + b), Math.abs(a + b)] : [Math.abs(a) + Math.abs(b), Math.abs(Math.abs(a) - Math.abs(b))];
    const [p, q] = [tone(a / FULL, DRAWN), tone(b / FULL, DRAWN + beats)];
    const size = (t) => Math.hypot(a + b * Math.cos(2 * Math.PI * beats * t), b * Math.sin(2 * Math.PI * beats * t)) / FULL;
    trace('first').setAttribute('d', line(p));
    trace('second').setAttribute('d', line(q));
    trace('sum').setAttribute('d', line((t) => p(t) + q(t)));
    trace('envelope').setAttribute('d', line(size) + line((t) => -size(t)));
    root.style.setProperty('--high', String(peak / FULL));
    root.style.setProperty('--low', String(trough / FULL));
    root.classList.toggle('is-flat', d === 0);
    const { sum, rectified } = lines(FIRST, frequency - FIRST, a / LEVEL, b / LEVEL);
    spectrum('spectrum-sum', sum);
    spectrum('spectrum-rectified', rectified);
    const hertz = `${(FIRST + d).toLocaleString('en')}\u00a0Hz`;
    says('second').textContent = hertz;
    says('blue').textContent = `${signed(a)} along n*`;
    says('yellow').textContent = `${signed(b)} along n*`;
    says('peak').textContent = volts(peak);
    says('swing').textContent = volts(values[here]);
    slider.setAttribute('aria-valuetext', hertz);
    const named = head.places[data.labels[here]];
    const place = named ? (/^(left|right) /.test(named) ? 'the ' + named : named) : 'the brain';
    const [e1, e2] = [Math.sqrt(aa[here]), Math.sqrt(bb[here])];
    const apart = (Math.acos(Math.max(-1, Math.min(1, ab[here] / (e1 * e2)))) * 180) / Math.PI;
    const fieldsAre = `The two fields are ${e1.toFixed(3)} and ${volts(e2)} long, ${Math.round(apart)}\u00b0 apart.`;
    now.textContent = d === 0
      ? `In ${place}, with both fields at 2,000\u00a0Hz and in phase, the amplitude of the sum along n* is constant at ${volts(peak)}: there is no beat. ${fieldsAre}`
      : `In ${place}, the amplitude of the sum along n* is modulated at ${d}\u00a0Hz, between ${trough.toFixed(3)} and ${volts(peak)}. ${fieldsAre}`;
    const point = root.querySelector('.beat__point');
    [point.style.left, point.style.top] = slice.percent(cut.at(here)).map((v) => v + '%');
    if (!sound) return;
    const { audio, tones } = sound;
    tones[1].oscillator.frequency.setTargetAtTime(TONE + frequency - FIRST, audio.currentTime, EASE);
    parts().forEach((loud, k) => tones[k].part.gain.setTargetAtTime(loud, audio.currentTime, EASE));
  }

  /** Reads a point of the cut in mm; false where there is no brain. */
  function pickAt(mm) {
    const i = cut.index(mm);
    if (i < 0) return false;
    here = i;
    draw();
    return true;
  }
  const canvas = root.querySelector('canvas');
  const move = (e) => {
    const box = canvas.getBoundingClientRect();
    pickAt(slice.mm(e.clientX - box.left, e.clientY - box.top));
  };
  canvas.addEventListener('pointerdown', (e) => {
    canvas.setPointerCapture(e.pointerId);
    move(e);
  });
  canvas.addEventListener('pointermove', (e) => e.buttons && move(e));
  canvas.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: [-3, 0], ArrowRight: [3, 0], ArrowUp: [0, 3], ArrowDown: [0, -3] }[e.key];
    if (!step) return;
    e.preventDefault();
    // Over a ventricle or a fold the point goes on to the next brain.
    let [x, y] = cut.at(here);
    for (let i = 0; i < 12; i++) if (pickAt([(x += step[0]), (y += step[1])])) return;
  });

  /**
   * A point beside a pair: from halfway between its electrodes, or from either electrode, toward the
   * middle and 6 mm into the brain; of these, where the pair's field most outweighs the other's, at a
   * place the atlas names if one of them is.
   */
  function beside(pair) {
    const [p, q] = head.pairs[pair].map((name) => cut.toCut(head.electrodes[name].slice(0, 3)));
    let best = [0, strongest];
    for (let [x, y] of [[(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], p, q]) {
      const long = Math.hypot(middle[0] - x, middle[1] - y);
      const [dx, dy] = [(middle[0] - x) / long, (middle[1] - y) / long];
      let i = cut.index([x, y]);
      for (let k = 0; k < long && i < 0; k++) i = cut.index([(x += dx), (y += dy)]);
      const deeper = cut.index([x + 6 * dx, y + 6 * dy]);
      if (deeper >= 0) i = deeper;
      if (i < 0) continue;
      const [a, b] = alongBeat(aa[i], bb[i], ab[i]);
      const outweighs = (pair === 'blue' ? a / b : b / a) * (head.places[data.labels[i]] ? 1 : 0.5);
      if (outweighs > best[0]) best = [outweighs, i];
    }
    return best[1];
  }
  for (const button of root.querySelectorAll('[data-go]')) {
    const { go } = button.dataset;
    button.addEventListener('click', () => {
      here = go === 'strongest' ? strongest : beside(go);
      draw();
    });
  }

  // Two quiet tones as far apart as the two currents and as loud as their fields at the point, after a press on Listen, which then reads Stop.
  // While they sound the slider retunes the second, so the beat changes under the reader's hand. They
  // fade out on Stop, when the page is hidden, when the lesson leaves the window, or after LASTS s.
  let sound = null; // { audio, tones, volume, timer } while they sound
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
    const [p, q] = parts().map((loud, k) => {
      const oscillator = audio.createOscillator();
      const part = audio.createGain();
      oscillator.frequency.value = TONE + k * (slider.valueAsNumber - FIRST);
      part.gain.value = loud;
      oscillator.connect(part).connect(volume);
      oscillator.start();
      return { oscillator, part };
    });
    sound = { audio, tones: [p, q], volume, timer: setTimeout(hush, LASTS * 1000) };
    listen.textContent = 'Stop';
  });
  document.addEventListener('visibilitychange', () => document.hidden && hush());
  new IntersectionObserver((entries) => entries.at(-1).isIntersecting || hush()).observe(root);
  // Two equal frequencies first, then the second leaves the first and the beat appears.
  playOnce(root, (value) => {
    frequency = value;
    draw();
  }, (t) => FIRST + (RESTS - FIRST) * t, PART);
}
