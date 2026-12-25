/**
 * Electrode names while the head turns and zooms (`scene/labelLayout.ts`).
 *
 * 2026-12-24, user report: names jumped up and down through an orbit and piled up when zoomed out.
 * A name now keeps its place beside its electrode and only its opacity answers to crowding. The
 * orbit and zoom checks run a cap of 185 synthetic electrodes on a sphere through the real camera
 * projection; overlap is this file's own rectangle test.
 * Run: npx vitest run tests/unit/scene-label-layout.test.ts
 */
import { describe, expect, it } from "vitest";
import { projectToCanvas, type OrbitCamera } from "../../src/renderer/scene/camera";
import { facingAlpha, nameFont, nameOpacities, nameOrder, nameSides, NAME_FONT_MAX, NAME_FONT_MIN, typicalSpacing, type NameBox } from "../../src/renderer/scene/labelLayout";

const box = (x: number, y: number, more: Partial<NameBox> = {}): NameBox => ({ x, y, w: 30, h: 10, alpha: 1, keep: false, ...more });

describe("nameOpacities", () => {
  it("shows names that are clear of each other, and drops the later of two that touch", () => {
    expect(nameOpacities([box(0, 0), box(100, 0), box(10, 4)])).toEqual([1, 1, 0]);
  });
  it("fades with the room between two names", () => {
    // 30 px between centres is touching. Gone at 1.1 x 30 = 33, clear at 1.4 x 30 = 42; halfway, 37.5, half shown.
    expect(nameOpacities([box(0, 0), box(33, 0)])[1]).toBe(0);
    expect(nameOpacities([box(0, 0), box(37.5, 0)])[1]).toBeCloseTo(0.5, 5);
    expect(nameOpacities([box(0, 0), box(42, 0)])[1]).toBeCloseTo(1, 5);
  });
  it("never fades a name to keep, and a name nobody sees blocks nothing", () => {
    expect(nameOpacities([box(0, 0, { keep: true }), box(5, 0, { keep: true })])).toEqual([1, 1]);
    expect(nameOpacities([box(0, 0, { alpha: 0 }), box(5, 0)])).toEqual([0, 1]);
  });
});

describe("the order and side of names", () => {
  it("puts names to keep first, then the farthest from those before", () => {
    const line = [0, 1, 2, 10].map((x) => [x, 0, 0] as const);
    // Keep 0; then 10 (farthest), then 2 (2 from 0, 8 from 10), then 1.
    expect(nameOrder(line, [true, false, false, false])).toEqual([0, 3, 2, 1]);
  });
  it("names two close kept electrodes on opposite sides, the upper one above", () => {
    expect(nameSides([[0, 0, 0], [10, 0, 5], [90, 0, 9]], [true, true, true])).toEqual([1, -1, 1]);
    expect(nameSides([[0, 0, 0], [10, 0, 0]], [true, true])).toEqual([-1, 1]);
    expect(nameSides([[0, 0, 0], [10, 0, 5]], [true, false])).toEqual([1, 1]);
  });
  it("sizes the text with the spacing, within what can be read", () => {
    expect(typicalSpacing([[0, 0, 0], [10, 0, 0], [20, 0, 0]])).toBe(10);
    expect([nameFont(5), nameFont(30), nameFont(Infinity)]).toEqual([NAME_FONT_MIN, 9, NAME_FONT_MAX]);
  });
});

describe("a 185-electrode cap in motion", () => {
  const cap = Array.from({ length: 185 }, (_, i) => {
    const z = 1 - (1.35 * (i + 0.5)) / 185;
    const a = i * Math.PI * (3 - Math.sqrt(5));
    const r = Math.sqrt(1 - z * z);
    return [95 * r * Math.cos(a), 95 * r * Math.sin(a), 95 * z] as [number, number, number];
  });
  const keep = cap.map((_, i) => i === 40 || i === 90);
  const order = nameOrder(cap, keep);
  const spacing = typicalSpacing(cap);
  const W = 640, H = 600;

  /** Opacity per electrode, and the boxes, as the overlay computes them. */
  const names = (yaw: number, dist: number) => {
    const camera: OrbitCamera = { target: [0, 0, 0], yaw, pitch: 0.2, distance: dist, fovY: 0.6 };
    const pxPerMm = H / (2 * dist * Math.tan(0.3));
    const font = nameFont(spacing * pxPerMm);
    const boxes = order.map((i) => {
      const p = cap[i]!;
      const q = projectToCanvas(camera, p, W, H);
      return { i, box: { x: q.x, y: q.y + 3 * pxPerMm + 1, w: 2.5 * font, h: 1.15 * font, alpha: facing(camera, p), keep: keep[i]! } };
    });
    const alpha = nameOpacities(boxes.map((b) => b.box));
    const out = new Array<number>(cap.length).fill(0);
    boxes.forEach((b, k) => { out[b.i] = alpha[k]!; });
    return { out, boxes: boxes.map((b, k) => ({ ...b.box, a: alpha[k]! })) };
  };
  const facing = (camera: OrbitCamera, p: [number, number, number]) => {
    // On a sphere about the target the outward axis is the point itself.
    const q = projectToCanvas(camera, p, W, H), o = projectToCanvas(camera, [0, 0, 0], W, H), pole = projectToCanvas(camera, [-p[0], -p[1], -p[2]], W, H);
    const edge = Math.min(1, Math.hypot(q.x - o.x, q.y - o.y) / ((95 * H) / (2 * camera.distance * Math.tan(0.3))));
    return q.depth < pole.depth ? facingAlpha(Math.sqrt(1 - edge * edge)) : 0;
  };

  it.each([420, 700, 1200])("never blinks through an orbit at %i mm", (dist) => {
    let before = names(0, dist).out;
    let largest = 0;
    // A quarter of a degree a step.
    for (let k = 1; k <= 360; k += 1) {
      const now = names((k * Math.PI) / 720, dist).out;
      now.forEach((a, i) => { largest = Math.max(largest, Math.abs(a - before[i]!)); });
      before = now;
    }
    expect(largest).toBeLessThan(0.35);
  });

  it("shows fewer names from farther away, never two clear ones overlapping, and always the kept ones", () => {
    const counts = [420, 700, 1200, 2000].map((dist) => {
      const { boxes } = names(0.3, dist);
      const clear = boxes.filter((b) => b.a > 0.5 && !b.keep);
      for (const a of clear) for (const b of clear)
        if (a !== b) expect(Math.abs(a.x - b.x) < (a.w + b.w) / 2 && Math.abs(a.y - b.y) < (a.h + b.h) / 2).toBe(false);
      for (const b of boxes) if (b.keep) expect(b.a).toBe(b.alpha < 0.02 ? 0 : b.alpha);
      return clear.length;
    });
    // From 700 mm on the text is at its smallest; nearer, the eye simply sees less of the head.
    expect(counts.slice(1)).toEqual([...counts.slice(1)].sort((a, b) => b - a));
    expect(counts[0]).toBeGreaterThan(40);
    expect(counts[3]).toBeGreaterThan(0);
  });
});
