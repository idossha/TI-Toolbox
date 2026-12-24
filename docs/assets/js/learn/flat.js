// A horizontal slice of a head as dev/build_site_learn.py packs it: the scan, the brain's points on
// a 2.5 mm grid, the thalamus's outline, the skin, and electrodes standing at their real size.
import { createSlice, electrodeMark, stand } from '../home/slice.js';

/** Points inside any of the closed rings (even-odd), as build_site_learn.py's inside_rings. */
function within(rings, x, y) {
  let found = false;
  for (const ring of rings) {
    let inside = false;
    for (let k = 0, j = ring.length - 1; k < ring.length; j = k++) {
      const [a, b] = ring[j];
      const [c, d] = ring[k];
      if (b !== d && (b > y) !== (d > y) && x < ((c - a) * (y - b)) / (d - b) + a) inside = !inside;
    }
    found ||= inside;
  }
  return found;
}

/**
 * `grid` is the 2.5 mm grid {x, y, step, shape}, `inside` its brain points (u1), `scan` and `t1` the
 * picture, `outline` the thalamus, `skin` the head's rings, `stands` the electrodes' foot and normal.
 */
export function flatSlice(canvas, { grid, inside, scan, t1, outline, skin, stands, range }) {
  const slice = createSlice(canvas, { scan, t1, field: grid, inside, outline: skin, range });
  canvas.style.aspectRatio = String(slice.aspect);
  const points = [];
  inside.forEach((v, i) => v && points.push(i));
  const at = (i) => [grid.x + (i % grid.shape[1]) * grid.step, grid.y - Math.floor(i / grid.shape[1]) * grid.step];
  const thalamus = Uint8Array.from(points, (i) => within(outline, ...at(i)));
  const marks = stands.map(() => {
    const mark = electrodeMark('');
    canvas.parentNode.append(mark);
    return mark;
  });
  const values = new Float32Array(inside.length);
  const place = () => marks.forEach((mark, k) => stand(mark, slice, stands[k].slice(0, 3), stands[k].slice(3)));
  let painted = false;
  const again = () => {
    if (!painted) return;
    slice.show();
    slice.trace(outline, '#ffffff', 0.9);
    place();
  };
  new ResizeObserver(again).observe(canvas);
  return {
    slice, points, thalamus, marks,
    /** mm of the k-th brain point */
    at: (k) => at(points[k]),
    /** Paints one value per brain point. */
    paint(list) {
      points.forEach((i, k) => (values[i] = list[k]));
      slice.paint(values);
      painted = true;
      again();
    },
  };
}
