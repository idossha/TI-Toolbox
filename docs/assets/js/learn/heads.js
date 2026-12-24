// Lesson 6: two people's heads cut alike through the thalamus, side by side, with the beat of one
// montage on one color scale, on which each head's mean in the thalami is marked. What stands under
// the heads is in learn.md; dev/build_site_learn.py ships each head's beat and its two numbers.
import { LOW } from '../home/field.js';
import { createSlice, electrodeMark, stand } from '../home/slice.js';
import { loadOnce } from './cut.js';
import { scaleTop } from './words.js';

const RANGE = [LOW, 0.25];

export async function start(root) {
  const { head, data } = await loadOnce(root.dataset.file);
  scaleTop(root, RANGE);
  // One scale for both: each slice is as wide as its scan, the wider filling its column.
  const wide = (key) => head.arrays[key + 'T1'].shape[1] * head.heads[key].scan.step;
  const widest = Math.max(...Object.keys(head.heads).map(wide));
  const [blue, yellow] = head.montage;
  for (const [key, h] of Object.entries(head.heads)) {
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
    const toCut = (p) => h.axes.map((axis) => axis.reduce((sum, x, k) => sum + x * (p[k] - h.origin[k]), 0));
    const marks = {};
    for (const name of Object.keys(h.electrodes)) {
      marks[name] = electrodeMark('');
      marks[name].classList.add(`slice-electrode--${blue.includes(name) ? 'a' : 'b'}`);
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
    let k = 0;
    inside.forEach((v, i) => v && (values[i] = data[key + 'Beat'][k++] * head.field.unit));
    const draw = () => {
      slice.show();
      slice.trace(h.outline, '#ffffff', 0.9);
      place();
    };
    slice.paint(values);
    new ResizeObserver(draw).observe(canvas);
    const at = (h.strength - RANGE[0]) / (RANGE[1] - RANGE[0]);
    root.querySelector(`[data-mark="${key}"]`).style.left = `${(100 * at).toFixed(1)}%`;
  }
}
