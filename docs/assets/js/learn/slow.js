// Lesson 0: the opening's two pairs at 1 mA each, time slowed 25 times. The second current runs
// 2π Δf t ahead of the first, so the field at a point, A cos(ωt) + B cos(ωt + 2π Δf t), grows and
// shrinks between |A + B| and |A − B|. Where A and B push against each other, |A + B| is the smaller
// of the two: those places swell while the others fade.
import { LOW, envelope, volts } from '../home/field.js';
import { cutSlice, loadCut } from './cut.js';

const BEAT = 10; // Hz, 2,010 − 2,000
const SLOWER = 25;
const PLAYED = 250; // ms of real time played once: two and a half beats, ending where the pairs cancel
const still = matchMedia('(prefers-reduced-motion: reduce)');

/** The largest length of A cos(ωt) + B cos(ωt + phase) over one fast cycle, from |A|², |B|² and A·B. */
function size(aa, bb, ab, phase) {
  const half = (aa + bb) / 2 + ab * Math.cos(phase);
  const apart = Math.sin(phase) ** 2 * (aa * bb - ab * ab);
  return Math.sqrt(Math.max(0, half + Math.sqrt(Math.max(0, half * half - apart))));
}

export async function start(root) {
  const cut = await loadCut(root.dataset.file);
  const { n, data, aa, bb, ab, head } = cut;
  const at = (i, ms) => size(aa[i], bb[i], ab[i], (2 * Math.PI * BEAT * ms) / 1000);
  let meet = 0;
  for (let i = 0; i < n; i++) if (data.inside[i] && envelope(aa[i], bb[i], ab[i]) > envelope(aa[meet], bb[meet], ab[meet])) meet = i;
  // Beside the blue pair: from halfway between its electrodes 12 mm into the brain.
  const [p, q] = head.pairs.blue.map((name) => cut.toCut(head.electrodes[name]));
  let [x, y] = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
  while (cut.index([x, y]) < 0) x += 1;
  const near = cut.index([x + 12, y]);
  const points = { meet, near };

  const { slice, paint } = cutSlice(root, cut, [LOW, head.top]);
  const values = new Float32Array(n);
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const mark = (name) => root.querySelector(`[data-point="${name}"]`);

  // How strong the field is at both points over the 300 ms the slider spans.
  const top = Math.max(at(meet, 0), at(near, 0));
  for (const name of ['meet', 'near']) {
    const i = points[name];
    let path = '';
    for (let k = 0; k <= 600; k++) path += `${k ? 'L' : 'M'}${(k / 0.6).toFixed(1)} ${(-at(i, k / 2) / top * 96).toFixed(2)}`;
    trace(name).setAttribute('d', path);
  }
  const place = () => {
    for (const name of ['meet', 'near']) [mark(name).style.left, mark(name).style.top] = slice.percent(cut.at(points[name])).map((v) => v + '%');
  };
  new ResizeObserver(place).observe(root.querySelector('canvas'));

  function show(ms) {
    for (let i = 0; i < n; i++) values[i] = data.inside[i] ? at(i, ms) : 0;
    paint(values);
    place();
    trace('now').setAttribute('x1', ms / 0.3);
    trace('now').setAttribute('x2', ms / 0.3);
    const phase = ((ms * BEAT) / 1000) % 1;
    const moment =
      phase < 0.15 || phase > 0.85 ? 'the two currents are in step' :
      phase > 0.35 && phase < 0.65 ? 'the two currents are opposed' : 'the two currents drift apart and back';
    now.textContent = `At ${Math.round(ms)} ms ${moment}: the field is ${volts(at(meet, ms))} where the pairs meet and ${volts(at(near, ms))} beside the blue pair.`;
  }
  slider.addEventListener('input', () => {
    cancelAnimationFrame(frame);
    show(slider.valueAsNumber);
  });

  let frame = 0;
  function play() {
    cancelAnimationFrame(frame);
    const began = performance.now();
    const step = (time) => {
      const ms = Math.min(PLAYED, (time - began) / SLOWER);
      slider.value = String(ms);
      show(ms);
      if (ms < PLAYED) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
  }
  root.querySelector('[data-play]').addEventListener('click', play);
  show(slider.valueAsNumber);
  // Once, when it first comes into view.
  if (!still.matches) {
    const seen = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      seen.disconnect();
      play();
    }, { threshold: 0.6 });
    seen.observe(root.querySelector('.lesson__picture'));
  }
}
