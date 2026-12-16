// The opening and the beat share one head, one montage, one split of the current and one point.
import { RANGE, envelope, load, volts } from './field.js';
import { createHead } from './head.js';
import { startBeat } from './beat.js';

const START = { turn: 205, lift: 46 };
const still = matchMedia('(prefers-reduced-motion: reduce)');

export async function startOpening(root, beat) {
  const file = await load(root.dataset.file);
  const { head, data } = file;
  const [rows, columns] = head.arrays.labels.shape;
  const n = rows * columns;

  // `solved` counts the changes of the field, so that a scene knows when to paint it again.
  const state = { ...START, montage: 'thalamus', split: 0, point: null, solved: 0 };

  /** At every sample of the cut: both pairs' squared fields and their product, for 1 mA in each. */
  const products = {};
  function dotted() {
    const { montage } = state;
    if (products[montage]) return products[montage];
    const made = [0, 1, 2].map(() => new Float32Array(n));
    const [left, right] = [data[montage + '_left'], data[montage + '_right']];
    for (let i = 0; i < n; i++) {
      for (let j = 0; j < 3; j++) {
        const a = left[j * n + i] * head.field.unit;
        const b = right[j * n + i] * head.field.unit;
        made[0][i] += a * a;
        made[1][i] += b * b;
        made[2][i] += a * b;
      }
    }
    return (products[montage] = made);
  }
  const values = new Float32Array(n);
  const currents = () => [1 + state.split, 1 - state.split];
  const at = (i) => {
    const [p, q] = currents();
    const [aa, bb, ab] = dotted();
    return [aa[i] * p * p, bb[i] * q * q, ab[i] * p * q];
  };
  function read(i) {
    const [aa, bb, ab] = at(i);
    const place = head.places[data.labels[i]];
    return {
      index: i,
      at: [head.field.x + (i % columns) * head.field.step, head.field.y - ((i / columns) | 0) * head.field.step],
      left: Math.sqrt(aa),
      right: Math.sqrt(bb),
      // Along the envelope's own direction the weaker field has half of it; the stronger has at least that.
      ...along(aa, bb, ab),
      value: envelope(aa, bb, ab),
      place: place ? (/^(left|right) /.test(place) ? 'the ' + place : place) : 'the brain',
    };
  }
  function nearest([x, y]) {
    const c = Math.round((x - head.field.x) / head.field.step);
    const r = Math.round((head.field.y - y) / head.field.step);
    const i = r * columns + c;
    return c >= 0 && r >= 0 && c < columns && r < rows && data.inside[i] ? i : -1;
  }
  let strongest = null;
  function solve() {
    let best = 0;
    for (let i = 0; i < n; i++) {
      values[i] = data.inside[i] ? envelope(...at(i)) : 0;
      if (values[i] > values[best]) best = i;
    }
    strongest = read(best);
    state.solved++;
  }

  const canvas = root.querySelector('canvas');
  const scene = createHead(canvas, file);
  const mark = root.querySelector('.scene__mark');
  const sides = [...root.querySelectorAll('.scene__side')];
  const value = root.querySelector('[data-value]');
  const place = root.querySelector('[data-place]');
  const back = root.querySelector('[data-strongest]');
  const above = root.querySelector('[data-above]');
  // Face to face with the head its right is on the left; from above its left is.
  const sets = [controls(root, -1), ...(beat ? [controls(beat, 1)] : [])];
  const other = beat && startBeat(beat, { file, state, values, currents, pickAt });

  /** A montage choice and a slider. Both sets show the same; the spot follows the handle. */
  function controls(area, toward) {
    const slider = area.querySelector('input[type="range"]');
    const choices = [...area.querySelectorAll('.choices input')];
    const part = (name, side) => area.querySelector(`[data-${name}="${side}"]`);
    slider.addEventListener('input', () => {
      cancelAnimationFrame(sweep);
      setSplit(toward * slider.valueAsNumber);
    });
    choices.forEach((choice) => choice.addEventListener('change', () => setMontage(choice.value)));
    return () => {
      const [left, right] = currents().map((mA) => mA.toFixed(1) + ' mA');
      const pairs = head.montages[state.montage];
      choices.forEach((choice) => (choice.checked = choice.value === state.montage));
      slider.value = String(toward * state.split);
      slider.style.setProperty('--at', `${(0.5 + (toward * state.split) / 1.6) * 100}%`);
      slider.setAttribute('aria-valuetext', `left pair ${left}, right pair ${right}`);
      part('names', 'left').textContent = pairs.left.join('–');
      part('names', 'right').textContent = pairs.right.join('–');
      part('current', 'left').textContent = left;
      part('current', 'right').textContent = right;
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
    const now = reading();
    value.textContent = volts(now.value);
    place.textContent = `in ${now.place}` + (state.point === null ? ', strongest on this cut' : '');
    back.hidden = state.point === null;
    above.hidden = strongest.value < RANGE[1] + 0.005;
    sets.forEach((show) => show());
    other?.update(now);
  }
  function setSplit(split) {
    state.split = Math.round(split * 100) / 100;
    solve();
    tell();
    redraw();
  }
  /** Another montage starts at its own strongest point. */
  function setMontage(montage) {
    cancelAnimationFrame(sweep);
    state.montage = montage;
    state.point = null;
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

  turning(canvas, state, redraw, (x, y) => pickAt(scene.pick(x, y)));
  new ResizeObserver(redraw).observe(canvas);
  canvas.addEventListener('webglcontextlost', () => root.classList.remove('is-live'));
  paint();
  root.classList.add('is-live');
  document.documentElement.dataset.opening = 'live';

  // Once, when the page opens: the spot comes in from the side and settles in the middle.
  // The reading is announced from the first change that the visitor makes.
  const announce = () => value.parentNode.setAttribute('aria-live', 'polite');
  for (const type of ['input', 'pointerdown', 'keydown']) root.addEventListener(type, announce, { once: true });
  if (!still.matches && scrollY < innerHeight / 2) {
    const began = performance.now();
    const step = (now) => {
      const t = Math.min(1, (now - began) / 2200);
      const split = 0.75 * (1 - t) ** 3 * Math.cos(t * 2.2);
      setSplit(t < 1 ? split : 0);
      if (t < 1) sweep = requestAnimationFrame(step);
    };
    sweep = requestAnimationFrame(step);
  }
}

function along(aa, bb, ab) {
  const low = Math.min(aa, bb);
  const d = Math.abs(ab);
  const half = envelope(aa, bb, ab) / 2;
  const strong = low > 0 && low <= d ? d / Math.sqrt(low) : half;
  return aa < bb ? { alongLeft: half, alongRight: strong } : { alongLeft: strong, alongRight: half };
}

/** Drag or arrow keys turn the head; a click reads a point. Up and down still scroll a phone. */
function turning(canvas, view, redraw, click) {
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
  canvas.addEventListener('pointercancel', () => (from = null));
  canvas.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, -6], ArrowDown: [0, 6] }[e.key];
    if (!step) return;
    e.preventDefault();
    turn(...step);
  });
}
