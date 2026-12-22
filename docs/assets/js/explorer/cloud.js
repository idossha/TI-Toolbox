// The cloud: every montage of the cap on one region, 1 mA in each pair, as a picture of strength (across) against
// focality (up). Both are regionStats' mean and focality, to about 1 % (accuracy.cloud in the head's expected.json).
import { countOf, montagesOf } from './cloud-worker.js';

const PART = 60000; // montages in one answer of a worker

/** The cloud of an opened field. One for each head: its workers keep the grey matter's means, 4 bytes a montage. */
export function openCloud(field, { width = 512, height = 320, workers = Math.min(8, Math.max(1, (navigator.hardwareConcurrency || 4) - 1)) } = {}) {
  const pool = field.manifest.electrodes.map((e) => e.name);
  const count = countOf(pool.length);
  const parts = Math.ceil(count / PART);
  const electrodes = montagesOf(pool.length);
  const owner = new Array(parts); // the worker that has a part's means of the grey matter
  const team = Array.from({ length: workers }, () => new Worker(new URL('./cloud-worker.js', import.meta.url), { type: 'module' }));
  const free = team.map(() => Promise.resolve());
  let current = 0;
  let end;
  const ended = new Promise((resolve) => (end = resolve));

  /** The electrodes of a montage: two pairs. */
  const montage = (m) => {
    const [a, b, c, d] = electrodes(m).map((e) => pool[e]);
    return [{ plus: a, minus: b }, { plus: c, minus: d }];
  };
  const scored = ([m, strength, focality]) => ({ montage: m, pairs: montage(m), strength, focality });

  return {
    count,
    montage,
    /**
     * Scores all montages on a region, in place of the region before, and resolves to the picture, or to null if another
     * score() or close() came between. `onProgress(picture)` is called whenever it has grown. Row 0 of a picture is the
     * least focality; `montages` has one of the montages in each cell that `counts` says is not empty. Its axes hold all
     * montages, and the strongest and the most focal one are known from the start; the best by a composite (`COMPOSITES`)
     * is the best of those done, so it is final when `done` is `count`.
     */
    async score(atlasId, regionId, onProgress = () => {}) {
      const mine = ++current;
      const { target, gm, limits } = await field.loadCloud(atlasId, regionId);
      if (mine !== current) return null;
      const room = 0.02 * (limits.mostFocal[2] - limits.least);
      const picture = {
        width,
        height,
        axes: { strength: [0, 1.02 * limits.strongest[1]], focality: [limits.least - room, limits.mostFocal[2] + room] },
        counts: new Uint32Array(width * height),
        montages: new Uint32Array(width * height),
        strongest: scored(limits.strongest),
        mostFocal: scored(limits.mostFocal),
        done: 0,
        count,
      };
      const top = {};
      const left = new Set(owner.keys());
      const work = async (me) => {
        if (mine !== current) return;
        team[me].postMessage({ target, gm, electrodes: pool.length, width, height, axes: picture.axes });
        for (;;) {
          const part = [...left].find((p) => (owner[p] ??= me) === me);
          if (part === undefined || mine !== current) return;
          left.delete(part);
          const [from, to] = [part * PART, Math.min((part + 1) * PART, count)];
          const got = await Promise.race([ask(team[me], { from, to }), ended]);
          if (mine !== current) return;
          got.counts.forEach((n, i) => {
            if (!n) return;
            if (!picture.counts[i] || got.montages[i] < picture.montages[i]) picture.montages[i] = got.montages[i];
            picture.counts[i] += n;
          });
          for (const [name, { score, scored: found }] of Object.entries(got.best)) {
            if (!(score <= top[name])) [top[name], picture[name]] = [score, scored(found)];
          }
          picture.done += to - from;
          onProgress(picture);
        }
      };
      await Promise.all(team.map((_, me) => (free[me] = free[me].catch(() => {}).then(() => work(me)))));
      return mine === current ? picture : null;
    },
    /** Ends the workers. */
    close() {
      current++;
      end();
      team.forEach((w) => w.terminate());
    },
  };
}

function ask(worker, job) {
  return new Promise((resolve, reject) => {
    worker.onmessage = ({ data }) => resolve(data);
    worker.onerror = (e) => reject(new Error(e.message || 'the search did not start'));
    worker.postMessage(job);
  });
}
