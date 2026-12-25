/**
 * Electrode names over the head: which show, and how strongly.
 *
 * A name keeps one fixed place beside its electrode, so it moves exactly as the electrode does.
 * Crowding changes only its opacity, and every opacity here is a continuous function of where the
 * names are on screen: turning or zooming the head fades names, never makes one jump or blink. The
 * earlier layout nudged each name clear of its neighbours frame by frame, and names hopped a row up
 * and down through an orbit (user report, 2026-12-24).
 */
export type Point3 = readonly [number, number, number];

/** A name's centre and size in CSS px, and how strongly it would show with nothing in its way. */
export interface NameBox { x: number; y: number; w: number; h: number; alpha: number; keep: boolean }

/** Font size limits (px). Below the smallest a name cannot be read; it is left out instead. */
export const NAME_FONT_MIN = 8;
export const NAME_FONT_MAX = 12;
/** Two electrodes that both keep their names and are nearer than this (mm) name on opposite sides. */
const CLOSE_PAIR_MM = 30;

/** Distance between two names, in name sizes (1 = touching): at `GONE` the later one is invisible, at
 *  `CLEAR` neither affects the other. */
const GONE = 1.1;
const CLEAR = 1.4;

const distance = (a: Point3, b: Point3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const smoothstep = (from: number, to: number, v: number) => {
  const t = Math.min(1, Math.max(0, (v - from) / (to - from)));
  return t * t * (3 - 2 * t);
};

/**
 * The order names claim their space in: those to keep, then each next one the farthest from all
 * before it. Any first part of the order covers the head evenly, so a zoomed-out cap shows a
 * regular subset. It depends on the electrodes alone, never on the camera.
 */
export function nameOrder(world: readonly Point3[], keep: readonly boolean[]): number[] {
  const order = world.map((_, i) => i).filter((i) => keep[i]);
  const near = world.map((p) => Math.min(Infinity, ...order.map((k) => distance(p, world[k]!))));
  const left = new Set(world.map((_, i) => i).filter((i) => !keep[i]));
  while (left.size > 0) {
    let next = -1;
    for (const i of left) if (next < 0 || near[i]! > near[next]!) next = i;
    left.delete(next);
    order.push(next);
    for (const i of left) near[i] = Math.min(near[i]!, distance(world[i]!, world[next]!));
  }
  return order;
}

/** The typical distance (mm) from an electrode to its nearest neighbour; Infinity for fewer than two. */
export function typicalSpacing(world: readonly Point3[]): number {
  if (world.length < 2) return Infinity;
  const nearest = world.map((p, i) => Math.min(...world.map((q, j) => (i === j ? Infinity : distance(p, q)))));
  return nearest.sort((a, b) => a - b)[Math.floor(nearest.length / 2)]!;
}

/** The font size at which names fit between electrodes `spacingPx` apart on screen. */
export const nameFont = (spacingPx: number) => Math.min(NAME_FONT_MAX, Math.max(NAME_FONT_MIN, spacingPx * 0.3));

/**
 * -1 = the name goes above its electrode, 1 = below (the default). Of two kept names on close
 * electrodes the upper one's goes above, so E1+ and E2+ side by side are both readable. Decided on
 * the head, not the screen, so it never flips while the head turns.
 */
export function nameSides(world: readonly Point3[], keep: readonly boolean[]): number[] {
  return world.map((p, i) => {
    if (!keep[i]) return 1;
    const above = world.some((q, j) => j !== i && keep[j] && distance(p, q) < CLOSE_PAIR_MM && (p[2] > q[2] || (p[2] === q[2] && i < j)));
    return above ? -1 : 1;
  });
}

/** How strongly a name shows for the cosine between its electrode's axis and the line to the eye:
 *  gone before the electrode turns edge-on, full once it is clearly on the near side. */
export const facingAlpha = (cos: number) => smoothstep(0.12, 0.4, cos);

/**
 * The opacity of each name, given in claiming order. A name fades out as it closes on one before
 * it and is gone just before they touch, in proportion to how strongly that one shows. `keep` names are
 * never faded by another.
 */
export function nameOpacities(boxes: readonly NameBox[]): number[] {
  const out: number[] = [];
  boxes.forEach((box) => {
    let alpha = box.alpha;
    for (let k = 0; !box.keep && k < out.length && alpha > 0; k += 1) {
      const other = boxes[k]!;
      if (out[k] === 0) continue;
      // 1 where the boxes touch along the axis that separates them best.
      const apart = Math.max((2 * Math.abs(box.x - other.x)) / (box.w + other.w), (2 * Math.abs(box.y - other.y)) / (box.h + other.h));
      if (apart < CLEAR) alpha = Math.min(alpha, 1 - Math.min(1, 2 * out[k]!) * (1 - smoothstep(GONE, CLEAR, apart)));
    }
    out.push(alpha < 0.02 ? 0 : alpha);
  });
  return out;
}
