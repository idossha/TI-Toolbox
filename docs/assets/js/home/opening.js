// The opening and the beat share one head, one cut through the thalamus, one split of the current and one point.
import { LOW, envelope, load, volts } from './field.js';
import { createHead } from './head.js';
import { startBeat } from './beat.js';

const FIRST = 'thalamus';
const still = matchMedia('(prefers-reduced-motion: reduce)');
const [SWEEP, BACK] = [3200, 300]; // ms: the welcome, and its way back to the middle when cut short
const LONGEST = 160; // ms of the welcome that one frame may cover
const STOPS = ['input', 'pointerdown', 'keydown', 'wheel', 'touchstart'];

export async function startOpening(root, beat) {
  const targets = {};
  let scene = null;
  function prepare(id, { head, data }) {
    const [rows, columns] = head.arrays.labels.shape;
    const n = rows * columns;
    const { origin, axes } = head;
    let middle = [0, 0, 0];
    for (let i = 0; i < n; i++) {
      if (data.inside[i]) middle = [middle[0] + (i % columns), middle[1] + ((i / columns) | 0), middle[2] + 1];
    }
    scene?.add(id, { head, data });
    // The target's labels are those the atlas names after it ("left thalamus" for "Thalamus"), and
    // `near` marks the points of the cut within 3 mm of one of its points.
    const called = head.name.toLowerCase();
    const mine = new Set(Object.keys(head.places).filter((k) => [called, 'left ' + called, 'right ' + called].includes(head.places[k])).map(Number));
    const near = new Uint8Array(n);
    const reach = Math.floor(3 / head.field.step);
    for (let i = 0; i < n; i++) {
      if (!mine.has(data.labels[i])) continue;
      const [r, c] = [(i / columns) | 0, i % columns];
      for (let dr = -reach; dr <= reach; dr++) {
        for (let dc = -reach; dc <= reach; dc++) {
          const [rr, cc] = [r + dr, c + dc];
          if (rr >= 0 && cc >= 0 && rr < rows && cc < columns && Math.hypot(dr, dc) * head.field.step <= 3) near[rr * columns + cc] = 1;
        }
      }
    }
    return (targets[id] = {
      called, mine, near,
      id, head, data, rows, columns, n,
      values: new Float32Array(n),
      /** Both pairs' squared fields and their product at every sample of the cut, 1 mA in each. */
      products: null,
      /** A point of the head in the cut's frame. */
      toCut: (p) => axes.map((axis) => axis.reduce((sum, a, i) => sum + a * (p[i] - origin[i]), 0)),
      // The middle of the brain on the cut, where a walk from a pair inward goes.
      middle: [head.field.x + (middle[0] / middle[2]) * head.field.step, head.field.y - (middle[1] / middle[2]) * head.field.step],
    });
  }
  const first = prepare(FIRST, await load(root.dataset.file));

  // `solved` counts the changes of the field, so that a scene knows when to paint it again.
  const state = { ...first.head.view, target: FIRST, split: 0, point: null, solved: 0, low: LOW };
  const now = () => targets[state.target];

  function dotted() {
    const r = now();
    if (r.products) return r.products;
    const { n, data, head } = r;
    const made = [0, 1, 2].map(() => new Float32Array(n));
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < 3; j++) {
        const a = data.blue[j * n + i] * head.field.unit;
        const b = data.yellow[j * n + i] * head.field.unit;
        made[0][i] += a * a;
        made[1][i] += b * b;
        made[2][i] += a * b;
      }
    }
    return (r.products = made);
  }
  const currents = () => [1 + state.split, 1 - state.split];
  const at = (i) => {
    const [p, q] = currents();
    const [aa, bb, ab] = dotted();
    return [aa[i] * p * p, bb[i] * q * q, ab[i] * p * q];
  };
  function read(i) {
    const { head, data, columns, called, mine, near } = now();
    const [aa, bb, ab] = at(i);
    const place = head.places[data.labels[i]];
    const named = place ? (/^(left|right) /.test(place) ? 'the ' + place : place) : 'the brain';
    return {
      index: i,
      at: [head.field.x + (i % columns) * head.field.step, head.field.y - ((i / columns) | 0) * head.field.step],
      blue: Math.sqrt(aa),
      yellow: Math.sqrt(bb),
      // Along the envelope's own direction the weaker field has half of it; the stronger has at least that.
      ...along(aa, bb, ab),
      value: envelope(aa, bb, ab),
      // Where it is: in the target, beside it (within 3 mm), or what the atlas calls the place.
      place: mine.has(data.labels[i]) ? 'in ' + named : near[i] ? 'beside the ' + called : 'in ' + named,
    };
  }
  function nearest([x, y]) {
    const { head, data, rows, columns } = now();
    const c = Math.round((x - head.field.x) / head.field.step);
    const r = Math.round((head.field.y - y) / head.field.step);
    const i = r * columns + c;
    return c >= 0 && r >= 0 && c < columns && r < rows && data.inside[i] ? i : -1;
  }
  let strongest = null;
  function solve() {
    const { n, data, values } = now();
    let best = 0;
    for (let i = 0; i < n; i++) {
      values[i] = data.inside[i] ? envelope(...at(i)) : 0;
      if (values[i] > values[best]) best = i;
    }
    strongest = read(best);
    state.solved++;
  }

  const canvas = root.querySelector('canvas');
  scene = createHead(canvas, first.data);
  scene?.add(FIRST, first);
  const mark = root.querySelector('.scene__mark');
  const sides = [...root.querySelectorAll('.scene__side')];
  const value = root.querySelector('[data-value]');
  const place = root.querySelector('[data-place]');
  const back = root.querySelector('[data-strongest]');
  const above = root.querySelector('[data-above]');
  const top = root.querySelector('[data-top]');
  const scale = root.querySelector('.scale');
  // Face to face with the head its right is on the left; from above its left is.
  const sets = [controls(root, -1), ...(beat ? [controls(beat, 1)] : [])];
  const other = beat && startBeat(beat, { state, now, currents, pickAt });

  /** A slider. Both show the same; the spot follows the handle. */
  function controls(area, toward) {
    const slider = area.querySelector('input[type="range"]');
    const part = (name, pair) => area.querySelector(`[data-${name}="${pair}"]`);
    slider.addEventListener('input', () => {
      setSplit(toward * slider.valueAsNumber);
    });
    return () => {
      const [blue, yellow] = currents().map((mA) => mA.toFixed(1) + ' mA');
      const { pairs } = now().head;
      slider.value = String(toward * state.split);
      slider.style.setProperty('--at', `${(0.5 + (toward * state.split) / 1.6) * 100}%`);
      slider.setAttribute('aria-valuetext', `blue pair ${blue}, yellow pair ${yellow}`);
      part('names', 'blue').textContent = pairs.blue.join('–');
      part('names', 'yellow').textContent = pairs.yellow.join('–');
      part('current', 'blue').textContent = blue;
      part('current', 'yellow').textContent = yellow;
    };
  }

  const reading = () => (state.point === null ? strongest : read(state.point));
  const put = (element, [x, y]) => (element.style.translate = `${x}px ${y}px`);

  let sweep = 0;
  let frame = 0;
  const redraw = () => (frame ||= requestAnimationFrame(paint));
  function paint() {
    frame = 0;
    if (!scene) return;
    scene.draw(state);
    if (!canvas.width) return;
    put(mark, scene.project([...reading().at, 0]));
    sides.forEach((s) => put(s, scene.project([s.textContent === 'L' ? -97 : 97, 0, 0])));
  }
  function tell() {
    const shown = reading();
    const { top: highest } = now().head;
    value.textContent = volts(shown.value);
    place.textContent = shown.place + (state.point === null ? ', strongest on this cut' : '');
    back.hidden = state.point === null;
    top.textContent = highest.toFixed(2);
    above.hidden = strongest.value < highest + 0.005;
    scale.setAttribute('aria-label', `Color scale from ${LOW.toFixed(2)} to ${highest.toFixed(2)}${above.hidden ? '' : ' or more'} volts per meter`);
    sets.forEach((show) => show());
    other?.update(shown);
  }
  function setSplit(split) {
    state.split = Math.round(split * 100) / 100;
    solve();
    tell();
    redraw();
  }
  /** Reads a point of the cut in mm, or the strongest one; false where there is no brain. */
  function pickAt(mm) {
    const i = mm ? nearest(mm) : -1;
    if (mm && i < 0) return false;
    state.point = mm ? i : null;
    tell();
    redraw();
    return true;
  }
  back.addEventListener('click', () => pickAt(null));

  setSplit(0);
  if (!scene) return;

  turning(canvas, state, {
    redraw,
    click: (x, y) => pickAt(scene.pick(x, y)),
  });
  new ResizeObserver(redraw).observe(canvas);
  canvas.addEventListener('webglcontextlost', () => root.classList.remove('is-live'));
  paint();
  root.classList.add('is-live');
  document.documentElement.dataset.opening = 'live';

  // Once, when the page opens: the spot swings to one side, across to the other and back to rest in
  // the middle, where the still picture had it. Input on a slider or the head ends it where it is;
  // any other (a scroll, a key, a touch elsewhere) brings it back to the middle in a short ease, so
  // that the beat below, which shares the split, is never left at an odd one.
  // The reading is announced from the first change that the visitor makes.
  const announce = () => value.parentNode.setAttribute('aria-live', 'polite');
  for (const type of ['input', 'pointerdown', 'keydown']) root.addEventListener(type, announce, { once: true });
  const rest = () => (document.documentElement.dataset.opening = 'rest');
  if (still.matches || scrollY >= innerHeight / 2) return rest();
  // Where frames are slow, as the first one often is, the welcome takes longer instead of skipping a side.
  let [gone, last] = [0, 0];
  // One cycle of a sine on an eased clock: it leaves the middle and comes back to it at rest.
  let path = (t) => -0.8 * Math.sin(Math.PI * (1 - Math.cos(Math.PI * t)));
  let length = SWEEP;
  const step = (time) => {
    if (last) gone += Math.min(time - last, LONGEST);
    last = time;
    const t = Math.min(1, gone / length);
    setSplit(t < 1 ? path(t) : 0);
    if (t < 1) sweep = requestAnimationFrame(step);
    else end();
  };
  sweep = requestAnimationFrame(step);
  function end() {
    cancelAnimationFrame(sweep);
    sweep = 0;
    rest();
    for (const type of STOPS) removeEventListener(type, stop, true);
  }
  function stop(e) {
    if (!sweep) return;
    if (e.target === canvas || e.target.closest?.('.split')) return end(); // either slider, or the head
    for (const type of STOPS) removeEventListener(type, stop, true);
    const from = state.split;
    [gone, length, path] = [0, BACK, (t) => from * (1 - t) ** 3];
  }
  for (const type of STOPS) addEventListener(type, stop, { capture: true, passive: true });
}

