// One head in five steps. While the steps scroll past the middle of the window, the picture crosses
// from one step's to the next in step with the scroll, so that the same head seems to change; a
// step's button scrolls its text to the middle. On a phone, and where motion is reduced, the steps
// are buttons that switch the picture. Once the section is near, a film takes over the crossing: the
// scroll plays it forward and backward, and around each step it rests on that step's crisp still.
import { loadFilm } from './film.js';

const PX = 10; // of scroll per frame of the film, over at most 75 % of the way from one step to the next

export function startStory(root) {
  const steps = [...root.querySelectorAll('.story__steps > li')];
  const pictures = [...root.querySelectorAll('.story__pictures img')];
  const still = matchMedia('(prefers-reduced-motion: reduce), (max-width: 900px)');
  const canvas = root.querySelector('.story__film');
  let film = null;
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
    if (film) return play(k, t, centres[k + 1] - centres[k]);
    const fade = ease(t);
    pictures.forEach((picture, j) => {
      picture.style.opacity = j === k ? '1' : j === k + 1 ? fade.toFixed(3) : '0';
    });
    const i = fade > 0.5 ? k + 1 : k;
    if (i !== on) mark(i);
  }
  // The film plays over the middle of the way from step k to the next, PX of scroll a frame, and rests
  // on a still elsewhere. Until the frames it needs are decoded, what was shown stays.
  function play(k, t, way) {
    const [a, b] = [film.stops[k], film.stops[k + 1] ?? film.stops[k]];
    const span = b > a ? Math.min(((b - a) * PX) / way, 0.75) : 0; // the share of the way it plays in
    const u = span ? Math.min(Math.max((t - (1 - span) / 2) / span, 0), 1) : 0;
    const at = a + u * (b - a);
    const stop = u === 0 ? k : u === 1 ? k + 1 : -1;
    const rest = stop >= 0 && pictures[stop].complete ? stop : -1; // a still not yet loaded: the film's frame
    if (!film.show(at) && rest < 0) return; // at rest it still draws the stop once, hidden, to leave from
    canvas.style.opacity = rest < 0 ? '1' : '0';
    pictures.forEach((picture, j) => (picture.style.opacity = j === rest ? '1' : '0'));
    const i = u > 0.5 ? k + 1 : k;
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
  // The picture's height places it and the first step (_story.scss): set at once, so that a link to a
  // section below lands on it.
  const box = root.querySelector('.story__pictures');
  const measure = () => root.style.setProperty('--story-h', `${box.offsetHeight}px`);
  measure();
  new ResizeObserver(measure).observe(box);
  root.classList.add('is-live');
  still.addEventListener('change', mode);
  addEventListener('scroll', later, { passive: true });
  addEventListener('resize', later, { passive: true });
  mode();

  // The film, once the page has loaded and the section comes into view; not on a phone,
  // with reduced motion or with Save-Data, where the stills do.
  if (!canvas || navigator.connection?.saveData) return;
  const near = new IntersectionObserver((entries) => {
    if (!entries.at(-1).isIntersecting || still.matches) return;
    near.disconnect();
    loadFilm(root.dataset.film, canvas, later).then(
      (made) => {
        film = made;
        root.classList.add('has-film');
        follow();
      },
      (error) => console.warn('The story stays five pictures.', error),
    );
  });
  if (document.readyState === 'complete') near.observe(root);
  else addEventListener('load', () => near.observe(root), { once: true });
}
