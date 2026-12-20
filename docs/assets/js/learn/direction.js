// Lesson 5: at a point of the opening's cut (AT, in the left thalamus), both pairs' fields at 1 mA seen
// from above, their sum, and a neuron turning in the cut's plane. Where the beat is in its cycle φ, the
// sum's tip runs once around the ellipse (A + B cos φ) cos θ − B sin φ sin θ in each fast cycle; its
// long axis, along which the field peaks, swings to and fro in every beat. Along a direction n the
// two fields are a = |A·n| and b = |B·n|; the field along n swings between |a − b| and a + b, so its
// beat is 2 min(a, b). The petal is that beat for every direction; the dot is the neuron's.
import { envelope, volts } from '../home/field.js';
import { loadCut } from './cut.js';
import { playOnce } from './play.js';
import { tiMax } from './words.js';

// mm of the cut. The fields stand 49 degrees apart here, 51 in the middle point of this cut's brain, and
// lie within 12 degrees of its plane, so that the flat picture is close to the whole.
const AT = [-6, 15];
const BEAT = 100; // ms, at 10 Hz
const RESTS = 130; // ms, where the ellipse is open
const PLAYS = 5200; // ms to run there
const GHOSTS = [0, 45, 90, 135, 180]; // degrees of the beat at which a faint ellipse stands

const dot = (u, w) => u[0] * w[0] + u[1] * w[1] + u[2] * w[2];
const along = (a, b, n) => 2 * Math.min(Math.abs(dot(a, n)), Math.abs(dot(b, n)));
const direction = (degrees) => [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180), 0];

export async function start(root) {
  const cut = await loadCut(root.dataset.file);
  const { aa, bb, ab } = cut;
  const top = cut.index(AT);
  const [a, b] = [cut.vector('blue', top), cut.vector('yellow', top)];
  const most = envelope(aa[top], bb[top], ab[top]);
  // Everything shares one scale: 110 units of the picture for the largest the sum can be.
  const scale = 110 / Math.max(...[1, -1].map((s) => Math.hypot(a[0] + s * b[0], a[1] + s * b[1])));
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const point = (r, d) => [r * scale * Math.cos((d * Math.PI) / 180), -r * scale * Math.sin((d * Math.PI) / 180)];
  const arrow = (name, v) => {
    const [x, y] = [v[0] * scale, -v[1] * scale];
    [['x1', -x], ['y1', -y], ['x2', x], ['y2', y]].forEach(([k, value]) => trace(name).setAttribute(k, value.toFixed(1)));
  };
  arrow('blue', a);
  arrow('yellow', b);
  /** The sum at `phase` degrees of the beat: its ellipse as a path, and its peak as a vector. */
  function sum(phase) {
    const [c, s] = [Math.cos((phase * Math.PI) / 180), Math.sin((phase * Math.PI) / 180)];
    const [u, v] = [a.map((x, k) => x + b[k] * c), b.map((x) => -x * s)];
    const at = (t) => u.map((x, k) => x * Math.cos(t) + v[k] * Math.sin(t));
    let path = '';
    for (let k = 0; k <= 72; k++) path += `${k ? 'L' : 'M'}${at((k * Math.PI) / 36).slice(0, 2).map((x, j) => ((j ? -x : x) * scale).toFixed(1)).join(' ')}`;
    // |sum|² turns with 2 θ; it is largest at half the angle of its cosine and sine parts.
    return { path: path + 'Z', peak: at(Math.atan2(2 * dot(u, v), dot(u, u) - dot(v, v)) / 2) };
  }
  trace('ghosts').setAttribute('d', GHOSTS.map((phase) => sum(phase).path).join(''));
  // The whole petal, drawn once: the beat along every direction in the cut's plane.
  let best = 0;
  let path = '';
  for (let d = 0; d <= 360; d++) {
    const r = along(a, b, direction(d));
    if (r > along(a, b, direction(best))) best = d % 180;
    path += `${d ? 'L' : 'M'}${point(r, d).map((v) => v.toFixed(1)).join(' ')}`;
  }
  trace('petal').setAttribute('d', path + 'Z');
  const flat = along(a, b, direction(best));
  // Its name under the picture, where the petal never reaches.
  const name = root.querySelector('[data-name="petal"]');
  [['x', 0], ['y', 127], ['text-anchor', 'middle']].forEach(([k, v]) => name.setAttribute(k, v));

  // The field along the neuron over two beats, on a scale that holds the largest swing in the cut.
  const u0 = direction(best);
  const [bp, bq] = [Math.abs(dot(a, u0)), Math.abs(dot(b, u0))];
  let full = 0;
  for (let d = 0; d < 180; d++) full = Math.max(full, Math.abs(dot(a, direction(d))) + Math.abs(dot(b, direction(d))));
  const Y = (v) => (95 - (v / full) * 190).toFixed(2);
  for (const [name, v] of [['most-top', bp + bq], ['most-bottom', Math.abs(bp - bq)]]) {
    trace(name).setAttribute('y1', Y(v));
    trace(name).setAttribute('y2', Y(v));
  }

  const [clock, slider] = root.querySelectorAll('input[type="range"]');
  const now = root.querySelector('[data-now]');
  let [ms, degrees] = [RESTS, best];
  function show() {
    const u = direction(degrees);
    const { path: ellipse, peak } = sum((ms / BEAT) * 360);
    const size = Math.sqrt(dot(peak, peak));
    trace('ellipse').setAttribute('d', ellipse);
    for (const x of ['x1', 'x2']) trace('now').setAttribute(x, ((ms / (2 * BEAT)) * 1000).toFixed(1));
    const apart = Math.round((Math.acos(Math.min(1, Math.abs(dot(peak, u)) / size)) * 180) / Math.PI);
    clock.setAttribute('aria-valuetext', `${Math.round(ms)} milliseconds`);
    trace('neuron').setAttribute('transform', `rotate(${90 - degrees})`);
    // Signed: along a neuron on which the two point opposite ways, the beat is half a beat later.
    const [p, q] = [dot(a, u), dot(b, u)];
    let line = 'M0 95';
    for (let k = 0; k <= 200; k++) line += `L${k * 5} ${Y(Math.sqrt(p * p + q * q + 2 * p * q * Math.cos(4 * Math.PI * (k / 200))))}`;
    trace('band').setAttribute('d', line + 'L1000 95Z');
    const here = along(a, b, u);
    const [x, y] = point(here, degrees);
    trace('dot').setAttribute('cx', x.toFixed(1));
    trace('dot').setAttribute('cy', y.toFixed(1));
    slider.setAttribute('aria-valuetext', `${Math.round(degrees)} degrees, beat ${volts(here)}`);
    now.replaceChildren(
      `At ${Math.round(ms)}\u00a0ms the summed field peaks at ${volts(size)}, ${apart}° from this neuron. Along this neuron the beat is ${volts(here)}; the largest over all directions here, `,
      tiMax(),
      `, is ${volts(most)}${most > flat * 1.05 ? ', along a direction out of this plane' : ''}.`,
    );
  }
  // The time runs by itself once; the neuron turns only under a person's hand.
  const turn = () => {
    degrees = slider.valueAsNumber;
    slider.style.setProperty('--at', `${((degrees / Number(slider.max)) * 100).toFixed(2)}%`);
    show();
  };
  slider.value = String(best);
  slider.addEventListener('input', turn);
  turn();
  playOnce(root, (value) => {
    ms = value;
    show();
  }, (t) => RESTS * t, PLAYS);
}
