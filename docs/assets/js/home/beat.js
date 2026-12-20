// Two fast fields, one slow beat: the same cut from above, a point to move, and what each pair
// does there. The target, the currents and the point are the opening's.
import { createSlice, electrodeMark, stand as standOn } from './slice.js';
import { LOW, volts } from './field.js';

// The window shown: two beats of 100 ms. The fast waves have 200 cycles in a beat; they are drawn
// with 24 and 25 so that they can be seen (the page says so). One beat is the one cycle between them.
const BEATS = 2;
const CYCLES = [24, 25];
const FULL = 0.34; // V/m at the top of a trace; a field above it makes every trace smaller
const LEAST = 0.5; // of the plot that the sum's peak fills at least: a weak field makes every trace larger
export function startBeat(root, { state, now, currents, pickAt }) {
  const canvas = root.querySelector('canvas');
  const slices = {};
  /** Each target's cut from above, made when it is first shown. */
  function sliceOf({ id, head, data }) {
    if (slices[id]) return slices[id];
    const rim = [];
    for (let i = 0; i < data.rim.length; i += 2) rim.push([data.rim[i] / 64, data.rim[i + 1] / 64]);
    return (slices[id] = createSlice(canvas, {
      scan: { ...head.scan, shape: head.arrays.t1.shape },
      t1: data.t1,
      field: { ...head.field, shape: head.arrays.labels.shape },
      inside: data.inside,
      outline: [rim],
      range: [LOW, head.top],
    }));
  }
  let slice = sliceOf(now());
  canvas.style.aspectRatio = String(slice.aspect);

  const handle = root.querySelector('.beat__point');
  const place = (element, at) => ([element.style.left, element.style.top] = slice.percent(at).map((p) => p + '%'));
  // Each electrode stands where it is on the skin, drawn at its real size and facing in px around its foot.
  const electrodes = Array.from({ length: 4 }, (_, i) => {
    const mark = electrodeMark(`beat-electrode slice-electrode--${i < 2 ? 'a' : 'b'}`);
    canvas.parentNode.append(mark);
    return mark;
  });
  function stand() {
    const target = now();
    const { pairs, electrodes: at } = target.head;
    [...pairs.blue, ...pairs.yellow].forEach((name, i) => {
      const [foot, normal] = [at[name].slice(0, 3), at[name].slice(3)];
      const f = target.toCut(foot), tip = target.toCut(foot.map((x, k) => x + normal[k]));
      standOn(electrodes[i], slice, f, tip.map((x, k) => x - f[k]));
    });
  }

  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const [blue, yellow] = ['blue', 'yellow'].map(trace);
  const says = (name) => root.querySelector(`[data-says="${name}"]`);
  const samples = BEATS * 600;
  /** A path over the window of f, whose time runs in beats. */
  const wave = (f) => {
    let path = '';
    for (let i = 0; i <= samples; i++) path += `${i ? 'L' : 'M'}${((i / samples) * 1000).toFixed(1)} ${(-f((i / samples) * BEATS) * 100).toFixed(2)}`;
    return path;
  };
  const tone = (amplitude, cycles) => (t) => amplitude * Math.cos(2 * Math.PI * cycles * t);

  let seen = false;
  let here = null;
  let painted = null;
  function draw() {
    if (!seen || !here) return;
    if (painted !== state.solved) {
      const target = now();
      slice = sliceOf(target);
      canvas.style.aspectRatio = String(slice.aspect);
      slice.paint(target.values);
      outline();
      stand();
    }
    painted = state.solved;
    place(handle, here.at);
    // Every wave is the field at the point along one direction, that in which the envelope swings most:
    // each pair's, then their sum. So the envelope runs along the sum's crests, the sum peaks at a + b,
    // and TI_max is that peak less the trough, |a - b|. HF_peak, the highest peak along any direction,
    // can be higher than the peak shown.
    const [a, b] = here.beating;
    const peak = a + b;
    const full = Math.max(Math.min(FULL, peak / LEAST), peak) || FULL; // no trace is higher than the sum's peak
    blue.setAttribute('d', wave(tone(a / full, CYCLES[0])));
    yellow.setAttribute('d', wave(tone(b / full, CYCLES[1])));
    const [p, q] = [tone(a / full, CYCLES[0]), tone(b / full, CYCLES[1])];
    trace('fast').setAttribute('d', wave((t) => p(t) + q(t)));
    const size = (t) => Math.hypot(a + b * Math.cos(2 * Math.PI * t), b * Math.sin(2 * Math.PI * t)) / full;
    trace('envelope').setAttribute('d', wave(size) + wave((t) => -size(t)));
    root.style.setProperty('--high', String(peak / full));
    root.style.setProperty('--low', String(Math.abs(a - b) / full));
    const [mA, mB] = currents();
    says('blue').textContent = `${volts(a)} from ${mA.toFixed(1)} mA`;
    says('yellow').textContent = `${volts(b)} from ${mB.toFixed(1)} mA`;
    says('sum').textContent = volts(here.value);
    says('peak').textContent = volts(peak);
    says('place').textContent = here.place[0].toUpperCase() + here.place.slice(1);
  }

  // Only when it comes near the window, and again when its size changes.
  new IntersectionObserver(
    (entries) => {
      seen = entries.at(-1).isIntersecting;
      draw();
    },
    { rootMargin: '40% 0px' }
  ).observe(root);
  const outline = () => slice.trace(now().head.outline, '#ffffff', 0.9);
  new ResizeObserver(() => {
    if (!seen) return;
    slice.show();
    outline();
    stand();
  }).observe(canvas);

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
    let [x, y] = here.at;
    for (let i = 0; i < 12; i++) if (pickAt([(x += step[0]), (y += step[1])])) return;
  });

  /**
   * A point beside a pair: from halfway between its electrodes, or from either electrode when they
   * stand far apart, toward the middle and 6 mm into the brain; of these, where the pair's share of
   * the beat most outweighs the other's, at a place the atlas names if one of them is.
   */
  function beside(pair) {
    const { head, toCut, middle } = now();
    const [p, q] = head.pairs[pair].map((name) => toCut(head.electrodes[name]));
    let best = null;
    for (let [x, y] of [[(p[0] + q[0]) / 2, (p[1] + q[1]) / 2], p, q]) {
      const long = Math.hypot(middle[0] - x, middle[1] - y);
      const [dx, dy] = [(middle[0] - x) / long, (middle[1] - y) / long];
      for (let i = 0; i < long && !pickAt([x, y]); i++) [x, y] = [x + dx, y + dy];
      pickAt([x + 6 * dx, y + 6 * dy]);
      const [own, other] = pair === 'blue' ? here.beating : [...here.beating].reverse();
      const outweighs = (own / other) * (here.place === 'in the brain' ? 0.5 : 1);
      if (!best || outweighs > best[0]) best = [outweighs, here.at];
    }
    pickAt(best[1]);
  }
  for (const button of root.querySelectorAll('[data-go]')) {
    const { go } = button.dataset;
    button.addEventListener('click', () => (go === 'strongest' ? pickAt(null) : beside(go)));
  }
  root.classList.add('is-live');
  return {
    update(reading) {
      here = reading;
      draw();
    },
  };
}
