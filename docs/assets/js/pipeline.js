// The pipeline diagram (_includes/pipeline.html): choosing a part shows what it does, what goes in
// and what comes out, and lights the lines that lead to it and away from it.
const REST = 90; // ms that a mouse has to rest on a part: on its way to a link it chooses nothing

for (const root of document.querySelectorAll('[data-pipeline]')) {
  const parts = [...root.querySelectorAll('[data-part]')];
  const details = [...root.querySelectorAll('[data-detail]')];
  const lines = [...root.querySelectorAll('[data-line]')];

  function choose(part) {
    const lit = part.dataset.lines.split(' ');
    parts.forEach((p) => p.setAttribute('aria-pressed', String(p === part)));
    details.forEach((d) => d.classList.toggle('is-on', d.dataset.detail === part.dataset.part));
    lines.forEach((line) => line.classList.toggle('is-on', lit.includes(line.dataset.line)));
  }

  let rest = 0;
  for (const part of parts) {
    part.addEventListener('click', () => choose(part));
    part.addEventListener('focus', () => choose(part));
    part.addEventListener('pointermove', (e) => {
      clearTimeout(rest);
      if (e.pointerType === 'mouse') rest = setTimeout(choose, REST, part);
    });
    part.addEventListener('pointerleave', () => clearTimeout(rest));
  }
  choose(parts.find((p) => p.getAttribute('aria-pressed') === 'true'));
}
