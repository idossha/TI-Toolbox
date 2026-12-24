// One head in five steps. Each step is a bay of the page (bays.js): as the page sets off for it, the
// picture crosses from the step it shows to this one, so that the same head seems to change. A film
// plays that crossing on its own clock, forward or backward, and comes to rest on the step's crisp
// still; how fast or how far the page was scrolled does not matter. Until the film has loaded, or
// without it, one still fades into the next. On a phone, and where motion is reduced, the steps are
// buttons that switch the picture.
import { heading } from '../bays.js';
import { loadFilm } from './film.js';

const LANDED = 90; // ms without a scroll after which the page stands

export function startStory(root) {
  const steps = [...root.querySelectorAll('.story__steps > li')];
  const pictures = [...root.querySelectorAll('.story__pictures img')];
  const still = matchMedia('(prefers-reduced-motion: reduce), (max-width: 900px)');
  const canvas = root.querySelector('.story__film');
  const box = root.querySelector('.story__pictures');
  const { stops } = JSON.parse(root.dataset.film);
  let film = null;
  let on = 0;
  let timer = 0;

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

  /** How far each step is from where it lands, in windows. */
  function offsets() {
    const header = document.querySelector('.site-header')?.offsetHeight ?? 0;
    return steps.map((step) => (step.getBoundingClientRect().top - header) / (innerHeight - header));
  }
  function scrolled() {
    if (still.matches) return;
    // A step's words are gone before the next one's come, and before they reach the heading. The first
    // step's arrive with the title and the picture, and the last one's leave with them.
    offsets().forEach((off, k) => {
      const edge = (k === 0 && off > 0) || (k === steps.length - 1 && off < 0);
      steps[k].style.opacity = edge ? '1' : Math.min(Math.max(1.6 - 4 * Math.abs(off), 0), 1).toFixed(3);
    });
    clearTimeout(timer);
    const i = steps.indexOf(heading);
    if (film && i >= 0) cross(i);
    else timer = setTimeout(land, LANDED);
  }
  /** The page stands: cross to the step it stands at. */
  function land() {
    if (still.matches) return;
    const far = offsets().map(Math.abs);
    const i = far.indexOf(Math.min(...far));
    if (film) cross(i);
    else if (i !== on) mark(i);
  }
  function cross(i) {
    const { top, bottom } = box.getBoundingClientRect();
    if (bottom < 0 || top > innerHeight) film.stand(i); // nobody sees it
    else film.go(i);
  }
  /** The film's canvas while it plays, or the still of step `rest` that it has come to rest on. */
  function show(rest) {
    canvas.style.opacity = rest < 0 ? '1' : '0';
    pictures.forEach((picture, k) => (picture.style.opacity = k === rest ? '1' : '0'));
  }
  function played(frame) {
    if (still.matches) return;
    show(-1);
    root.classList.add('is-moving');
    // The step changes halfway between two stops.
    const k = Math.max(stops.findLastIndex((s) => s <= frame), 0);
    const i = k < steps.length - 1 && frame > (stops[k] + stops[k + 1]) / 2 ? k + 1 : k;
    if (i !== on) mark(i);
  }
  function rested(i, crisp) {
    if (still.matches) return;
    show(crisp ? i : -1); // a still not yet loaded: the film's frame stays
    root.classList.remove('is-moving');
    if (i !== on) mark(i);
  }

  steps.forEach((step, i) =>
    step.querySelector('button').addEventListener('click', () => {
      if (still.matches) mark(i);
      else step.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }),
  );
  function mode() {
    const live = Boolean(film) && !still.matches;
    root.classList.toggle('has-film', live);
    if (!live) {
      [...pictures, ...(still.matches ? steps : []), canvas].forEach((e) => e?.style.removeProperty('opacity'));
      root.classList.remove('is-moving');
    }
    film?.stand(on); // where the stills take over, nothing plays on behind them
    scrolled();
  }
  /** The film has stopped for good: the stills for the rest of the visit, as where it never loaded. */
  function quit() {
    film = null;
    mode();
  }
  root.classList.add('is-live');
  still.addEventListener('change', mode);
  addEventListener('scroll', scrolled, { passive: true });
  addEventListener('resize', scrolled, { passive: true });
  mode();

  // The film, once the page has loaded and the section comes into view (at first it begins where the window ends); not on a phone,
  // with reduced motion or with Save-Data, where the stills do.
  if (!canvas || navigator.connection?.saveData) return;
  const near = new IntersectionObserver((entries) => {
    if (!entries.at(-1).isIntersecting || still.matches) return;
    near.disconnect();
    loadFilm(root, canvas, pictures).then(
      (made) => {
        film = Object.assign(made, { onframe: played, onrest: rested, onquit: quit });
        mode();
      },
      (error) => console.warn('The story stays five pictures.', error),
    );
  }, { rootMargin: '-1% 0px' });
  if (document.readyState === 'complete') near.observe(root);
  else addEventListener('load', () => near.observe(root), { once: true });
}
