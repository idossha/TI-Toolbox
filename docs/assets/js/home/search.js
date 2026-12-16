// The exhaustive search: a cloud of every montage's score, and the field of the one picked. Until it
// runs, the plot holds one montage, the one shown further up the page (`data-before` in index.md).
import { envelope, load } from './field.js';
import { createSlice } from './slice.js';
import { montages } from './search-worker.js';

// The same axes for every target, so that the clouds compare: V/m in the target, target over grey
// matter. The ticks in _sass/_home.scss stand on these.
const AXIS = { x: [0, 0.27], y: [0.3, 2.6] };
const FIELD = { range: [0.04, 0.3], fade: [0.06, 0.11] };
// So many montages are drawn in a frame, however fast they are scored: the cloud grows for 1.5 s.
const PART = 1200;
const still = matchMedia('(prefers-reduced-motion: reduce)');

export function startSearch(root) {
  const run = root.querySelector('[data-run]');
  const plot = root.querySelector('[data-plot]');
  const cloud = plot.querySelector('canvas');
  const ring = plot.querySelector('.search__ring');
  const above = plot.querySelector('.search__above');
  const status = root.querySelector('[data-status]');
  const says = (name) => root.querySelector(`[data-says="${name}"]`);
  const choice = () => root.querySelector('input[name="target"]:checked').value;

  let loading = null;
  let file = null;
  let table = null;
  let before = -1; // the number of the montage further up
  let worker = null;
  let slices = {};
  let scores = null; // strength and focality of every montage, by its number
  let best = -1;
  let shown = -1;

  async function start() {
    run.disabled = true;
    try {
      if (!file) status.textContent = 'Loading the fields of 32 electrodes…';
      file = await (loading ??= load(root.dataset.file));
      table ??= montages(file.head.pool.length);
      before = number(above.dataset.montage.split(' ').map((name) => file.head.pool.indexOf(name)));
      score(choice());
    } catch {
      loading = null;
      status.textContent = 'The search could not load. Press the button to try again.';
      run.disabled = false;
    }
  }
  /** The row of `table` that holds two pairs; its rows and pairs start with the lower number. */
  function number([a, b, c, d]) {
    const row = [[a, b], [c, d]].map((pair) => pair.sort((i, j) => i - j)).sort((p, q) => p[0] - q[0]).flat();
    for (let m = 0; m < table.length; m += 4) if (row.every((e, i) => table[m + i] === e)) return m / 4;
    return -1;
  }

  function score(target) {
    worker?.terminate();
    root.classList.add('is-live');
    best = shown = -1;
    ring.hidden = above.hidden = true;
    scores = new Float32Array((table.length / 4) * 2);
    clear();
    const began = performance.now();
    const parts = [];
    let [seconds, frame] = [0, 0];
    const { head, data } = file;
    worker = new Worker(new URL('./search-worker.js', import.meta.url), { type: 'module' });
    worker.onerror = () => {
      status.textContent = 'This browser cannot run the search.';
      run.disabled = false;
    };
    worker.onmessage = ({ data: part }) => {
      if (part.done === part.count) seconds = (performance.now() - began) / 1000;
      parts.push(part);
      frame ||= requestAnimationFrame(draw);
    };
    const mine = worker;
    function draw() {
      frame = 0;
      if (mine !== worker) return; // another target was chosen
      for (const part of parts.splice(0, still.matches ? parts.length : 1)) add(part);
      if (parts.length) frame = requestAnimationFrame(draw);
    }
    function add(part) {
      for (let i = 0; i < part.which.length; i++) {
        const m = part.which[i];
        const [x, y] = [part.scores[i * 2], part.scores[i * 2 + 1]];
        scores[m * 2] = x;
        scores[m * 2 + 1] = y;
        if (best < 0 || x * y > merit(best)) best = m;
      }
      dots(part.scores);
      status.textContent = `${part.done.toLocaleString('en')} of ${part.count.toLocaleString('en')} montages`;
      if (part.done < part.count) {
        if (!still.matches || shown < 0) show(best);
        return;
      }
      status.textContent = `Scored in ${seconds.toFixed(1)} s on this computer. Point at the cloud to see another montage.`;
      run.disabled = false;
      root.dataset.done = target;
      place(above, before);
      shown = -1;
      show(best);
    }
    delete root.dataset.done;
    const copy = (a) => a.slice();
    worker.postMessage({ target: copy(data[target + 'At']), gm: copy(data.gm), electrodes: head.pool.length, unit: head.unit, part: PART });
    slice(target);
  }
  const merit = (m) => scores[m * 2] * scores[m * 2 + 1];

  const share = (x, y) => [(x - AXIS.x[0]) / (AXIS.x[1] - AXIS.x[0]), 1 - (y - AXIS.y[0]) / (AXIS.y[1] - AXIS.y[0])];
  const toPlot = (x, y) => {
    const [across, down] = share(x, y);
    return [across * cloud.clientWidth, down * cloud.clientHeight];
  };
  let pen = null;
  function clear() {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    [cloud.width, cloud.height] = [cloud.clientWidth * ratio, cloud.clientHeight * ratio];
    pen = cloud.getContext('2d');
    pen.scale(ratio, ratio);
  }
  function dots(list) {
    pen.fillStyle = getComputedStyle(cloud).color;
    for (let i = 0; i < list.length; i += 2) {
      const [x, y] = toPlot(list[i], list[i + 1]);
      pen.fillRect(x - 0.6, y - 0.6, 1.2, 1.2);
    }
  }

  function slice(target) {
    const { head, data } = file;
    const canvas = root.querySelector('[data-slice] canvas');
    const t = head.targets[target];
    slices[target] ??= createSlice(canvas, {
      scan: head.scan,
      t1: data[target + 'T1'],
      field: head.slice,
      inside: data[target + 'Inside'],
      outline: t.skin,
      ...FIELD,
    });
    canvas.style.aspectRatio = String(slices[target].aspect);
    const over = canvas.parentNode;
    over.querySelectorAll('.electrode').forEach((e) => e.remove());
    head.pool.forEach((name, i) => {
      const dot = document.createElement('span');
      dot.className = 'electrode';
      dot.dataset.name = name;
      [dot.style.left, dot.style.top] = slices[target].percent(head.positions[i]).map((p) => p + '%');
      over.append(dot);
    });
    root.dataset.target = target;
  }

  /** Field, electrodes and numbers of one montage. */
  function show(m) {
    if (m === shown || m < 0) return;
    shown = m;
    const { head, data } = file;
    const target = root.dataset.target;
    const [a, b, c, d] = table.subarray(m * 4, m * 4 + 4);
    const fields = data[target + 'Slice'];
    const inside = data[target + 'Inside'];
    const size = fields.length / head.pool.length;
    const values = new Float32Array(inside.length);
    for (let i = 0, k = 0; i < inside.length; i++) {
      if (!inside[i]) continue;
      let [aa, bb, ab] = [0, 0, 0];
      for (let j = 0; j < 3; j++, k++) {
        const p = fields[a * size + k] - fields[b * size + k];
        const q = fields[c * size + k] - fields[d * size + k];
        aa += p * p;
        bb += q * q;
        ab += p * q;
      }
      values[i] = envelope(aa, bb, ab) * head.unit;
    }
    const s = slices[target];
    s.paint(values);
    s.trace(head.targets[target].outline, '#ffffff', 0.9);
    root.querySelectorAll('.electrode').forEach((dot, i) => {
      dot.classList.toggle('electrode--a', i === a || i === b);
      dot.classList.toggle('electrode--b', i === c || i === d);
    });
    const name = (i) => head.pool[i];
    const [x, y] = [scores[m * 2], scores[m * 2 + 1]];
    says('rank').textContent = !root.dataset.done
      ? 'Best so far'
      : { [before]: 'The thalamus montage above', [best]: 'Best montage, the highest strength × focality' }[m] ?? 'This montage';
    says('pairs').textContent = `${name(a)}–${name(b)} with ${name(c)}–${name(d)}`;
    says('strength').textContent = x.toFixed(2);
    says('focality').textContent = y.toFixed(2);
    place(ring, m);
  }
  function place(mark, m) {
    mark.hidden = false;
    [mark.style.left, mark.style.top] = share(scores[m * 2], scores[m * 2 + 1]).map((p) => p * 100 + '%');
  }

  // The montage nearest the pointer; a mouse that leaves the cloud shows the best one again.
  const point = (e) => {
    if (!root.dataset.done) return;
    const box = cloud.getBoundingClientRect();
    const [px, py] = [e.clientX - box.left, e.clientY - box.top];
    let [near, distance] = [-1, 400];
    for (let m = 0; m < scores.length / 2; m++) {
      const [x, y] = toPlot(scores[m * 2], scores[m * 2 + 1]);
      const d = (x - px) ** 2 + (y - py) ** 2;
      if (d < distance) [near, distance] = [m, d];
    }
    if (near >= 0) show(near);
  };
  const leave = (e) => root.dataset.done && e.pointerType !== 'touch' && show(best);
  cloud.addEventListener('pointermove', point);
  cloud.addEventListener('pointerdown', point);
  cloud.addEventListener('pointerleave', leave);
  for (const on of ['pointerenter', 'focus', 'click']) above.addEventListener(on, () => root.dataset.done && show(before));
  for (const off of ['pointerleave', 'blur']) above.addEventListener(off, leave);

  run.addEventListener('click', start);
  root.querySelectorAll('input[name="target"]').forEach((input) =>
    input.addEventListener('change', start)
  );
  const redraw = () => {
    if (!scores || !pen) return;
    clear();
    dots(scores);
    const m = shown;
    shown = -1;
    show(m);
  };
  new ResizeObserver(redraw).observe(cloud);
  document.addEventListener('themechange', redraw);
  root.querySelectorAll('[data-before]').forEach((e) => (e.textContent = e.dataset.before));
  ring.hidden = true;
  root.classList.add('is-ready');
}
