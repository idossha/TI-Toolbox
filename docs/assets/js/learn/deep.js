// Lesson 1: one pair at 1 mA turns once around the head on a level slice through the thalami. Its field
// is strongest away from the thalamus, whichever way it turns.
import { LOW, volts } from '../home/field.js';
import { flatSlice } from './flat.js';
import { loadOnce } from './cut.js';
import { playOnce } from './play.js';
import { scaleTop } from './words.js';

const ROUND = 4200; // ms for all turns

export async function start(root) {
  const { head, data } = await loadOnce(root.dataset.file);
  const { turns, unit } = head;
  const names = Object.keys(head.stands);
  const canvas = root.querySelector('canvas');
  const count = data.size.length / turns.length;
  let highest = 0;
  for (const s of data.size) highest = Math.max(highest, s * unit);
  const range = [LOW, highest];
  const flat = flatSlice(canvas, {
    grid: head.slice, inside: data.inside, scan: head.scan, t1: data.t1,
    outline: head.outline, skin: head.skin, stands: names.map((n) => head.stands[n]), range,
  });
  scaleTop(root, range);
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const mark = root.querySelector('[data-point="top"]');

  let shown = -1;
  function show(turn) {
    if (turn === shown) return;
    shown = turn;
    const [one, two] = turns[turn];
    const size = Array.from(data.size.subarray(turn * count, (turn + 1) * count), (s) => s * unit);
    let [top, sum, inside] = [0, 0, 0];
    size.forEach((s, k) => {
      if (s > size[top]) top = k;
      if (flat.thalamus[k]) [sum, inside] = [sum + s, inside + 1];
    });
    flat.paint(size);
    flat.marks.forEach((m, i) => m.classList.toggle('slice-electrode--a', names[i] === one || names[i] === two));
    [mark.style.left, mark.style.top] = flat.slice.percent(flat.at(top)).map((p) => p + '%');
    const mean = sum / inside;
    slider.setAttribute('aria-valuetext', `${one} and ${two}`);
    now.textContent = `${one} and ${two}, 1\u00a0mA: the field is strongest at the circle, ${volts(size[top])}. The thalamus receives ${volts(mean)} on average, ${Math.round((100 * mean) / size[top])}\u00a0% of that.`;
  }
  const last = turns.length - 1;
  slider.max = String(last);
  playOnce(root, show, (t) => Math.round(last * (1 - t)), ROUND);
}
