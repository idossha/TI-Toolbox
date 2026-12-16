// Lesson 1: one pair at 1 mA turns around the head on a level slice through the thalami. Its field is
// strongest away from the thalamus, whichever way it turns.
import { LOW, volts } from '../home/field.js';
import { flatSlice } from './flat.js';
import { loadOnce } from './cut.js';

export async function start(root) {
  const { head, data } = await loadOnce(root.dataset.file);
  const { turns, unit } = head;
  const names = Object.keys(head.stands);
  const canvas = root.querySelector('canvas');
  const count = data.size.length / turns.length;
  let highest = 0;
  for (const s of data.size) highest = Math.max(highest, s * unit);
  const flat = flatSlice(canvas, {
    grid: head.slice, inside: data.inside, scan: head.scan, t1: data.t1,
    outline: head.outline, skin: head.skin, stands: names.map((n) => head.stands[n]), range: [LOW, highest],
  });
  const skin = head.skin.flat();
  const depth = ([x, y]) => Math.min(...skin.map(([u, v]) => Math.hypot(x - u, y - v)));
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const mark = root.querySelector('[data-point="top"]');

  function show(turn) {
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
    now.textContent = `${one} and ${two}, 1 mA: the field is strongest, ${volts(size[top])}, ${Math.round(depth(flat.at(top)))} mm under the skin${flat.thalamus[top] ? ', in the thalamus' : ''}. The thalamus gets ${volts(mean)} on average, ${Math.round((100 * mean) / size[top])} % of that.`;
  }
  slider.max = String(turns.length - 1);
  slider.addEventListener('input', () => show(slider.valueAsNumber));
  show(slider.valueAsNumber);
}
