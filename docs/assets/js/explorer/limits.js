// How far a region's cloud reaches: its largest mean, its largest and its least focality, so that the picture has axes
// before the first montage is drawn. A search, not a count of all: from the best of a fixed sample, one electrode at a
// time is changed for the better until none is. The same input gives the same answer.
// shortcut: it can stop short of the end, by up to 9 % in the heads there are; cloud.js leaves room for that.
import { pairs } from '../home/search-worker.js';
import { countOf, montagesOf } from './cloud-worker.js';

const SAMPLE = 4000;
const STARTS = 12;
const WAYS = [[0, 1, 2, 3], [0, 2, 1, 3], [0, 3, 1, 2]];

/** For the grey matter's points and n electrodes, a function from a region's points to its limits. */
export function limitsOf(gm, n) {
  const inGrey = pairs(gm, n, 1);
  const decode = montagesOf(n);
  return async (target) => {
    const inTarget = pairs(target, n, 1);
    const measure = (four) => {
      const [a, b, c, d] = four;
      const [one, two] = [Math.min(a, b) * n + Math.max(a, b), Math.min(c, d) * n + Math.max(c, d)];
      const strength = inTarget(one, two);
      return { four, strength, focality: strength / inGrey(one, two) };
    };
    const best = async (value) => {
      let top = -Infinity;
      const better = (a, b) => (value(b) > value(a) ? b : a);
      for (let at of sample.toSorted((x, y) => value(y) - value(x)).slice(0, STARTS)) {
        for (let last = null; at !== last; ) {
          last = at;
          for (let place = 0; place < 4; place++) {
            for (let e = 0; e < n; e++) if (!last.four.includes(e)) at = better(at, measure(last.four.with(place, e)));
          }
          for (const way of WAYS) at = better(at, measure(way.map((i) => last.four[i])));
        }
        top = Math.max(top, value(at));
        await new Promise((next) => setTimeout(next)); // the page goes on meanwhile
      }
      return top;
    };
    const step = countOf(n) / SAMPLE;
    const sample = Array.from({ length: SAMPLE }, (_, i) => measure([...decode(Math.floor((i + 0.5) * step))]));
    return { strongest: await best((m) => m.strength), mostFocal: await best((m) => m.focality), least: -(await best((m) => -m.focality)) };
  };
}
