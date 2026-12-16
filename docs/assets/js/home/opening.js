// The opening and the beat share one head, one target, one split of the current and one point.
import { LOW, envelope, load, volts } from './field.js';
import { createHead, ease } from './head.js';
import { startBeat } from './beat.js';

const FIRST = 'thalamus';
const GLIDE = 1100; // ms for a change of target
const still = matchMedia('(prefers-reduced-motion: reduce)');

export async function startOpening(root, beat) {
  // Each target has its own file; the first also holds the skin. The others come when the page is
  // idle, or when they are asked for. One that fails to come is fetched again the next time.
  const files = {};
  const bring = (id) => (files[id] ??= load(root.dataset.file.replace(FIRST, id)).then((file) => prepare(id, file)).catch((error) => {
    delete files[id];
    throw error;
  }));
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
  const first = await bring(FIRST);

  // `solved` counts the changes of the field, so that a scene knows when to paint it again.
  const state = { ...first.head.view, target: FIRST, split: 0, point: null, solved: 0, low: LOW, from: null, t: 1 };
  let wanted = FIRST;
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

  /** A choice of target and a slider. Both sets show the same; the spot follows the handle. */
  function controls(area, toward) {
    const slider = area.querySelector('input[type="range"]');
    const choices = [...area.querySelectorAll('.choices input')];
    const part = (name, pair) => area.querySelector(`[data-${name}="${pair}"]`);
    slider.addEventListener('input', () => {
      cancelAnimationFrame(sweep);
      setSplit(toward * slider.valueAsNumber);
    });
    choices.forEach((choice) => choice.addEventListener('change', () => setTarget(choice.value)));
    return () => {
      const [blue, yellow] = currents().map((mA) => mA.toFixed(1) + ' mA');
      const { pairs } = now().head;
      choices.forEach((choice) => (choice.checked = choice.value === wanted));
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
    scale.setAttribute('aria-label', `Colour scale from ${LOW.toFixed(2)} to ${highest.toFixed(2)} volts per metre`);
    above.hidden = strongest.value < highest + 0.005;
    sets.forEach((show) => show());
    other?.update(shown);
  }
  function setSplit(split) {
    state.split = Math.round(split * 100) / 100;
    solve();
    tell();
    redraw();
  }
  /** Another target starts at its own strongest point. The old one stays until the new file has come. */
  async function setTarget(id) {
    wanted = id;
    sets.forEach((show) => show());
    const target = await bring(id).catch(() => null);
    if (wanted !== id) return;
    if (!target) {
      wanted = state.target;
      sets.forEach((show) => show());
      return;
    }
    if (state.target === id) return;
    cancelAnimationFrame(sweep);
    const from = state.target;
    state.target = id;
    state.point = null;
    solve();
    tell();
    glide(from, target.head.view);
  }

  // A change of target glides the head to the new target's view while the cut travels. Whoever turns
  // the head meanwhile keeps it: the glide only moves the view while nobody has.
  let turns = 0;
  let held = false;
  let moving = 0;
  function glide(from, view) {
    cancelAnimationFrame(moving);
    const start = { turn: state.turn, lift: state.lift };
    const by = ((((view.turn - start.turn) % 360) + 540) % 360) - 180;
    const mine = turns;
    if (still.matches || !scene) {
      if (!held) Object.assign(state, { turn: start.turn + by, lift: view.lift });
      state.from = null;
      redraw();
      return;
    }
    const began = performance.now();
    state.from = from;
    root.classList.add('is-moving');
    const step = (time) => {
      const t = Math.min(1, (time - began) / GLIDE);
      if (turns === mine && !held) {
        state.turn = start.turn + by * ease(t);
        state.lift = start.lift + (view.lift - start.lift) * ease(t);
      }
      state.t = t;
      if (t === 1) {
        state.from = null;
        root.classList.remove('is-moving');
      }
      paint();
      if (t < 1) moving = requestAnimationFrame(step);
    };
    moving = requestAnimationFrame(step);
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
    turned: () => turns++,
    hold: (on) => (held = on),
    click: (x, y) => pickAt(scene.pick(x, y)),
  });
  new ResizeObserver(redraw).observe(canvas);
  canvas.addEventListener('webglcontextlost', () => root.classList.remove('is-live'));
  paint();
  root.classList.add('is-live');
  document.documentElement.dataset.opening = 'live';
  const later = window.requestIdleCallback ?? ((then) => setTimeout(then, 2000));
  later(() => [...root.querySelectorAll('.choices input')].forEach((choice) => bring(choice.value).catch(() => {})));

  // Once, when the page opens: the spot comes in from the side and settles in the middle.
  // The reading is announced from the first change that the visitor makes.
  const announce = () => value.parentNode.setAttribute('aria-live', 'polite');
  for (const type of ['input', 'pointerdown', 'keydown']) root.addEventListener(type, announce, { once: true });
  if (!still.matches && scrollY < innerHeight / 2) {
    const began = performance.now();
    const step = (time) => {
      const t = Math.min(1, (time - began) / 2200);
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
  return aa < bb ? { alongBlue: half, alongYellow: strong } : { alongBlue: strong, alongYellow: half };
}

/** Drag or arrow keys turn the head; a click reads a point. Up and down still scroll a phone. */
function turning(canvas, view, { redraw, turned, hold, click }) {
  const turn = (dx, dy) => {
    turned();
    view.turn -= dx;
    view.lift = Math.min(86, Math.max(18, view.lift + dy));
    redraw();
  };
  let from = null;
  canvas.addEventListener('pointerdown', (e) => {
    if (e.button) return;
    from = { x: e.clientX, y: e.clientY, moved: 0 };
    hold(true);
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
    hold(false);
  });
  canvas.addEventListener('pointercancel', () => {
    from = null;
    hold(false);
  });
  canvas.addEventListener('keydown', (e) => {
    const step = { ArrowLeft: [-8, 0], ArrowRight: [8, 0], ArrowUp: [0, -6], ArrowDown: [0, 6] }[e.key];
    if (!step) return;
    e.preventDefault();
    turn(...step);
  });
}
