// Lesson 4: a walk from the left ear to the right through the beat's strongest point on the opening's
// cut. Each pair's field (vectors averaged over a band 6 mm either side of the walk) and the beat,
// TI_max of the two, for the current shared as the slider says. Under it, the scan along the band.
import { envelope, volts } from '../home/field.js';
import { loadCut } from './cut.js';

const BAND = 4; // rows of 1.5 mm either side of the walk
const TICKS = [0.1, 0.2];

/** The walk: for each column with brain in the band, x (mm) and both pairs' averaged vectors at 1 mA. */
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
  return { y: head.field.y - row * head.field.step, steps };
}

/** Both fields and the beat along the walk, for `split` of the current (blue 1 + split, yellow 1 − split mA). */
function profile({ steps }, split) {
  const dot = (u, w) => u[0] * w[0] + u[1] * w[1] + u[2] * w[2];
  return steps.map(({ x, a, b }) => {
    const [p, q] = [a.map((v) => v * (1 + split)), b.map((v) => v * (1 - split))];
    return { x, blue: Math.sqrt(dot(p, p)), yellow: Math.sqrt(dot(q, q)), beat: envelope(dot(p, p), dot(q, q), dot(p, q)) };
  });
}

export async function start(root) {
  const cut = await loadCut(root.dataset.file);
  const path = walk(cut);
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const label = (name) => root.querySelector(`[data-label="${name}"]`);
  const part = (name, pair) => root.querySelector(`[data-${name}="${pair}"]`);
  const ends = [path.steps[0].x, path.steps.at(-1).x];
  const top = 0.25; // V/m at the top of the plot; nearer the electrodes the lines leave it
  const X = (x) => ((x - ends[0]) / (ends[1] - ends[0])) * 1000;
  const Y = (v) => 400 - (v / top) * 400; // above the top the plot cuts the line off
  const line = (list, key) => list.map((s, k) => `${k ? 'L' : 'M'}${X(s.x).toFixed(1)} ${Y(s[key]).toFixed(1)}`).join('');
  trace('ticks').innerHTML = TICKS.map((v) => `<line class="profile__grid" x1="0" x2="1000" y1="${Y(v)}" y2="${Y(v)}"/>`).join('');
  for (const v of TICKS) root.querySelector(`[data-tick="${v}"]`).style.top = (Y(v) / 4) + '%';
  // Each name goes beside its own line where no line and no other name is drawn: the first free
  // place, nearest the place it prefers, a little above or below its line.
  const area = root.querySelector('.profile__area');
  let placed = null;
  // The names are placed once the plot has a size: the lesson starts hidden, and a phone turns.
  new ResizeObserver(() => placed && placeLabels(...placed)).observe(area);
  function placeLabels(list, peak) {
    placed = [list, peak];
    if (!area.clientWidth) return;
    const sx = 1000 / area.clientWidth;
    const sy = 400 / area.clientHeight;
    const taken = [];
    const prefer = { blue: 0.15, yellow: 0.85, beat: (X(peak.x) / 1000) };
    for (const key of ['beat', 'blue', 'yellow']) {
      const element = label(key);
      element.hidden = false;
      const [w, h] = [element.offsetWidth * sx + 10, element.offsetHeight * sy + 6];
      const tries = [];
      for (let k = 2; k < list.length - 2; k++) {
        for (const side of [-1, 1, 0]) {
          const x0 = X(list[k].x) - w / 2;
          // beside its line, or else (side 0, last choice) above the plot
          const y0 = side < 0 ? Y(list[k][key]) - h - 8 : side > 0 ? Y(list[k][key]) + 8 : -h;
          if (x0 < 0 || x0 + w > 1000 || y0 < -h || y0 + h > 400) continue; // may stand just above the plot
          const free = list.every((s) => {
            const x = X(s.x);
            if (x < x0 || x > x0 + w) return true;
            return ['blue', 'yellow', 'beat'].every((c) => Y(s[c]) < y0 || Y(s[c]) > y0 + h);
          }) && TICKS.every((v) => Y(v) < y0 || Y(v) > y0 + h) && taken.every((t) => x0 > t[0] + t[2] || x0 + w < t[0] || y0 > t[1] + t[3] || y0 + h < t[1]);
          if (free) tries.push([Math.abs((x0 + w / 2) / 1000 - prefer[key]) + (side ? 0 : 1), x0, y0]);
        }
      }
      tries.sort((p, q) => p[0] - q[0]);
      const [, x0, y0] = tries[0] || [0, 0, 0];
      element.hidden = !tries.length;
      taken.push([x0, y0, w, h]);
      Object.assign(element.style, { left: (x0 + 5) / 10 + '%', top: (y0 + 3) / 4 + '%' });
    }
  }

  // The scan along the walk's band, at its true height for the plot's width.
  const floor = root.querySelector('.profile__floor');
  const { head, data } = cut;
  const [tRows, tColumns] = head.arrays.t1.shape;
  const drawFloor = () => {
    const ratio = Math.min(devicePixelRatio || 1, 2);
    const w = Math.round(floor.clientWidth * ratio);
    const h = Math.round(w * ((2 * BAND + 1) * head.field.step) / (ends[1] - ends[0]));
    if (!w) return;
    [floor.width, floor.height] = [w, h];
    floor.style.aspectRatio = `${w} / ${h}`;
    const image = new ImageData(w, h);
    for (let py = 0; py < h; py++) {
      const y = path.y + (BAND + 0.5) * head.field.step - (py / h) * (2 * BAND + 1) * head.field.step;
      const r = Math.round((head.scan.y - y) / head.scan.step);
      for (let px = 0; px < w; px++) {
        const x = ends[0] + (px / w) * (ends[1] - ends[0]);
        const c = Math.round((x - head.scan.x) / head.scan.step);
        const grey = r >= 0 && c >= 0 && r < tRows && c < tColumns ? data.t1[r * tColumns + c] * 0.94 : 0;
        const o = (py * w + px) * 4;
        image.data.set([grey, grey, grey, 255], o);
      }
    }
    floor.getContext('2d').putImageData(image, 0, 0);
  };
  new ResizeObserver(drawFloor).observe(floor);

  function show(split) {
    const list = profile(path, split);
    trace('blue').setAttribute('d', line(list, 'blue'));
    trace('yellow').setAttribute('d', line(list, 'yellow'));
    trace('beat').setAttribute('d', `M${X(ends[0])} 400` + list.map((s) => `L${X(s.x).toFixed(1)} ${Y(s.beat).toFixed(1)}`).join('') + `L${X(ends[1])} 400Z`);
    const peak = list.reduce((best, s) => (s.beat > best.beat ? s : best));
    placeLabels(list, peak);
    const [mA, mB] = [1 + split, 1 - split].map((m) => m.toFixed(1) + ' mA');
    part('current', 'blue').textContent = mA;
    part('current', 'yellow').textContent = mB;
    slider.setAttribute('aria-valuetext', `blue pair ${mA}, yellow pair ${mB}`);
    const side = Math.abs(peak.x) < 1 ? 'in the middle' : `${Math.round(Math.abs(peak.x))} mm ${peak.x < 0 ? 'left' : 'right'} of the middle`;
    now.textContent = `Blue ${mA}, yellow ${mB}: the beat peaks ${side} at ${volts(peak.beat)}, where the two fields are ${volts(peak.blue)} and ${volts(peak.yellow)}.`;
  }
  slider.addEventListener('input', () => show(Math.round(slider.valueAsNumber * 100) / 100));
  show(0);
}
