// A lesson plays once, when most of its picture first comes into view: its slider moves by itself and
// shows what it does. Whatever a person does with the slider ends that; with reduced motion nothing moves.
const still = matchMedia('(prefers-reduced-motion: reduce)');
const LONGEST = 160; // ms that one frame may cover: a slow computer takes longer and skips nothing

/** Calls `begin` once, when most of `element` is in view; never with reduced motion. */
export function onceSeen(element, begin) {
  if (still.matches) return;
  const seen = new IntersectionObserver((entries) => {
    if (!entries.at(-1).isIntersecting) return;
    seen.disconnect();
    begin();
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
  const go = (t) => {
    slider.value = String(path(t));
    show(path(t));
  };
  function play() {
    stop();
    slider.step = 'any'; // it glides between its steps
    let [gone, last] = [0, 0];
    const next = (time) => {
      if (last) gone += Math.min(time - last, LONGEST);
      last = time;
      const t = Math.min(1, gone / ms);
      go(t);
      if (t < 1) frame = requestAnimationFrame(next);
      else stop();
    };
    frame = requestAnimationFrame(next);
  }
  for (const type of ['pointerdown', 'keydown']) slider.addEventListener(type, stop);
  slider.addEventListener('input', () => {
    stop();
    show(slider.valueAsNumber);
  });
  go(still.matches ? 1 : 0);
  onceSeen(root.querySelector('.lesson__picture'), play);
  return play;
}
