// The vector lab: two carrier fields E1, E2 from one origin and a direction n, seen in the plane the two
// fields span. Along n the fields are a = E1·n and b = E2·n, and the envelope of their sum swings by
// E_AM(n) = 2 min(|a|, |b|); TI_max is its largest value over n, along n*. Over time the summed field
// E(t) = E1 cos(2π f1 t) + E2 cos(2π f2 t) runs round an ellipse in every fast cycle, and that ellipse
// opens, turns and closes in every beat. With carrier-only (f1 = f2, in phase) there is no beat: one
// field E1 + E2 at one frequency. The plane holds every quantity drawn here exactly (TI_max and hf_peak
// are reached in the plane of E1 and E2). Ported from a standalone page of the maintainer's; the Field
// vectors page (vectors.js) uses all of it, the direction lesson (direction.js) a quiet part of it.

const NS = 'http://www.w3.org/2000/svg';
const C = 220; // the vector picture's middle, in its 440-unit box
const R0 = 170; // units of the picture for one `unit` of field (V/m)
const HIT = 34; // px around a handle that grab it, at any size of the picture
// What the reader may do with the fields, in `unit`s: |E1| + |E2| at most the outer ring, since nothing drawn
// reaches farther than that sum (the lobe, |a| + |b|, E(t), E1 + E2) and so all of it stays in the picture and
// the trace's fixed axis; and each field at least a twentieth of it, so that its direction, n* and the angles
// stay defined. The examples lie inside (tests/test_site_learn.py).
export const MOST = 1;
export const LEAST = 0.05;
export const BEATS = 2; // the window, in beats
export const LOOP = 40; // s that the window lasts at 1x

export const dot = (u, v) => u[0] * v[0] + u[1] * v[1];
export const len = (u) => Math.hypot(u[0], u[1]);
const add = (u, v) => [u[0] + v[0], u[1] + v[1]];
const sub = (u, v) => [u[0] - v[0], u[1] - v[1]];
const scl = (u, k) => [u[0] * k, u[1] * k];
const turnBy = (u, deg) => {
  const [c, s] = [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180)];
  return [c * u[0] - s * u[1], s * u[0] + c * u[1]];
};
export const nvec = (th) => [Math.cos((th * Math.PI) / 180), Math.sin((th * Math.PI) / 180)];
export const eam = (a, b) => 2 * Math.min(Math.abs(a), Math.abs(b));

// Grossman 2017's first case, TI_max along the weaker field. Where the two cases meet they agree, so the tolerance
// changes TI_max by under one part in 1e10; without it rounding sends E1 = ±E2 to the second case, which is 0 / 0 there.
const alongWeaker = (e1, e2) => Math.min(len(e1), len(e2)) <= (1 + 1e-10) * Math.sqrt(Math.abs(dot(e1, e2)));

/** TI_max of two fields in their plane (Hirata 2024's form, which needs no relabelling or sign flip). */
export function tiMax(e1, e2) {
  const m = Math.min(len(e1), len(e2));
  if (m === 0) return 0;
  if (alongWeaker(e1, e2)) return 2 * m;
  const cross = Math.abs(e1[0] * e2[1] - e1[1] * e2[0]);
  return (2 * cross) / Math.min(len(sub(e1, e2)), len(add(e1, e2)));
}

/**
 * The direction of TI_max, n*, in degrees, by Grossman 2017's two cases: along the weaker field where it
 * is reached there, else at right angles to the shorter of E1 - E2 and E1 + E2, along which both fields
 * have half of TI_max. Where E1 and E2 are at right angles its mirror image is an n* too.
 */
export function bestDir(e1, e2) {
  let w = len(e1) <= len(e2) ? e1 : e2;
  if (!alongWeaker(e1, e2)) {
    const [d, s] = [sub(e1, e2), add(e1, e2)];
    const m = len(d) <= len(s) ? d : s;
    w = [-m[1], m[0]];
  }
  return (Math.atan2(w[1], w[0]) * 180) / Math.PI;
}

/**
 * Two 3D fields laid into a plane without changing their lengths or the angle between them: the plane
 * they span is turned, about its line through the cut, onto the cut's plane, so that the picture is
 * nearly the view from above (x to the head's right, y to its front). Returns [e1, e2] and the tilt of
 * their plane from the cut, degrees.
 */
