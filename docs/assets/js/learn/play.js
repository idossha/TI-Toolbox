import { landed } from '../bays.js';

// A lesson plays once, when the page has landed with most of its picture in view: its slider moves by itself and
// shows what it does. Whatever a person does with the slider ends that; with reduced motion nothing moves.
// When a play has ended, by itself or under a person's hand, the lesson wears data-played.
const still = matchMedia('(prefers-reduced-motion: reduce)');
const LONGEST = 160; // ms that one frame may cover: a slow computer takes longer and skips nothing

/** Calls `begin` once, when the page rests with most of `element` in view; never with reduced motion. */
export function onceSeen(element, begin) {
  if (still.matches) return;
  let [inView, begun] = [false, false];
  const seen = new IntersectionObserver((entries) => {
    inView = entries.at(-1).isIntersecting;
    if (!inView) return;
    landed().then(() => {
      if (!inView || begun) return; // only passed on the way
      begun = true;
      seen.disconnect();
      begin();
    });
  }, { threshold: 0.6 });
  seen.observe(element);
}

/**
 * Shows the slider's value whenever it moves, and moves it once along `path` (from 0 to 1, to a value)
 * in `ms`. The lesson waits at the path's beginning and rests at its end. Returns what plays it again.
 */
export function playOnce(root, show, path, ms) {
  const slider = root.querySelector('input[type="range"]');
  const { step } = slider;
  let frame = 0;
  const stop = () => {
    cancelAnimationFrame(frame);
    slider.step = step;
  };
  const end = () => {
    stop();
    root.dataset.played = '';
  };
  // The track is filled up to the handle (_learn.scss); the split slider colors its own.
  const fill = slider.closest('.split') ? () => {} : () => {
    const at = (slider.valueAsNumber - Number(slider.min)) / (Number(slider.max) - Number(slider.min));
    slider.style.setProperty('--at', `${(100 * at).toFixed(2)}%`);
  };
  const go = (t) => {
    slider.value = String(path(t));
    fill();
    show(path(t));
  };
  function play() {
    stop();
    delete root.dataset.played;
    slider.step = 'any'; // it glides between its steps
    let [gone, last] = [0, 0];
    const next = (time) => {
      if (last) gone += Math.min(time - last, LONGEST);
      last = time;
      const t = Math.min(1, gone / ms);
      go(t);
      if (t < 1) frame = requestAnimationFrame(next);
      else end();
    };
    frame = requestAnimationFrame(next);
  }
  for (const type of ['pointerdown', 'keydown']) slider.addEventListener(type, end);
  slider.addEventListener('input', () => {
    end();
    fill();
    show(slider.valueAsNumber);
  });
  go(still.matches ? 1 : 0);
  onceSeen(root.querySelector('.lesson__picture'), play);
  return play;
}
