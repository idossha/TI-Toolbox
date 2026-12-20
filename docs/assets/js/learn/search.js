// Lesson 7: the pipeline diagram's films of the two searches, one at a time: played once when the lesson
// comes near, and again on a press or when the other search is chosen, once most of it is in view. The same bytes under a new address start again from the first frame (as in pipeline.js).
// With reduced motion or Save-Data the last frame stays, as it does without a script.
import { onceSeen } from './play.js';

export function start(root) {
  const img = root.querySelector('img[data-film]');
  const again = root.querySelector('[data-play]');
  const films = {};
  async function play() {
    const url = img.dataset.film;
    films[url] ??= fetch(url).then((r) => (r.ok ? r.blob() : null)).catch(() => null);
    const bytes = await films[url];
    if (!bytes) delete films[url];
    if (!bytes || url !== img.dataset.film) return; // the other search was chosen meanwhile
    if (img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
    img.src = URL.createObjectURL(bytes);
  }
  again.addEventListener('click', play);
  const quiet = matchMedia('(prefers-reduced-motion: reduce)').matches || navigator.connection?.saveData;
  for (const input of root.querySelectorAll('input[name="search"]')) {
    input.addEventListener('change', () => {
      const { film, end, alt, caption } = input.dataset;
      if (img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
      Object.assign(img, { src: end, alt });
      img.dataset.film = film;
      root.querySelector('[data-caption]').textContent = caption;
      if (!quiet) play();
    });
  }
  // The lesson starts as it comes near; the film waits until most of it is in view.
  if (!navigator.connection?.saveData) onceSeen(img, play);
}
