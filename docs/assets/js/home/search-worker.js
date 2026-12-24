// Scores every two-pair montage on one target, 1 mA in each pair: the mean TI_max in the target and
// its ratio to the mean in the grey matter, as tit/opt/ex/engine.py does on the whole leadfield.
import { envelope } from './field.js';

/** Every set of four of `n` electrodes, three ways each: rows of [+1, -1, +2, -2]. */
export function montages(n) {
  const four = [];
  for (let a = 0; a < n; a++)
    for (let b = a + 1; b < n; b++) for (let c = b + 1; c < n; c++) for (let d = c + 1; d < n; d++) four.push(a, b, c, d);
  const table = new Uint8Array(four.length * 3);
  for (let i = 0; i < four.length; i += 4) {
    const [a, b, c, d] = [four[i], four[i + 1], four[i + 2], four[i + 3]];
    table.set([a, b, c, d], i);
    table.set([a, c, b, d], i + four.length);
    table.set([a, d, b, c], i + four.length * 2);
  }
  return table;
}

/** The field of every pair of electrodes at `points`, three numbers each, and its squared length. */
export function pairs(fields, electrodes, unit) {
  const size = fields.length / electrodes;
  const field = new Float32Array(electrodes * electrodes * size);
  const square = new Float32Array((electrodes * electrodes * size) / 3);
  for (let a = 0; a < electrodes; a++) {
    for (let b = a + 1; b < electrodes; b++) {
      const k = (a * electrodes + b) * size;
      for (let i = 0; i < size; i++) field[k + i] = (fields[a * size + i] - fields[b * size + i]) * unit;
      for (let i = 0; i < size; i += 3) {
        square[(k + i) / 3] = field[k + i] ** 2 + field[k + i + 1] ** 2 + field[k + i + 2] ** 2;
      }
    }
  }
  return (one, two) => {
    const [p, q] = [one * size, two * size];
    let sum = 0;
    for (let i = 0; i < size; i += 3) {
      const ab = field[p + i] * field[q + i] + field[p + i + 1] * field[q + i + 1] + field[p + i + 2] * field[q + i + 2];
      sum += envelope(square[(p + i) / 3], square[(q + i) / 3], ab);
    }
    return sum / (size / 3);
  };
}

if (typeof WorkerGlobalScope !== 'undefined') {
  self.onmessage = ({ data: { target, gm, electrodes, unit, part } }) => {
    const table = montages(electrodes);
    const inTarget = pairs(target, electrodes, unit);
    const inGm = pairs(gm, electrodes, unit);
    const count = table.length / 4;
    // A stride prime to the count visits every montage once, spread over the whole set, so the
    // cloud fills evenly while it grows.
    const stride = 60013;
    for (let done = 0; done < count; done += part) {
      const n = Math.min(part, count - done);
      const scores = new Float32Array(n * 2);
      const which = new Uint32Array(n);
      for (let i = 0; i < n; i++) {
        const m = ((done + i) * stride) % count;
        const [a, b, c, d] = table.subarray(m * 4, m * 4 + 4);
        const strength = inTarget(a * electrodes + b, c * electrodes + d);
        which[i] = m;
        scores[i * 2] = strength;
        scores[i * 2 + 1] = strength / inGm(a * electrodes + b, c * electrodes + d);
      }
      self.postMessage({ which, scores, done: done + n, count }, [which.buffer, scores.buffer]);
    }
  };
}
