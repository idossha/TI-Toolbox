// Lesson 5: at a point of the opening's cut (POINT, in the left thalamus), both pairs' fields at 1 mA seen
// from above, laid into their own plane, their sum over a beat and TI_max: one state of the Field vectors
// page, drawn by the same code (lab.js) without its handles. Where the beat is in its cycle, the sum's tip
// runs once round an ellipse in each fast cycle, and the ellipse opens, turns and closes in every beat.
// The one control is the time; it runs slowly by itself once, at an eightieth of the real pace.
import { envelope, volts } from '../home/field.js';
import { POINT, loadCut } from './cut.js';
import { createLab, inPlane, len } from './lab.js';
import { playOnce } from './play.js';
import { tiMax } from './words.js';

const BEAT = 100; // ms, at 10 Hz
const RESTS = 130; // ms, where the ellipse is open
const PLAYS = 10400; // ms to run there: eight seconds to a beat
const UNIT = 0.15; // V/m at the outer ring
const CYCLES = 10; // carrier cycles drawn per beat

export async function start(root) {
  const cut = await loadCut(root.dataset.file);
  const i = cut.index(POINT);
  const [e1, e2] = inPlane(cut.vector('blue', i), cut.vector('yellow', i));
  const lab = createLab(root, { e1, e2, th: 90, unit: UNIT }, { drag: false, quiet: true, sides: true, cycles: CYCLES });
  const most = envelope(cut.aa[i], cut.bb[i], cut.ab[i]);
  const apart = Math.round((Math.acos(Math.abs(e1[0] * e2[0] + e1[1] * e2[1]) / (len(e1) * len(e2))) * 180) / Math.PI);
  const clock = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const fields = `the fields, ${volts(len(e1))} and ${volts(len(e2))}, stand ${apart}° apart, and `;
  playOnce(root, (ms) => {
    lab.time(ms / (2 * BEAT));
    clock.setAttribute('aria-valuetext', `${Math.round(ms)} milliseconds`);
    const beats = ms / BEAT;
    const sum = [0, 1].map((k) => e1[k] * Math.cos(2 * Math.PI * CYCLES * beats) + e2[k] * Math.cos(2 * Math.PI * (CYCLES + 1) * beats));
    now.replaceChildren(`At ${Math.round(ms)}\u00a0ms the sum is ${volts(len(sum))}; ${fields}`, tiMax(), ` here is ${volts(most)}.`);
  }, (t) => RESTS * t, PLAYS);
}
