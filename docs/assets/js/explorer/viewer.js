// The head behind the Montage explorer, and the page's only contact with TetraVox.
//   v = await open(canvas, engineUrl, base, manifest)   resolves with the scan up; v.surfaces when the 3D head is
//   v.setField(values, [low, top, from])        V/m on the manifest's grid, 0 outside the brain, null for none; resolves once shown
//   v.setRange([low, top, from])        the same values' colors, with nothing shown under `from`
//   v.setElectrodes([{ name, position, slot }])   slot 0-3: E1+, E1-, E2+, E2-
//   v.setOpacity('skin' | 'skull' | 'brain', 0..1)
//   v.setLayout('grid' | '3d'), v.setCut(axis 0-2, side)   side 1 keeps what lies above the crosshair on that axis, -1 below;
//                                          left out, the one that shows more electrodes. Returns the side.
//   v.setAtlas({ dims, affine, data } | url | null, regions), v.setRegion(id | null)
//   v.rotation(), v.turn(rotation)          of the 3D camera
//   v.setCursor([x, y, z]), v.onCursor(f), v.reset(), v.destroy()     mm; f hears the visitor only
// In the 3D pane it adds its own buttons, which turn the head and nothing else.
import { COVER } from '../home/field.js';

const SLICES = ['sagittal', 'coronal', 'axial']; // by the axis each one cuts
const SKINS = { skin: [0.86, 0.68, 0.58, 1], skull: [0.93, 0.9, 0.82, 1], brain: [0.8, 0.77, 0.74, 1] };
const SIDES = { A: 'front', P: 'back', L: 'left', R: 'right', S: 'top', I: 'bottom' };
export const RISE = 0.07; // of the scale: over this part, from its low end, the colors come in

