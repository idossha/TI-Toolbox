// The flat cap: every electrode of the net on a disc, nose up, as buttons of one toolbar (one tab stop, arrow keys
// between neighbours). It draws what it is told and reports picks; what a pick means is slots.js's.
const SIZE = 100; // the unit disc's radius in the picture's units

export function createCapMap(svg, electrodes, onPick) {
  const at = electrodes.map(({ map: [u, v] }) => [u * SIZE, -v * SIZE]);
  const apart = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  let nearest = Infinity;
  at.forEach((a, i) => at.slice(i + 1).forEach((b) => { nearest = Math.min(nearest, apart(a, b)); }));
  const r = nearest * 0.48;
  svg.style.setProperty('--r', r);
  const head = Math.max(...at.map((a) => apart(a, [0, 0]))) + r + 2;
  svg.setAttribute('viewBox', `${-head - 8} ${-head - 12} ${2 * head + 16} ${2 * head + 16}`);
  svg.innerHTML = `<path class="cap__head" d="M-11 ${-head + 1}L0 ${-head - 10}L11 ${-head + 1}M${-head} -14q-8 14 0 28M${head} -14q8 14 0 28"/><circle class="cap__head" r="${head}"/>`
    + at.map(([x, y]) => `<g class="cap__site" role="button" tabindex="-1" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><circle r="${r.toFixed(2)}"/><text dy="0.35em"></text></g>`).join('');
  const sites = [...svg.querySelectorAll('.cap__site')];
  electrodes.forEach((e, i) => {
    sites[i].lastChild.textContent = e.name;
    sites[i].lastChild.style.setProperty('--r', r * Math.min(1, 3.3 / e.name.length)); // four letters stay in the circle
  });

  let focus = Math.max(0, electrodes.findIndex((e) => e.name === 'Cz'));
  sites[focus].tabIndex = 0;
  function rove(i) {
    sites[focus].tabIndex = -1;
    focus = i;
    sites[i].tabIndex = 0;
  }
  // A press counts for the nearest electrode, so that a fingertip need not hit a small circle.
  svg.addEventListener('click', (e) => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.getScreenCTM().inverse());
    const d = at.map((a) => apart(a, [p.x, p.y]));
    const i = d.indexOf(Math.min(...d));
    if (d[i] > 1.6 * r) return;
    rove(i);
    onPick(electrodes[i].name);
  });
  svg.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onPick(electrodes[focus].name);
      return;
    }
    const to = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!to) return;
    e.preventDefault();
    let best = -1, least = Infinity;
    at.forEach(([x, y], i) => {
      const [dx, dy] = [x - at[focus][0], y - at[focus][1]];
      const along = dx * to[0] + dy * to[1], aside = Math.abs(dx * to[1]) + Math.abs(dy * to[0]);
      if (along > 1 && along + 2 * aside < least) [best, least] = [i, along + 2 * aside];
    });
    if (best < 0) return;
    rove(best);
    sites[best].focus();
  });

  return {
    /** `slots`: the electrode of E1+, E1-, E2+, E2- ('' for none); `names` what each slot is called. */
    show(slots, names) {
      sites.forEach((site, i) => {
        const slot = slots.indexOf(electrodes[i].name);
        if (slot < 0) delete site.dataset.pole; else site.dataset.pole = slot;
        site.setAttribute('aria-pressed', String(slot >= 0));
        site.setAttribute('aria-label', electrodes[i].name + (slot < 0 ? '' : `, ${names[slot]}`));
      });
    },
  };
}
