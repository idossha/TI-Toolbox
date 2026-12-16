// Lesson 5: at the beat's strongest point of the opening's cut (in the right thalamus), both pairs'
// fields at 1 mA seen from above, and a neuron turning in the cut's plane. Along a direction n the
// two fields are a = |A·n| and b = |B·n|; the field along n swings between |a − b| and a + b, so its
// beat is 2 min(a, b). The petal is that beat for every direction; the dot is the neuron's.
import { envelope, volts } from '../home/field.js';
import { loadCut } from './cut.js';
import { playOnce } from './play.js';
import { tiMax } from './words.js';

const TURN = 4200; // ms to turn to one side, to the other and back

const dot = (u, w) => u[0] * w[0] + u[1] * w[1] + u[2] * w[2];
const along = (a, b, n) => 2 * Math.min(Math.abs(dot(a, n)), Math.abs(dot(b, n)));
const direction = (degrees) => [Math.cos((degrees * Math.PI) / 180), Math.sin((degrees * Math.PI) / 180), 0];

export async function start(root) {
  const cut = await loadCut(root.dataset.file);
  const { n, data, aa, bb, ab } = cut;
  let top = 0;
  for (let i = 0; i < n; i++) if (data.inside[i] && envelope(aa[i], bb[i], ab[i]) > envelope(aa[top], bb[top], ab[top])) top = i;
  const [a, b] = [cut.vector('blue', top), cut.vector('yellow', top)];
  const most = envelope(aa[top], bb[top], ab[top]);
  // The field lines and the petal share one scale: 110 units of the picture for the largest of them.
  const scale = 110 / Math.max(most, Math.hypot(a[0], a[1]), Math.hypot(b[0], b[1]));
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const point = (r, d) => [r * scale * Math.cos((d * Math.PI) / 180), -r * scale * Math.sin((d * Math.PI) / 180)];
  const arrow = (name, v) => {
    const [x, y] = [v[0] * scale, -v[1] * scale];
    [['x1', -x], ['y1', -y], ['x2', x], ['y2', y]].forEach(([k, value]) => trace(name).setAttribute(k, value.toFixed(1)));
  };
  arrow('blue', a);
  arrow('yellow', b);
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

  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  function show(degrees) {
    const u = direction(degrees);
    trace('neuron').setAttribute('transform', `rotate(${90 - degrees})`);
    const [p, q] = [Math.abs(dot(a, u)), Math.abs(dot(b, u))];
    let line = 'M0 95';
    for (let k = 0; k <= 200; k++) line += `L${k * 5} ${Y(Math.sqrt(p * p + q * q + 2 * p * q * Math.cos(4 * Math.PI * (k / 200))))}`;
    trace('band').setAttribute('d', line + 'L1000 95Z');
    const here = along(a, b, u);
    const [x, y] = point(here, degrees);
    trace('dot').setAttribute('cx', x.toFixed(1));
    trace('dot').setAttribute('cy', y.toFixed(1));
    slider.setAttribute('aria-valuetext', `${Math.round(degrees)} degrees, beat ${volts(here)}`);
    now.replaceChildren(
      `Along this neuron the beat is ${volts(here)}. The largest that any direction sees here, `,
      tiMax(),
      `, is ${volts(most)}${most > flat * 1.05 ? ', along a direction out of this cut' : ''}.`,
    );
  }
  // It rests along the larger part of the two fields, where the beat is clear, and turns no further
  // than the slider does: there the drawing would jump from head to foot.
  const reach = Math.min(best, 179 - best, 80);
  playOnce(root, show, (t) => best + reach * Math.sin(Math.PI * (1 - Math.cos(Math.PI * t))), TURN);
}