/** A camera's rotation, looking at the head from `az` degrees (0 the front, 90 its left) and `el` above the ears. */
function look(az, el) {
  const [a, e] = [az, el].map((d) => (d * Math.PI) / 360);
  const times = ([ax, ay, az_, aw], [bx, by, bz, bw]) => [aw * bx + ax * bw + ay * bz - az_ * by, aw * by - ax * bz + ay * bw + az_ * bx, aw * bz + ax * by - ay * bx + az_ * bw, aw * bw - ax * bx - ay * by - az_ * bz];
  return times(times([0, 0, Math.sin(a), Math.cos(a)], [0, Math.SQRT1_2, Math.SQRT1_2, 0]), [-Math.sin(e), 0, 0, Math.cos(e)]);
}
const towards = (az, el) => { const [a, e] = [az, el].map((d) => (d * Math.PI) / 180); return [-Math.sin(a) * Math.cos(e), Math.cos(a) * Math.cos(e), Math.sin(e)]; };
/** An affine written in rows, as field.js has it, in the engine's order. */
const columns = (rows) => [0, 1, 2, 3].flatMap((c) => [...[0, 1, 2].map((r) => rows[r][c]), c === 3 ? 1 : 0]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
/** The vector v turned by the rotation q. */
function turn([x, y, z, w], [a, b, c]) {
  const [p, q, r] = [2 * (y * c - z * b), 2 * (z * a - x * c), 2 * (x * b - y * a)];
  return [a + w * p + y * r - z * q, b + w * q + z * p - x * r, c + w * r + x * q - y * p];
}
const letter = (v) => { const k = [0, 1, 2].reduce((a, b) => (Math.abs(v[b]) > Math.abs(v[a]) ? b : a)); return ['RL', 'AP', 'SI'][k][v[k] < 0 ? 1 : 0]; };

/** The points and triangles of a GIFTI surface as this site's builder writes it: the engine keeps its own to itself. */
async function readSurface(bytes) {
  const xml = new DOMParser().parseFromString(new TextDecoder().decode(bytes), 'text/xml');
  const [positions, indices] = await Promise.all([...xml.querySelectorAll('DataArray > Data')].map(async (el) => {
    const zipped = Uint8Array.from(atob(el.textContent.trim()), (c) => c.charCodeAt(0));
    return new Response(new Blob([zipped]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer();
  }));
  return { positions: new Float32Array(positions), indices: new Int32Array(indices) };
}

/**
 * The scan as far as the skin, in its own steps of 1/255: outside it the values fall steeply through 0, below which
 * nothing is drawn. The scan itself fades to black over several mm there. Inside, nothing is black enough to be left out.
 */
function trim({ dims, affine, data }, { positions, indices }) {
  const [nx, ny, nz] = dims, steps = [1, nx, nx * ny], inside = new Uint8Array(data.length).fill(1);
  const at = Float32Array.from(positions, (v, i) => (v - affine[12 + (i % 3)]) / affine[5 * (i % 3)] + 1e-4); // in voxels, off their own lines
  // Outside is what a straight line from the left, right, front, back or top reaches before the skin: the skin's own
  // hollows, nose and sinuses, stay part of the head.
  for (const [k, a, b] of [[0, 1, 2], [1, 0, 2], [2, 0, 1]]) {
    const [wide, long] = [dims[a], dims[b]], first = new Float32Array(wide * long).fill(Infinity), last = new Float32Array(wide * long).fill(-Infinity);
    for (let t = 0; t < indices.length; t += 3) {
      const [p, q, r] = [3 * indices[t], 3 * indices[t + 1], 3 * indices[t + 2]];
      const [pa, pb, qa, qb, ra, rb] = [at[p + a], at[p + b], at[q + a], at[q + b], at[r + a], at[r + b]];
      const area = (qa - pa) * (rb - pb) - (ra - pa) * (qb - pb);
      if (!area) continue;
      const [a1, b1] = [Math.min(wide - 1, Math.max(pa, qa, ra)), Math.min(long - 1, Math.max(pb, qb, rb))];
      for (let j = Math.max(0, Math.ceil(Math.min(pb, qb, rb))); j <= b1; j++) for (let i = Math.max(0, Math.ceil(Math.min(pa, qa, ra))); i <= a1; i++) {
        const u = ((i - pa) * (rb - pb) - (ra - pa) * (j - pb)) / area, v = ((qa - pa) * (j - pb) - (i - pa) * (qb - pb)) / area;
        if (u < 0 || v < 0 || u + v > 1) continue;
        const hit = at[p + k] + u * (at[q + k] - at[p + k]) + v * (at[r + k] - at[p + k]), line = i + wide * j;
        if (hit < first[line]) first[line] = hit;
        if (hit > last[line]) last[line] = hit;
      }
    }
    for (let line = 0; line < first.length; line++) {
      const start = (line % wide) * steps[a] + Math.floor(line / wide) * steps[b];
      for (let i = 0; i < dims[k]; i++) if (i > last[line] || (i < first[line] && k !== 2)) inside[start + i * steps[k]] = 0; // the scan's bottom is no outside
    }
  }
  // At the surface, the part of a voxel's surroundings that is inside: a smooth outline.
  const row = nx * ny, around = [1, -1, nx, -nx, row, -row], edge = new Uint8Array(data.length);
  for (let i = row; i < data.length - row; i++) {
    if (around.every((s) => inside[i + s] === inside[i])) continue;
    edge[i] = 1;
    for (const s of around) edge[i + s] = 1;
  }
  const out = new Int16Array(data.length), STEP = 500;
  for (let i = 0; i < out.length; i++) {
    let m = inside[i];
    if (edge[i] && i > row && i < out.length - row) {
      m = 0;
      for (const [z, c] of [[-row, 1], [0, 2], [row, 1]]) for (const [y, b] of [[-nx, 1], [0, 2], [nx, 1]]) m += c * b * (inside[i + z + y - 1] + 2 * inside[i + z + y] + inside[i + z + y + 1]);
      m /= 64;
    }
    out[i] = m < 0.5 ? data[i] - STEP * (0.5 - m) : Math.max(DARK, data[i]);
  }
  return out;
}
const MIDDLE = [0, -15, 10]; // mm: of the head, for which way an electrode looks
const BEHIND = 0.4; // mm: the surfaces start this far under the cut's face, or they show through it in specks
const DARK = 12; // of 255: the scan's edge comes in over this

export async function open(canvas, engineUrl, base, grid) {
  const { create, volumeSource } = await import(engineUrl);
  const ratio = () => Math.min(devicePixelRatio || 1, 2);
  const engine = create(canvas, { dpr: ratio() });
  /** Ends the engine and gives back its context: Safari keeps the buffers of one that is only let go, 145 MB at 1440 x 900 x 2. */
  const end = () => { engine.destroy(); canvas.getContext('webgl2')?.getExtension('WEBGL_lose_context')?.loseContext(); };
  const css = getComputedStyle(canvas);
  const colour = (name) => { const h = css.getPropertyValue(name).trim(); return [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).concat(1); };
  const stage = colour('--stage');
  engine.setTheme({ background: stage, text: colour('--stage-text'), halo: stage, activeBorder: stage });
  engine.setAnnotations({ cornerInfo: false, conventionBadge: false, colorbars: false, scaleBar: false, orientationCube: false, crosshair: false, orientationLabels: false });
  engine.setLayout({ kind: '2x2', cells: ['axial', 'sagittal', 'coronal', 'view3d'] });

  const shells = {}, opacity = { skin: 1, skull: 1, brain: 1 };
  let layout = 'grid', cut = { axis: 2, side: -1 }, cursor = [0, 0, 0], mine = false, follows = false, listener = () => {}, dead = false;
  let electrodes = [], points = null, atlas = null, chosen = null, atlasTurn = 0, turned = false;

  // The scan ends at the skin, so the two come first.
  const [scan, [skin, skinData]] = await Promise.all([
    engine.addDataset({ kind: 'path', path: `${base}t1.nii.gz` }),
    fetch(`${base}skin.gii`).then(async (file) => {
      if (!file.ok) throw new Error(`skin.gii: ${file.status}`);
      const bytes = await file.arrayBuffer(), surface = await readSurface(bytes);
      return [surface, await engine.addDataset({ kind: 'bytes', name: 'skin.gii', bytes })];
    }),
  ]).catch((error) => { end(); throw error; });
  const { dims, affine, bounds } = scan, head = trim(scan, skin);
  const { id: headId } = await engine.addDataset(volumeSource('head', dims, affine, head));
  engine.removeDataset(scan.id);
  /** Nothing up to lo, then in over `soft`. */
  const from = (lo, soft) => ({ mode: 'hide', symmetric: false, lo, hi: 1e4, softEdge: soft / (1e4 - lo) });
  const picture = { kind: 'volume', colormap: 'gray', showIn3D: true };
  const scanLayer = engine.addLayer({ ...picture, datasetId: headId, scale: { kind: 'linear', lo: 0, hi: 255 }, threshold: from(0, DARK) });

  // Over the picture, in the page's own type: letters at the edges and the crosshair in the slices; in 3D the axes,
  // which turn with the head, and buttons to turn it. (The engine's orientation cube has no names and no keyboard.)
  const marks = Object.assign(document.createElement('div'), { className: 'explorer__marks' });
  const panes = Object.fromEntries(['axial', 'sagittal', 'coronal', 'view3d'].map((id) => {
    const el = document.createElement('div');
    if (id === 'view3d') {
      el.innerHTML = `<div class="explorer__axes" aria-hidden="true"><svg viewBox="-1 -1 2 2"><path/></svg>${['R', 'L', 'A', 'P', 'S', 'I'].map((l) => `<b>${l}</b>`).join('')}</div>`
        + `<div class="explorer__turn" role="group" aria-label="Turn the 3D head">${Object.entries(SIDES).map(([l, side]) => `<button type="button" data-side="${l}" title="From the ${side}" aria-label="View from the ${side}">${l}</button>`).join('')}`
        + '<button type="button" data-side="" title="Reset the 3D view" aria-label="Reset the 3D view"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4v6h6M4.6 15a8 8 0 1 0 1.2-8.4L4 10"/></svg></button></div>';
      el.addEventListener('click', (e) => { const to = e.target.closest('[data-side]')?.dataset.side; if (to) from3D(to); else if (to === '') face(); });
    } else {
      el.setAttribute('aria-hidden', 'true');
      el.append(...'bbbbii'.split('').map((tag) => document.createElement(tag)));
    }
    marks.append(el);
    return [id, el];
  }));
  canvas.after(marks);
  function mark(id) {
    const { camera } = engine.views.find((x) => x.id === id);
    if (id === 'view3d') return axes(camera.rotation);
    const [top, bottom, left, right, across, down] = panes[id].children;
    const [x, y] = { axial: [[1, 0, 0], [0, 1, 0]], sagittal: [[0, -1, 0], [0, 0, 1]], coronal: [[1, 0, 0], [0, 0, 1]] }[id];
    [[top, y], [bottom, y.map((v) => -v)], [left, x.map((v) => -v)], [right, x]].forEach(([el, v]) => { const l = letter(v); if (el.textContent !== l) el.textContent = l; });
    // The engine measures a slice's camera from the middle of all that is loaded.
    const boxes = [...engine.scene.datasets.values()].map((d) => d.bounds), middle = [0, 1, 2].map((k) => (Math.min(...boxes.map((b) => b.min[k])) + Math.max(...boxes.map((b) => b.max[k]))) / 2);
    const off = cursor.map((v, k) => v - middle[k]), px = camera.mmPerPx * ratio();
    down.style.transform = `translateX(${(dot(off, x) - camera.center[0]) / px}px)`;
    across.style.transform = `translateY(${(camera.center[1] - dot(off, y)) / px}px)`;
  }

  /** Each axis as the camera sees it; an end that points away is behind and faint. */
  function axes(rotation) {
    const [right, up, back] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((v) => turn(rotation, v)), [svg, ...ends] = panes.view3d.firstChild.children;
    svg.firstChild.setAttribute('d', [0, 1, 2].map((k) => `M${-right[k]} ${up[k]}L${right[k]} ${-up[k]}`).join(''));
    ends.forEach((el, i) => {
      const k = i >> 1, sign = i % 2 ? -1 : 1, near = sign * back[k];
      el.style.cssText = `left:${50 + 50 * sign * right[k]}%;top:${50 - 50 * sign * up[k]}%;z-index:${Math.round(10 + 9 * near)};opacity:${near < -0.1 ? 0.5 : 1}`;
    });
  }

  // The 3D head is cut through the crosshair, and the cut's slice closes it.
  function place() {
    mine = true;
    engine.setCursor(cursor);
    mine = false;
    const normal = [0, 0, 0];
    normal[cut.axis] = cut.side;
    const planes = [{ plane: { normal, offset: -cut.side * cursor[cut.axis] - BEHIND }, enabled: true }];
    // The scan ends above the neck: an upright cut ends the surfaces there too, or its face would stand over a hollow.
    if (cut.axis !== 2) planes.push({ plane: { normal: [0, 0, 1], offset: -bounds.min[2] }, enabled: true });
    for (const layer of Object.values(shells)) engine.updateLayer(layer.id, { clip: { planes } });
    stand();
    if (follows) fit();
  }
  /** The electrodes on the part of the head that is there. */
  function stand() {
    if (!shells.skin) return;
    const there = electrodes.filter((e) => cut.side * (e.position[cut.axis] - cursor[cut.axis]) > -6);
    const key = there.map((e) => e.name + e.slot).join();
    if ((points?.key ?? '') === key) return;
    if (points) engine.removeLayer(points.id);
    points = there.length ? { key, id: engine.addLayer({
      datasetId: shells.skin.datasetId, kind: 'points', shape: 'eeg-electrode', radiusMm: 7, pickable: false, showLabels: false,
      points: there.map((e) => ({ name: e.name, position: e.position, color: colour(e.slot < 2 ? '--pair-a' : '--pair-b') })),
    }).id } : null;
    engine.setActiveLayer(scanLayer.id);
  }

  /**
   * Turns the camera to the cut's face, from where most electrodes show beside it. The head then stays centered as
   * the cut moves, until the visitor turns or zooms it.
   */
  function pose(axis, sides) {
    let best = null;
    for (const side of sides) for (const el of [15, 25, 40, -40]) for (let az = -180; az < 180; az += 15) {
      const view = towards(az, el), facing = -side * view[axis];
      if (facing < 0.5) continue;
      let seen = 0; // how squarely each electrode is looked at, of those on the side kept
      for (const { position } of electrodes) {
        const out = position.map((v, k) => v - MIDDLE[k]);
        if (side * (position[axis] - cursor[axis]) > -6) seen += Math.min(0.7, Math.max(0, dot(view, out) / Math.hypot(...out)));
      }
      const score = 2 * seen + facing + 0.3 * view[1] + 0.3 * Math.min(0, el);
      if (!best || score > best.score) best = { score, side, rotation: look(az, el) };
    }
    return best;
  }
  function face() {
    turned = false;
    engine.resetView('view3d');
    const { camera } = engine.views.find((x) => x.id === 'view3d');
    engine.setView('view3d', { camera: { ...camera, rotation: pose(cut.axis, [cut.side]).rotation } });
    follows = true;
    fit();
  }
  /** From one of the head's six sides. */
  function from3D(side) {
    engine.cameraPreset('view3d', side);
    follows = true;
    fit();
  }
  /** Of a size to hold the whole head with its electrodes, and centered on the part kept. */
  function fit() {
    const { camera } = engine.views.find((x) => x.id === 'view3d'), [right, up, back] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]].map((v) => turn(camera.rotation, v));
    // The pane's sides are the buttons', its top and bottom edge stay free.
    const n = layout === '3d' ? 1 : 2, [w, h] = [canvas.clientWidth / n, canvas.clientHeight / n], up1 = Math.tan((camera.fovYDeg * Math.PI) / 360);
    const slope = up1 * Math.max(0.5, 1 - 20 / h), across = (up1 * w) / h * Math.max(0.5, 1 - 72 / w), floor = cut.axis === 2 ? -Infinity : bounds.min[2];
    // How far off the eye must stand for each of the view's four sides to clear the points.
    const clear = (part) => {
      const far = [-Infinity, -Infinity, -Infinity, -Infinity], p = skin.positions;
      const add = (at) => {
        if (part && cut.side * (at[cut.axis] - cursor[cut.axis]) < 0) return;
        const z = dot(at, back), x = dot(at, right) / across, y = dot(at, up) / slope;
        [x, -x, y, -y].forEach((d, k) => { far[k] = Math.max(far[k], z + d); });
      };
      for (let i = 0; i < p.length; i += 24) add([p[i], p[i + 1], Math.max(floor, p[i + 2])]);
      for (const { position } of electrodes) add(position.map((v, k) => v + 0.12 * (v - MIDDLE[k]))); // they stand out by a centimeter
      return far;
    };
    const all = clear(false), kept = clear(true), depth = dot(camera.target, back);
    if (kept[0] === -Infinity) return;
    const x = ((kept[0] - kept[1]) / 2) * across, y = ((kept[2] - kept[3]) / 2) * slope, z = Math.max(all[0] + all[1], all[2] + all[3]) / 2;
    engine.setView('view3d', { camera: { ...camera, target: [0, 1, 2].map((k) => x * right[k] + y * up[k] + depth * back[k]), distance: z - depth } });
  }
  /** How much wider than the head a pane shows, so that its letters stand beside it. */
  const margin = () => { const h = canvas.clientHeight / (layout === '3d' ? 1 : 2); return h / Math.max(h / 2, h - 34); };
  function frame() {
    for (const id of SLICES) {
      engine.frameLayer(id, scanLayer.id);
      const { camera } = engine.views.find((x) => x.id === id);
      engine.setView(id, { camera: { ...camera, mmPerPx: margin() * camera.mmPerPx } });
    }
  }
  function resize() {
    const [w, h] = [canvas.clientWidth, canvas.clientHeight].map((n) => Math.round(n * ratio()));
    if (!w || !h || (canvas.width === w && canvas.height === h)) return;
    [canvas.width, canvas.height] = [w, h];
    engine.requestRender();
    requestAnimationFrame(() => { if (!dead) { frame(); fit(); } });
  }
  const resized = new ResizeObserver(resize);
  resized.observe(canvas);
  resize();

  // The field's grid is coarser than the scan. It is carried a little past the brain's edge, so that its colors do
  // not fade there, and the scan is laid over it again outside the brain, whose edge is then as fine as the scan.
  let shell = null, coverLayer = null, wanted = null;
  const near = [1, grid.dims[0], grid.dims[0] * grid.dims[1]].flatMap((s) => [s, -s]);
  function edge(values) {
    const ring = Uint8Array.from(values, (v) => (v > 0 ? 1 : 0));
    shell = [];
    for (let r = 2; r < 4; r++) for (let i = near[4]; i < values.length - near[4]; i++) {
      if (ring[i]) continue;
      const from = near.filter((s) => ring[i + s] && ring[i + s] < r).map((s) => i + s);
      if (from.length) { ring[i] = r; shell.push([i, from]); }
    }
  }
  async function cover(values) {
    const [nx, ny] = grid.dims, out = new Int16Array(head.length);
    // The brain blurred by a voxel and read between voxels: its outline without the grid's steps.
    let soft = Float32Array.from(values, (v) => (v > 0 ? 1 : 0));
    for (const s of [1, nx, nx * ny]) soft = soft.map((v, i) => (2 * v + (soft[i - s] || 0) + (soft[i + s] || 0)) / 4);
    const at = dims.map((n, k) => Array.from({ length: n }, (_, i) => {
      const x = (affine[12 + k] + i * affine[5 * k] - grid.affine[k][3]) / grid.affine[k][k];
      const low = Math.max(0, Math.min(grid.dims[k] - 2, Math.floor(x)));
      return [low, Math.max(0, Math.min(1, x - low))];
    }));
    for (let k = 0, o = 0; k < dims[2]; k++) for (let j = 0; j < dims[1]; j++) {
      const [[k0, c], [j0, b]] = [at[2][k], at[1][j]], row = nx * (j0 + ny * k0);
      for (let i = 0; i < dims[0]; i++, o++) {
        const [i0, a] = at[0][i], p = row + i0;
        const line = (q) => soft[q] * (1 - a) + soft[q + 1] * a;
        const m = (line(p) * (1 - b) + line(p + nx) * b) * (1 - c) + (line(p + nx * ny) * (1 - b) + line(p + nx * ny + nx) * b) * c;
        out[o] = m < 0.5 ? 1000 + 4 * head[o] : 1000 - 4000 * (m - 0.5); // up to 1000: not drawn
      }
    }
    const ds = await engine.addDataset(volumeSource('outside', dims, affine, out));
    if (dead) return;
    coverLayer = engine.addLayer({ ...picture, datasetId: ds.id, scale: { kind: 'linear', lo: 1000, hi: 2020 }, threshold: from(1000, 120) });
    order();
  }
  const colours = ([low, top, least = low]) => ({
    scale: { kind: 'linear', lo: low, hi: top },
    threshold: from(least, (least > low ? 0.01 : RISE) * (top - low)),
  });
  // Opened with a fraction in it: whole numbers would make it a label volume.
  const field = await engine.addDataset(volumeSource('field', grid.dims, columns(grid.affine), new Float32Array(grid.dims[0] * grid.dims[1] * grid.dims[2]).fill(0.5)));
  const fieldLayer = engine.addLayer({ datasetId: field.id, kind: 'volume', colormap: 'inferno', opacity: COVER, showIn3D: true, visible: false, ...colours([0.06, 0.6]) });
  let span = null; // the newest range: it can change while values are on their way
  async function send(values) {
    if (!shell && values.some((v) => v > 0)) { edge(values); await cover(values); }
    if (dead || values !== wanted) return;
    const wide = values.slice();
    for (const [i, from] of shell ?? []) wide[i] = from.reduce((sum, n) => sum + wide[n], 0) / from.length;
    await engine.setVolumeValues(field.id, wide); // the engine drops the maps that a newer one has overtaken
    if (!dead && values === wanted) engine.updateLayer(fieldLayer.id, { visible: true, ...colours(span) });
  }
  function order() {
    engine.reorderLayers([scanLayer, fieldLayer, coverLayer, atlas, chosen, ...Object.values(shells), points].filter(Boolean).map((l) => l.id));
    engine.setActiveLayer(scanLayer.id);
  }

  const surfaces = Promise.all(Object.keys(SKINS).map(async (name) => {
    const ds = name === 'skin' ? skinData : await engine.addDataset({ kind: 'path', path: `${base}${name}.gii` });
    if (dead) return;
    shells[name] = engine.addLayer({ datasetId: ds.id, kind: 'surface', colorMode: 'solid', solidColor: SKINS[name], opacity: opacity[name], visible: opacity[name] > 0, contoursIn2D: false, pickable: false });
    place();
  })).then(() => { if (!dead) { order(); frame(); if (turned) fit(); else face(); } });

  const stop = [
    engine.on('cursor', (at) => {
      if (mine) return;
      cursor = [...at];
      place();
      listener([...at]);
    }),
    engine.on('frame', ({ viewId }) => mark(viewId)),
    engine.on('error', (e) => console.warn(e.code, e.message)),
  ];
  let pane = 'axial';
  const press = (e) => {
    const b = canvas.getBoundingClientRect(), hit = engine.paneAt(e.clientX - b.left, e.clientY - b.top);
    if (hit) pane = hit.viewId;
    if (hit?.viewId === 'view3d') follows = false;
    canvas.focus({ preventScroll: true }); // the engine takes the press, and with it the focus
  };
  const zoom = (e) => { const b = canvas.getBoundingClientRect(); if (engine.paneAt(e.clientX - b.left, e.clientY - b.top)?.viewId === 'view3d') follows = false; };
  canvas.addEventListener('pointerdown', press, true);
  canvas.addEventListener('wheel', zoom, { capture: true, passive: true });
  const keys = (e) => {
    const [x, y] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key] ?? [];
    const slice = pane === 'view3d' || layout === '3d' ? SLICES[cut.axis] : pane;
    if (x !== undefined) engine.nudgeCursor(slice, 2 * x, 2 * y);
    else if (e.key === 'PageUp' || e.key === 'PageDown') engine.stepCursor(slice, e.key === 'PageUp' ? 2 : -2);
    else return;
    e.preventDefault();
  };
  canvas.addEventListener('keydown', keys);

  return {
    engine,
    surfaces,
    setField(values, range) {
      wanted = values;
      span = range;
      if (values) return send(values).catch((e) => console.warn(e));
      engine.updateLayer(fieldLayer.id, { visible: false });
    },
    setRange(range) { span = range; engine.updateLayer(fieldLayer.id, colours(range)); },
    setElectrodes(list) { electrodes = list; stand(); },
    setOpacity(name, value) {
      opacity[name] = value;
      if (shells[name]) engine.updateLayer(shells[name].id, { opacity: value, visible: value > 0 });
    },
    setLayout(kind) {
      layout = kind;
      engine.setLayout(kind === '3d' ? { kind: '3d-only', cells: ['view3d'] } : { kind: '2x2', cells: ['axial', 'sagittal', 'coronal', 'view3d'] });
      marks.classList.toggle('is-single', kind === '3d');
      requestAnimationFrame(() => { if (!dead) { frame(); fit(); } });
    },
    setCut(axis, side = pose(axis, axis === 2 ? [-1] : [-1, 1]).side) {
      cut = { axis, side };
      engine.setView('view3d', { slicePlanes: [SLICES[axis]] });
      place();
      face();
      return side;
    },
    setCursor(at) { cursor = [...at]; place(); },
    onCursor(f) { listener = f; },
    reset() { frame(); face(); },
    async setAtlas(volume, regions = []) {
      const turn = ++atlasTurn;
      const ds = volume && await engine.addDataset(typeof volume === 'string' ? { kind: 'path', path: volume } : volumeSource('atlas', volume.dims, columns(volume.affine), volume.data));
      if (dead) return;
      if (turn !== atlasTurn) { if (ds) engine.removeDataset(ds.id); return; }
      if (atlas) { engine.removeLayer(atlas.id); engine.removeLayer(chosen.id); engine.removeDataset(atlas.datasetId); }
      const outline = ds && {
        datasetId: ds.id, kind: 'volume', labelMode: 'outline', outlineWidthPx: ratio(), opacity: 0.85,
        labelColors: Object.fromEntries(regions.map((r) => [r.id, [...r.color.map((c) => c / 255), 1]])),
      };
      atlas = ds && engine.addLayer({ ...outline, showIn3D: false });
      chosen = ds && engine.addLayer({ ...outline, showIn3D: true, visible: false }); // on the 3D cut only the one region
      order();
    },
    setRegion(id) {
      if (!atlas) return;
      const ids = id == null ? [] : [id];
      engine.updateLayer(atlas.id, { selectedLabels: ids });
      engine.updateLayer(chosen.id, { selectedLabels: ids, visibleLabels: ids, visible: id != null });
    },
    rotation: () => engine.views.find((x) => x.id === 'view3d').camera.rotation,
    turn(rotation) {
      const { camera } = engine.views.find((x) => x.id === 'view3d');
      engine.setView('view3d', { camera: { ...camera, rotation } });
      turned = follows = true;
      fit();
    },
    destroy() {
      dead = true;
      stop.forEach((f) => f());
      resized.disconnect();
      marks.remove();
      canvas.removeEventListener('pointerdown', press, true);
      canvas.removeEventListener('wheel', zoom, true);
      canvas.removeEventListener('keydown', keys);
      end();
    },
  };
}
