// Two fast fields, one slow beat: the same cut from above, a point to move, and what each pair
// does there. The montage, the currents and the point are the opening's.
import { createSlice } from './slice.js';
import { volts } from './field.js';

// The window shown: two beats of 100 ms. The fast waves have 200 cycles in a beat; they are drawn
// with 24 and 25 so that they can be seen (the page says so). One beat is the one cycle between them.
const BEATS = 2;
const CYCLES = [24, 25];
const FULL = 0.34; // V/m at the top of a trace; a field above it makes every trace smaller

export function startBeat(root, { file, state, values, currents, pickAt }) {
  const { head, data } = file;
  const canvas = root.querySelector('canvas');
  const rim = [];
  for (let i = 0; i < data.rim.length; i += 2) rim.push([data.rim[i] / 64, data.rim[i + 1] / 64]);
  const slice = createSlice(canvas, {
    scan: { ...head.scan, shape: head.arrays.t1.shape },
    t1: data.t1,
    field: { ...head.field, shape: head.arrays.labels.shape },
    inside: data.inside,
    outline: [rim],
  });
  canvas.style.aspectRatio = String(slice.aspect);

  const handle = root.querySelector('.beat__point');
  const place = (element, at) => ([element.style.left, element.style.top] = slice.percent(at).map((p) => p + '%'));
  const electrodes = Array.from({ length: 4 }, (_, i) => {
    const dot = document.createElement('span');
    dot.className = `electrode electrode--${i < 2 ? 'a' : 'b'}`;
    canvas.parentNode.append(dot);
    return dot;
  });

  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const [left, right, sum] = ['left', 'right', 'sum'].map(trace);
  const says = (name) => root.querySelector(`[data-says="${name}"]`);
  const samples = BEATS * 600;
  const wave = (f) => {
    let path = '';
    for (let i = 0; i <= samples; i++) path += `${i ? 'L' : 'M'}${((i / samples) * 1000).toFixed(1)} ${(-f(i / samples) * 100).toFixed(2)}`;
    return path;
  };
  const tone = (amplitude, cycles) => (t) => amplitude * Math.cos(2 * Math.PI * cycles * BEATS * t);

  let seen = false;
  let now = null;
  let painted = null;
  function draw() {
    if (!seen || !now) return;
    if (painted !== state.solved) {
      slice.paint(values);
      const { left, right } = head.montages[state.montage];
      [...left, ...right].forEach((name, i) => place(electrodes[i], head.electrodes[name]));
    }
    painted = state.solved;
    place(handle, now.at);
    const full = Math.max(FULL, now.alongLeft + now.alongRight);
    const [a, b] = [now.alongLeft / full, now.alongRight / full];
    const [p, q] = [tone(a, CYCLES[0]), tone(b, CYCLES[1])];
    left.setAttribute('d', wave(p));
    right.setAttribute('d', wave(q));
    sum.setAttribute('d', wave((t) => p(t) + q(t)));
    const high = a + b;
    const low = Math.abs(a - b);
    const size = (t) => Math.hypot(a + b * Math.cos(2 * Math.PI * BEATS * t), b * Math.sin(2 * Math.PI * BEATS * t));
    trace('envelope').setAttribute('d', wave(size) + wave((t) => -size(t)));
    root.style.setProperty('--high', String(high));
    root.style.setProperty('--low', String(low));
    const [mA, mB] = currents();
    says('left').textContent = `${volts(now.alongLeft)} from ${mA.toFixed(1)} mA`;
    says('right').textContent = `${volts(now.alongRight)} from ${mB.toFixed(1)} mA`;
    says('sum').textContent = `swings by ${volts(now.value)}`;
    says('place').textContent = now.place;
  }

  // Only when it comes near the window, and again when its size changes.
  new IntersectionObserver(
    ([e]) => {
      seen = e.isIntersecting;
      draw();
    },
    { rootMargin: '40% 0px' }
  ).observe(root);
  new ResizeObserver(() => seen && slice.show()).observe(canvas);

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
    let [x, y] = now.at;
    for (let i = 0; i < 12; i++) if (pickAt([(x += step[0]), (y += step[1])])) return;
  });

  /** A point beside a pair: from halfway between its electrodes inward, 6 mm into the brain. */
  function beside(side) {
    const [p, q] = head.montages[state.montage][side].map((name) => head.electrodes[name]);
    const y = (p[1] + q[1]) / 2;
    let x = (p[0] + q[0]) / 2;
    const inward = -Math.sign(x);
    while (!pickAt([x, y])) x += inward;
    pickAt([x + 6 * inward, y]);
  }
  for (const button of root.querySelectorAll('[data-go]')) {
    const { go } = button.dataset;
    button.addEventListener('click', () => (go === 'strongest' ? pickAt(null) : beside(go)));
  }
  root.classList.add('is-live');
  return {
    update(reading) {
      now = reading;
      draw();
    },
  };
}
