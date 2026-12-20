// The home page's cut through the thalamus (opening-thalamus.bin), loaded once for every lesson that
// shows it: both pairs' fields at 1 mA, as squared lengths and their dot product, and a slice to draw.
import { load } from '../home/field.js';
import { createSlice, electrodeMark, stand } from '../home/slice.js';
import { scaleTop } from './words.js';

// mm of the cut: the point in the left thalamus at which the direction lesson and the Field vectors page's
// "Example head" show both pairs' fields. They stand 49 degrees apart here and their plane is 12 degrees
// from the cut's, so that the picture is close to the view from above.
export const POINT = [-6, 15];

const files = {};
/** A file that did not arrive is asked for again the next time a lesson needs it. */
export const loadOnce = (url) => (files[url] ??= load(url).catch((error) => {
  delete files[url];
  throw error;
}));

export async function loadCut(url) {
  const { head, data } = await loadOnce(url);
  const [rows, columns] = head.arrays.labels.shape;
  const n = rows * columns;
  const [aa, bb, ab] = [0, 1, 2].map(() => new Float32Array(n));
  const a = [0, 0, 0];
  const b = [0, 0, 0];
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < 3; j++) {
      a[j] = data.blue[j * n + i] * head.field.unit;
      b[j] = data.yellow[j * n + i] * head.field.unit;
    }
    aa[i] = a[0] * a[0] + a[1] * a[1] + a[2] * a[2];
    bb[i] = b[0] * b[0] + b[1] * b[1] + b[2] * b[2];
    ab[i] = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  }
  const { origin, axes } = head;
  const toCut = (p) => axes.map((axis) => axis.reduce((sum, x, k) => sum + x * (p[k] - origin[k]), 0));
  /** The field of a pair at point i, V/m per mA, turned into the cut's frame (right, front, up). */
  const vector = (pair, i) => {
    const v = [0, 1, 2].map((j) => data[pair][j * n + i] * head.field.unit);
    return axes.map((axis) => axis[0] * v[0] + axis[1] * v[1] + axis[2] * v[2]);
  };
  return { head, data, rows, columns, n, aa, bb, ab, toCut, vector,
    /** mm of the cut at point i */
    at: (i) => [head.field.x + (i % columns) * head.field.step, head.field.y - Math.floor(i / columns) * head.field.step],
    /** The nearest point of the brain to mm, or -1. */
    index([x, y]) {
      const c = Math.round((x - head.field.x) / head.field.step);
      const r = Math.round((head.field.y - y) / head.field.step);
      const i = r * columns + c;
      return c >= 0 && r >= 0 && c < columns && r < rows && data.inside[i] ? i : -1;
    },
  };
}

/** A slice of the cut in `root`'s canvas with the four electrodes standing on the skin. */
export function cutSlice(root, cut, range) {
  const { head, data } = cut;
  const canvas = root.querySelector('canvas');
  const rim = [];
  for (let i = 0; i < data.rim.length; i += 2) rim.push([data.rim[i] / 64, data.rim[i + 1] / 64]);
  const slice = createSlice(canvas, {
    scan: { ...head.scan, shape: head.arrays.t1.shape },
    t1: data.t1,
    field: { ...head.field, shape: head.arrays.labels.shape },
    inside: data.inside,
    outline: [rim],
    range,
  });
  canvas.style.aspectRatio = String(slice.aspect);
  scaleTop(root, range);
  const names = [...head.pairs.blue, ...head.pairs.yellow];
  const marks = names.map((_, i) => {
    const mark = electrodeMark(`slice-electrode--${i < 2 ? 'a' : 'b'}`);
    canvas.parentNode.append(mark);
    return mark;
  });
  const outline = () => slice.trace(head.outline, '#ffffff', 0.9);
  const place = () => names.forEach((name, i) => {
    const e = head.electrodes[name];
    const foot = cut.toCut(e.slice(0, 3));
    const tip = cut.toCut(e.slice(0, 3).map((x, k) => x + e[3 + k]));
    stand(marks[i], slice, foot, tip.map((x, k) => x - foot[k]));
  });
  new ResizeObserver(() => {
    slice.show();
    outline();
    place();
  }).observe(canvas);
  return {
    slice,
    paint(values) {
      slice.paint(values);
      outline();
      place();
    },
  };
}
