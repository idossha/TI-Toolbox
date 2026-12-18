// Lesson 4: a walk from the left ear to the right through the beat's strongest point on the opening's
// cut. Each pair's field (vectors averaged over a band 6 mm either side of the walk) and the beat,
// TI_max of the two, for the current shared as the slider says.
import { envelope, volts } from '../home/field.js';
import { loadCut } from './cut.js';
import { playOnce } from './play.js';

const BAND = 4; // rows of 1.5 mm either side of the walk
const TOP = 0.25; // V/m at the top of the plot; nearer the electrodes the lines leave it
const TICKS = [0.1, 0.2];
const SWAY = 4200; // ms to one side, to the other and back

/** The walk: for each column with brain in the band, x (mm from the middle) and both pairs' averaged vectors at 1 mA. */
function walk(cut) {
  const { n, data, columns, aa, bb, ab, head } = cut;
  let top = 0;
  for (let i = 0; i < n; i++) if (data.inside[i] && envelope(aa[i], bb[i], ab[i]) > envelope(aa[top], bb[top], ab[top])) top = i;
  const row = Math.floor(top / columns);
  const steps = [];
  for (let c = 0; c < columns; c++) {
    const [a, b] = [[0, 0, 0], [0, 0, 0]];
    let count = 0;
    for (let r = row - BAND; r <= row + BAND; r++) {
      const i = r * columns + c;
      if (!data.inside[i]) continue;
      count++;
      const [p, q] = [cut.vector('blue', i), cut.vector('yellow', i)];
      for (let j = 0; j < 3; j++) [a[j], b[j]] = [a[j] + p[j], b[j] + q[j]];
    }
    if (count) steps.push({ x: head.field.x + c * head.field.step, a: a.map((v) => v / count), b: b.map((v) => v / count) });
  }
  return steps;
}

/** Both fields and the beat along the walk, for `split` of the current (blue 1 + split, yellow 1 − split mA). */
function profile(steps, split) {
  const dot = (u, w) => u[0] * w[0] + u[1] * w[1] + u[2] * w[2];
  return steps.map(({ x, a, b }) => {
    const [p, q] = [a.map((v) => v * (1 + split)), b.map((v) => v * (1 - split))];
    return { x, blue: Math.sqrt(dot(p, p)), yellow: Math.sqrt(dot(q, q)), beat: envelope(dot(p, p), dot(q, q), dot(p, q)) };
  });
}

export async function start(root) {
  const steps = walk(await loadCut(root.dataset.file));
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const ends = [steps[0].x, steps.at(-1).x];
  const X = (x) => ((x - ends[0]) / (ends[1] - ends[0])) * 1000;
  const Y = (v) => 400 - (v / TOP) * 400; // above the top the plot cuts the line off
  const line = (list, key) => list.map((s, k) => `${k ? 'L' : 'M'}${X(s.x).toFixed(1)} ${Y(s[key]).toFixed(1)}`).join('');
  trace('ticks').innerHTML = TICKS.map((v) => `<line class="profile__grid" x1="0" x2="1000" y1="${Y(v)}" y2="${Y(v)}"/>`).join('');
  for (const v of TICKS) root.querySelector(`[data-tick="${v}"]`).style.top = Y(v) / 4 + '%';
  root.querySelector('[data-middle]').style.left = X(0) / 10 + '%';

  function show(value) {
    const split = Math.round(value * 100) / 100;
    const list = profile(steps, split);
    trace('blue').setAttribute('d', line(list, 'blue'));
    trace('yellow').setAttribute('d', line(list, 'yellow'));
    trace('beat').setAttribute('d', `M${X(ends[0])} 400` + list.map((s) => `L${X(s.x).toFixed(1)} ${Y(s.beat).toFixed(1)}`).join('') + `L${X(ends[1])} 400Z`);
    const peak = list.reduce((best, s) => (s.beat > best.beat ? s : best));
    const [mA, mB] = [1 + split, 1 - split].map((m) => m.toFixed(1) + ' mA');
    root.querySelector('[data-current="blue"]').textContent = mA;
    root.querySelector('[data-current="yellow"]').textContent = mB;
    slider.style.setProperty('--at', `${(0.5 + split / 1.6) * 100}%`);
    slider.setAttribute('aria-valuetext', `blue pair ${mA}, yellow pair ${mB}`);
    const side = Math.abs(peak.x) < 1 ? 'in the middle' : `${Math.round(Math.abs(peak.x))} mm ${peak.x < 0 ? 'left' : 'right'} of the middle`;
    now.textContent = `Blue ${mA}, yellow ${mB}: the beat peaks ${side} at ${volts(peak.beat)}, where the two fields are ${volts(peak.blue)} and ${volts(peak.yellow)}.`;
  }
  playOnce(root, show, (t) => -0.8 * Math.sin(Math.PI * (1 - Math.cos(Math.PI * t))), SWAY);
}
