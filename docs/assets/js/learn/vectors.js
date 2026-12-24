// The Field vectors page (/learn/vectors/): the vector lab (lab.js) with its presets, TI or carrier-only,
// play, speed and scrub over two beats, and the two slow rotations. The preset "Example head" loads the
// two pairs' fields at the direction lesson's point of the opening's cut, 1 mA each, laid into their own
// plane (lab.js inPlane): the lesson's picture is that state of the lab.
import { POINT, loadCut } from './cut.js';
import { createLab, inPlane } from './lab.js';

// V/m, in the plane; th is n in degrees; unit is the field at the outer ring. dev/build_site_learn.py
// LAB_PRESETS holds the same numbers and checks what the page shows for each.
const PRESETS = {
  study: { e1: [0.42, 0.08], e2: [0.16, 0.26], th: 70, unit: 1 },
  eqpar: { e1: [0.3, 0], e2: [0.3, 0], th: 0, unit: 1 },
  uneqpar: { e1: [0.42, 0], e2: [0.12, 0], th: 0, unit: 1 },
  orth: { e1: [0.3, 0], e2: [0, 0.3], th: 45, unit: 1 },
  opp: { e1: [0.5, 0], e2: [-0.2, 0.3464], th: 60, unit: 1 },
  miss: { e1: [0.4, 0.1], e2: [0.1, 0.36], th: -15.5, unit: 1 },
};
const HEAD_UNIT = 0.15; // V/m at the outer ring for the example head, whose fields are ten times weaker

const root = document.getElementById('vectors');
// An example stands chosen, and the head's note shows, while the lab's fields and n are that example's, however they came to change.
const showing = ({ state }) => {
  const now = JSON.stringify(state);
  for (const b of root.querySelectorAll('[data-preset]')) b.setAttribute('aria-pressed', String(JSON.stringify(PRESETS[b.dataset.preset]) === now));
  root.classList.toggle('is-head', JSON.stringify(PRESETS.head) === now);
};
const lab = createLab(root, PRESETS.study, { drag: true, onChange: showing });
const pressed = (group, on) => root.querySelectorAll(group).forEach((b) => b.setAttribute('aria-pressed', String(b === on)));

async function headPreset() {
  const cut = await loadCut(root.dataset.file);
  const i = cut.index(POINT);
  const [e1, e2] = inPlane(cut.vector('blue', i), cut.vector('yellow', i));
  return { e1, e2, th: 90, unit: HEAD_UNIT };
}
const status = root.querySelector('[data-status]');
let wanted = ''; // the example chosen last: the head's data may arrive after another choice or a drag
for (const button of root.querySelectorAll('[data-preset]')) {
  button.addEventListener('click', async () => {
    const name = (wanted = button.dataset.preset);
    status.textContent = '';
    if (name === 'head' && !PRESETS.head) {
      status.textContent = 'Loading\u2026';
      let said = '';
      try {
        PRESETS.head = await headPreset();
      } catch (error) {
        console.warn(error);
        said = 'The example head did not load.';
      }
      if (wanted === name) status.textContent = said;
    }
    if (wanted === name && PRESETS[name]) lab.set(PRESETS[name]);
  });
}
root.addEventListener('lab:edit', () => {
  wanted = '';
  status.textContent = '';
});
for (const button of root.querySelectorAll('[data-mode]')) {
  button.addEventListener('click', () => {
    lab.setMode(button.dataset.mode);
    pressed('[data-mode]', button);
    root.classList.toggle('is-carrier-only', button.dataset.mode === 'co');
  });
}

const play = root.querySelector('[data-play]');
const scrub = root.querySelector('#lab-time');
const speed = root.querySelector('#lab-speed');
const spins = { spinN: root.querySelector('#lab-spin-n'), spinE: root.querySelector('#lab-spin-e') };
const playing = (on) => {
  lab.play(on);
  play.textContent = on ? 'Pause' : 'Play';
  play.setAttribute('aria-pressed', String(on));
};
play.addEventListener('click', () => {
  held = false;
  playing(!lab.playing);
});
scrub.addEventListener('input', () => {
  if (lab.playing) playing(false);
  lab.time(scrub.valueAsNumber / 1000);
});
const options = () => lab.options({ speed: Number(speed.value), spinN: spins.spinN.checked, spinE: spins.spinE.checked });
for (const control of [speed, ...Object.values(spins)]) control.addEventListener('change', options);
// It plays from the start, and holds while out of view; with reduced motion nothing moves until Play, and
// then at the slowest speed.
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
if (still) speed.value = '0.1';
options();
let held = false;
new IntersectionObserver(([entry]) => {
  if (entry.isIntersecting === held) {
    held = !held && lab.playing;
    if (held || entry.isIntersecting) playing(entry.isIntersecting);
  }
}).observe(root.querySelector('.lab__grid'));
if (!still) playing(true);
root.addEventListener('lab:frame', ({ detail }) => {
  scrub.value = String(Math.round(detail * 1000));
  scrub.style.setProperty('--at', `${(detail * 100).toFixed(2)}%`);
  scrub.setAttribute('aria-valuetext', root.querySelector('[data-lab="time-label"]').textContent.split(',')[0]);
});
document.addEventListener('visibilitychange', () => document.hidden && lab.playing && playing(false));
root.classList.add('is-live');
