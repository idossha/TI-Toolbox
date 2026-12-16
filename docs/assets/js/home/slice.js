// One slice of the head in 2D, front up and the head's left on the left: the scan in grey, a field
// in colour over it, outside the head nothing.
import { COVER, FADE, INFERNO, RANGE, smoothstep } from './field.js';

/**
 * `scan` and `field` are grids: {x, y} of the first column and row in mm, {step}, {shape: [rows, columns]}.
 * `outline` is the head's, as rings of [x, y]; `range` and `fade` are V/m.
 */
export function createSlice(canvas, { scan, t1, field, inside, outline, range = RANGE, fade = FADE }) {
  const [rows, columns] = scan.shape;
  const buffer = document.createElement('canvas');
  [buffer.width, buffer.height] = [columns, rows];
  const pixels = new ImageData(columns, rows);

  // The part of the scan that is drawn, in mm: the head and a margin for the electrodes.
  const xs = outline.flat().map((p) => p[0]);
  const ys = outline.flat().map((p) => p[1]);
  const margin = 9;
  const left = Math.min(...xs) - margin;
  const top = Math.max(...ys) + margin;
  const width = Math.max(...xs) + margin - left;
  const height = top - Math.min(...ys) + margin;

  const slice = {
    aspect: width / height,
    /** Paints `values`, one per point of the field's grid. */
    paint(values) {
      const [fieldRows, fieldColumns] = field.shape;
      const out = pixels.data;
      for (let r = 0, o = 0; r < rows; r++) {
        const v = (field.y - (scan.y - r * scan.step)) / field.step;
        const v0 = Math.floor(v);
        for (let c = 0; c < columns; c++, o += 4) {
          const grey = t1[r * columns + c] * 0.94;
          const u = (scan.x + c * scan.step - field.x) / field.step;
          const u0 = Math.floor(u);
          let e = 0;
          let cover = 0;
          if (u0 >= 0 && v0 >= 0 && u0 < fieldColumns - 1 && v0 < fieldRows - 1) {
            const i = v0 * fieldColumns + u0;
            const [a, b] = [u - u0, v - v0];
            const mix = (g) =>
              (g[i] * (1 - a) + g[i + 1] * a) * (1 - b) +
              (g[i + fieldColumns] * (1 - a) + g[i + fieldColumns + 1] * a) * b;
            const within = mix(inside);
            if (within > 0.35) {
              e = mix(values) / within;
              cover = COVER * smoothstep(0.35, 0.65, within) * smoothstep(fade[0], fade[1], e);
            }
          }
          const k = 3 * Math.round(255 * Math.min(1, Math.max(0, (e - range[0]) / (range[1] - range[0]))));
          for (let j = 0; j < 3; j++) out[o + j] = grey + (INFERNO[k + j] - grey) * cover;
          out[o + 3] = 255;
        }
      }
      buffer.getContext('2d').putImageData(pixels, 0, 0);
      slice.show();
    },
    /** Draws the painted slice at the canvas's size. */
    show() {
      const ratio = Math.min(devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth * ratio);
      const h = Math.round(canvas.clientHeight * ratio);
      if (!w || !h) return;
      [canvas.width, canvas.height] = [w, h];
      const draw = canvas.getContext('2d');
      const scale = w / width;
      draw.setTransform(scale, 0, 0, -scale, -left * scale, top * scale);
      const path = new Path2D();
      for (const ring of outline) {
        ring.forEach(([x, y], i) => (i ? path.lineTo(x, y) : path.moveTo(x, y)));
        path.closePath();
      }
      draw.save();
      draw.clip(path);
      draw.imageSmoothingQuality = 'high';
      draw.scale(1, -1);
      draw.drawImage(buffer, scan.x - scan.step / 2, -scan.y - scan.step / 2, columns * scan.step, rows * scan.step);
      draw.restore();
    },
    /** A ring of [x, y] points on top of the slice. */
    trace(rings, colour, thick) {
      const draw = canvas.getContext('2d');
      draw.strokeStyle = colour;
      draw.lineWidth = thick;
      draw.lineJoin = 'round';
      for (const ring of rings) {
        draw.beginPath();
        ring.forEach(([x, y], i) => (i ? draw.lineTo(x, y) : draw.moveTo(x, y)));
        draw.closePath();
        draw.stroke();
      }
    },
    /** mm to percent of the canvas, for marks placed over it, and back from CSS pixels. */
    percent: ([x, y]) => [((x - left) / width) * 100, ((top - y) / height) * 100],
    mm: (px, py) => [left + (px / canvas.clientWidth) * width, top - (py / canvas.clientHeight) * height],
  };
  return slice;
}
