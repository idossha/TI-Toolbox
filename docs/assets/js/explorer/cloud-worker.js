// Scores a share of all montages on one region, 1 mA in each pair, into a picture of strength against focality.
// The home page's search-worker.js answers with a score per montage and holds a table of them; for the whole cap
// that is 46 MB in every worker. Its field and mean of a pair (`pairs`) and the order of its table are used here.
import { pairs } from '../home/search-worker.js';

// A stride prime to the count visits every montage once, spread over the whole set: any run is a fair picture.
const STRIDE = 60013;

/** The number of ways to choose k (0 to 4) of n. */
const choose = (n, k) => (k ? (n * choose(n - 1, k - 1)) / k : 1);

export const countOf = (n) => 3 * choose(n, 4);

/** A function from a montage's number to its electrodes, as places in the pool: [plus, minus, plus, minus]. */
export function montagesOf(n) {
  const fours = choose(n, 4);
  const ways = Array.from({ length: 4 }, (_, k) => Uint32Array.from({ length: n }, (_, e) => choose(n - 1 - e, k)));
  const out = [0, 0, 0, 0];
  return (m) => {
    const way = Math.floor(m / fours);
    let left = m - way * fours;
    let e = 0;
    for (let k = 3; k >= 0; k--, e++) {
      while (left >= ways[k][e]) left -= ways[k][e++];
      out[3 - k] = e;
    }
    const [a, b, c, d] = out;
    if (way === 1) [out[1], out[2]] = [c, b];
    if (way === 2) [out[1], out[2], out[3]] = [d, b, c];
    return out;
  };
}

/** Calls each(number, strength, focality) for the visits from..to; `grey` keeps the grey matter's means between regions. */
export function scorer({ target, gm, electrodes, grey }) {
  const n = electrodes;
  const [montage, all] = [montagesOf(n), countOf(n)];
  const inTarget = pairs(target, n, 1);
  let inGrey; // made when first needed: with the means kept, it is not
  return (from, to, each) => {
    let kept = grey.get(from);
    const fresh = !kept;
    if (fresh) {
      grey.set(from, (kept = new Float32Array(to - from)));
      inGrey ??= pairs(gm, n, 1);
    }
    for (let i = from; i < to; i++) {
      const m = (i * STRIDE) % all;
      const [a, b, c, d] = montage(m);
      if (fresh) kept[i - from] = inGrey(a * n + b, c * n + d);
      const strength = inTarget(a * n + b, c * n + d);
      each(m, strength, strength / kept[i - from]);
    }
  };
}

/** What the choices of a best montage rank by. `composite` is ex-search's Composite_Index. */
export const CHOICES = {
  strongest: (strength) => strength,
  mostFocal: (strength, focality) => focality,
  composite: (strength, focality) => strength * focality,
  composite2: (strength, focality) => strength ** 2 * focality,
};

if (typeof WorkerGlobalScope !== 'undefined') {
  const grey = new Map();
  let score;
  self.onmessage = ({ data }) => {
    if (data.target) return void (score = { ...data, run: scorer({ ...data, grey }) });
    const { width, height, axes, run } = score;
    const [counts, montages] = [new Uint32Array(width * height), new Uint32Array(width * height)];
    const best = {};
    const cell = (v, [low, high], n) => Math.min(n - 1, Math.max(0, Math.floor(((v - low) / (high - low)) * n)));
    run(data.from, data.to, (m, strength, focality) => {
      const at = cell(focality, axes.focality, height) * width + cell(strength, axes.strength, width);
      if (!counts[at]++ || m < montages[at]) montages[at] = m;
      for (const name in CHOICES) {
        const score = CHOICES[name](strength, focality);
        if (!(score <= best[name]?.score)) best[name] = { score, scored: [m, strength, focality] };
      }
    });
    self.postMessage({ counts, montages, best }, [counts.buffer, montages.buffer]);
  };
}
