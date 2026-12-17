// Lesson 6: two heads cut alike through the thalamus, side by side, with the beat of one montage on
// one color scale. The montages are the home page's and the best of all 107,880 for each head, as
// Ex-search scores them on the whole head; dev/build_site_learn.py ships each one's beat and ranks.
import { LOW, volts } from '../home/field.js';
import { createSlice, electrodeMark, stand } from '../home/slice.js';
import { loadOnce } from './cut.js';
import { scaleTop } from './words.js';

const RANGE = [LOW, 0.25];
const STRONG = 0.1; // V/m, the threshold of von Conta 2021
const NAMES = { ernie: 'the example head', mni: 'the average head' };
const pairName = (m) => `${m[0].join('–')} with ${m[1].join('–')}`;
const ordinal = (n) => n.toLocaleString('en') + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

export async function start(root) {
  const { head, data } = await loadOnce(root.dataset.file);
  const now = root.querySelector('[data-now]');
  scaleTop(root, RANGE);
  // One scale for both: each slice is as wide as its scan, the wider filling its column.
  const wide = (key) => head.arrays[key + 'T1'].shape[1] * head.heads[key].scan.step;
  const widest = Math.max(...Object.keys(head.heads).map(wide));
  const views = Object.entries(head.heads).map(([key, h]) => {
    const canvas = root.querySelector(`[data-head="${key}"] canvas`);
    const rim = [];
    const r = data[key + 'Rim'];
    for (let i = 0; i < r.length; i += 2) rim.push([r[i] / 64, r[i + 1] / 64]);
    const inside = data[key + 'Inside'];
    const slice = createSlice(canvas, {
      scan: { ...h.scan, shape: head.arrays[key + 'T1'].shape },
      t1: data[key + 'T1'],
      field: head.field,
      inside,
      outline: [rim],
      range: RANGE,
    });
    canvas.style.aspectRatio = String(slice.aspect);
    canvas.parentNode.style.width = (100 * wide(key)) / widest + '%';
    const points = [];
    inside.forEach((v, i) => v && points.push(i));
    const toCut = (p) => h.axes.map((axis) => axis.reduce((sum, x, k) => sum + x * (p[k] - h.origin[k]), 0));
    const marks = {};
    for (const name of Object.keys(h.electrodes)) {
      marks[name] = electrodeMark('');
      canvas.parentNode.append(marks[name]);
    }
    const place = () => {
      for (const [name, e] of Object.entries(h.electrodes)) {
        const foot = toCut(e.slice(0, 3));
        const tip = toCut(e.slice(0, 3).map((x, k) => x + e[3 + k]));
        stand(marks[name], slice, foot, tip.map((x, k) => x - foot[k]));
      }
    };
    const values = new Float32Array(inside.length);
    let shown = false;
    const draw = () => {
      if (!shown) return;
      slice.show();
      slice.trace(h.outline, '#ffffff', 0.9);
      place();
    };
    new ResizeObserver(draw).observe(canvas);
    return {
      key,
      says: root.querySelector(`[data-says="${key}"]`),
      /** Paints montage m; the mean beat in the thalamus (V/m) and the share of it above STRONG. */
      paint(m) {
        const beat = data[key + 'Beat'].subarray(m * points.length, (m + 1) * points.length);
        const thalamus = data[key + 'Thalamus'];
        let [sum, strong, count] = [0, 0, 0];
        points.forEach((i, k) => {
          values[i] = beat[k] * head.field.unit;
          if (thalamus[k]) [sum, strong, count] = [sum + values[i], strong + (beat[k] > STRONG / head.field.unit), count + 1];
        });
        const [blue, yellow] = head.montages[m];
        for (const [name, mark] of Object.entries(marks)) {
          mark.classList.toggle('slice-electrode--a', blue.includes(name));
          mark.classList.toggle('slice-electrode--b', yellow.includes(name));
          mark.hidden = !blue.includes(name) && !yellow.includes(name);
        }
        slice.paint(values);
        shown = true;
        draw();
        return { mean: sum / count, above: strong / count };
      },
    };
  });

  function show(m) {
    const beat = {};
    for (const view of views) {
      beat[view.key] = view.paint(m);
      view.says.textContent = `${volts(beat[view.key].mean)} in the thalamus`;
    }
    const montage = pairName(head.montages[m]);
    const own = Object.keys(head.best).find((k) => head.best[k] === m && m > 0);
    const other = own && Object.keys(head.best).find((k) => k !== own);
    const share = (key) => `${Math.round(100 * beat[key].above)} %`;
    now.textContent = own
      ? `${montage}: the best of 107,880 for ${NAMES[own]}. For ${NAMES[other]} it is ${ordinal(head.ranks[other][m])}, nearly as good.`
      : `${montage}, as in the lessons above: ${share('ernie')} of the thalamus gets more than ${STRONG}\u00a0V/m in the example head, ${share('mni')} in the average head.`;
  }
  for (const input of root.querySelectorAll('input[name="montage"]')) input.addEventListener('change', () => show(Number(input.value)));
  show(Number(root.querySelector('input[name="montage"]:checked').value));
}
