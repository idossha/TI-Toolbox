// One slice of the head in 2D, front up and the head's left on the left: the scan in grey, a field
// in colour over it, outside the head nothing.
import { COVER, FADE, INFERNO, smoothstep } from './field.js';

// The stimulation electrode as the 3D head draws it (head.js): a housing 12.6 mm across and 2.2 mm
// high, with its back 8.6 mm across.
const HOUSING = { radius: 6.3, high: 2.2, back: 4.3 };

/** Points of the plane (mm), convex hull, counter-clockwise. */
function hull(points) {
  const p = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const half = (list) => list.reduce((h, q) => {
    while (h.length > 1 && cross(h.at(-2), h.at(-1), q) <= 0) h.pop();
    return [...h, q];
  }, []);
  const lower = half(p), upper = half(p.reverse());
  return [...lower.slice(0, -1), ...upper.slice(0, -1)];
}

/**
 * An electrode seen from above the cut: its foot and normal in the cut's frame (mm) give the outline
 * of the housing and of its back, each as points of the cut's plane.
 */
export function seenFromAbove(foot, normal) {
  const n = normal.map((x) => x / Math.hypot(...normal));
  const pick = Math.abs(n[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const u = cross(n, pick).map((x, _, a) => x / Math.hypot(...a));
  const v = cross(n, u);
  const ring = (radius, high) => Array.from({ length: 48 }, (_, i) => {
    const t = (i / 48) * 2 * Math.PI;
    return [0, 1].map((k) => foot[k] + n[k] * high + radius * (Math.cos(t) * u[k] + Math.sin(t) * v[k]));
  });
  return { housing: hull([...ring(HOUSING.radius, 0), ...ring(HOUSING.radius, HOUSING.high)]), back: hull(ring(HOUSING.back, HOUSING.high)) };
}

/** A mark over a slice for one electrode; `stand` draws it at its foot and normal (mm, the slice's frame). */
export function electrodeMark(className) {
  const mark = document.createElement('span');
  mark.className = `slice-electrode ${className}`;
  mark.innerHTML = '<svg viewBox="-40 -40 80 80" aria-hidden="true"><polygon class="slice-electrode__housing"/><polygon class="slice-electrode__back"/></svg>';
  return mark;
}
export function stand(mark, slice, foot, normal) {
  const perMm = ((slice.percent([1, 0])[0] - slice.percent([0, 0])[0]) / 100) * mark.parentNode.clientWidth;
  const shape = seenFromAbove(foot, normal);
  const px = (list) => list.map(([x, y]) => `${((x - foot[0]) * perMm).toFixed(2)},${(-(y - foot[1]) * perMm).toFixed(2)}`).join(' ');
  const [housing, back] = mark.querySelectorAll('polygon');
  housing.setAttribute('points', px(shape.housing));
  back.setAttribute('points', px(shape.back));
  [mark.style.left, mark.style.top] = slice.percent(foot).map((p) => p + '%');
}


/**
 * `scan` and `field` are grids: {x, y} of the first column and row in mm, {step}, {shape: [rows, columns]}.
 * `outline` is the head's, as rings of [x, y]; `range` and `fade` are V/m.
 */
export function createSlice(canvas, { scan, t1, field, inside, outline, range, fade = FADE }) {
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