function along(aa, bb, ab) {
  const low = Math.min(aa, bb);
  const d = Math.abs(ab);
  const half = envelope(aa, bb, ab) / 2;
  const strong = low > 0 && low <= d ? d / Math.sqrt(low) : half;
  return aa < bb ? { alongBlue: half, alongYellow: strong } : { alongBlue: strong, alongYellow: half };
}

/** Drag or arrow keys turn the head; a click reads a point. Up and down still scroll a phone. */
function turning(canvas, view, { redraw, click }) {
  const turn = (dx, dy) => {
    view.turn -= dx;
    view.lift = Math.min(86, Math.max(18, view.lift + dy));
    redraw();
  };
  let from = null;
  canvas.addEventListener('pointerdown', (e) => {
    if (e.button) return;
    from = { x: e.clientX, y: e.clientY, moved: 0 };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!from) return;
    const [dx, dy] = [e.clientX - from.x, e.clientY - from.y];
    from = { x: e.clientX, y: e.clientY, moved: from.moved + Math.abs(dx) + Math.abs(dy) };
    if (from.moved > 4) turn(dx * 0.4, e.pointerType === 'touch' ? 0 : dy * 0.3);
  });
  canvas.addEventListener('pointerup', (e) => {
    if (from && from.moved <= 4) {
      const box = canvas.getBoundingClientRect();
      click(e.clientX - box.left, e.clientY - box.top);
    }
    from = null;
  });
  canvas.addEventListener('pointercancel', () => {
    from = null;
  });
  canvas.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, -6], ArrowDown: [0, 6] }[e.key];
    if (!step) return;
    e.preventDefault();
    turn(...step);
  });
}
