// One head in five steps: the picture follows the step whose text stands nearest the middle of the
// window. On a phone, and where motion is reduced, the steps are buttons only.
export function startStory(root) {
  const steps = [...root.querySelectorAll('.story__steps > li')];
  const pictures = [...root.querySelectorAll('.story__pictures img')];
  function show(i) {
    steps.forEach((step, k) => {
      step.classList.toggle('is-on', k === i);
      step.querySelector('button').setAttribute('aria-pressed', String(k === i));
    });
    pictures.forEach((picture, k) => {
      picture.classList.toggle('is-on', k === i);
      picture.setAttribute('aria-hidden', String(k !== i));
    });
  }
  steps.forEach((step, i) => step.querySelector('button').addEventListener('click', () => show(i)));
  root.classList.add('is-live');
  if (matchMedia('(prefers-reduced-motion: reduce), (max-width: 900px)').matches) return;
  let frame = 0;
  const follow = () => {
    frame = 0;
    const middle = innerHeight / 2;
    const far = steps.map((step) => {
      const box = step.getBoundingClientRect();
      return Math.abs((box.top + box.bottom) / 2 - middle);
    });
    show(far.indexOf(Math.min(...far)));
  };
  addEventListener('scroll', () => (frame ||= requestAnimationFrame(follow)), { passive: true });
}
