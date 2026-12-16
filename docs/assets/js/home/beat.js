// Two fast fields, one slow beat: the same cut from above, a point to move, and what each pair
// does there. The target, the currents and the point are the opening's.
import { createSlice } from './slice.js';
import { LOW, volts } from './field.js';

// The window shown: two beats of 100 ms. The fast waves have 200 cycles in a beat; they are drawn
// with 24 and 25 so that they can be seen (the page says so). One beat is the one cycle between them.
const BEATS = 2;
const CYCLES = [24, 25];
const FULL = 0.34; // V/m at the top of a trace; a field above it makes every trace smaller
// The stimulation electrode as the 3D head draws it (head.js): a housing 12.6 mm across and 2.2 mm
// high, with its back 8.6 mm across.
const HOUSING = { radius: 6.3, high: 2.2, back: 4.3 };
const NS = 'http://www.w3.org/2000/svg';

/** Points of the plane (mm), convex hull, counter-clockwise. */
function hull(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list) => list.reduce((h, q) => {
    while (h.length > 1 && cross(h.at(-2), h.at(-1), q) <= 0) h.pop();
    return [...h, q];
  }, []);
  const lower = half(p), upper = half(p.reverse());
  return [...lower.slice(0, -1), ...upper.slice(0, -1)];
}

/**
 * An electrode seen from above the cut: its foot and normal in the cut's frame (mm) give the outline
 * of the housing and of its back, each as points of the cut's plane.
 */
export function seenFromAbove(foot, normal) {
  const n = normal.map((x) => x / Math.hypot(...normal));
  const pick = Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const u = cross(n, pick).map((x, _, a) => x / Math.hypot(...a));
  const v = cross(n, u);
  const ring = (radius, high) => Array.from({ length: 48 }, (_, i) => {
    const t = (i / 48) * 2 * Math.PI;
    return [0, 1].map((k) => foot[k] + n[k] * high + radius * (Math.cos(t) * u[k] + Math.sin(t) * v[k]));
  });
  return { housing: hull([...ring(HOUSING.radius, 0), ...ring(HOUSING.radius, HOUSING.high)]), back: hull(ring(HOUSING.back, HOUSING.high)) };
}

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
    const mark = document.createElement('span');
    mark.className = `beat-electrode beat-electrode--${i < 2 ? 'a' : 'b'}`;
    mark.innerHTML = `<svg viewBox="-40 -40 80 80" aria-hidden="true"><polygon class="beat-electrode__housing"/><polygon class="beat-electrode__back"/></svg>`;
    canvas.parentNode.append(mark);
    return mark;
  });
  function stand() {
    const target = now();
    const { pairs, electrodes: at } = target.head;
    const perMm = ((slice.percent([1, 0])[0] - slice.percent([0, 0])[0]) / 100) * canvas.clientWidth;
    [...pairs.blue, ...pairs.yellow].forEach((name, i) => {
      const [foot, normal] = [at[name].slice(0, 3), at[name].slice(3)];
      const f = target.toCut(foot), tip = target.toCut(foot.map((x, k) => x + normal[k]));
      const shape = seenFromAbove(f, tip.map((x, k) => x - f[k]));
      const px = (list) => list.map(([x, y]) => `${((x - f[0]) * perMm).toFixed(2)},${(-(y - f[1]) * perMm).toFixed(2)}`).join(' ');
      const [housing, back] = electrodes[i].querySelectorAll('polygon');
      housing.setAttribute('points', px(shape.housing));
      back.setAttribute('points', px(shape.back));
      place(electrodes[i], f);
    });
  }

  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const [blue, yellow, sum] = ['blue', 'yellow', 'sum'].map(trace);
  const says = (name) => root.querySelector(`[data-says="${name}"]`);
  const samples = BEATS * 600;
  const wave = (f) => {
    let path = '';
    for (let i = 0; i <= samples; i++) path += `${i ? 'L' : 'M'}${((i / samples) * 1000).toFixed(1)} ${(-f(i / samples) * 100).toFixed(2)}`;
    return path;
  };
  const tone = (amplitude, cycles) => (t) => amplitude * Math.cos(2 * Math.PI * cycles * BEATS * t);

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
    const full = Math.max(FULL, here.alongBlue + here.alongYellow);
    const [a, b] = [here.alongBlue / full, here.alongYellow / full];
    const [p, q] = [tone(a, CYCLES[0]), tone(b, CYCLES[1])];
    blue.setAttribute('d', wave(p));
    yellow.setAttribute('d', wave(q));
    sum.setAttribute('d', wave((t) => p(t) + q(t)));
    const high = a + b;
    const low = Math.abs(a - b);
    const size = (t) => Math.hypot(a + b * Math.cos(2 * Math.PI * BEATS * t), b * Math.sin(2 * Math.PI * BEATS * t));
    trace('envelope').setAttribute('d', wave(size) + wave((t) => -size(t)));
    root.style.setProperty('--high', String(high));
    root.style.setProperty('--low', String(low));
    const [mA, mB] = currents();
    says('blue').textContent = `${volts(here.alongBlue)} from ${mA.toFixed(1)} mA`;
    says('yellow').textContent = `${volts(here.alongYellow)} from ${mB.toFixed(1)} mA`;
    says('sum').textContent = `swings by ${volts(here.value)}`;
    says('place').textContent = here.place[0].toUpperCase() + here.place.slice(1);
  }

  // Only when it comes near the window, and again when its size changes.
  new IntersectionObserver(
    ([e]) => {
      seen = e.isIntersecting;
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
      const [own, other] = pair === 'blue' ? [here.alongBlue, here.alongYellow] : [here.alongYellow, here.alongBlue];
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
