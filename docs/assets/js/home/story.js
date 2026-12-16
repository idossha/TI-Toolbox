// One head in five steps. While the steps scroll past the middle of the window, the picture crosses
// from one step's to the next in step with the scroll, so that the same head seems to change; a
// step's button scrolls its text to the middle. On a phone, and where motion is reduced, the steps
// are buttons that switch the picture.
export function startStory(root) {
  const steps = [...root.querySelectorAll('.story__steps > li')];
  const pictures = [...root.querySelectorAll('.story__pictures img')];
  const still = matchMedia('(prefers-reduced-motion: reduce), (max-width: 900px)');
  let on = 0;
  let frame = 0;
  function mark(i) {
    on = i;
    steps.forEach((step, k) => {
      step.classList.toggle('is-on', k === i);
      step.querySelector('button').setAttribute('aria-pressed', String(k === i));
    });
    pictures.forEach((picture, k) => {
      picture.classList.toggle('is-on', k === i);
      picture.setAttribute('aria-hidden', String(k !== i));
    });
  }
  // Picture k stays opaque while k + 1, which lies above it, fades in over the middle half of the
  // way between their steps; the page never shows through the head.
  const ease = (t) => {
    const x = Math.min(Math.max((t - 0.25) / 0.5, 0), 1);
    return x * x * (3 - 2 * x);
  };
  function follow() {
    frame = 0;
    if (still.matches) return;
    // The middle of the window below the header, where the pinned picture's middle is.
    const header = document.querySelector('.site-header')?.offsetHeight ?? 0;
    const middle = (innerHeight + header) / 2;
    const centres = steps.map((step) => {
      const box = step.getBoundingClientRect();
      return (box.top + box.bottom) / 2;
    });
    // A step fades as it leaves the middle, and is gone before it reaches the header.
    const room = middle - header - 70; // about half a step: its edge, not its middle, meets the header
    steps.forEach((step, j) => (step.style.opacity = Math.min(Math.max(1.6 * (1 - Math.abs(centres[j] - middle) / room), 0), 1).toFixed(3)));
    const k = Math.max(centres.findLastIndex((c) => c <= middle), 0);
    const t = k < steps.length - 1 ? (middle - centres[k]) / (centres[k + 1] - centres[k]) : 0;
    const fade = ease(t);
    pictures.forEach((picture, j) => {
      picture.style.opacity = j === k ? '1' : j === k + 1 ? fade.toFixed(3) : '0';
    });
    const i = fade > 0.5 ? k + 1 : k;
    if (i !== on) mark(i);
  }
  const later = () => (frame ||= requestAnimationFrame(follow));
  steps.forEach((step, i) =>
    step.querySelector('button').addEventListener('click', () => {
      if (still.matches) mark(i);
      else step.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }),
  );
  function mode() {
    root.classList.toggle('is-scrubbed', !still.matches);
    if (still.matches) [...pictures, ...steps].forEach((e) => e.style.removeProperty('opacity'));
    follow();
  }
  // The picture's height places it and the first step (_story.scss).
  const box = root.querySelector('.story__pictures');
  new ResizeObserver(() => root.style.setProperty('--story-h', `${box.offsetHeight}px`)).observe(box);
  root.classList.add('is-live');
  still.addEventListener('change', mode);
  addEventListener('scroll', later, { passive: true });
  addEventListener('resize', later, { passive: true });
  mode();
}
