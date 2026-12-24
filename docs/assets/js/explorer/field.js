// The Montage explorer's field: one file per electrode, combined here into the two pairs' fields and
// their TI_max, and its mean in the regions of an atlas. Data: dev/build_site_explorer.py. Also runs in
// Node (tests/test_site_explorer.py).
import { envelope, load } from '../home/field.js';

const STEPS = 127;

/** The numbers of an array packed by dev/build_site_explorer.py as signed square roots, so that weak ones keep their detail. */
function unpacked(bytes, peak) {
  const value = Float32Array.from({ length: 256 }, (_, u) => {
    const q = (u - STEPS - 1) / STEPS;
    return q * Math.abs(q) * peak;
  });
  return Float32Array.from(bytes, (u) => value[u]);
}

/** A label volume as dev/build_atlas_assets.py writes it: whole numbers of 1 or 2 bytes on a grid that is not turned. */
async function readLabels(url) {
  const file = await fetch(url);
  if (!file.ok) throw new Error(`${url}: ${file.status}`);
  const bytes = await new Response(file.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  const head = new DataView(bytes);
  const dims = [42, 44, 46].map((at) => head.getInt16(at, true));
  const affine = [280, 296, 312].map((row) => [0, 4, 8, 12].map((at) => head.getFloat32(row + at, true)));
  const Type = { 2: Uint8Array, 512: Uint16Array }[head.getInt16(70, true)];
  if (!Type) throw new Error(`${url}: not a label volume`);
  return { dims, affine, data: new Type(bytes, head.getFloat32(108, true), dims[0] * dims[1] * dims[2]) };
}

/** The place of a point, in mm, in a volume's data, or -1. Its axes are not turned: each has its step and start. */
function place([x, y, z], { dims, affine }) {
  const [i, j, k] = [x, y, z].map((v, a) => Math.round((v - affine[a][3]) / affine[a][a]));
  const within = i >= 0 && j >= 0 && k >= 0 && i < dims[0] && j < dims[1] && k < dims[2];
  return within ? i + dims[0] * (j + dims[1] * k) : -1;
}

/** Opens the data at baseUrl: the manifest, and which voxels are brain and in which region. */
export async function openField(baseUrl) {
  const base = baseUrl.replace(/\/*$/, '/');
  const file = await fetch(base + 'manifest.json');
  if (!file.ok) throw new Error(`${base}manifest.json: ${file.status}`);
  const manifest = await file.json();
  const { nerves } = manifest;
  const [{ brain }, { region }, weights] = (
    await Promise.all(['brain.bin', 'regions.bin', 'weights.bin'].map((name) => load(base + name)))
  ).map((f, i) => (i < 2 ? f.data : f));
  const { unit } = weights.head; // mm3
  const mni = manifest.space.startsWith('MNI') ? null : await load(base + 'mni.bin');
  let cloud = null; // the promise of cloud.bin
  const voxels = Uint32Array.from(brain.keys()).filter((i) => brain[i]);
  const n = voxels.length;
  const files = new Map(); // name -> the promise of its file
  const ready = new Map(); // name -> its field, V/m per mA: n x, then n y, then n z
  const atlases = new Map(); // id -> the promise of its volume
  const opened = new Map(); // id -> its volume, and its regions' voxels
  let last = null; // the last compute's pairs, currents and products
  let shown = null; // its values
  let gmMean = null; // their mean over the grey matter, once asked for

  /**
   * Squared lengths and dot product of the two pairs' fields at each brain voxel, for 1 mA in each: a current only
   * scales them, so a step of its slider needs no field again.
   */
  function productsOf(pairs) {
    const [p, m, q, o] = pairs.flatMap(({ plus, minus }) => [plus, minus]).map((name) => {
      if (!ready.has(name)) throw new Error(`electrode not loaded: ${name}`);
      return ready.get(name);
    });
    const [aa, bb, ab] = [0, 1, 2].map(() => new Float64Array(n));
    for (let i = 0; i < n; i++) {
      let [a, b, c] = [0, 0, 0];
      for (let k = i; k < 3 * n; k += n) {
        const e = p[k] - m[k];
        const f = q[k] - o[k];
        a += e * e;
        b += f * f;
        c += e * f;
      }
      aa[i] = a;
      bb[i] = b;
      ab[i] = c;
    }
    return { aa, bb, ab };
  }

  /** The value at a place in the order of the first m of x, whose largest is max: only the last bin is sorted. */
  function ranked(x, m, max, place) {
    const bins = new Uint32Array(1025);
    const of = 1024 / (max || 1);
    for (let i = 0; i < m; i++) bins[Math.floor(x[i] * of)]++;
    let bin = 0;
    let below = 0;
    while (below + bins[bin] <= place) below += bins[bin++];
    return x.subarray(0, m).filter((v) => Math.floor(v * of) === bin).sort()[place - below];
  }

  /** From a point in the head to its place in MNI space, mm: between the 8 points around it that mni.bin has. */
  function awayAt(mm) {
    const { dims, affine, unit: step } = mni.head;
    const cell = mm.map((v, a) => Math.min(Math.max((v - affine[a][3]) / affine[a][a], 0), dims[a] - 1.001));
    const low = cell.map(Math.floor);
    const sum = [0, 0, 0];
    for (let corner = 0; corner < 8; corner++) {
      const up = [0, 1, 2].map((b) => (corner >> b) & 1);
      const share = up.reduce((p, on, b) => p * (on ? cell[b] - low[b] : 1 - cell[b] + low[b]), step);
      const [i, j, k] = low.map((n, b) => n + up[b]);
      for (let a = 0; a < 3; a++) sum[a] += share * mni.data.away[3 * (i + dims[0] * (j + dims[1] * k)) + a];
    }
    return sum;
  }

  /** The labels of an atlas, without the regions the manifest leaves out; per region its voxels and their mm3. */
  function openAtlas(atlas, { dims, affine, data }) {
    const parts = new Map(atlas.regions.map(({ id }) => [id, new Map()]));
    const sub = 1 / Math.round(Math.abs((manifest.affine[0][0] / affine[0][0]) ** 3)); // of a voxel here
    let at = 0;
    for (let k = 0; k < dims[2]; k++) {
      for (let j = 0; j < dims[1]; j++) {
        for (let i = 0; i < dims[0]; i++, at++) {
          if (!data[at]) continue;
          const part = parts.get(data[at]);
          if (!part) {
            data[at] = 0;
            continue;
          }
          const mm = [i, j, k].map((v, a) => affine[a][a] * v + affine[a][3]);
          const voxel = place(mm, manifest);
          const volume = voxel < 0 ? 0 : weights.data.brain[voxel] * unit * sub;
          if (volume) part.set(voxel, (part.get(voxel) ?? 0) + volume);
        }
      }
    }
    const regions = new Map();
    for (const [id, part] of parts) {
      regions.set(id, { voxels: Uint32Array.from(part.keys()), volumes: Float32Array.from(part.values()) });
    }
    return { dims, affine, data, regions };
  }

  function atlasOf(id) {
    if (!opened.has(id)) throw new Error(`atlas not loaded: ${id}`);
    return opened.get(id);
  }

  return {
    manifest,

    load(name) {
      if (!manifest.electrodes.some((e) => e.name === name)) {
        return Promise.reject(new Error(`no such electrode: ${name}`));
      }
      if (!files.has(name)) {
        const loading = load(`${base}electrodes/${name}.bin`).then(({ head, data }) => {
          if (data.field.length !== 3 * n) throw new Error(`${name}: not this head's data`);
          ready.set(name, unpacked(data.field, head.peak));
        });
        files.set(name, loading);
        loading.catch(() => files.delete(name)); // a failed download can be tried again
      }
      return files.get(name);
    },

    compute({ pairs, quantity }) {
      const pick = {
        ti_max: envelope,
        pair1: (aa) => Math.sqrt(aa),
        pair2: (aa, bb) => Math.sqrt(bb),
      }[quantity];
      if (!pick) throw new Error(`no such quantity: ${quantity}`);
      for (const { mA } of pairs) if (!Number.isFinite(mA)) throw new Error(`not a current: ${mA}`);
      const names = pairs.map(({ plus, minus }) => `${plus} ${minus}`).join();
      const same = last?.names === names;
      const [I, J] = pairs.map(({ mA }) => mA);
      const { aa, bb, ab } = same ? last : productsOf(pairs);
      last = { names, aa, bb, ab, II: I * I, JJ: J * J, IJ: I * J };
      const { II, JJ, IJ } = last;
      const inside = new Float32Array(n);
      const values = new Float32Array(brain.length);
      let m = 0;
      let max = 0;
      for (let i = 0; i < n; i++) {
        const v = pick(II * aa[i], JJ * bb[i], IJ * ab[i]);
        values[voxels[i]] = v;
        if (brain[voxels[i]] === nerves.brain) continue; // the scale is the brain's, not the optic nerves'
        inside[m++] = v;
        if (v > max) max = v;
      }
      shown = values;
      gmMean = null;
      max = Math.fround(max);
      return { values, max, p999: ranked(inside, m, max, Math.floor(0.999 * (m - 1))) };
    },

    at(mm) {
      const voxel = place(mm, manifest);
      if (!last || !brain[voxel]) return null;
      const i = voxels.indexOf(voxel);
      const [aa, bb, ab] = [last.II * last.aa[i], last.JJ * last.bb[i], last.IJ * last.ab[i]];
      return {
        tiMax: envelope(aa, bb, ab),
        e1: Math.sqrt(aa),
        e2: Math.sqrt(bb),
        region: brain[voxel] === nerves.brain ? nerves.name : manifest.regions[region[voxel]],
      };
    },

    /** The place in MNI space of a point in the head, both in mm. */
    toMni: (mm) => (mni ? mm.map((v, a) => v + awayAt(mm)[a]) : [...mm]),

    /** The point in the head at a place in MNI space: toMni turned round. */
    fromMni(place) {
      let mm = [...place];
      if (mni) for (let i = 0; i < 40; i++) mm = awayAt(mm).map((d, a) => place[a] - d);
      return mm;
    },

    /**
     * What cloud.js scores for a region: a few points of it and of the grey matter, with every electrode's field, whose
     * plain means of TI_max are regionStats' to about 1 %. cloud.bin has the points without saying whose they are: a
     * region's are those that lie mostly in it, among the points chosen for its atlas. `limits`: its largest mean, its
     * largest and its least focality, roughly.
     */
    async loadCloud(atlasId, regionId) {
      cloud ??= Promise.all([load(base + 'cloud.bin'), import('./limits.js')]).then(([{ head, data }, { limitsOf }]) => {
        const gm = unpacked(data.grey, head.greyPeak);
        return { head, data, gm, limits: limitsOf(gm, manifest.electrodes.length) };
      });
      cloud.catch(() => (cloud = null)); // a failed download can be tried again
      const [{ head, data, gm, limits }] = await Promise.all([cloud, this.loadAtlas(atlasId)]);
      const part = opened.get(atlasId).regions.get(regionId);
      if (!part) throw new Error(`no such region: ${atlasId} ${regionId}`);
      const inside = new Set(part.voxels.filter((v, i) => part.volumes[i] > 0.51 * weights.data.brain[v] * unit));
      const [from, to] = head.atlases[atlasId];
      const mine = [];
      for (let p = from; p < to; p++) if (inside.has(data.voxel[2 * p] * 65536 + data.voxel[2 * p + 1])) mine.push(p);
      const row = (3 * data.voxel.length) / 2; // of one electrode, x, y and z of every point
      const target = new Float32Array(3 * mine.length * head.peaks.length);
      head.peaks.forEach((peak, e) => {
        const bytes = mine.flatMap((p) => [0, 1, 2].map((a) => data.field[e * row + 3 * p + a]));
        target.set(unpacked(bytes, peak), 3 * mine.length * e);
      });
      return { target, gm, pool: manifest.electrodes.map((e) => e.name), limits: await limits(target) };
    },

    /** Fetches one of manifest.atlases, once. */
    loadAtlas(id) {
      const atlas = manifest.atlases.find((a) => a.id === id);
      if (!atlas) return Promise.reject(new Error(`no such atlas: ${id}`));
      if (!atlases.has(id)) {
        const loading = readLabels(base + atlas.file).then((labels) => {
          opened.set(id, openAtlas(atlas, labels));
        });
        atlases.set(id, loading);
        loading.catch(() => atlases.delete(id)); // a failed download can be tried again
      }
      return atlases.get(id);
    },

    /** The region at a point, in mm, or null. */
    regionAt(mm, atlasId) {
      const atlas = atlasOf(atlasId);
      if (brain[place(mm, manifest)] === nerves.brain) return null;
      return atlas.data[place(mm, atlas)] || null;
    },

    /**
     * What the last compute gives in a region, as the toolbox's ex-search has it: the mean over all of its brain,
     * grey and white, by volume; that over the mean of all grey matter; and the brain's volume in it, mm3.
     */
    regionStats(atlasId, regionId) {
      const part = atlasOf(atlasId).regions.get(regionId);
      if (!part) throw new Error(`no such region: ${atlasId} ${regionId}`);
      if (!shown) return null;
      let [sum, volume] = [0, 0];
      part.voxels.forEach((voxel, i) => {
        sum += part.volumes[i] * shown[voxel];
        volume += part.volumes[i];
      });
      if (gmMean === null) {
        const { grey } = weights.data;
        let [all, total] = [0, 0];
        for (const voxel of voxels) {
          all += grey[voxel] * shown[voxel];
          total += grey[voxel];
        }
        gmMean = all / total;
      }
      const mean = sum / volume;
      return { mean, focality: mean / gmMean, gmMean, volume };
    },

    /** The labels as a volume, x fastest: the ids of manifest.atlases, 0 for none. */
    atlasVolume(atlasId) {
      const { dims, affine, data } = atlasOf(atlasId);
      return { dims, affine, data };
    },
  };
}
