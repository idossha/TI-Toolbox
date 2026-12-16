// Starts each lesson when it comes near the window: its script and its data load then, not before.
// A lesson that cannot run keeps its words and its still picture.
const near = new IntersectionObserver(
  (entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      near.unobserve(target);
      import(`./${target.dataset.lesson}.js`)
        .then((lesson) => lesson.start(target))
        .then(() => target.classList.add('is-live'))
        .catch((error) => console.warn(`The lesson "${target.id}" stays a still picture.`, error));
    }
  },
  { rootMargin: '60% 0px' }
);
document.querySelectorAll('[data-lesson]').forEach((lesson) => near.observe(lesson));
