// Small pieces of text the lessons share.

/** "TI" with "max" as a subscript, as the page's words write it. */
export function tiMax() {
  const name = document.createElement('span');
  const sub = document.createElement('sub');
  sub.textContent = 'max';
  name.append('TI', sub);
  return name;
}

/** Writes the top of the color range a picture is painted with beside its scale, if it has one. */
export function scaleTop(root, range) {
  const top = root.querySelector('[data-top]');
  if (top) top.textContent = range[1].toFixed(2);
}

/** Reads a lesson's sentence out once it rests, after a person moved something: not at every step, nor on arrival. */
export function readOut(lesson) {
  const now = lesson.querySelector('[data-now]');
  if (!now) return;
  const said = document.createElement('p');
  said.className = 'sr-only';
  said.setAttribute('aria-live', 'polite');
  now.after(said);
  let acted = false;
  let timer = 0;
  for (const type of ['input', 'click', 'keydown', 'pointerdown']) lesson.addEventListener(type, () => (acted = true), { capture: true });
  new MutationObserver(() => {
    clearTimeout(timer);
    if (!acted) return;
    timer = setTimeout(() => {
      said.textContent = now.textContent;
      timer = setTimeout(() => said.replaceChildren(), 7000); // the page would hold the sentence twice
    }, 600);
  }).observe(now, { childList: true, characterData: true, subtree: true });
}
