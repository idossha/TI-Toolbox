/**
 * Electrode names never sit on top of each other.
 *
 * 2026-12-17: candidate labels E1+/E1-/E2+/E2- overlapped when two electrodes were close.
 * `layoutLabels` nudges a label that meets an already placed one up or down by the least that
 * clears it, but never farther than MAX_NUDGE_ROWS label rows (height + gap) from its electrode:
 * a label that cannot be cleared within that stays on its anchor, as before the layout existed.
 * Every expected offset here is hand-derived from the box edges (written next to it); the
 * separation check is its own geometry, not the module's.
 * Run: npx vitest run tests/unit/scene-label-layout.test.ts
 */
import { describe, expect, it } from "vitest";
import { layoutLabels, MAX_NUDGE_ROWS, type LabelBox } from "../../src/renderer/scene/labelLayout";

const GAP = 1;
const H = 14;
/** One row: a 14 px name plus the gap. */
const BOUND = MAX_NUDGE_ROWS * (H + GAP);
const moved = (boxes: LabelBox[], dy: number[]) => boxes.map((box, i) => ({ ...box, y: box.y + dy[i]! }));
/** True when two boxes are closer than `gap` on both axes. */
const meet = (a: LabelBox, b: LabelBox, gap: number) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
function assertSeparated(boxes: LabelBox[]) {
  for (let i = 0; i < boxes.length; i += 1)
    for (let j = i + 1; j < boxes.length; j += 1) expect(meet(boxes[i]!, boxes[j]!, GAP), `labels ${i} and ${j} meet`).toBe(false);
}

describe("layoutLabels", () => {
  it("bounds a move to one label row", () => expect(MAX_NUDGE_ROWS).toBe(1));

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

  it("separates labels ~10 px apart, like a candidate's E1+ and E2+, within the bound", () => {
    const boxes = [{ x: 200, y: 100, w: 24, h: H }, { x: 206, y: 108, w: 24, h: H }, { x: 400, y: 100, w: 24, h: H }];
    const dy = layoutLabels(boxes, GAP);
    // Second: down 114 + 1 - 108 = 7, up 100 - 1 - 14 - 108 = -23; 7 is within 15.
    expect(dy).toEqual([0, 7, 0]);
    assertSeparated(moved(boxes, dy));
  });

  it("a stack it cannot clear within one row leaves the rest on their anchors", () => {
    const boxes = Array.from({ length: 9 }, () => ({ x: 50, y: 50, w: 26, h: H }));
    // One row is 15 px: one label goes down, one up, every other stays where its electrode is.
    expect(layoutLabels(boxes, GAP)).toEqual([0, 15, -15, 0, 0, 0, 0, 0, 0]);
  });

  it("never moves a label of a dense cloud beyond the bound", () => {
    let seed = 7;
    const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const boxes = Array.from({ length: 60 }, () => ({ x: rand() * 200, y: rand() * 120, w: 20 + rand() * 20, h: H }));
    const dy = layoutLabels(boxes, GAP);
    expect(Math.max(...dy.map(Math.abs))).toBeLessThanOrEqual(BOUND);
    expect(dy.some((d) => d !== 0)).toBe(true);
});
});