export function inPlane(a, b) {
  const m = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const size = Math.hypot(...m);
  if (!size) return [[a[0], a[1]], [b[0], b[1]], 0];
  let n = m.map((x) => x / size);
  if (n[2] < 0) n = n.map((x) => -x);
  // Rodrigues: the rotation about k = n x z by the angle between n and z.
  const k = [n[1], -n[0], 0];
  const s = Math.hypot(k[0], k[1]);
  const c = n[2];
  const turn = (v) => {
    if (s < 1e-12) return [v[0], v[1]];
    const u = [k[0] / s, k[1] / s, 0];
    const ud = u[0] * v[0] + u[1] * v[1];
    const cr = [u[1] * v[2], -u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
    return [0, 1].map((i) => v[i] * c + cr[i] * s + u[i] * ud * (1 - c));
  };
  return [turn(a), turn(b), (Math.acos(Math.min(1, c)) * 180) / Math.PI];
}

/**
 * Draws the lab into `root`. Its parts are found by data-lab: "vectors" (the svg of the fields, required),
 * "trace", "readout", "angle", "caption" (the trace in words), "legend", "trace-legend" and "time-label"
 * (each optional). `state` is
 * { e1, e2, th, unit }, `options.drag` lets the reader move E1, E2 and n, `options.quiet` draws only
 * the fields, their sum and TI_max (the lesson). Returns { set(state), time(t), mode(m), play, ... }.
 */
// `cycles` is the carrier cycles drawn per beat: far fewer than the kHz carriers have, so that they can be seen.
export function createLab(root, state, { drag = true, quiet = false, sides = false, cycles = 30, onChange = () => {} } = {}) {
  const F1 = cycles;
  const part = (name) => root.querySelector(`[data-lab="${name}"]`);
  const svg = part('vectors');
  const tr = part('trace');
  let st = { ...state };
  let [mode, t, playing, last, sel] = ['ti', 0, false, null, 'e1'];
  let [speed, spinN, spinE] = [1, false, false];
  const S = () => R0 / st.unit;
  const P = (v) => [C + v[0] * S(), C - v[1] * S()];
  const f3 = (x) => x.toFixed(3);
  const isZero = (x) => f3(x) === '0.000'; // as the reader sees it
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    parent.appendChild(e);
    return e;
  };
  let col = {};
  const css = (n) => getComputedStyle(root).getPropertyValue(n).trim();
  const readColors = () => {
    col = { ink: css('--color-text'), ink2: css('--color-text-muted'), rule: css('--color-border'), hf: css('--color-text-muted'),
      max: css('--wave-envelope'), n: css('--color-primary'), e1: css('--pair-a'), e2: css('--pair-b-line'), panel: css('--color-bg') };
  };

  function arrow(parent, from, to, color, width, dash, op = 1) {
    const [a, b] = [P(from), P(to)];
    const g = el('g', { opacity: op, stroke: color }, parent); // its color, for a reader of the page
    const ang = Math.atan2(b[1] - a[1], b[0] - a[0]);
    const l = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const h = Math.min(10, l * 0.5);
    const bb = [b[0] - 0.6 * h * Math.cos(ang), b[1] - 0.6 * h * Math.sin(ang)]; // the shaft stops under the head
    el('line', { x1: a[0], y1: a[1], x2: bb[0], y2: bb[1], stroke: color, 'stroke-width': width, 'stroke-dasharray': dash || '', 'stroke-linecap': 'round' }, g);
    if (l > 4) el('path', { d: `M${b[0]},${b[1]} L${b[0] - h * Math.cos(ang - 0.4)},${b[1] - h * Math.sin(ang - 0.4)} L${b[0] - h * Math.cos(ang + 0.4)},${b[1] - h * Math.sin(ang + 0.4)} Z`, fill: color }, g);
    return g;
  }
  function text(parent, x, y, s, color, extra = {}) {
    const e = el('text', { x, y, fill: color, class: 'lab__text', stroke: col.panel, 'stroke-width': 4, 'paint-order': 'stroke', 'pointer-events': 'none', ...extra }, parent);
    e.textContent = s;
    if (drag && !extra.transform) keepIn(e); // on the page a word never leaves its picture; the lesson's stand as they were
    return e;
  }
  // Words in the vector picture that must not overlap: tip labels win, then the ring labels, then the sum and
  // difference lines' names, which are hidden if no nearby place is free.
  let vecLabels = [];
  const rank = (e, r, hide) => (vecLabels.push({ e, r, hide }), e);
  function settleLabels() {
    const [x0, free] = [(e) => +e.getAttribute('x'), []];
    const hit = (a, b) => a.x < b.x + b.width + 1 && b.x < a.x + a.width + 1 && a.y < b.y + b.height + 1 && b.y < a.y + a.height + 1;
    for (const { e, hide } of vecLabels.sort((a, b) => a.r - b.r)) {
      const [ox, oy] = [x0(e), +e.getAttribute('y')];
      const spot = [[0, 0], [0, 14], [0, -14], [0, 28], [0, -28], [28, 0], [-28, 0], [28, 14], [-28, -14]].find(([dx, dy]) => {
        e.setAttribute('x', ox + dx);
        e.setAttribute('y', oy + dy);
        keepIn(e);
        return !free.some((b) => hit(e.getBBox(), b));
      });
      if (spot) free.push(e.getBBox());
      else if (hide) e.remove();
      else { e.setAttribute('x', ox); e.setAttribute('y', oy); free.push(e.getBBox()); }
    }
    vecLabels = [];
  }
  function keepIn(e) {
    const [b, box] = [e.getBBox(), e.ownerSVGElement.viewBox.baseVal];
    if (!b.width) return; // not laid out
    const dx = Math.max(2 - b.x, Math.min(0, box.width - 2 - b.x - b.width));
    const dy = Math.max(2 - b.y, Math.min(0, box.height - 2 - b.y - b.height));
    if (dx) e.setAttribute('x', +e.getAttribute('x') + dx);
    if (dy) e.setAttribute('y', +e.getAttribute('y') + dy);
  }
  const line = (parent, pts, color, w, dash, op) => el('path', { d: 'M' + pts.map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join('L'), fill: 'none', stroke: color, 'stroke-width': w, 'stroke-dasharray': dash || '', 'stroke-opacity': op ?? 1 }, parent);
  const axisLine = (parent, u, color, w, dash, extra = {}) => {
    const [a, b] = [P(scl(u, -1.2 * st.unit)), P(scl(u, 1.2 * st.unit))];
    return el('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: color, 'stroke-width': w, 'stroke-dasharray': dash, ...extra }, parent);
  };

  const N = 900; // moments drawn across the trace's window
  let cur = null; // what the static and the moving layers share
  function compute() {
    const { e1, e2, th } = st;
    const u = nvec(th);
    const best = bestDir(e1, e2);
    const ustar = nvec(best);
    const s = add(e1, e2);
    const d = sub(e1, e2);
    const ang = (Math.acos(Math.min(1, Math.abs(dot(ustar, u)))) * 180) / Math.PI;
    // E1 ⟂ E2: the beat is as large along the mirror image of n* in E1, so n* is not one direction.
    const twoBest = Math.abs(dot(e1, e2)) <= 1e-9 * len(e1) * len(e2);
    const dsum = len(s) > 1e-9 ? scl(s, 1 / len(s)) : [1, 0];
    // The envelope along a direction runs between ||a| - |b|| and |a| + |b|; its swing is E_AM.
    const swing = (w) => {
      const [a, b] = [Math.abs(dot(e1, w)), Math.abs(dot(e2, w))];
      return { pk: a + b, tro: Math.abs(a - b) };
    };
    cur = { u, ustar, best, ang, twoBest, dsum, along: { best: swing(ustar), n: swing(u) },
      ti: { tm: tiMax(e1, e2), tn: eam(dot(e1, u), dot(e2, u)), peak: Math.max(len(s), len(d)) }, co: { peak: len(s) } };
  }

  // ---------- static layers ----------
  // The trace is 260 units tall and as wide as its place on the page makes it (fit, below), so that the time runs
  // across all of it; L and Rt are its left and right edges.
  const MID = 118;
  let [L, Rt] = [44, 430];
  const Y = (x) => MID - ((x / st.unit) * 95) / 1.1;
  const GUTTER = 92; // CSS px right of the time, in TI, for the swings' brackets and their names
  const end = () => (mode === 'ti' ? Rt - GUTTER * tu : Rt);
  const X = (tt) => L + tt * (end() - L);
  const f2 = () => (mode === 'ti' ? F1 + 1 : F1);
  const setup = (svgEl) => {
    svgEl.replaceChildren();
    return [el('g', {}, svgEl), el('g', { 'pointer-events': 'none' }, svgEl)];
  };
  const [gVecStatic, gVecDyn] = setup(svg);
  const [gTrStatic, gTrDyn] = tr ? setup(tr) : [null, null];
  const unitText = (r) => `${+(r * st.unit).toFixed(3)} V/m`;

  function drawVecStatic() {
    const { e1, e2 } = st;
    const s = add(e1, e2);
    const u = cur.u;
    const g = gVecStatic;
    g.replaceChildren();
    for (const r of [0.25, 0.5, 0.75, 1.0]) el('circle', { cx: C, cy: C, r: r * R0, fill: 'none', stroke: col.rule }, g);
    vecLabels = [];
    // The rings' values stand on the first half axis that E1, E2 and n (whose handle is on the outer ring) keep 25° off.
    const clear = ([x, y]) => [e1, e2, u].every((v) => dot(v, [x, y]) < Math.cos((25 * Math.PI) / 180) * len(v));
    const [ax, ay] = (drag && [[1, 0], [-1, 0], [0, -1], [0, 1]].find(clear)) || [1, 0];
    for (const r of [0.5, 1.0]) {
      const [x, y] = [C + ax * (r * R0 + 3) + (ay ? 4 : 0), C - ay * r * R0 + (ay < 0 ? 14 : -4)];
      rank(text(g, x, y, unitText(r), col.ink2, { class: 'lab__text lab__text--small', 'text-anchor': ax < 0 ? 'end' : 'start' }), 1);
    }
    el('line', { x1: 12, y1: C, x2: 428, y2: C, stroke: col.rule }, g);
    el('line', { x1: C, y1: 12, x2: C, y2: 428, stroke: col.rule }, g);
    if (sides) {
      rank(text(g, 14, C + 16, 'L', col.ink2, { class: 'lab__text lab__text--side' }), 1);
      rank(text(g, 418, C + 16, 'R', col.ink2, { class: 'lab__text lab__text--side' }), 1);
      rank(text(g, C - 6, 24, 'front', col.ink2, { class: 'lab__text lab__text--small', 'text-anchor': 'end' }), 1);
    }
    if (mode === 'ti') {
      if (!quiet) {
        const [lobeA, lobeH] = [[], []];
        for (let i = 0; i <= 180; i++) {
          const w = nvec(i * 2);
          const [a, b] = [dot(e1, w), dot(e2, w)];
          lobeA.push(P(scl(w, eam(a, b))));
          lobeH.push(P(scl(w, Math.abs(a) + Math.abs(b))));
        }
        line(g, lobeH, col.hf, 1.3, '5 4', 0.8);
        // The two lines the ellipse closes onto: along E1 + E2 with the carriers in phase, E1 - E2 in antiphase.
        const d = sub(e1, e2);
        for (const [v, name, dy] of [[s, 'E₁+E₂', -6], [d, 'E₁−E₂', 14]]) {
          line(g, [P(scl(v, -1)), P(v)], col.ink2, 1, '', 0.5);
          if (len(v) > 0.08 * st.unit) rank(text(g, P(v)[0] + 4, P(v)[1] + dy, name, col.ink2, { class: 'lab__text lab__text--small' }), 2, true);
        }
        el('path', { d: 'M' + lobeA.map((p) => p.join(',')).join('L') + 'Z', fill: col.max, 'fill-opacity': 0.12, stroke: col.max, 'stroke-width': 2, 'data-trace': 'lobe' }, g);
      }
      axisLine(g, cur.ustar, col.max, 1.2, '6 4', { 'data-trace': 'best' });
      const pe = P(scl(cur.ustar, 1.2 * st.unit));
      rank(text(g, pe[0] + 4, pe[1] - 4, 'n*', col.max), 0);
      if (quiet) arrow(g, [0, 0], scl(cur.ustar, cur.ti.tm), col.max, 4, '', 0.9).dataset.trace = 'ti-max';
      const pm = P(scl(cur.ustar, cur.ti.tm));
      el('circle', { cx: pm[0], cy: pm[1], r: 5, fill: col.max, stroke: col.panel, 'stroke-width': 1.5, 'data-trace': 'ti-max-dot' }, g);
      if (!quiet) {
        const pn = P(scl(u, cur.ti.tn));
        el('circle', { cx: pn[0], cy: pn[1], r: 5, fill: col.n, stroke: col.panel, 'stroke-width': 1.5 }, g);
      }
    } else {
      el('path', { d: `M${P([0, 0])}L${P(e1)}L${P(s)}L${P(e2)}Z`, fill: 'none', stroke: col.ink2, 'stroke-width': 1, 'stroke-dasharray': '2 3' }, g);
      arrow(g, [0, 0], s, col.hf, 2.5, '', 0.9);
      rank(text(g, P(s)[0] + 8, P(s)[1] + 14, 'E₁+E₂', col.hf), 2, true);
    }
    if (!quiet) {
      axisLine(g, u, col.n, 1.5, '1 4', { 'stroke-linecap': 'round' });
      for (const [e, c] of [[e1, col.e1], [e2, col.e2]]) {
        const [a, b] = [P(e), P(scl(u, dot(e, u)))];
        el('line', { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: c, 'stroke-dasharray': '2 2', 'stroke-opacity': 0.6 }, g);
        el('circle', { cx: b[0], cy: b[1], r: 2.5, fill: c }, g);
      }
    }
    const ghost = playing && !quiet ? 0.35 : 1; // the carriers fade while the summed field moves
    arrow(g, [0, 0], e1, col.e1, 3, '', ghost).dataset.trace = 'e1';
    arrow(g, [0, 0], e2, col.e2, 3, '', ghost).dataset.trace = 'e2';
    rank(text(g, P(e1)[0] + 10, P(e1)[1] - 10, 'E₁', col.e1), 0);
    rank(text(g, P(e2)[0] + 10, P(e2)[1] - 10, 'E₂', col.e2), 0);
    if (drag) {
      const hN = P(scl(u, 1.15 * st.unit));
      for (const [k, p, c] of [['n', hN, col.n], ['e1', P(e1), col.e1], ['e2', P(e2), col.e2]]) {
        el('circle', { cx: p[0], cy: p[1], r: (k === 'n' ? 12 : 11) * px, fill: c, 'fill-opacity': sel === k ? 0.3 : 0.12, stroke: c, 'stroke-width': sel === k ? 2.5 : 1.5, class: 'lab__handle', 'data-handle': k }, g);
      }
      rank(text(g, hN[0] + 14, hN[1] + 4, 'n', col.n), 0);
    }
    if (drag) settleLabels();
  }

  function drawTraceStatic() {
    const { e1, e2 } = st;
    const g = gTrStatic;
    g.replaceChildren();
    const R = end();
    for (const v of [-1, -0.5, 0, 0.5, 1]) {
      el('line', { x1: L, y1: Y(v * st.unit), x2: R, y2: Y(v * st.unit), stroke: col.rule, 'stroke-width': v === 0 ? 1.2 : 0.8 }, g);
      text(g, L - 6, Y(v * st.unit) + 3, `${+(v * st.unit).toFixed(3)}`, col.ink2, { 'text-anchor': 'end', class: 'lab__text lab__text--small', 'stroke-width': 0 });
    }
    const series = (dir) => {
      const [a, b] = [dot(e1, dir), dot(e2, dir)];
      const [car, up, lo] = [[], [], []];
      for (let i = 0; i <= N; i++) {
        const tau = (i / N) * BEATS;
        const x = X(i / N);
        car.push([x, Y(a * Math.cos(2 * Math.PI * F1 * tau) + b * Math.cos(2 * Math.PI * f2() * tau))]);
        const env = Math.sqrt(Math.max(0, a * a + b * b + 2 * a * b * Math.cos(2 * Math.PI * (f2() - F1) * tau)));
        up.push([x, Y(env)]);
        lo.push([x, Y(-env)]);
      }
      return { car, up, lo };
    };
    const legend = part('trace-legend');
    tr.setAttribute('aria-label', mode === 'ti'
      ? 'Over two beats: the field along n*, its envelope and the envelope along n, a shaded band from the trough to the top of each envelope that swings, with TI max and TI normal as their heights, and hf peak as a dashed line'
      : 'Carrier-only: the field along E1 + E2 and along n, each of constant amplitude with no envelope, and hf peak as a dashed line');
    if (mode === 'ti') {
      const [sm, sn] = [series(cur.ustar), series(cur.u)];
      // Each envelope's swing, which is TI_max or TI_normal and not its height: a band from its trough to its top
      // across the time, ended right of it by a bracket named with the value. No band where the value reads 0.000.
      const swings = [[cur.along.best, col.max, 'TI_max', cur.ti.tm, 'max'], [cur.along.n, col.n, 'TI_normal', cur.ti.tn, 'normal']]
        .map(([w, c, name, value, key], k) => ({ w, c, key, x: R + (10 + 9 * k) * tu, still: isZero(value), words: [name, f3(value)] }));
      for (const { w, c, key, x, still, words } of swings) {
        if (still) {
          words.push('no swing');
          continue;
        }
        el('rect', { x: L, y: Y(w.pk), width: x - L, height: Y(w.tro) - Y(w.pk), fill: c, 'fill-opacity': 0.13, 'data-trace': `band-${key}` }, g);
        for (const v of [w.tro, w.pk]) el('line', { x1: L, y1: Y(v), x2: x, y2: Y(v), stroke: c, 'stroke-width': 1.1, 'stroke-dasharray': '4 3', 'data-trace': `guide-${key}` }, g);
      }
      line(g, sm.car, col.ink2, 0.7, '', 0.7).dataset.trace = 'carrier';
      line(g, sm.up, col.max, 2.2).dataset.trace = 'envelope-best';
      line(g, sm.lo, col.max, 1, '', 0.3); // only so far that the carrier along n* reads as between ± its envelope
      line(g, sn.up, col.n, 2).dataset.trace = 'envelope-n';
      line(g, [[L, Y(cur.ti.peak)], [R, Y(cur.ti.peak)]], col.hf, 1.2, '5 4').dataset.trace = 'hf-peak';
      text(g, R - 2, Y(cur.ti.peak) - 4, `hf_peak ${f3(cur.ti.peak)}`, col.hf, { 'text-anchor': 'end', class: 'lab__text lab__text--small' });
      // The brackets' names stand at their middles, or one under the other where those are too near.
      const tall = (s) => 14 * s.words.length * tu;
      for (const s of swings) s.mid = (Y(s.w.pk) + Y(s.w.tro)) / 2;
      const [above, below] = swings[0].mid <= swings[1].mid ? swings : [swings[1], swings[0]];
      const gap = (tall(above) + tall(below)) / 2;
      above.mid = Math.max(tall(above) / 2, Math.min(above.mid, (above.mid + below.mid - gap) / 2));
      below.mid = Math.max(below.mid, above.mid + gap);
      for (const s of swings) {
        const { w, c, key, x, words, mid } = s;
        line(g, [[x - 4 * tu, Y(w.pk)], [x, Y(w.pk)], [x, Y(w.tro)], [x - 4 * tu, Y(w.tro)]], c, 2).dataset.trace = `swing-${key}`;
        words.forEach((said, i) => text(g, R + 32 * tu, mid - tall(s) / 2 + (12 + 13 * i) * tu, said, c, { class: 'lab__text lab__text--small', 'data-label': key }));
      }
      if (legend) legend.innerHTML = '<span style="--c: var(--color-text-muted)">E·n* (carrier)</span><span style="--c: var(--wave-envelope)">envelope along n* · swing = TI<sub>max</sub></span><span style="--c: var(--color-primary)">envelope along n · swing = TI<sub>normal</sub></span><span>Shaded band: how far an envelope swings, from its trough to its top.</span>';
    } else {
      const [sm, sn] = [series(cur.dsum), series(cur.u)];
      line(g, sm.car, col.hf, 1.1).dataset.trace = 'carrier';
      line(g, sn.car, col.n, 1, '', 0.8);
      line(g, [[L, Y(cur.co.peak)], [R, Y(cur.co.peak)]], col.hf, 1.2, '5 4').dataset.trace = 'hf-peak';
      text(g, R - 2, Y(cur.co.peak) - 4, `hf_peak ${f3(cur.co.peak)}`, col.hf, { 'text-anchor': 'end', class: 'lab__text lab__text--small' });
      if (legend) legend.innerHTML = '<span style="--c: var(--color-text-muted)">field along E₁+E₂ (no envelope)</span><span style="--c: var(--color-primary)">field along n</span>';
    }
    const vx = Math.max(10, 11 * tu); // the rotated word's tops stay inside the trace's left edge
    text(g, vx, MID, 'V/m', col.ink2, { transform: `rotate(-90 ${vx} ${MID})`, 'text-anchor': 'middle', class: 'lab__text lab__text--small', 'stroke-width': 0 });
    const caption = text(g, (L + R) / 2, 252, mode === 'ti' ? 'time: two beats (the carriers drawn far slower than kHz)' : 'time: the same window; f₁ = f₂, a constant amplitude', col.ink2, { 'text-anchor': 'middle', class: 'lab__text lab__text--small', 'stroke-width': 0 });
    if (caption.getBBox().width > R + 6) { // a narrow trace (a phone) keeps the caption's first words
      caption.textContent = mode === 'ti' ? 'time: two beats' : 'time: the same window';
      caption.setAttribute('x', (L + R) / 2);
      keepIn(caption);
    }
  }

  function readout() {
    const box = part('readout');
    if (!box) return;
    const ti = mode === 'ti';
    const x = ti ? cur.ti : cur.co;
    const rows = [
      ['normal', 'TI<sub>normal</sub>', ti ? 'E<sub>AM</sub> along n<span data-only="head">: no cortical surface here, you choose n</span>' : 'needs a beat', ti ? cur.ti.tn : null, '--color-primary'],
      ['max', 'TI<sub>max</sub>', ti ? 'E<sub>AM</sub> along n*, the direction of largest modulation' : 'needs a beat', ti ? cur.ti.tm : null, '--wave-envelope'],
      ['peak', 'hf<sub>peak</sub>', ti ? 'max(|E<sub>1</sub>+E<sub>2</sub>|, |E<sub>1</sub>−E<sub>2</sub>|)' : '|E<sub>1</sub>+E<sub>2</sub>|', x.peak, '--color-text-muted'],
    ]; // not |E1| + |E2|: no field reaches it unless E1 and E2 are parallel; it is a full bar, the same in both modes
    const full = len(st.e1) + len(st.e2);
    box.innerHTML = rows.map(([key, lab, what, val, c]) =>
      `<span class="lab__name"><span>${lab}</span><small>${what}</small></span><span class="lab__meter"><i style="--c: var(${c}); width: ${val === null || isZero(val) ? 0 : ((val / full) * 100).toFixed(1)}%"></i></span><span class="lab__value" data-says="${key}">${val === null ? '<span class="lab__none">undefined</span>' : f3(val) + '\u00a0V/m'}</span>`).join('');
    const angle = part('angle');
    if (angle) angle.innerHTML = ti
      ? `Angle between n* and n: <b data-says="toBest">${cur.ang.toFixed(1)}°</b>${cur.twoBest ? ' (E<sub>1</sub> ⟂ E<sub>2</sub>: n* is one of two directions)' : ''}. TI<sub>normal</sub> / TI<sub>max</sub> = <b>${(cur.ti.tm > 0 ? cur.ti.tn / cur.ti.tm : 0).toFixed(2)}</b>`
      : `Carrier-only: one field, E₁ + E₂, at one frequency. hf<sub>peak</sub> with a beat ${f3(cur.ti.peak)}, without ${f3(cur.co.peak)}\u00a0V/m.`;
    const caption = part('caption');
    if (caption) caption.innerHTML = ti ? tiCaption() : `E(t) swings along E₁+E₂ between ±<span data-says="caption-peak">${f3(cur.co.peak)}</span>\u00a0V/m, the same in every cycle: nothing beats, so there is no envelope to swing and no TI<sub>max</sub> or TI<sub>normal</sub>.`;
  }

  // The trace in words, from the numbers the readouts show. It gives each swing and its trough, not the top too:
  // three rounded numbers need not add up. Two quantities are equal, or one is less, only if the printed numbers are.
  function tiCaption() {
    const [m, n] = [cur.along.best, cur.along.n];
    const [tm, tn, peak] = [cur.ti.tm, cur.ti.tn, cur.ti.peak].map(f3);
    const b = (key, x) => `<span data-says="caption-${key}">${x}</span>`;
    const max = `TI<sub>max</sub> = ${b('max', tm)}\u00a0V/m`;
    const normal = `TI<sub>normal</sub> = ${b('normal', tn)}`;
    const first = `Along n* the envelope swings by ${max} from its trough at ${f3(m.tro)}.`;
    const second = cur.ang < 0.05
      ? ` n lies along n*: ${normal}.`
      : isZero(cur.ti.tn)
        ? ` Along n it stays at ${f3(n.pk)}, so there is no beat: ${normal}.`
        : ` Along n it ${n.pk > m.pk + 0.005 * st.unit && tn < tm ? 'peaks higher but swings less, by' : 'swings by'} ${normal} from ${f3(n.tro)}.`;
    // Where the carriers are in phase E(t) is (E1 + E2) cos wt, in antiphase (E1 - E2) cos wt: the larger is hf_peak.
    const [[big, when], [small, then, low]] = [['|E₁+E₂|', 'in phase', cur.co.peak], ['|E₁−E₂|', 'in antiphase', len(sub(st.e1, st.e2))]].sort((x, y) => y[2] - x[2]);
    const third = ` hf<sub>peak</sub> = ${b('peak', peak)} is ${f3(low) === peak
      ? 'reached in phase, as |E₁+E₂|, and in antiphase, as |E₁−E₂|'
      : `${big}, carriers ${when}; ${then} the field reaches ${small} = ${b('low', f3(low))}`}.`;
    const top = tm === peak ? ' TI<sub>max</sub> equals hf<sub>peak</sub>.' : '';
    return first + second + third + top;
  }

  // ---------- the moving layer, each frame ----------
  function drawDyn() {
    const tau = t * BEATS;
    const c1 = scl(st.e1, Math.cos(2 * Math.PI * F1 * tau));
    const c2 = scl(st.e2, Math.cos(2 * Math.PI * f2() * tau));
    const E = add(c1, c2);
    gVecDyn.replaceChildren();
    gTrDyn?.replaceChildren();
    // The ellipse that the summed field's tip runs round in this fast cycle, where the beat now is.
    const phase = 2 * Math.PI * (f2() - F1) * tau;
    const pts = [];
    for (let k = 0; k <= 72; k++) {
      const w = (k * Math.PI) / 36;
      pts.push(P(add(scl(st.e1, Math.cos(w)), scl(st.e2, Math.cos(w + phase)))));
    }
    line(gVecDyn, pts, col.ink, quiet ? 1.6 : 1.2, '', quiet ? 0.55 : 0.4).dataset.trace = 'ellipse';
    if (!quiet) {
      arrow(gVecDyn, [0, 0], c1, col.e1, 2, '', 0.9);
      arrow(gVecDyn, c1, E, col.e2, 2, '', 0.9);
    }
    arrow(gVecDyn, [0, 0], E, col.ink, 3).dataset.trace = 'sum';
    const dir = mode === 'ti' ? cur.ustar : cur.dsum;
    if (!quiet) {
      const [pr, pn] = [P(scl(dir, dot(E, dir))), P(scl(cur.u, dot(E, cur.u)))];
      el('circle', { cx: pr[0], cy: pr[1], r: 3.5, fill: mode === 'ti' ? col.max : col.hf }, gVecDyn);
      el('circle', { cx: pn[0], cy: pn[1], r: 3.5, fill: col.n }, gVecDyn);
    }
    if (gTrDyn) {
      const x = X(t);
      el('line', { x1: x, y1: 14, x2: x, y2: 222, stroke: col.ink, 'stroke-width': 1, 'stroke-opacity': 0.5 }, gTrDyn);
      el('circle', { cx: x, cy: Y(dot(E, dir)), r: 4, fill: col.ink2, stroke: col.panel, 'stroke-width': 1.5, 'data-trace': 'now-carrier' }, gTrDyn);
      if (mode === 'ti') {
        for (const [u, c] of [[cur.ustar, col.max], [cur.u, col.n]]) {
          const [a, b] = [dot(st.e1, u), dot(st.e2, u)];
          const env = Math.sqrt(Math.max(0, a * a + b * b + 2 * a * b * Math.cos(2 * Math.PI * (f2() - F1) * tau)));
          el('circle', { cx: x, cy: Y(env), r: 3.5, fill: c, stroke: col.panel, 'stroke-width': 1.2 }, gTrDyn);
        }
      }
    }
    const label = part('time-label');
    if (label) label.textContent = `t = ${mode === 'ti' ? `${tau.toFixed(2)} beats` : `${t.toFixed(2)} of the window`}, |E(t)| = ${f3(len(E))} V/m`;
  }

  // ---------- one frame at a time ----------
  let [dirty, frame] = [true, 0];
  const schedule = () => (frame ||= requestAnimationFrame(draw));
  const invalidate = () => {
    dirty = true;
    schedule();
  };
  function redraw() {
    readColors();
    compute();
    drawVecStatic();
    if (tr) drawTraceStatic();
    readout();
    dirty = false;
    onChange(api);
  }
  function draw(now) {
    frame = 0;
    if (playing) {
      const dt = last === null ? 0 : Math.min(0.1, (now - last) / 1000);
      last = now;
      t = (t + (dt * speed) / LOOP) % 1;
      if (spinN) [st.th, dirty] = [(st.th + dt * speed * 4) % 360, true];
      if (spinE) [st.e1, st.e2, dirty] = [turnBy(st.e1, dt * speed * 3), turnBy(st.e2, -dt * speed * 2), true];
    } else last = null;
    if (dirty) redraw();
    drawDyn();
    if (playing) schedule();
    root.dispatchEvent(new CustomEvent('lab:frame', { detail: t }));
  }

  // ---------- dragging: the nearest handle within HIT ----------
  if (drag) {
    let held = null;
    const toSvg = (evt) => {
      const pt = svg.createSVGPoint();
      [pt.x, pt.y] = [evt.clientX, evt.clientY];
      return pt.matrixTransform(svg.getScreenCTM().inverse());
    };
    const toModel = (q) => [(q.x - C) / S(), (C - q.y) / S()];
    // The lengths field k may take: the other field keeps its own, the moving one gives way.
    const room = (k) => [LEAST * st.unit, MOST * st.unit - len(st[k === 'e1' ? 'e2' : 'e1'])];
    const nearest = (q) => {
      let [best, bd] = [null, HIT * px];
      for (const [k, p] of [['e1', P(st.e1)], ['e2', P(st.e2)], ['n', P(scl(nvec(st.th), 1.15 * st.unit))]]) {
        const d = Math.hypot(q.x - p[0], q.y - p[1]);
        if (d < bd) [bd, best] = [d, k];
      }
      if (!best) { // anywhere along the n axis grabs n too
        const m = toModel(q);
        const u = nvec(st.th);
        if (len(m) > 0.3 * st.unit && Math.abs(m[0] * u[1] - m[1] * u[0]) * S() < 11 * px) best = 'n';
      }
      return best;
    };
    const apply = (k, m, snap) => {
      if (k === 'n') {
        let th = (Math.atan2(m[1], m[0]) * 180) / Math.PI;
        if (snap) th = Math.round(th / 15) * 15;
        st.th = th;
      } else {
        const [lo, hi] = room(k);
        let th = len(m) ? Math.atan2(m[1], m[0]) : Math.atan2(st[k][1], st[k][0]);
        if (snap) th = Math.round(th / (Math.PI / 12)) * (Math.PI / 12);
        const l = Math.min(hi, Math.max(lo, len(m))); // the tip follows the pointer's direction along the limit
        st[k] = [l * Math.cos(th), l * Math.sin(th)];
      }
      root.dispatchEvent(new Event('lab:edit'));
      invalidate();
    };
    svg.addEventListener('pointerdown', (e) => {
      const k = nearest(toSvg(e));
      if (!k) return;
      [held, sel] = [k, k];
      svg.setPointerCapture(e.pointerId);
      svg.classList.add('is-dragging');
      e.preventDefault();
      apply(k, toModel(toSvg(e)), e.shiftKey);
    });
    // A drag asks for a new state at every move; the page draws one per frame.
    svg.addEventListener('pointermove', (e) => {
      const q = toSvg(e);
      if (!held) return void svg.classList.toggle('is-near', !!nearest(q));
      apply(held, toModel(q), e.shiftKey);
    });
    const end = () => {
      held = null;
      svg.classList.remove('is-dragging');
    };
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) svg.addEventListener(type, end);
    svg.addEventListener('keydown', (e) => {
      const step = (e.shiftKey ? 0.05 : 0.01) * st.unit;
      const k = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key];
      if (!k && !['1', '2', 'n'].includes(e.key)) return;
      if (e.key === '1') sel = 'e1';
      else if (e.key === '2') sel = 'e2';
      else if (e.key === 'n') sel = 'n';
      else if (sel === 'n') st.th += ((k[0] + k[1]) / st.unit) * 100;
      else {
        const [lo, hi] = room(sel);
        let v = add(st[sel], k);
        if (len(v) < lo) { // across the least circle round the middle along the key's line, never stuck at it
          const d = scl(k, 1 / len(k));
          const b = dot(v, d);
          v = add(v, scl(d, Math.sqrt(b * b - dot(v, v) + lo * lo) - b));
        }
        st[sel] = len(v) > hi ? scl(v, hi / len(v)) : v;
      }
      e.preventDefault();
      root.dispatchEvent(new Event('lab:edit'));
      invalidate();
    });
  }
  // On the Field vectors page the picture and the trace take the size the window leaves them (_lab.scss): the
  // trace's box takes the shape of its place, and the text (--u, units per CSS px) and the handles keep their
  // size on the screen. The direction lesson's picture keeps its plain box.
  let [px, tu, size] = [1, 1, ''];
  const fit = () => {
    const now = [svg.clientWidth, tr?.clientWidth, tr?.clientHeight].join();
    if (now === size || !svg.clientWidth) return;
    size = now;
    px = 440 / svg.clientWidth;
    svg.style.setProperty('--u', px.toFixed(4));
    if (tr?.clientHeight) {
      const u = 260 / tr.clientHeight;
      Rt = Math.round(tr.clientWidth * u) - 10;
      [L, tu] = [Math.max(44, Math.round(64 * u)), u]; // 64 px on the screen for the ticks and "V/m", whatever its size
      tr.setAttribute('viewBox', `0 0 ${Rt + 10} 260`);
      tr.style.setProperty('--u', u.toFixed(4));
    }
    // At once, before the frame is painted: a new size drawn with the old one's marks would put them out of place.
    redraw();
    drawDyn();
  };
  if (drag) {
    const watch = new ResizeObserver(fit);
    for (const e of [svg, tr]) if (e) watch.observe(e);
  }
  matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', invalidate);
  new MutationObserver(invalidate).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

  const api = {
    get state() { return st; },
    get numbers() { return cur; },
    get mode() { return mode; },
    get t() { return t; },
    get playing() { return playing; },
    set(next) {
      st = { ...next };
      invalidate();
    },
    setMode(m) {
      mode = m;
      invalidate();
    },
    time(value) {
      t = value;
      schedule();
    },
    play(on) {
      playing = on;
      invalidate();
    },
    options({ speed: s = speed, spinN: n = spinN, spinE: e = spinE }) {
      [speed, spinN, spinE] = [s, n, e];
    },
  };
  invalidate();
  return api;
}
