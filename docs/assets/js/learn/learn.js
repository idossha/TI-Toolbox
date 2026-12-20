// Starts each lesson when it comes near the window: its script and its data load then, not before.
// A lesson that cannot run keeps its words and its still picture, says so, and tries again when it
// next comes near.
import { startBays } from '../bays.js';

startBays();
const tried = new Set();
const near = new IntersectionObserver(
  (entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) tried.delete(target);
      if (!isIntersecting || tried.has(target)) continue;
      tried.add(target);
      import(`./${target.dataset.lesson}.js`)
        .then((lesson) => lesson.start(target))
        .then(() => {
          near.unobserve(target);
          target.querySelector('.lesson__missing')?.remove();
          target.classList.add('is-live');
          readOut(target);
        })
        .catch((error) => {
          console.warn(`The lesson "${target.id}" stays a still picture.`, error);
          missing(target);
        });
    }
  },
  { rootMargin: '60% 0px' }
);
document.querySelectorAll('[data-lesson]').forEach((lesson) => near.observe(lesson));

function missing(lesson) {
  if (lesson.querySelector('.lesson__missing')) return;
  const note = document.createElement('p');
  note.className = 'lesson__missing';
  note.textContent = 'The live picture could not load. Reload the page to try again.';
  lesson.querySelector('.lesson__picture').append(note);
}

/** Reads a lesson's sentence out once it rests, after a person moved something: not at every step, nor on arrival. */
function readOut(lesson) {
  const now = lesson.querySelector('[data-now]');
  if (!now) return;
  const said = document.createElement('p');
  said.className = 'sr-only';
  said.setAttribute('aria-live', 'polite');
  now.after(said);
  let acted = false;
  let timer = 0;
  for (const type of ['input', 'click']) lesson.addEventListener(type, () => (acted = true), { capture: true });
  new MutationObserver(() => {
    clearTimeout(timer);
    if (!acted) return;
    timer = setTimeout(() => {
      said.textContent = now.textContent;
      timer = setTimeout(() => said.replaceChildren(), 7000); // the page would hold the sentence twice
    }, 600);
  }).observe(now, { childList: true });
}
