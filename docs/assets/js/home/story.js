// One head in five steps. Each step is a bay of the page (bays.js): as the page sets off for it, the
// picture crosses from the step it shows to this one, so that the same head seems to change. A film
// plays that crossing on its own clock, forward or backward, and comes to rest on the step's crisp
// still; how fast or how far the page was scrolled does not matter. Until the film has loaded, or
// without it, one still fades into the next. On a phone, and where motion is reduced, the steps are
// buttons that switch the picture.
import { heading } from '../bays.js';
import { loadFilm } from './film.js';

const LANDED = 90; // ms without a scroll after which the page stands
const FRAME = 61; // ms per frame of the film, on average: 1.8 to 2.9 s from one step to the next
const LONGEST = 4200; // ms, across several steps
const FADE = 8; // frames' time for the fade that stands for the search on the way back

export function startStory(root) {
  const steps = [...root.querySelectorAll('.story__steps > li')];
  const pictures = [...root.querySelectorAll('.story__pictures img')];
  const still = matchMedia('(prefers-reduced-motion: reduce), (max-width: 900px)');
  const canvas = root.querySelector('.story__film');
  const box = root.querySelector('.story__pictures');
  let film = null;
  let on = 0;
  let timer = 0;
  let [head, way] = [0, null]; // the frame shown, and the crossing that plays: { from, to, ms, gone }
  let fade = null; // the search, [first, last] frame: on the way back it is not played, the last fades into the first
  let [frame, last] = [0, 0];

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
    // A step's words are gone before the next one's come, and before they reach the heading.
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
  /** A frame's place in time, and back: the fade is shorter than what it skips. */
  const place = (at) => (!fade || at <= fade[0] ? at : at >= fade[1] ? at - fade[1] + fade[0] + FADE : fade[0] + (FADE * (at - fade[0])) / (fade[1] - fade[0]));
  const frameAt = (p) => (!fade || p <= fade[0] ? p : p >= fade[0] + FADE ? p - fade[0] - FADE + fade[1] : fade[0] + ((p - fade[0]) * (fade[1] - fade[0])) / FADE);
  /** The page stands: cross to the step it stands at. */
  function land() {
    if (still.matches) return;
    const far = offsets().map(Math.abs);
    const i = far.indexOf(Math.min(...far));
    if (film) cross(i);
    else if (i !== on) mark(i);
  }
  function cross(i) {
    const to = film.stops[i];
    if (to === (way?.to ?? head)) return;
    const { top, bottom } = box.getBoundingClientRect();
    if (bottom < 0 || top > innerHeight) head = to; // nobody sees it
    const [first, end] = film.skip;
    if (!fade || head <= fade[0] || head >= fade[1]) fade = to <= first && head > first ? [first, Math.min(Math.ceil(head), end)] : null; // else it turns round within the fade
    way = { from: place(head), to, ms: Math.min(Math.abs(place(to) - place(head)) * FRAME, LONGEST), gone: 0 };
    last = 0;
    next();
  }
  const next = () => (frame ||= requestAnimationFrame(play));
  function play(time) {
    frame = 0;
    if (!film || still.matches) return;
    const past = way?.wait ?? (last ? Math.min(time - last, 250) : 0); // a slow computer shows fewer frames; a longer pause skips nothing
    last = time;
    let at = head;
    if (way) {
      const t = way.ms ? Math.min((way.gone + past) / way.ms, 1) : 1;
      at = t < 1 ? frameAt(way.from + (place(way.to) - way.from) * (0.5 - Math.cos(Math.PI * t) / 2)) : way.to;
    }
    const off = film.show(at, fade);
    const stop = film.stops.indexOf(at);
    const rest = stop >= 0 && pictures[stop].complete && pictures[stop].naturalWidth ? stop : -1; // a still not yet loaded: the film's frame
    if (rest < 0 && off > 1) {
      if (way) way.wait = past; // the clock waits for this very place until its frames are decoded; what was shown stays
      return next();
    }
    head = at;
    canvas.style.opacity = rest < 0 ? '1' : '0';
    pictures.forEach((picture, k) => (picture.style.opacity = k === rest ? '1' : '0'));
    const k = Math.max(film.stops.findLastIndex((s) => s <= head), 0);
    const i = k < steps.length - 1 && head > (film.stops[k] + film.stops[k + 1]) / 2 ? k + 1 : k;
    if (i !== on) mark(i);
    if (!way) return;
    way.gone += past;
    way.wait = undefined;
    if (head === way.to) way = null;
    if (way || off) next();
  }

  steps.forEach((step, i) =>
    step.querySelector('button').addEventListener('click', () => {
      if (still.matches) mark(i);
      else step.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }),
  );
  function mode() {
    root.classList.toggle('has-film', Boolean(film) && !still.matches);
    way = null;
    if (still.matches) [...pictures, ...steps].forEach((e) => e.style.removeProperty('opacity'));
    else if (film) {
      head = film.stops[on];
      next();
    }
    scrolled();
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
    loadFilm(root.dataset.film, canvas, next).then(
      (made) => {
        film = made;
        pictures.forEach((picture, k) => {
          const stand = () => createImageBitmap(picture).then((image) => film.rest(k, image), () => {});
          if (picture.complete && picture.naturalWidth) stand();
          else picture.addEventListener('load', () => (stand(), next()), { once: true });
        });
        mode();
      },
      (error) => console.warn('The story stays five pictures.', error),
    );
  }, { rootMargin: '-1% 0px' });
  if (document.readyState === 'complete') near.observe(root);
  else addEventListener('load', () => near.observe(root), { once: true });
}
