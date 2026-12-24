// Lesson 2: a passive membrane is a resistor and a capacitor side by side. For a current at f hertz
// its voltage swings by 1 / sqrt(1 + (2π f τ)²) of what a steady current of the same size gives,
// and lags by atan(2π f τ). The window always holds three cycles, so every cycle drawn is real.
import { playOnce } from './play.js';

const TAU = 0.0165; // s: human cortical pyramidal cells, 16.5 ± 3.7 ms (Eyal et al. 2016, eLife 5:e16553)
const LOWEST = 1;
const HIGHEST = 2000;
const CYCLES = 3;
const RISE = 4500; // ms from the lowest frequency to the highest
const gain = (f) => 1 / Math.hypot(1, 2 * Math.PI * f * TAU);
const hertz = (f) => (f < 10 ? f.toFixed(1) : Math.round(f).toLocaleString('en')) + ' Hz';
const duration = (s) => (s >= 1 ? s.toFixed(1) + ' s' : s >= 0.01 ? Math.round(s * 1000) + ' ms' : (s * 1000).toFixed(1) + ' ms');

export function start(root) {
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const span = root.querySelector('[data-says="window"]');
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  const wave = (amplitude, lag) => {
    let path = '';
    for (let k = 0; k <= 600; k++) {
      const t = (k / 600) * CYCLES;
      path += `${k ? 'L' : 'M'}${(k / 0.6).toFixed(1)} ${(-amplitude * 92 * Math.sin(2 * Math.PI * t - lag)).toFixed(2)}`;
    }
    return path;
  };
  function show(v) {
    const f = LOWEST * (HIGHEST / LOWEST) ** v;
    const g = gain(f);
    trace('current').setAttribute('d', wave(1, 0));
    trace('membrane').setAttribute('d', wave(g, Math.atan(2 * Math.PI * f * TAU)));
    slider.setAttribute('aria-valuetext', hertz(f));
    const share = g >= 0.1 ? Math.round(g * 100) : (g * 100).toFixed(1);
    span.textContent = duration(CYCLES / f);
    now.textContent = `At ${hertz(f)} the membrane's voltage swings by ${share} % of what a steady current of the same size gives.`;
  }
  playOnce(root, show, (t) => t, RISE);
}
