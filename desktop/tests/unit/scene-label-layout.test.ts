/**
 * Electrode names never sit on top of each other.
 *
 * 2026-12-17: candidate labels E1+/E1-/E2+/E2- overlapped when two electrodes were close.
 * `layoutLabels` nudges a label that meets an already placed one up or down by the least that
 * clears it. Every expected offset here is hand-derived from the box edges (written next to it);
 * the separation check is its own geometry, not the module's.
 * Run: npx vitest run tests/unit/scene-label-layout.test.ts
 */
import { describe, expect, it } from "vitest";
import { layoutLabels, type LabelBox } from "../../src/renderer/scene/labelLayout";

const GAP = 1;
const moved = (boxes: LabelBox[], dy: number[]) => boxes.map((box, i) => ({ ...box, y: box.y + dy[i]! }));
/** True when two boxes are closer than `gap` on both axes. */
const meet = (a: LabelBox, b: LabelBox, gap: number) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
function assertSeparated(boxes: LabelBox[]) {
  for (let i = 0; i < boxes.length; i += 1)
    for (let j = i + 1; j < boxes.length; j += 1) expect(meet(boxes[i]!, boxes[j]!, GAP), `labels ${i} and ${j} meet`).toBe(false);
}

describe("layoutLabels", () => {
  it("moves the second of two labels 3 px apart by the least that clears the first", () => {
    const boxes = [{ x: 0, y: 0, w: 30, h: 14 }, { x: 3, y: 3, w: 30, h: 14 }];
    const dy = layoutLabels(boxes, GAP);
    // Down: first's bottom 14 + gap 1 - 3 = 12. Up: 0 - 1 - 14 - 3 = -18. Down is smaller.
    expect(dy).toEqual([0, 12]);
    assertSeparated(moved(boxes, dy));
  });

  it("goes up when up is the shorter way out", () => {
    const boxes = [{ x: 0, y: 10, w: 30, h: 14 }, { x: 5, y: 0, w: 30, h: 14 }];
    // Down: 24 + 1 - 0 = 25. Up: 10 - 1 - 14 - 0 = -5.
    expect(layoutLabels(boxes, GAP)).toEqual([0, -5]);
  });

  it("leaves labels that do not meet where they are", () => {
    const boxes = [{ x: 0, y: 0, w: 30, h: 14 }, { x: 100, y: 0, w: 30, h: 14 }, { x: 0, y: 40, w: 30, h: 14 }];
    expect(layoutLabels(boxes, GAP)).toEqual([0, 0, 0]);
  });

  it("is deterministic for the same input order", () => {
    const boxes = Array.from({ length: 12 }, (_, i) => ({ x: (i * 7) % 20, y: (i * 5) % 9, w: 26, h: 14 }));
    expect(layoutLabels(boxes, GAP)).toEqual(layoutLabels(structuredClone(boxes), GAP));
  });

  it("separates many labels stacked on one spot, alternating down and up", () => {
    const boxes = Array.from({ length: 9 }, () => ({ x: 50, y: 50, w: 26, h: 14 }));
    const dy = layoutLabels(boxes, GAP);
    assertSeparated(moved(boxes, dy));
    // One row is h + gap = 15 px: the best packing is 0, +15, -15, +30, -30, ...
    expect(dy).toEqual([0, 15, -15, 30, -30, 45, -45, 60, -60]);
  });

  it("separates a dense random cloud", () => {
    let seed = 7;
    const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const boxes = Array.from({ length: 60 }, () => ({ x: rand() * 200, y: rand() * 120, w: 20 + rand() * 20, h: 14 }));
    assertSeparated(moved(boxes, layoutLabels(boxes, GAP)));
  });
});
