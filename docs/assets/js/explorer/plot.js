// The plot of every montage, strength in a region against focality, in the classes of the home page's search
// (home/search.js, home/_search.scss). It draws counted cells, not montages, so their number does not matter.
//   p = createPlot(root, { onPick })      root: the page's [data-cloud]; onPick(montage number, its strength, its focality)
//   p.show(picture)      of cloud.js, again as it grows: drawn once a frame
//   p.say(words)         instead of a picture; p.wait() keeps the old one, faint
//   p.ring(strength, focality), p.ring(null)
const REACH = 20; // px, as in home/search.js
const LOW = [66, 98, 178], HIGH = [232, 238, 255]; // one montage, and the most in a cell, on --stage

/** Round numbers inside [lo, hi], five at most. */
export function ticks([lo, hi]) {
  const step = [1, 2, 5].flatMap((n) => [-4, -3, -2, -1, 0, 1].map((e) => n * 10 ** e)).sort((a, b) => a - b).find((s) => (hi - lo) / s <= 5);
  const out = [];
  for (let i = Math.ceil(lo / step); i * step <= hi; i++) out.push(Number((i * step).toPrecision(6)));
  return out;
}

/** The nearest cell with a montage in it, at most REACH px from a point, as its index; or null. */
export function nearest({ width: columns, height: rows, counts }, px, py, across, up) {
  const [w, h] = [across / columns, up / rows], [cx, cy] = [px / w - 0.5, (up - py) / h - 0.5];
  let best = null, least = REACH ** 2;
  for (let r = Math.max(0, Math.ceil(cy - REACH / h)); r <= Math.min(rows - 1, cy + REACH / h); r++) {
    for (let c = Math.max(0, Math.ceil(cx - REACH / w)); c <= Math.min(columns - 1, cx + REACH / w); c++) {
      if (!counts[r * columns + c]) continue;
      const d = ((c - cx) * w) ** 2 + ((r - cy) * h) ** 2;
      if (d <= least) [least, best] = [d, r * columns + c];
    }
  }
  return best;
}

export function createPlot(root, { onPick }) {
  const $ = (name) => root.querySelector(`[data-${name}]`);
  const area = $('dots'), canvas = area.querySelector('canvas'), ring = area.querySelector('.search__ring'), choice = $('best'), sheet = document.createElement('canvas');
  let picture = null, mine = null, frame = 0;

  const axes = () => ({ x: picture.axes.strength, y: picture.axes.focality });
  const share = (x, y) => [(x - axes().x[0]) / (axes().x[1] - axes().x[0]), (y - axes().y[0]) / (axes().y[1] - axes().y[0])];
  const inside = (v) => Math.max(0, Math.min(1, v));
  function draw() {
    frame = 0;
    const [w, h] = [canvas.clientWidth, canvas.clientHeight].map((n) => Math.round(n * Math.min(devicePixelRatio || 1, 2)));
    if (!picture || !w || !h) return;
    [canvas.width, canvas.height] = [w, h];
    const { width: columns, height: rows, counts } = picture;
    // Cells at least as large as the screen's pixels, so that a single montage stays a visible dot; all of one size, or lines show.
    const [wide, high] = [Math.ceil(columns / w), Math.ceil(rows / h)], [cols, lines] = [Math.ceil(columns / wide), Math.ceil(rows / high)], seen = new Float32Array(cols * lines);
    let most = 1;
    for (let r = 0, i = 0; r < rows; r++) {
      const line = (lines - 1 - Math.floor(r / high)) * cols;
      for (let c = 0; c < columns; c++, i++) if (counts[i]) { const n = (seen[line + Math.floor(c / wide)] += counts[i]); if (n > most) most = n; }
    }
    [sheet.width, sheet.height] = [cols, lines];
    const pen = sheet.getContext('2d'), image = pen.createImageData(cols, lines), top = Math.log1p(most);
    seen.forEach((n, i) => {
      if (!n) return;
      const t = Math.log1p(n) / top;
      image.data.set([...LOW.map((v, k) => v + t * (HIGH[k] - v)), 255], 4 * i);
    });
    pen.putImageData(image, 0, 0);
    const to = canvas.getContext('2d');
    to.imageSmoothingEnabled = false;
    to.drawImage(sheet, 0, h - (lines * high * h) / rows, (cols * wide * w) / columns, (lines * high * h) / rows);
    area.querySelectorAll('.plot__tick').forEach((t) => t.remove());
    for (const [name, k] of [['x', 0], ['y', 1]]) for (const v of ticks(axes()[name])) {
      const t = Object.assign(document.createElement('span'), { className: 'plot__tick', textContent: v });
      t.dataset[name] = v;
      t.style[k ? 'bottom' : 'left'] = `${100 * share(v, v)[k]}%`;
      area.append(t);
    }
    circle();
  }
  function circle() {
    ring.hidden = !mine || !picture;
    // The choice stands only as long as its montage does.
    const { strength, focality } = picture?.[choice.value] ?? {};
    if (choice.value && (ring.hidden || strength !== mine[0] || focality !== mine[1])) choice.value = '';
    if (ring.hidden) return;
    const [x, y] = share(...mine).map(inside);
    ring.style.left = `${100 * x}%`;
    ring.style.top = `${100 * (1 - y)}%`;
  }
  const under = (e) => {
    if (!picture || root.dataset.state) return null;
    const box = canvas.getBoundingClientRect();
    return nearest(picture, e.clientX - box.left, e.clientY - box.top, box.width, box.height);
  };
  canvas.addEventListener('pointermove', (e) => { canvas.style.cursor = under(e) === null ? 'default' : 'pointer'; });
  canvas.addEventListener('click', (e) => {
    const cell = under(e);
    if (cell === null) return;
    const { width, height, montages } = picture, { x, y } = axes();
    onPick(montages[cell], x[0] + (((cell % width) + 0.5) / width) * (x[1] - x[0]), y[0] + ((Math.floor(cell / width) + 0.5) / height) * (y[1] - y[0]));
  });
  choice.addEventListener('change', () => { const { montage, strength, focality } = picture[choice.value]; onPick(montage, strength, focality); });
  new ResizeObserver(() => { frame ||= requestAnimationFrame(draw); }).observe(canvas);

  return {
    show(next) {
      picture = next;
      delete root.dataset.state;
      const whole = picture.done >= picture.count;
      $('progress').textContent = whole ? `${picture.count.toLocaleString('en', { notation: 'compact', maximumFractionDigits: 1 })} montages` : `${Math.floor((100 * picture.done) / picture.count)}%`;
      $('progress').classList.toggle('is-whole', whole);
      choice.disabled = !whole; // the best of all is known only then
      frame ||= requestAnimationFrame(draw);
    },
    say(words, ...more) {
      picture = null;
      root.dataset.state = 'words';
      $('words').replaceChildren(words, ...more);
      $('progress').textContent = '';
      choice.disabled = true;
      circle();
    },
    wait() {
      if (!picture) return this.say('Scoring\u2026');
      root.dataset.state = 'waiting';
      $('progress').textContent = '';
      choice.disabled = true;
    },
    ring(strength, focality) { mine = strength === null ? null : [strength, focality]; circle(); },
  };
}
