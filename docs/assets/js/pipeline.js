// The pipeline diagram (_includes/pipeline.html, _data/pipeline.yml). Choosing a step plays it once:
// what goes in lights and travels to the step, then what comes out travels away from it, and the
// panel's picture turns from the input into the output. It ends still, with both lit and marked.
// Choosing data plays the same way: out of the step that makes it, then into the steps that take it.
// Choosing a form of a route (DWI, tensors, tracts) lights the whole route.
const REST = 90; // ms that a mouse has to rest on a part: on its way to a link it chooses nothing
const TRAVEL = 450; // ms a dot takes along a line
const OUT = 650; // ms after the start that the outputs follow the inputs
const NS = 'http://www.w3.org/2000/svg';
const calm = matchMedia('(prefers-reduced-motion: reduce)');

for (const root of document.querySelectorAll('[data-pipeline]')) {
  const { data, steps, lines, quiet } = JSON.parse(root.querySelector('script[type="application/json"]').textContent);
  const chart = root.querySelector('.pipeline__chart');
  const svg = chart.querySelector('svg');
  const parts = [...root.querySelectorAll('[data-part]')];
  const details = [...root.querySelectorAll('[data-detail]')];
  const said = root.querySelector('.pipeline__said');
  const stepOf = new Map(steps.map((s) => [s.id, s]));
  const routeOf = new Map(data.flatMap((d) => (d.forms || []).filter((f) => f.route).map((f) => [`${d.id}.${f.id}`, f.route])));

  // The items of a step, one per form (or one for data taken whole), each with the line it travels on
  // and whether it goes into the step or comes out of it.
  const items = (step, dir) => Object.entries(step[dir] || {}).flatMap(([node, forms]) =>
    (forms.length ? forms : [null]).map((f) => {
      const form = f && f.replace('?', ''), optional = !!f && f.endsWith('?');
      const own = form && (dir === 'in' ? `${node}.${form}>${step.id}` : `${step.id}>${node}.${form}`);
      return { step: step.id, dir, node, form, optional, line: own && own in lines ? own : dir === 'in' ? `${node}>${step.id}` : `${step.id}>${node}` };
    }));

  /** Whether an item belongs to this data, or to this form of it ("head.tensors"). */
  const belongs = (id) => {
    const [node, form] = id.split('.');
    return (i) => i.node === node && (!form || !i.form || i.form === form);
  };

  // What a choice lights: the lines toward the chosen part (`in`), then away from it (`out`).
  function lit(id) {
    const step = stepOf.get(id);
    // A step lights what it needs; what is optional is only named in its panel.
    if (step) return { in: items(step, 'in').filter((i) => !i.optional), out: items(step, 'out').filter((i) => !i.optional) };
    const route = routeOf.get(id);
    const ids = route ? [...routeOf].filter(([, r]) => r === route).map(([k]) => k) : [id];
    const found = { in: [], out: [] };
    for (const one of ids) {
      for (const s of steps) {
        found.in.push(...items(s, 'out').filter(belongs(one))); // its maker: toward the data
        found.out.push(...items(s, 'in').filter(belongs(one))); // its users: away from it
      }
    }
    return found;
  }

  // Lines are drawn in px from the data's points, again whenever the chart changes size. A y in the
  // data is in px of a 16 px root, as the boxes' places are (rem / 16, _includes/pipeline.html): in a
  // large window, where the root grows (_base.scss), it grows with them.
  const groups = new Map();
  let rem = 16;
  function edge(ref, axis) {
    if (typeof ref === 'number') return axis === 'x' ? (ref / 100) * chart.clientWidth : (ref * rem) / 16;
    const cut = ref.lastIndexOf('.');
    const id = ref.slice(0, cut), side = ref.slice(cut + 1);
    const part = chart.querySelector(`[data-part="${id}"]`);
    const whole = ['t', 'b', 'cx'].includes(side) && chart.querySelector(`[data-node="${id}"]`);
    const r = (whole || part).getBoundingClientRect(), c = chart.getBoundingClientRect();
    const gap = part.classList.contains('pipeline__step') ? 1 : 5;
    return { l: r.left - c.left - gap, r: r.right - c.left + gap, cx: (r.left + r.right) / 2 - c.left,
      t: r.top - c.top - gap, b: r.bottom - c.top + gap, cy: (r.top + r.bottom) / 2 - c.top }[side];
  }
  function draw() {
    rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
    for (const [key, spec] of Object.entries(lines)) {
      let g = groups.get(key);
      if (!g) {
        g = document.createElementNS(NS, 'g');
        g.dataset.line = key;
        g.append(document.createElementNS(NS, 'polyline'), document.createElementNS(NS, 'path'));
        if (quiet.includes(key) || key.split('>').some((end) => routeOf.has(end))) g.classList.add('is-quiet');
        groups.set(key, g);
        svg.append(g);
      }
      const pts = spec.map(([x, y]) => [edge(x, 'x'), edge(y, 'y')]);
      g.points = pts;
      g.firstChild.setAttribute('points', pts.map((p) => p.join(',')).join(' '));
      const [[x0, y0], [x1, y1]] = pts.slice(-2), a = Math.atan2(y1 - y0, x1 - x0) * (180 / Math.PI);
      g.lastChild.setAttribute('d', 'M0 0L-8 -4.5V4.5z');
      g.lastChild.setAttribute('transform', `translate(${x1} ${y1}) rotate(${a})`);
    }
  }

  // A dot travels once along a line, in the direction it points.
  function travel(g) {
    const pts = g.points, lens = pts.slice(1).map((p, i) => Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]));
    const total = lens.reduce((a, b) => a + b, 0);
    let run = 0;
    const frames = pts.map((p, i) => {
      if (i) run += lens[i - 1];
      return { transform: `translate(${p[0]}px, ${p[1]}px)`, offset: total ? run / total : i / (pts.length - 1) };
    });
    const dot = document.createElementNS(NS, 'circle');
    dot.setAttribute('r', '3.5');
    dot.classList.add('pipeline__dot');
    svg.append(dot);
    dot.animate(frames, { duration: TRAVEL, easing: 'ease-in-out' }).finished.then(() => dot.remove(), () => dot.remove());
  }

  let chosen = null, timer = 0;
  // A film (the two searches) is fetched when its step is chosen. The same bytes under a new address
  // start again from the first frame; a film plays once and stops on its last, which is also what
  // stands there with reduced motion and when it cannot be fetched (the next time it is asked for again).
  const films = new Map();
  const filmOf = (detail) => (calm.matches ? null : detail.querySelector('img[data-film]'));
  async function fetched(img) {
    if (!films.has(img)) films.set(img, fetch(img.dataset.film).then((r) => (r.ok ? r.blob() : null)).catch(() => null));
    const film = await films.get(img);
    if (!film) films.delete(img);
    return film;
  }
  let turn = 0;
  async function show(detail, dir) {
    const mine = ++turn, img = dir === 'out' ? filmOf(detail) : null, film = img && (await fetched(img));
    if (mine !== turn) return; // something else was chosen meanwhile
    if (film) {
      URL.revokeObjectURL(img.src);
      img.src = URL.createObjectURL(film);
      await img.decode().catch(() => {});
      if (mine !== turn) return;
    }
    detail.querySelectorAll('[data-show]').forEach((e) => {
      if (e.tagName === 'IMG') e.classList.toggle('is-shown', e.dataset.show === dir);
      else e.setAttribute('aria-pressed', String(e.dataset.show === dir));
    });
  }
  // The far end of each line wears the item's word, always seen from the step: "in" for what goes
  // into it, "out" for what comes out. A route's other lines light without one, and with them the
  // names of its forms: the tensors and the tracts that a DWI becomes.
  function light(list, move) {
    const step = stepOf.has(chosen), route = routeOf.has(chosen), mine = belongs(chosen);
    for (const i of list) {
      const g = groups.get(i.line);
      g.classList.add('is-on');
      svg.append(g); // a lit line lies above the unlit lines that share its way
      if (move) travel(g);
      if (step || mine(i)) {
        const end = chart.querySelector(step ? `[data-node="${i.node}"]` : `[data-part="${i.step}"]`);
        end.dataset.mark = end.querySelector('.pipeline__mark').textContent = i.dir;
      }
      if ((step || route) && i.form) chart.querySelector(`[data-part="${i.node}.${i.form}"]`).classList.add('is-lit');
    }
  }

  // The strip of the home page follows the step; for data, the last step that makes it (a montage is
  // saved by hand or by a search), and for a scan, which no step makes, the first that takes it.
  const strips = [...document.querySelectorAll('[data-pipeline-strip] [data-strip]')];
  function follow(id) {
    const node = id.split('.')[0];
    const step = stepOf.get(id) || steps.filter((s) => node in (s.out || {})).at(-1) || steps.find((s) => node in (s.in || {}));
    strips.forEach((s) => s.classList.toggle('is-on', s.dataset.strip === step.id));
  }

  function choose(part, play = true) {
    const id = part.dataset.part;
    if (id === chosen) return;
    chosen = id;
    follow(id);
    clearTimeout(timer);
    svg.querySelectorAll('.pipeline__dot').forEach((d) => d.remove());
    parts.forEach((p) => p.setAttribute('aria-pressed', String(p === part)));
    const detail = details.find((d) => d.dataset.detail === id);
    details.forEach((d) => d.classList.toggle('is-on', d === detail));
    root.querySelectorAll('[data-hand]').forEach((h) => h.getAnimations({ subtree: true }).forEach((a) => a.cancel()));
    groups.forEach((g) => g.classList.remove('is-on'));
    chart.querySelectorAll('[data-mark]').forEach((n) => { delete n.dataset.mark; n.querySelector('.pipeline__mark').textContent = ''; });
    chart.querySelectorAll('.is-lit').forEach((f) => f.classList.remove('is-lit'));
    if (play) said.textContent = [...detail.querySelectorAll('.pipeline__row')].map((r) => r.textContent.replace(/\s+/g, ' ').trim()).join('. ');
    const { in: ins, out: outs } = lit(id);
    if (calm.matches || !play) {
      light([...ins, ...outs], false);
      show(detail, 'out');
      return;
    }
    light(ins, true);
    show(detail, 'in');
    if (filmOf(detail)) fetched(filmOf(detail));
    const hand = handOf(detail);
    timer = setTimeout(() => { light(outs, true); show(detail, 'out'); }, hand ? tap(hand) : OUT);
  }

  // By hand: a hand comes in, taps each electrode of the montage on the cap, which lights in its pair's
  // colour, and leaves; then the montage shows. Returns when, in ms, the montage should show.
  const handOf = (detail) => (calm.matches ? null : detail.querySelector('[data-hand]'));
  const MOVE = 520, TAP = 260;
  function tap(hand) {
    hand.getAnimations({ subtree: true }).forEach((a) => a.cancel());
    const finger = hand.querySelector('g'), rings = [...hand.querySelectorAll('circle')];
    const at = (c, k = 2.2) => `translate(${c.getAttribute('cx')}px, ${c.getAttribute('cy')}px) scale(${k})`;
    const end = 200 + rings.length * (MOVE + TAP) + 300;
    const frames = [{ transform: 'translate(660px, 700px) scale(2.2)', offset: 0 }];
    let t = 200;
    rings.forEach((ring) => {
      t += MOVE;
      frames.push({ transform: at(ring), offset: t / end, easing: 'ease-out' });
      frames.push({ transform: at(ring, 1.9), offset: (t + TAP / 2) / end, easing: 'ease-in-out' });
      frames.push({ transform: at(ring), offset: (t + TAP) / end, easing: 'ease-in-out' });
      ring.animate([{ opacity: 0, transform: 'scale(1.8)' }, { opacity: 1, transform: 'scale(1)' }],
        { delay: t + TAP / 2, duration: 220, easing: 'ease-out', fill: 'forwards' });
      t += TAP;
    });
    frames.push({ transform: 'translate(700px, 640px) scale(2.2)', offset: 1 });
    finger.animate(frames, { duration: end, easing: 'ease-in-out', fill: 'forwards' });
    hand.animate([{ opacity: 1 }, { opacity: 1, offset: 0.9 }, { opacity: 0 }], { duration: end + 350 })
      .finished.then(() => [finger, ...rings].forEach((e) => e.getAnimations().forEach((a) => a.cancel())), () => {});
    return end;
  }

  // The In and Out rows show their picture again, to flip between before and after.
  root.querySelectorAll('button.pipeline__row').forEach((row) =>
    row.addEventListener('click', () => show(row.closest('[data-detail]'), row.dataset.show)));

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
  draw();
  new ResizeObserver(draw).observe(chart);
  document.fonts?.ready.then(draw);
  const start = parts.find((p) => p.getAttribute('aria-pressed') === 'true');
  choose(start, false);
}
