// Starts each lesson when it comes near the window: its script and its data load then, not before.
// A lesson that cannot run keeps its words and its still picture, says so, and tries again when it
// next comes near.
import { startBays } from '../bays.js';
import { readOut } from './words.js';

// Concepts and References have pages of their own now; their old addresses lead there. Without a script
// the anchors land on the links to them, in the page's last part.
const moved = { '#concepts': 'terms/', '#references': 'references/' }[location.hash];
if (moved) location.replace(new URL(moved, location.href.split('#')[0]));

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
