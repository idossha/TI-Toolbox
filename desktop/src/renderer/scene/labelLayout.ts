/** A label's screen box in CSS px: top-left corner, width, height. */
export interface LabelBox { x: number; y: number; w: number; h: number }

/**
 * The farthest a name may move from its electrode, in label rows (one row = the label's height plus
 * the gap). A name farther than that from its dot misleads more than an overlap does, so a label
 * that cannot be cleared within it stays on its electrode.
 */
export const MAX_NUDGE_ROWS = 1;

const meet = (a: LabelBox, b: LabelBox, gap: number) =>
  a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;

/**
 * Vertical offsets (whole px) that keep labels at least `gap` apart where that takes at most
 * `MAX_NUDGE_ROWS` rows. Labels are placed in input order; one that meets an already placed label
 * moves down or up by the least that clears every placed label in its column (down first on a tie),
 * or, when no such move is within the bound, stays at its anchor. The same input always lays out
 * the same.
 */
export function layoutLabels(boxes: LabelBox[], gap = 1): number[] {
  const placed: LabelBox[] = [];
  return boxes.map((box) => {
    // Only labels that overlap this one horizontally can block it.
    const column = placed.filter((p) => box.x < p.x + p.w + gap && p.x < box.x + box.w + gap);
    const bound = MAX_NUDGE_ROWS * (box.h + gap);
    const candidates = [0];
    for (const p of column) candidates.push(Math.ceil(p.y + p.h + gap - box.y), Math.floor(p.y - gap - box.h - box.y));
    candidates.sort((a, b) => Math.abs(a) - Math.abs(b) || b - a);
    const dy = candidates.find((d) => Math.abs(d) <= bound && column.every((p) => !meet({ ...box, y: box.y + d }, p, gap))) ?? 0;
    placed.push({ ...box, y: box.y + dy });
    return dy;
  });
}
