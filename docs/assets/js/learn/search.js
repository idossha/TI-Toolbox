// Lesson 7: the pipeline diagram's Ex-search film, played once when the lesson comes near and again on
// a press, once most of it is in view. The same bytes under a new address start again from the first frame (as in pipeline.js).
// With reduced motion or Save-Data the last frame stays, as it does without a script.
import { onceSeen } from './play.js';

export function start(root) {
  const img = root.querySelector('img[data-film]');
  const again = root.querySelector('[data-play]');
  let film = null;
  async function play() {
    film ??= fetch(img.dataset.film).then((r) => (r.ok ? r.blob() : null)).catch(() => null);
    const bytes = await film;
    if (!bytes) {
      film = null;
      return;
    }
    if (img.src.startsWith('blob:')) URL.revokeObjectURL(img.src);
    img.src = URL.createObjectURL(bytes);
  }
  again.addEventListener('click', play);
  // The lesson starts as it comes near; the film waits until most of it is in view.
  if (!navigator.connection?.saveData) onceSeen(img, play);
}
