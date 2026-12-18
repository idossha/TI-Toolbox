/** A label's screen box in CSS px: top-left corner, width, height. */
export interface LabelBox { x: number; y: number; w: number; h: number }

const meet = (a: LabelBox, b: LabelBox, gap: number) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;

/**
 * Vertical offsets (whole px) that keep labels at least `gap` apart. Labels are placed in input
 * order; one that meets an already placed label moves down or up by the least that clears every
 * placed label in its column (down first on a tie), so the same input always lays out the same.
 */
export function layoutLabels(boxes: LabelBox[], gap = 1): number[] {
  const placed: LabelBox[] = [];
  return boxes.map((box) => {
    // Only labels that overlap this one horizontally can block it.
    const column = placed.filter((p) => box.x < p.x + p.w + gap && p.x < box.x + box.w + gap);
    const candidates = [0];
    for (const p of column) candidates.push(Math.ceil(p.y + p.h + gap - box.y), Math.floor(p.y - gap - box.h - box.y));
    candidates.sort((a, b) => Math.abs(a) - Math.abs(b) || b - a);
    // The farthest candidate clears the whole column, so `find` always succeeds.
    const dy = candidates.find((d) => column.every((p) => !meet({ ...box, y: box.y + d }, p, gap)))!;
    placed.push({ ...box, y: box.y + dy });
    return dy;
  });
}
