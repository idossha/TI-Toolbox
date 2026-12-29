// Headless check of the page as a visitor uses it: sizes, themes, keyboard, sliders, failures. No window opens.
//   PLAYWRIGHT=<its package folder> HOST=http://127.0.0.1:4020/ [PAGE=learn/montage/] [ENGINE=webkit] node check.mjs [folder for screenshots]
// SIZES is a list of windows, [] for none. GPU=1 draws with the machine's graphics in Chromium, not in software.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
const pw = createRequire(import.meta.url)(process.env.PLAYWRIGHT);
const HOST = process.env.HOST, URL_ = HOST + (process.env.PAGE ?? ''), shots = process.argv[2], engine = process.env.ENGINE || 'chromium';
const launched = await pw[engine].launch({ headless: true, ...(engine === 'chromium' ? process.env.GPU ? { channel: 'chromium' } : { args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] } : {}) });
// The header's star count comes from GitHub, which refuses after some runs: answered here.
const browser = {
  close: () => launched.close(),
  async newPage(options) {
    const page = await launched.newPage(options);
    await page.route('https://api.github.com/**', (r) => r.fulfill({ json: {}, headers: { 'access-control-allow-origin': '*' } }));
    return page;
  },
};
const HEADS = await fetch(HOST + 'assets/explorer/heads.json').then((a) => a.json());
const text = (page, name) => page.locator(`[data-${name}]`).first().innerText();
// The picture as the visitor sees it: a fingerprint, and pixels by CSS position.
const shot = async (page) => (await page.locator('[data-view]').screenshot({ style: '.explorer__stage { border-radius: 0 } .explorer__axes { display: none }' })).toString('base64');
const colours = (page, png, points) => page.evaluate(async ([data, at]) => {
  const im = await createImageBitmap(await (await fetch('data:image/png;base64,' + data)).blob());
  const c = new OffscreenCanvas(im.width, im.height).getContext('2d', { willReadFrequently: true });
  c.drawImage(im, 0, 0);
  return at.map(([x, y]) => [...c.getImageData(Math.min(im.width - 1, x * im.width), Math.min(im.height - 1, y * im.height), 1, 1).data.slice(0, 3)].join());
}, [png, points]);
const drag = (page, name, value) => page.locator(name).evaluate((e, v) => { e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }, value);
/** One picture: text over the canvas may be smoothed a few levels differently from one frame to the next, and drawn in software
 *  the see-through tissues, which come out in pieces there, vary in four pixels. */
const same = async (page, a, b) => a === b || await page.evaluate(async (two) => {
  const [p, q] = await Promise.all(two.map(async (data) => { const im = await createImageBitmap(await (await fetch('data:image/png;base64,' + data)).blob()), c = new OffscreenCanvas(im.width, im.height).getContext('2d', { willReadFrequently: true }); c.drawImage(im, 0, 0); return c.getImageData(0, 0, im.width, im.height).data; }));
  let most = 0, n = 0;
  for (let i = 0; i < p.length; i++) { const d = Math.abs(p[i] - q[i]); if (d) n++; if (d > most) most = d; }
  if (most > 8 || n > 300 || p.length !== q.length) console.log(`differs by up to ${most} in ${n} values, ${p.length} and ${q.length}`);
  return p.length === q.length && n <= (most <= 8 ? 300 : 16);
}, [a, b]);
/** Waits until two pictures in a row are the same, so that a late field cannot pass for the last one. */
async function still(page) {
  for (let last = '', i = 0; i < 40; i++) { const now = await shot(page); if (now === last || (i > 8 && (await same(page, now, last)))) return now; last = now; await page.waitForTimeout(250); }
  throw new Error('the picture never came to rest');
}
const frames = (page) => page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
const settled = async (page) => { await page.waitForFunction(() => document.querySelector('[data-ti]')?.textContent.includes('V/m')); await page.waitForTimeout(150); };

const chooseAtlas = async (page, id) => { await page.selectOption('[data-atlases]', id); await page.waitForFunction(() => document.querySelector('[data-mean]').offsetParent && !document.querySelector('[data-regions]').disabled); };
/** What does not fit: scroll of the page or a part, parts over each other, text cut off. */
const layout = () => {
  const out = [], html = document.documentElement, pinned = innerWidth >= 900 || (innerWidth >= 700 && innerHeight >= 900);
  if (html.scrollWidth > innerWidth) out.push('sideways scroll ' + html.scrollWidth + ' ' + [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > innerWidth + 1).slice(0, 3).map((e) => e.outerHTML.slice(0, 60)));
  if (pinned && html.scrollHeight > innerHeight) out.push('scroll ' + (html.scrollHeight - innerHeight));
  const box = (s) => [...document.querySelectorAll(s)].filter((e) => e.offsetParent || e.tagName === 'svg').map((e) => [s, e.getBoundingClientRect(), e]);
  const over = (a, b, by) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > by && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > by;
  for (const [s, a] of [...box('.explorer__buttons button'), ...box('[data-status]')]) for (const [, b, e] of box('.cap__site')) if (over(a, b, 0)) out.push(`${s} over ${e.textContent}`);
  const parts = ['.page__title', '[data-status]', '.explorer__buttons', '.cap', '.explorer__pairs > *', '.explorer__views > *', '.explorer__view', '.explorer__side > *'].flatMap(box);
  parts.forEach(([s, a, e], i) => {
    if (a.left < 0 || a.right > innerWidth || (pinned && a.bottom > innerHeight - 4)) out.push(`${s} ${e.className} leaves the window: ${a.right} ${a.bottom}`);
    for (const [t, b] of parts.slice(i + 1)) if (over(a, b, 1) && !(t === '.cap' && /buttons|status/.test(s))) out.push(`${s} over ${t}`);
  });
  for (const e of document.querySelectorAll('.lab :is(button, dd, dt, .lab__value, .scale span, [data-status], .lab__segment)')) if (!e.classList.contains('sr-only') && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline') out.push('cut off: ' + e.outerHTML.slice(0, 80));
  const pane3 = document.querySelector('.explorer__marks > :last-child')?.getBoundingClientRect(), axes = document.querySelector('.explorer__axes')?.getBoundingClientRect();
  for (const [, a, e] of box('.explorer__turn button')) if (a.top < pane3.top || a.bottom > pane3.bottom || over(a, axes, -8)) out.push('turn button ' + e.title);
  for (const e of document.querySelectorAll('.lab, .lab div')) if (/auto|scroll/.test(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight) out.push('scrolls inside: ' + e.className);
  if (box('[data-cloud]').length) {
    const stage = document.querySelector('.explorer__stage').getBoundingClientRect(), view = document.querySelector('[data-view]').getBoundingClientRect(), [[, plot]] = box('[data-cloud]'), area = document.querySelector('[data-dots]').getBoundingClientRect(), all = box('[data-cloud] :is(button, select, .plot__tick, .plot__x, .plot__y, [data-progress].is-whole)').filter(([, , e]) => getComputedStyle(e).visibility !== 'hidden');
    if (plot.right > stage.right + 1 || plot.bottom > stage.bottom + 1 || area.width < 120 || area.height < 90) out.push(`plot ${plot.width}x${plot.height}, dots ${area.width}x${area.height}`);
    if (over(plot, view, 1) && plot.left < view.left + view.width / 2 - 1) out.push('the plot lies on a slice');
    all.forEach(([, a, e], i) => {
      if (a.left < plot.left - 1 || a.right > plot.right + 1 || a.bottom > plot.bottom + 1) out.push('leaves the plot: ' + e.textContent);
      for (const [, b, f] of all.slice(i + 1)) if (over(a, b, 1) && !e.contains(f)) out.push(`${e.textContent} over ${f.textContent}`);
    });
  }
  const c = document.querySelector('[data-view]'), v = c.getBoundingClientRect(), dpr = Math.min(devicePixelRatio, 2);
  if (!c.inert && Math.abs(c.width - v.width * dpr) + Math.abs(c.height - v.height * dpr) > 2) out.push(`canvas ${c.width}x${c.height} in ${v.width}x${v.height}`);
  const cap = document.querySelector('.cap').getBoundingClientRect(), name = document.querySelector('.cap__site text');
  return { out, places: ['.cap', '.explorer__side', '.explorer__view', '.explorer__views', '.page__title'].map((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.width].map(Math.round).join(); }), panes: Math.round((1000 * v.width * v.height) / innerWidth / innerHeight) / 10, cap: Math.round(cap.width), letters: name && +(parseFloat(getComputedStyle(name).fontSize) * cap.width / document.querySelector('.cap').viewBox.baseVal.width).toFixed(1), below: Math.round(cap.bottom) };
};
const scored = (page) => page.waitForFunction(() => document.querySelector('[data-progress].is-whole')?.textContent && !document.querySelector('[data-cloud]').dataset.state, null, { timeout: 60000 });
/** The axis marker against the engine's camera: each end where that direction of the head is on the screen. */
const marker = (page) => page.evaluate(() => {
  const m = document.querySelector('.explorer__axes'), b = m.getBoundingClientRect();
  return Object.fromEntries([...m.querySelectorAll('b')].map((e) => { const r = e.getBoundingClientRect(); return [e.textContent, [((r.x + r.width / 2 - b.x) / b.width) * 2 - 1, 1 - ((r.y + r.height / 2 - b.y) / b.height) * 2, Number(e.style.zIndex)]]; }));
});
const ALL = [[390, 844], [844, 390], [768, 1024], [1024, 600], [1180, 820], [1280, 720], [1288, 626], [1440, 900], [1920, 1080], [2560, 1440], [3840, 2160]];
for (const [width, height] of process.env.SIZES ? JSON.parse(process.env.SIZES) : ALL) for (const colorScheme of ['light', 'dark']) {
  const page = await browser.newPage({ viewport: { width, height }, colorScheme, ...(process.env.TOUCH ? { hasTouch: true, isMobile: true } : {}) });
  const noise = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type()) && !m.location().url.endsWith('heads.json') && !/GPU stall due to ReadPixels/.test(m.text())) noise.push(m.text() + ' ' + m.location().url); });
  page.on('pageerror', (e) => noise.push(String(e)));
  const heavy = [];
  page.on('request', (r) => { if (/assets\/(explorer|vendor)\//.test(r.url()) && !r.url().endsWith('heads.json')) heavy.push(r.url()); });
  await page.goto(URL_);
  await page.waitForSelector('[data-start]:enabled');
  await page.evaluate(() => document.fonts.ready);
  assert.deepEqual(heavy, [], 'nothing heavy before Start');
  if (shots) await page.screenshot({ path: `${shots}/${engine}-${width}-${colorScheme}-start.png` });
  const waiting = await page.evaluate(layout);
  await page.click('[data-start]');
  await settled(page);
  const problems = await page.evaluate(layout);
  assert.deepEqual(waiting.places, problems.places, 'the same layout before Start');
  assert.deepEqual(waiting.out, []);
  // Nothing but one flat colour around the head, in every pane and in the large 3D view.
  const corners = (n) => [...Array(n)].flatMap((_, p) => [0.03, 0.07, 0.1].flatMap((x) => [0.05, 0.12].map((y) => (n === 1 ? [x, y] : [(x + (p % 2)) / 2, (y + (p >> 1)) / 2]))));
  assert.deepEqual([...new Set(await colours(page, await still(page), corners(4)))], ['22,24,28'], 'flat ground, 2x2');
  await chooseAtlas(page, 'cortex');
  await page.selectOption('[data-regions]', '52'); // the longest name
  await page.waitForTimeout(300);
  const full = await page.evaluate(layout);
  console.log(engine, width, height, colorScheme, JSON.stringify({ ...problems, places: undefined }), full.out, noise);
  if (shots) await page.screenshot({ path: `${shots}/${engine}-${width}-${colorScheme}.png`, fullPage: width < 700 });
  if (await page.isVisible('[data-compare]')) for (const kind of ['grid', '3d']) {
    await page.click(`[data-layout="${kind}"]`);
    await page.click('[data-compare]');
    await scored(page);
    await still(page);
    full.out.push(...(await page.evaluate(layout)).out.map((o) => `with the plot, ${kind}: ${o}`));
    if (shots) await page.screenshot({ path: `${shots}/${engine}-${width}-${colorScheme}-plot-${kind}.png`, fullPage: width < 700 });
    await page.click('[data-shut]');
  }
  await page.click('[data-layout="3d"]');
  assert.deepEqual([...new Set(await colours(page, await still(page), corners(1)))], ['22,24,28'], 'flat ground, 3D');
  if (shots) await page.screenshot({ path: `${shots}/${engine}-${width}-${colorScheme}-3d.png`, fullPage: width < 700 });
  assert.deepEqual([...problems.out, ...full.out, ...(await page.evaluate(layout)).out], []);
  assert.deepEqual(noise, []);
  await page.close();
}

// The nearest montage against a plain search over all cells; the axes' numbers.
{
  const { nearest, ticks } = await import(new URL('../assets/js/explorer/plot.js', import.meta.url));
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const [columns, rows, width, height] = [50, 30, 330, 190], counts = Uint32Array.from({ length: columns * rows }, () => (random() < 0.02 ? 1 : 0));
  let found = 0;
  for (let n = 0; n < 500; n++) {
    const [px, py] = [random() * width, random() * height];
    let [best, least] = [null, Infinity];
    counts.forEach((c, i) => { const d = Math.hypot(((i % columns) + 0.5) * (width / columns) - px, height - (Math.floor(i / columns) + 0.5) * (height / rows) - py); if (c && d < least) [best, least] = [i, d]; });
    assert.equal(nearest({ width: columns, height: rows, counts }, px, py, width, height), least <= 20 ? best : null);
    if (least <= 20) found++;
  }
  assert.ok(found > 50 && found < 500, String(found));
  assert.deepEqual([ticks([0, 0.34]), ticks([0, 4.3]), ticks([0, 0.034])], [[0, 0.1, 0.2, 0.3], [0, 1, 2, 3, 4], [0, 0.01, 0.02, 0.03]]);
}
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto(URL_);
await page.waitForSelector('[data-start]:enabled');
await page.focus('[data-start]');
await page.keyboard.press('Enter');
await settled(page);
const numbers = async () => ({ e1: parseFloat(await text(page, 'e1')), e2: await text(page, 'e2'), ti: await text(page, 'ti') });
// Current: linear in its own pair's field, none in the other's; the picture follows, and a fast drag ends on the last value.
const [first, before] = [await still(page), await numbers()];
for (const v of [1.2, 0.4, 1.9, 0.1, 1.5, 0.7, 1.1]) await drag(page, '[data-current="0"]', v);
await drag(page, '[data-current="0"]', 2);
const [fast, after] = [await still(page), await numbers()];
assert.ok(Math.abs(after.e1 - 2 * before.e1) < 0.011, `${before.e1} doubles: ${after.e1}`);
assert.equal(after.e2, before.e2);
assert.ok(fast !== first, 'the picture follows the current');
await drag(page, '[data-current="0"]', 1);
assert.ok(await same(page, await still(page), first), 'and comes back');
await drag(page, '[data-current="0"]', 2);
assert.ok(await same(page, await still(page), fast), 'slow and fast end the same');
assert.equal(await text(page, 'top'), '0.6', 'the scale waits for the release');
await page.locator('[data-current="1"]').focus();
await page.keyboard.press('End');
await settled(page);
assert.notEqual(await text(page, 'top'), '0.6', 'and then holds the new field');
await page.click('[data-quantity="pair1"]');
// Opacity, cut, flip, layout: each changes the picture. The cut and the crosshair are one place.
let last = await still(page);
const changes = async (what) => { const now = await still(page); assert.ok(now !== last, what); last = now; };
for (const t of ['skin', 'skull', 'brain']) { await drag(page, `[data-tissue="${t}"]`, 0.2); await changes(t); }
await page.click('[data-layout="3d"]');
await changes('3D');
for (const c of [0, 1, 2]) {
  await page.click(`[data-cut="${c}"]`);
  await changes('cut ' + c);
  await drag(page, '[data-sweep]', -20);
  await changes('sweep ' + c);
  assert.equal((await text(page, 'position')).split(', ')[c], '−20');
  await page.click('[data-flip]');
  await changes('flip ' + c);
}
const eye = await page.locator('[data-view]').boundingBox();
await page.mouse.move(eye.x + 200, eye.y + 200);
await page.mouse.down();
await page.mouse.move(eye.x + 300, eye.y + 240, { steps: 5 });
await page.mouse.up();
await changes('orbit');
await page.mouse.wheel(0, -200);
await changes('zoom');
// Turning: the marker shows the head's directions as the camera sees them, each button the side it names, and
// "Reset the 3D view" the first view of this cut, with nothing else changed.
const state = async () => [await numbers(), await text(page, 'position'), await text(page, 'sweep-at'), await page.locator('[data-slot] b').allInnerTexts(), await page.locator('[aria-pressed="true"]').allInnerTexts()];
const near = (a, b, why) => assert.ok(a.every((v, k) => Math.abs(v - b[k]) < 0.03), `${why}: ${a} not ${b}`);
const kept = await state(), turnTo = (side) => page.click(`[data-side="${side}"]`);
await turnTo('');
const [home, homeMarks] = [await still(page), await marker(page)];
// On the screen: what is at the right, at the top and in front, for someone who faces that side of the head.
for (const [side, right, top] of [['A', 'L', 'S'], ['P', 'R', 'S'], ['L', 'P', 'S'], ['R', 'A', 'S'], ['S', 'R', 'A'], ['I', null, 'A']]) {
  await turnTo(side);
  await still(page);
  const at = await marker(page);
  assert.equal(Math.max(...Object.values(at).map((v) => v[2])), at[side][2], `${side} in front`);
  near(at[side].slice(0, 2), [0, 0], side);
  near(at[top].slice(0, 2), [0, 1], `${top} up from ${side}`);
  if (right) near(at[right].slice(0, 2), [1, 0], `${right} at the right from ${side}`);
  if (shots) await page.screenshot({ path: `${shots}/${engine}-side-${side}.png` });
}
await turnTo('A');
const box3 = await page.locator('[data-view]').boundingBox();
await page.mouse.move(box3.x + 300, box3.y + 300);
await page.mouse.down();
await page.mouse.move(box3.x + 380, box3.y + 300, { steps: 6 }); // the front follows the hand to the right
await page.mouse.up();
await still(page);
const orbit = await marker(page);
assert.ok(orbit.A[0] > 0.1 && orbit.A[2] > 10 && orbit.L[2] < 10, `after a drag to the right: ${JSON.stringify(orbit)}`);
assert.ok(Math.abs(Math.hypot(orbit.A[0], orbit.L[0], orbit.S[0]) - 1) < 0.05, 'a rotation');
await page.mouse.wheel(0, -300);
await still(page);
assert.deepEqual(await state(), kept, 'turning changes nothing else');
await turnTo('');
assert.ok(await same(page, await still(page), home), 'the 3D view as at first');
assert.deepEqual(await marker(page), homeMarks);
assert.deepEqual(await state(), kept);
await page.focus('[data-side="L"]');
await page.keyboard.press('Enter');
near((await still(page), await marker(page)).L.slice(0, 2), [0, 0], 'by keyboard');
// Another window size keeps the view, sharp.
await page.setViewportSize({ width: 1100, height: 700 });
await still(page);
near((await marker(page)).L.slice(0, 2), [0, 0], 'after a resize');
assert.deepEqual((await page.evaluate(layout)).out, []);
await page.setViewportSize({ width: 1440, height: 900 });
await still(page);
assert.deepEqual((await page.evaluate(layout)).out, []);
await page.click('[data-layout="grid"]');
assert.equal(await page.locator('.explorer__turn').count(), 1);
await page.click('[data-reset]');
await settled(page);
assert.equal(await page.getAttribute('[data-quantity="ti_max"]', 'aria-pressed'), 'true');
// One whole pair is enough to see that pair.
await page.locator('button[data-slot="2"]').focus();
await page.keyboard.press('Delete');
await page.waitForFunction(() => document.querySelector('[data-e1]').textContent.includes('V/m'));
assert.equal(await text(page, 'ti'), '–');
const none = await still(page);
await page.click('[data-quantity="pair1"]');
assert.ok(await still(page) !== none, 'pair 1 alone is drawn');
await page.click('[data-reset]');
await settled(page);
// Keyboard on the cap: focus starts there; a pick replaces E1+, a second press takes it away, no name twice.
await page.focus('.cap__site[tabindex="0"]');
await page.keyboard.press('ArrowLeft');
await page.keyboard.press('Enter');
await settled(page);
const slots = () => page.locator('[data-slot] b').allInnerTexts();
let names = await slots();
assert.equal(new Set(names).size, 4);
assert.notEqual(names[0], 'F7');
await page.keyboard.press('Enter');
assert.equal((await slots())[0], '–');
assert.equal(await text(page, 'ti'), '–');
await page.keyboard.press('Enter');
await settled(page);
await page.locator('button[data-slot="3"]').focus();
await page.keyboard.press('Delete');
assert.equal((await slots())[3], '–');
// The picture's keys and wheel move the crosshair.
await page.click('[data-reset]');
await settled(page);
assert.deepEqual(await slots(), ['F7', 'CP5', 'AF7', 'P3']);
const pos = await text(page, 'position');
const view = page.locator('[data-view]'), pane = await view.boundingBox();
await page.mouse.click(pane.x + pane.width * 0.3, pane.y + pane.height * 0.2); // in the axial slice
const clicked = await text(page, 'position');
assert.notEqual(clicked, pos);
await page.keyboard.press('ArrowRight');
const right = await text(page, 'position');
assert.notEqual(right, clicked);
const y = await page.evaluate(() => scrollY);
await page.mouse.wheel(0, 120);
await page.waitForTimeout(300);
assert.notEqual(await text(page, 'position'), right, 'the wheel changes the slice');
assert.equal(await page.evaluate(() => scrollY), y);
await page.click('[data-clear]');
assert.deepEqual(await slots(), ['–', '–', '–', '–']);
const dragged = async (...a) => { await drag(...a); await frames(page); }; // the numbers follow with the next frame
// Clear, then Reset; no current at all; and back: the picture is the one of the start each time.
await page.click('[data-reset]');
await settled(page);
await page.click('[data-layout="grid"]');
await page.click('[data-cut="2"]');
const begin = await still(page);
await page.click('[data-clear]');
const empty = await still(page);
assert.ok(empty !== begin, 'Clear');
await page.click('[data-reset]');
await settled(page);
assert.ok(await same(page, await still(page), begin), 'Clear and Reset');
for (const i of [0, 1]) await dragged(page, `[data-current="${i}"]`, 0);
assert.match(await text(page, 'ti'), /^0\.00/);
await still(page);
for (const i of [0, 1]) await dragged(page, `[data-current="${i}"]`, 1);
assert.ok(await same(page, await still(page), begin), 'from no current back');
// The picture against the numbers: the scan ends at the scalp, without a dark rim; the brightest place is where the
// field is strongest, and that lies on the left, as the letters say.
const pixels = (png) => page.evaluate(async (data) => {
  const im = await createImageBitmap(await (await fetch('data:image/png;base64,' + data)).blob()), c = new OffscreenCanvas(im.width, im.height).getContext('2d', { willReadFrequently: true });
  c.drawImage(im, 0, 0);
  const { data: d } = c.getImageData(0, 0, im.width, im.height), w = im.width, half = [w >> 1, im.height >> 1];
  let hot = [0, 0, 0];
  const rims = [];
  for (let y = 0; y < half[1]; y++) {
    let dark = 0;
    for (let x = 30; x < half[0]; x++) {
      const [r, g, b] = d.subarray(4 * (y * w + x), 4 * (y * w + x) + 3);
      if (r + g - b > hot[0]) if (r > g + 40) hot = [r + g - b, x, y];
      if (y % 7 || dark < 0 || y < half[1] * 0.3 || y > half[1] * 0.75) continue;
      if (r > 90) { rims.push(dark); dark = -1; } else if (r < 17) dark++;
    }
  }
  return { hot: hot.slice(1), rims, half };
}, png);
const seen = await pixels(begin);
assert.ok(seen.rims.length > 10 && Math.max(...seen.rims) <= 1, `dark rim ${seen.rims}`);
const frame_ = await page.locator('[data-view]').boundingBox();
await page.mouse.click(frame_.x + seen.hot[0], frame_.y + seen.hot[1]);
const [hotX, , hotZ] = (await text(page, 'position')).replaceAll('\u2212', '-').split(', ').map(Number);
assert.ok(hotX < -20 && hotZ === 0 && seen.hot[0] < seen.half[0] / 2, `hot spot at ${hotX}`);
const strongest = await page.evaluate(async () => {
  const f = await (await import(document.documentElement.dataset.baseurl + '/assets/js/explorer/field.js')).openField(document.documentElement.dataset.baseurl + '/assets/explorer/mni152/'), { dims, affine } = f.manifest;
  await Promise.all(['F7', 'CP5', 'AF7', 'P3'].map(f.load));
  const { values } = f.compute({ pairs: [{ plus: 'F7', minus: 'CP5', mA: 1 }, { plus: 'AF7', minus: 'P3', mA: 1 }], quantity: 'ti_max' });
  const size = dims[0] * dims[1], k = Math.round((0 - affine[2][3]) / affine[2][2]);
  return Math.max(...values.subarray(k * size, (k + 1) * size));
});
assert.ok(parseFloat(await text(page, 'ti')) > 0.75 * strongest, `${await text(page, 'ti')} of ${strongest}`);
// The threshold: only the picture changes; at each place the colors are gone where the number shown there is lower.
await page.click('[data-reset]');
await settled(page);
const whole_ = await still(page), all_ = await numbers(), handle = page.locator('[data-threshold]');
assert.equal(await text(page, 'low'), '0.06');
const spots = [];
for (let x = 0.12; x < 0.3; x += 0.03) for (let y = 0.12; y < 0.4; y += 0.05) {
  await page.mouse.click(frame_.x + x * frame_.width, frame_.y + y * frame_.height);
  spots.push([x, y, parseFloat(await text(page, 'ti'))]);
}
await page.mouse.click(frame_.x + 0.02 * frame_.width, frame_.y + 0.02 * frame_.height); // the crosshair out of the way
await handle.focus();
for (let i = 0; i < 14; i++) await page.keyboard.press('ArrowRight');
assert.equal(await text(page, 'low'), '0.20');
assert.equal(await handle.getAttribute('aria-valuetext'), '0.20 volts per meter');
const grips = await page.evaluate(() => { const r = document.querySelector('.explorer__scale .scale__bar').getBoundingClientRect(); return [r.left + (r.width * (0.2 - 0.06)) / 0.54, document.querySelector('[data-low]').getBoundingClientRect().right, r.width]; });
assert.ok(grips[2] > 80 && Math.abs(grips[0] - grips[1]) < 1.5, `the handle's edge at its color: ${grips}`);
const gone = await colours(page, await still(page), spots);
let [hidden, colored] = [0, 0];
spots.forEach(([x, y, v], i) => {
  const [r, g, b] = gone[i].split(',').map(Number), gray = Math.max(r, g, b) - Math.min(r, g, b) < 12;
  if (Number.isNaN(v) || Math.abs(v - 0.2) < 0.04) return; // outside the brain; or between the grid's steps
  assert.equal(gray, v < 0.2, `${v} V/m at ${x.toFixed(2)}, ${y.toFixed(2)}: ${gone[i]}`);
  if (gray) hidden++; else colored++;
});
assert.ok(hidden > 4 && colored > 4, `${hidden} hidden, ${colored} colored`);
console.log('threshold: places without and with color:', hidden, colored);
await page.click('[data-layout="3d"]');
const cutAt = await still(page);
await page.keyboard.press('Tab');
await handle.focus();
await page.keyboard.press('Home');
assert.ok(!(await same(page, await still(page), cutAt)), 'the 3D cut follows too');
assert.equal(await handle.getAttribute('aria-valuetext'), 'nothing hidden');
await page.click('[data-layout="grid"]');
// In V/m, whatever the currents and the scale do; past the scale's end it waits there. Reset takes it off.
await drag(page, '[data-threshold]', 0.3);
await drag(page, '[data-current="0"]', 0.5);
assert.equal(await text(page, 'low'), '0.30');
for (const [i, v] of [[0, 0.2], [1, 0.2]]) await page.locator(`[data-current="${i}"]`).evaluate((e, to) => { e.value = to; e.dispatchEvent(new Event('input')); e.dispatchEvent(new Event('change')); }, v);
await frames(page);
const small = parseFloat(await text(page, 'top'));
assert.ok(small < 0.3 && parseFloat(await text(page, 'low')) === small);
for (const i of [0, 1]) await page.locator(`[data-current="${i}"]`).evaluate((e) => { e.value = 1; e.dispatchEvent(new Event('input')); e.dispatchEvent(new Event('change')); });
await frames(page);
assert.equal(await text(page, 'low'), '0.30');
const grip = await page.locator('[data-low]').boundingBox(), bar = await handle.boundingBox(); // with the hand
await page.mouse.move(grip.x + grip.width / 2, grip.y + 5);
await page.mouse.down();
await page.mouse.move(bar.x - 5, grip.y + 5, { steps: 4 });
await page.mouse.up();
assert.equal(await text(page, 'low'), '0.06');
await drag(page, '[data-threshold]', 0.3);
await page.click('[data-reset]');
await settled(page);
assert.equal(await text(page, 'low'), '0.06');
assert.ok(await same(page, await still(page), whole_), 'nothing hidden after Reset');
assert.deepEqual(await numbers(), all_);
// The atlas: means and focalities as tit gives them (tests/site_explorer/), by name and by a click.
const { montages } = JSON.parse(readFileSync(new URL('../../tests/site_explorer/mni152.json', import.meta.url))); // the same way from docs/tests/
const { atlases } = await fetch(HOST + 'assets/explorer/mni152/manifest.json').then((a) => a.json());
const site = (name) => page.locator('.cap__site', { hasText: new RegExp(`^${name}$`) }).click();
const show = async (id) => { await page.selectOption('[data-atlases]', id); await page.waitForFunction((n) => document.querySelector('[data-regions]').options.length === n + 1 && !document.querySelector('[data-regions]').disabled, atlases.find((a) => a.id === id).regions.length); };
const stats = async () => [parseFloat(await text(page, 'mean')), parseFloat(await text(page, 'focality'))];
let compared = 0;
for (const name of ['thalami', 'one side', 'reference electrode']) {
  const m = montages[name];
  await page.click('[data-clear]');
  for (const e of m.pairs.flatMap((p) => [p.plus, p.minus])) await site(e);
  for (const i of [0, 1]) await dragged(page, `[data-current="${i}"]`, m.pairs[i].mA);
  await settled(page);
  for (const { id, regions } of atlases) {
    await show(id);
    const known = m.regions.filter((r) => r[0] === id);
    for (const [, r, mean, focality] of new Set([known[0], known[known.length >> 1], known.at(-1)].filter(Boolean))) { // the file need not know every atlas
      await page.selectOption('[data-regions]', String(r));
      const [a, b] = await stats();
      const near = (got, want) => Math.abs(got - want) <= 0.005 + 0.026 * want; // two shown decimals, and the site's packed 2 mm field against tit's (tests/test_site_explorer.py)
      assert.ok(near(a, mean) && near(b, focality), `${name} ${id} ${r}: ${a} ${b}, not ${mean} ${focality}`);
      const side = regions.find((x) => x.id === r).name.match(/^(Left|Right)/)?.[0], x = parseFloat((await text(page, 'position')).replace('\u2212', '-'));
      if (side) assert.ok(side === 'Left' ? x < 0 : x > 0, `${id} ${r} ${side} at ${x}`);
      compared++;
    }
  }
}
assert.ok(compared >= 9, `${compared} regions compared`);
console.log('regions compared with tit:', compared);
await page.click('[data-reset]');
await settled(page);
const region = async () => [await page.inputValue('[data-regions]'), await text(page, 'region')];
// A left region is drawn on the left: what its outline adds to the axial slice.
await show('subcortex');
await page.selectOption('[data-regions]', '4');
const { name: thalamus } = atlases.find((a) => a.id === 'subcortex').regions.find((r) => r.id === 4);
assert.match(thalamus, /^Left/);
const lit = await page.evaluate(async ([a, b]) => {
  const read = async (data) => { const im = await createImageBitmap(await (await fetch('data:image/png;base64,' + data)).blob()), c = new OffscreenCanvas(im.width, im.height).getContext('2d', { willReadFrequently: true }); c.drawImage(im, 0, 0); return c.getImageData(0, 0, im.width >> 1, im.height >> 1); };
  const [p, q] = [await read(a), await read(b)], xs = [];
  for (let i = 0; i < p.data.length; i += 4) if (Math.min(...p.data.subarray(i, i + 3)) > 170 && Math.min(...q.data.subarray(i, i + 3)) < 140) xs.push( // the picked region's outline is white
    ((i / 4) % p.width) / p.width);
  return [xs.length, xs.reduce((x, y) => x + y, 0) / xs.length];
}, [await still(page), (await page.selectOption('[data-atlases]', ''), await page.waitForTimeout(500), await still(page))]);
assert.ok(lit[0] > 20 && lit[1] < 0.5 && lit[1] > 0.3, `outline of the left thalamus: ${lit}`);
console.log('left thalamus outline, pixels and place across the axial pane:', lit[0], lit[1].toFixed(2));
// Nothing picked: the panel follows the crosshair. A click picks, and what is picked stays while the cut moves.
await page.click('[data-reset]');
await show('cortex');
const follow = [];
for (const z of [0, 30, 60]) { await dragged(page, '[data-sweep]', z); follow.push((await region()).join() + (await stats())); }
assert.equal(new Set(follow).size, 3, follow.join(' | '));
assert.ok(follow.every((f) => f.startsWith(',')));
await dragged(page, '[data-sweep]', 0);
await page.mouse.click(frame_.x + seen.hot[0], frame_.y + seen.hot[1]);
const pick = await region();
assert.match(pick[1], /^Left /);
const held = await stats();
await dragged(page, '[data-sweep]', 40);
assert.deepEqual([await region(), await stats()], [pick, held], 'a picked region stays');
await dragged(page, '[data-current="0"]', 2);
assert.ok((await stats())[0] > held[0], 'the mean follows a current');
await dragged(page, '[data-current="0"]', 1);
assert.deepEqual(await stats(), held);
await page.mouse.click(frame_.x + 6, frame_.y + 6); // beside the head
assert.deepEqual([await region(), await text(page, 'mean')], [['', 'None in this atlas'], '\u2013']);
await page.mouse.click(frame_.x + seen.hot[0], frame_.y + seen.hot[1]);
await page.click('[data-reset]');
await settled(page);
assert.match((await region())[1], /^Left Insular/, 'Reset lets go');
// In 3D only the region shown is outlined; the slices outline them all.
await page.click('[data-reset]');
await page.selectOption('[data-atlases]', '');
await page.mouse.click(frame_.x + 6, frame_.y + 6); // no region at the crosshair
const bare = await still(page);
await show('cortex');
assert.ok(!(await same(page, await still(page), bare)), 'outlines in the slices');
await page.click('[data-layout="3d"]');
const none3 = await still(page);
await page.selectOption('[data-atlases]', '');
await page.waitForTimeout(300);
assert.ok(await same(page, await still(page), none3), 'none in 3D without a region');
await show('cortex');
await page.selectOption('[data-regions]', '10');
const one3 = await still(page);
await page.selectOption('[data-atlases]', '');
await page.waitForTimeout(300);
assert.ok(!(await same(page, await still(page), one3)), 'one in 3D with a region');
await page.click('[data-layout="grid"]');
await page.click('[data-reset]');
await settled(page);
// Another head: the same montage, currents, view, threshold, place in MNI space and region; and back.
const ERNIE = await fetch(HOST + `assets/explorer/${HEADS[1].base}manifest.json`).then((a) => a.json());
const idOf = (list, name) => list.flatMap((a) => a.regions).find((g) => g.name.toLowerCase() === name).id;
await show('subcortex');
await page.selectOption('[data-regions]', String(idOf(atlases, 'left thalamus')));
await dragged(page, '[data-current="0"]', 1.4);
await page.locator('[data-current="0"]').dispatchEvent('change');
await drag(page, '[data-threshold]', 0.2);
await page.click('[data-layout="3d"]');
await page.click('[data-cut="1"]');
await page.click('[data-side="L"]');
const wear = async (id) => { await page.selectOption('[data-heads]', id); await page.waitForFunction(() => !document.querySelector('.explorer__panel').inert && document.querySelector('[data-ti]').textContent.includes('V/m')); await still(page); };
const worn = async () => [await page.locator('[data-slot] b').allInnerTexts(), await page.locator('[data-milliamps]').allInnerTexts(), await text(page, 'position'), await text(page, 'sweep-at'), await region(), await text(page, 'low'), await page.locator('[aria-pressed="true"]').allInnerTexts()];
const [atFirst, firstNumbers, firstView] = [await worn(), [await numbers(), await stats()], await still(page)];
const heap = async () => { const c = await page.context().newCDPSession(page); await c.send('HeapProfiler.collectGarbage'); return Math.round((await c.send('Runtime.getHeapUsage')).usedSize / 1e6); };
const heaps = [];
for (let i = 0; i < (engine === 'chromium' ? 4 : 1); i++) {
  await wear(HEADS[1].id);
  const now = await worn();
  assert.deepEqual(now[4], [String(idOf(ERNIE.atlases, 'left thalamus')), 'Left thalamus']); // spelled another way there
  assert.deepEqual(now.with(4, 0), atFirst.with(4, 0), 'the second head');
  near((await marker(page)).L.slice(0, 2), [0, 0], 'the view on the second head');
  const there = await numbers();
  assert.notDeepEqual(there, firstNumbers[0]); // the same MNI place is another place of it
  await wear(HEADS[0].id);
  assert.deepEqual(await worn(), atFirst, 'the first head again');
  assert.deepEqual([await numbers(), await stats()], firstNumbers);
  if (engine === 'chromium') heaps.push(await heap());
}
for (const { id, base } of HEADS.slice(2)) {
  const its = await fetch(HOST + `assets/explorer/${base}manifest.json`).then((a) => a.json());
  await wear(id);
  const now = await worn();
  assert.deepEqual(now.toSpliced(4, 1), atFirst.toSpliced(4, 1), id);
  assert.equal(await page.evaluate(() => document.querySelector('[data-atlases]').options.length - 1), its.atlases.length, id);
  await wear(HEADS[0].id);
  assert.deepEqual(await worn(), atFirst, `back from ${id}`);
}
assert.ok(await same(page, await still(page), firstView), 'the picture as before');
if (heaps.length) { console.log('MB of JS after each change of heads and back:', heaps.join(' ')); assert.ok(heaps.at(-1) < heaps[0] + 15, 'the old heads are let go'); }
assert.equal(await page.locator('.explorer__marks').count(), 1);
// Changed again and again, each time as soon as it can be, while the electrodes still load: the last one stays, without a complaint.
await page.evaluate(() => {
  window.complaints = [];
  new MutationObserver(() => { const t = document.querySelector('[data-status]').textContent + (document.querySelector('[data-lost]').hidden ? '' : 'lost'); if (/not load|lost/.test(t)) window.complaints.push(t); }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true });
});
await page.route(/electrodes\//, async (r) => { await new Promise((f) => setTimeout(f, 2500)); await r.continue(); });
for (const i of [1, 0, 1, 0]) {
  await page.selectOption('[data-heads]', HEADS[i].id);
  await page.waitForFunction(() => document.querySelector('.explorer__panel').inert);
  await page.waitForFunction(() => !document.querySelector('.explorer__panel').inert);
}
await page.unroute(/electrodes\//);
await page.waitForFunction(() => document.querySelector('[data-ti]').textContent.includes('V/m'), null, { timeout: 30000 });
await page.waitForTimeout(3000);
assert.deepEqual([await worn(), await page.evaluate(() => window.complaints), await page.locator('.explorer__marks').count()], [atFirst, [], 1]);
assert.ok(await same(page, await still(page), firstView), 'the picture after quick changes');
await page.route(/explorer\/ernie\/t1/, (r) => r.abort()); // one that does not load leaves the one there is
await page.selectOption('[data-heads]', HEADS[1].id);
await page.waitForSelector('[data-status] button');
assert.deepEqual([await worn(), await page.inputValue('[data-heads]')], [atFirst, HEADS[0].id]);
await page.unroute(/explorer\/ernie\/t1/);
await page.click('[data-status] button'); // "Try again"
await page.waitForFunction((id) => document.querySelector('[data-heads]').value === id && !document.querySelector('.explorer__panel').inert, HEADS[1].id);
await wear(HEADS[0].id);
assert.deepEqual(await worn(), atFirst, 'back after the second try');
await page.click('[data-reset]');
await settled(page);
// A region the other head has not: the crosshair stays and its own region there is told. An atlas it has not: none.
await page.click('[data-layout="grid"]');
await show('cortex');
await page.selectOption('[data-regions]', '10');
const place = await text(page, 'position');
await wear(HEADS[1].id);
{
  const [id, name] = await region();
  assert.equal(id, '', 'at the crosshair');
  assert.ok(ERNIE.atlases[0].regions.some((g) => g.name === name) || name === 'None in this atlas', name);
  assert.equal(await text(page, 'position'), place);
}
await wear(HEADS[0].id);
await show('nuclei');
await page.selectOption('[data-regions]', { index: 1 });
await page.click('[data-compare]');
await scored(page);
await wear(HEADS[1].id);
assert.equal(await page.inputValue('[data-atlases]'), '');
assert.equal(await page.isVisible('[data-cloud]'), false, 'no atlas, no plot');
await wear(HEADS[0].id);
await page.click('[data-reset]');
await settled(page);
// A region let go by "No atlas" goes for good, and the head still changes; so it does after "At crosshair".
{
  await show('cortex');
  await page.selectOption('[data-regions]', { index: 4 });
  await page.selectOption('[data-atlases]', '');
  await page.waitForSelector('[data-regions]', { state: 'hidden' });
  const shown = async () => [await page.inputValue('[data-heads]'), await page.evaluate(() => document.querySelector('[data-atlases]').options.length - 1)]; // the menu's head, and the atlases of the one there is
  const has = async (i) => [HEADS[i].id, (await fetch(HOST + `assets/explorer/${HEADS[i].base}manifest.json`).then((a) => a.json())).atlases.length], [first, second] = [await has(0), await has(1)];
  await wear(HEADS[1].id);
  assert.deepEqual(await shown(), second, 'after "No atlas"');
  await wear(HEADS[0].id);
  await show('cortex');
  assert.equal((await region())[0], '', 'no region comes back');
  await page.selectOption('[data-regions]', { index: 4 });
  await page.selectOption('[data-regions]', '');
  await wear(HEADS[1].id);
  assert.deepEqual([await shown(), (await region())[0]], [second, ''], 'after "At crosshair"');
  await wear(HEADS[0].id);
  // A change that fails halfway, with the plot of an atlas that the other head lacks: menu, atlas, region and plot as before.
  await show('nuclei');
  await page.selectOption('[data-regions]', { index: 2 });
  await page.click('[data-compare]');
  await scored(page);
  const kept = [await shown(), await region(), await page.inputValue('[data-atlases]')];
  for (const file of ['t1', 'manifest']) {
    await page.route(new RegExp(`${HEADS[1].base}${file}`), (r) => r.abort());
    await page.selectOption('[data-heads]', HEADS[1].id);
    await page.waitForSelector('[data-status] button');
    assert.deepEqual([await shown(), await region(), await page.inputValue('[data-atlases]')], kept, `without its ${file}`);
    assert.ok(await page.isVisible('[data-cloud]'), `the plot stays, without its ${file}`);
    await scored(page);
    await page.unroute(new RegExp(`${HEADS[1].base}${file}`));
  }
  await page.click('[data-shut]');
  // Nor does the old head's picture come back: said, the controls work, and "Show again" brings it.
  await page.route(/t1\.nii/, (r) => r.abort());
  await page.selectOption('[data-heads]', HEADS[1].id);
  await page.waitForSelector('[data-lost]:visible');
  await page.waitForSelector('[data-status] button');
  assert.deepEqual([await shown(), await page.evaluate(() => document.querySelector('.explorer__panel').inert)], [first, false]);
  await dragged(page, '[data-current="0"]', 1.2);
  await page.unroute(/t1\.nii/);
  await page.click('[data-again]');
  await page.waitForSelector('[data-lost]', { state: 'hidden' });
  await wear(HEADS[1].id);
  assert.deepEqual(await shown(), second);
  await wear(HEADS[0].id);
  await page.click('[data-reset]');
  await settled(page);
}
// Low in every head, at the brainstem and in the cerebellum, no blank band crosses a slice: a hole in the skin once blanked
// one of Colin27's. Counted is the background between parts of the head, in the middle 60 % of it: ears and neck leave gaps
// at its sides. In % of the head: 4.2 with that hole, 0.4 at most in a sound head (22 December 2026).
for (const { id, base } of HEADS) {
  const its = (await fetch(HOST + `assets/explorer/${base}manifest.json`).then((a) => a.json())).atlases, low = [];
  if (await page.inputValue('[data-heads]') !== id) await wear(id);
  for (const [atlas, wanted] of [['subcortex', (g) => /brain.?stem/i.test(g.name)], ['cerebellum', (g, i, all) => !i || i === all.length - 1]]) {
    const { regions } = its.find((a) => a.id === atlas), picks = regions.filter(wanted);
    assert.ok(picks.length, `${id} ${atlas}`);
    await page.selectOption('[data-atlases]', atlas);
    await page.waitForFunction(([n, a]) => document.querySelector('[data-regions]').options.length === n + 1 && !document.querySelector('[data-regions]').disabled && document.querySelector('[data-atlases]').value === a, [regions.length, atlas]);
    for (const g of picks) {
      await page.selectOption('[data-regions]', String(g.id));
      await still(page);
      const png = (await page.locator('[data-view]').screenshot({ style: '.explorer__stage { border-radius: 0 } .explorer__marks, .explorer__axes, .explorer__turn { display: none }' })).toString('base64');
      const blank = await page.evaluate(async (data) => {
        const im = await createImageBitmap(await (await fetch('data:image/png;base64,' + data)).blob()), c = new OffscreenCanvas(im.width, im.height).getContext('2d', { willReadFrequently: true });
        c.drawImage(im, 0, 0);
        const { data: d, width: w, height: h } = c.getImageData(0, 0, im.width, im.height), W = w >> 1, H = h >> 1, first = 4 * (12 * w + 12);
        const ground = (x, y) => [0, 1, 2].reduce((n, k) => n + Math.abs(d[4 * (y * w + x) + k] - d[first + k]), 0) < 3;
        return [[0, 0], [W, 0], [0, H]].flatMap(([x0, y0]) => {
          let [l, r, t, b, n] = [W, 0, H, 0, 0];
          for (let y = 2; y < H - 2; y++) for (let x = 2; x < W - 2; x++) if (!ground(x0 + x, y0 + y)) [l, r, t, b, n] = [Math.min(l, x), Math.max(r, x), Math.min(t, y), Math.max(b, y), n + 1];
          const between = (lo, hi, from, to, at) => {
            let found = 0;
            for (let u = Math.ceil(lo + 0.2 * (hi - lo)); u < hi - 0.2 * (hi - lo); u++) {
              let [a, z] = [from, to];
              while (a < z && at(u, a)) a++;
              while (z > a && at(u, z)) z--;
              for (; a < z; a++) found += at(u, a);
            }
            return n ? (100 * found) / n : 100;
          };
          return [between(l, r, t, b, (u, v) => ground(x0 + u, y0 + v)), between(t, b, l, r, (u, v) => ground(x0 + v, y0 + u))];
        });
      }, png);
      low.push(Math.max(...blank));
      assert.ok(low.at(-1) < 0.6, `${id} ${g.name}: blank inside the slices, % down and across in each: ${blank.map((v) => v.toFixed(2))}`);
    }
  }
  console.log(id, 'blank inside the low slices, %:', low.map((v) => v.toFixed(2)).join(' '));
}
await wear(HEADS[0].id);
await page.click('[data-reset]');
await settled(page);
// The plot of all montages.
{
  // Each scoring hands its region to every worker once.
  await page.evaluate(() => { const post = Worker.prototype.postMessage; window.handed = 0; Worker.prototype.postMessage = function (m, ...more) { if (m?.target) window.handed++; return post.call(this, m, ...more); }; });
  const team = () => page.workers().filter((w) => /cloud-worker/.test(w.url())).length, handed = () => page.evaluate(() => window.handed);
  await page.click('[data-layout="grid"]');
  await show('cortex');
  await page.waitForTimeout(400);
  assert.deepEqual([team(), await handed()], [0, 0], 'no scoring while it is closed');
  const opened = Date.now();
  await page.focus('[data-compare]');
  await page.keyboard.press('Enter');
  await scored(page);
  console.log('ms from the button to all montages:', Date.now() - opened, 'workers', team());
  const size = team();
  assert.equal(await handed(), size);
  // Where the ring stands, read off the axes' own numbers.
  const ringed = () => page.evaluate(() => {
    const area = document.querySelector('[data-dots]').getBoundingClientRect(), ring = document.querySelector('[data-dots] .search__ring');
    if (ring.hidden) return null;
    const at = ring.getBoundingClientRect(), mid = (r, k) => (k ? r.top + r.height / 2 : r.left + r.width / 2);
    return ['x', 'y'].map((name, k) => {
      const all = [...document.querySelectorAll(`.plot__tick[data-${name}]`)], [a, b] = [all[0], all.at(-1)], [p, q] = [a, b].map((t) => mid(t.getBoundingClientRect(), k));
      return Number(a.textContent) + ((mid(at, k) - p) / (q - p)) * (b.textContent - a.textContent);
    });
  });
  const stands = async (mean, focality, by = [0.008, 0.03]) => { const at = await ringed(); assert.ok(at && Math.abs(at[0] - mean) < by[0] && Math.abs(at[1] - focality) < by[1], `ring at ${at}, not ${mean} ${focality}`); return at; };
  const [mean1, focality1] = await stats(), start1 = await stands(mean1, focality1);
  await dragged(page, '[data-current="0"]', 1.8);
  await dragged(page, '[data-current="1"]', 0.4);
  assert.notDeepEqual(await stats(), [mean1, focality1]);
  assert.deepEqual(await ringed(), start1, 'the ring is at 1 mA');
  await page.click('[data-quantity="pair2"]');
  const of2 = await stats();
  assert.deepEqual(await ringed(), start1);
  // A dot: its montage, with the currents as they were; its field is what the panel then tells. Empty ground: nothing.
  const dots = await page.locator('[data-dots] canvas').boundingBox();
  const spot = await page.evaluate(() => { const c = document.querySelector('[data-dots] canvas'), { data } = c.getContext('2d').getImageData(0, 0, c.width, c.height); for (let x = c.width - 1; x > 0; x--) for (let y = 0; y < c.height; y++) if (data[4 * (y * c.width + x) + 3]) return [(x + 0.5) / c.width, (y + 0.5) / c.height]; });
  const milliamps = await page.locator('[data-milliamps]').allInnerTexts();
  await page.mouse.click(dots.x + dots.width - 4, dots.y + dots.height - 4);
  assert.deepEqual(await slots(), ['F7', 'CP5', 'AF7', 'P3'], 'empty ground');
  await page.mouse.click(dots.x + spot[0] * dots.width + 2, dots.y + spot[1] * dots.height); // the dot farthest right, a little beside it
  await settled(page);
  const taken = await slots();
  assert.equal(new Set(taken).size, 4);
  assert.notDeepEqual(taken, ['F7', 'CP5', 'AF7', 'P3']);
  assert.deepEqual(await page.locator('[data-milliamps]').allInnerTexts(), milliamps);
  await page.click('[data-quantity="ti_max"]');
  for (const i of [0, 1]) await dragged(page, `[data-current="${i}"]`, 1);
  const near = [0.02, 0.15], right1 = await stands(...await stats(), near);
  { const r = await page.locator('[data-dots] .search__ring').boundingBox(); assert.ok(Math.hypot(r.x + r.width / 2 - dots.x - spot[0] * dots.width, r.y + r.height / 2 - dots.y - spot[1] * dots.height) < 3, 'the ring on the dot'); }
  // The four choices, by keyboard and by hand: each loads its best, and stands until the montage is another one.
  const best = async () => page.inputValue('[data-best]'), ringAt = {};
  assert.equal(await best(), '');
  for (const name of ['strongest', 'mostFocal', 'composite', 'composite2']) {
    await page.selectOption('[data-best]', name);
    await settled(page);
    ringAt[name] = await stands(...await stats(), near);
    assert.equal(await best(), name);
    assert.deepEqual(await page.locator('[data-milliamps]').allInnerTexts(), ['1.00 mA', '1.00 mA']);
  }
  const value = { strongest: ([s]) => s, mostFocal: ([, f]) => f, composite: ([s, f]) => s * f, composite2: ([s, f]) => s * s * f };
  for (const name in value) for (const other in value) assert.ok(value[name](ringAt[name]) >= 0.995 * value[name](ringAt[other]), `${other} beats ${name}`);
  assert.ok(value.strongest(ringAt.strongest) >= right1[0] - 0.002);
  await page.selectOption('[data-best]', 'strongest');
  await page.focus('[data-best]');
  await page.keyboard.press('Shift+Tab');
  await page.keyboard.press('Tab');
  assert.equal(await page.evaluate(() => document.activeElement.matches('[data-best]')), true);
  const byHand = await slots();
  await page.keyboard.type('Foc');
  await page.waitForFunction((was) => [...document.querySelectorAll('[data-slot] b')].map((b) => b.textContent).join() !== was, byHand.join());
  assert.equal(await best(), 'mostFocal');
  await page.click('[data-reset]');
  await settled(page);
  assert.equal(await best(), '', 'the choice goes with its montage');
  assert.equal(await handed(), size, 'one scoring for one region');
  // The crosshair dragged over many regions: scored once it rests. Without a region: said. Closed: stopped.
  await page.evaluate(async () => { const e = document.querySelector('[data-sweep]'); for (let z = 0; z < 50; z += 4) { e.value = z; e.dispatchEvent(new Event('input', { bubbles: true })); await new Promise((f) => setTimeout(f, 60)); } e.dispatchEvent(new Event('change', { bubbles: true })); });
  await scored(page);
  { const n = (await handed()) / size - 1; assert.ok(n > 0 && n <= 2, `${n} scorings for one drag`); }
  await stands(...await stats());
  await page.mouse.click(frame_.x + 6, frame_.y + 6);
  await page.waitForFunction(() => document.querySelector('[data-cloud]').dataset.state === 'words');
  assert.equal(await text(page, 'words'), 'No region at the crosshair');
  assert.equal(await ringed(), null);
  await page.selectOption('[data-regions]', '20');
  await page.waitForTimeout(400);
  await page.click('[data-shut]');
  await page.waitForTimeout(300);
  assert.equal(team(), 0, 'closed, it stops');
  assert.equal(await page.evaluate(() => document.activeElement.matches('[data-compare]')), true);
  await page.click('[data-compare]');
  await scored(page);
  await page.click('[data-clear]');
  assert.equal(await ringed(), null, 'no montage, no ring');
  await page.click('[data-reset]');
  await settled(page);
  for (const id of [HEADS[1].id, HEADS[0].id]) {
    await wear(id);
    await scored(page);
    await stands(...await stats());
    assert.equal(team(), size, 'the other head\'s workers are gone');
    // Each best stands on its dot, however far the points it is scored by are from the full field.
    for (const which of await page.$$eval('[data-regions] option', (all) => [1, 20, 40, 60].map((i) => all[i].value))) {
      await page.selectOption('[data-regions]', which);
      await page.waitForFunction(() => document.querySelector('[data-cloud]').dataset.state === 'waiting');
      await scored(page);
      for (const name of ['strongest', 'mostFocal', 'composite', 'composite2']) {
        await page.selectOption('[data-best]', name);
        await settled(page);
        const off = await page.evaluate(() => {
          const c = document.querySelector('[data-dots] canvas'), box = c.getBoundingClientRect(), g = document.querySelector('[data-dots] .search__ring').getBoundingClientRect(), { data } = c.getContext('2d').getImageData(0, 0, c.width, c.height);
          const [x, y] = [(g.x + g.width / 2 - box.x) * (c.width / box.width), (g.y + g.height / 2 - box.y) * (c.height / box.height)];
          let least = Infinity;
          for (let j = 0; j < c.height; j++) for (let i = 0; i < c.width; i++) if (data[4 * (j * c.width + i) + 3]) least = Math.min(least, Math.hypot(i + 0.5 - x, j + 0.5 - y));
          return least;
        });
        assert.ok(off < 2.5, `${id} ${which} ${name}: the ring ${off} px from any dot`);
      }
    }
    await page.selectOption('[data-regions]', '');
    await page.click('[data-reset]');
    await settled(page);
    await scored(page);
  }
  // A download that fails: said, and again by the button.
  await page.click('[data-shut]');
  await page.reload();
  await page.route(/cloud\.bin/, (route) => route.abort());
  await page.click('[data-start]');
  await settled(page);
  await show('cortex');
  await page.click('[data-compare]');
  await page.waitForFunction(() => /did not load/.test(document.querySelector('[data-words]').textContent));
  await page.unroute(/cloud\.bin/);
  await page.click('[data-words] button');
  await scored(page);
  await page.selectOption('[data-atlases]', '');
  await page.waitForSelector('[data-cloud]', { state: 'hidden' });
  // As large as it gets: drawing does not grow with the montages.
  const cost = await page.evaluate(async () => {
    const { createPlot } = await import(document.documentElement.dataset.baseurl + '/assets/js/explorer/plot.js'), root = document.querySelector('[data-cloud]').cloneNode(true);
    root.hidden = false;
    document.querySelector('.explorer__stage').append(root);
    const cloud = createPlot(root, { onPick() {} }), counts = Uint32Array.from({ length: 512 * 320 }, (_, i) => i % 47), grid = { width: 512, height: 320, axes: { strength: [0, 1], focality: [0, 4] }, counts, montages: counts, strongest: {}, mostFocal: {}, done: 3848925, count: 3848925 };
    await new Promise((f) => setTimeout(f, 100));
    const times = [];
    for (let i = 0; i < 20; i++) { cloud.show(grid); await new Promise(requestAnimationFrame); const t = performance.now(); await new Promise((f) => { const c = new MessageChannel(); c.port1.onmessage = f; c.port2.postMessage(0); }); times.push(performance.now() - t); }
    root.remove();
    return Math.max(...times).toFixed(1);
  });
  console.log('ms to draw a full one, at most', cost);
}
// The best of each choice, as the workers find them, against every montage one after another, on each finished head.
for (const { id, base } of HEADS) {
  const rows = await page.evaluate(async (at) => {
    const [{ openField }, { openCloud }, { scorer, countOf }] = await Promise.all(['field', 'cloud', 'cloud-worker'].map((f) => import(document.documentElement.dataset.baseurl + `/assets/js/explorer/${f}.js`)));
    const field = await openField(document.documentElement.dataset.baseurl + `/assets/explorer/${at}`), cloud = openCloud(field), grey = new Map(), n = field.manifest.electrodes.length, out = [];
    const all = field.manifest.atlases.flatMap((a) => a.regions.map((r) => [a.id, r.id]));
    for (const region of [all[0], all[all.length >> 1], all.at(-1)]) {
      const t = performance.now(), picture = await cloud.score(...region), ms = performance.now() - t;
      const value = { strongest: (s) => s, mostFocal: (s, f) => f, composite: (s, f) => s * f, composite2: (s, f) => s * s * f }, names = Object.keys(value), most = names.map(() => -Infinity);
      const { strength: [, right], focality: [low, high] } = picture.axes;
      let seen = 0, beyond = 0, least = Infinity;
      const run = scorer({ ...await field.loadCloud(...region), electrodes: n, grey });
      run(0, countOf(n), (m, s, f) => { seen++; if (s > right || f < low || f > high) beyond++; if (f < least) least = f; for (let k = 0; k < 4; k++) { const v = value[names[k]](s, f); if (v > most[k]) most[k] = v; } });
      out.push({ region, ms, seen, beyond, filled: [most[0] / right, (most[1] - least) / (high - low)], off: names.map((name, k) => { const b = picture[name]; return value[name](b.strength, b.focality) / most[k] - 1; }), named: names.every((name) => JSON.stringify(picture[name].pairs) === JSON.stringify(cloud.montage(picture[name].montage))) });
    }
    cloud.close();
    return out;
  }, base);
  for (const { region, ms, seen, beyond, filled, off, named } of rows) {
    assert.equal(seen, 3848925);
    assert.ok(named && off.every((v) => Math.abs(v) < 1e-5), `${id} ${region}: ${off}`);
    // The axes hold the montages and are not mostly empty.
    assert.ok(beyond < 1e-3 * seen && filled.every((v) => v > 0.7), `${id} ${region}: ${beyond} beyond the axes, filled ${filled}`);
    console.log(id, region.join(' '), 'four best as by brute force; ms to score', Math.round(ms), 'beyond the axes', beyond, 'filled', filled.map((v) => v.toFixed(2)).join(' '));
  }
}
// Another atlas chosen while one loads: the last one wins.
await page.reload();
await page.route(/cerebellum\.nii/, async (r) => { await new Promise((f) => setTimeout(f, 1200)); await r.continue(); });
await page.click('[data-start]:enabled');
await settled(page);
await page.selectOption('[data-atlases]', 'cerebellum');
await show('nuclei');
await page.waitForTimeout(1800);
assert.equal(await page.locator('[data-regions] option').count(), 13);
assert.equal(await page.inputValue('[data-atlases]'), 'nuclei');
await page.selectOption('[data-atlases]', '');
await page.waitForSelector('[data-regions]', { state: 'hidden' });
assert.equal(await text(page, 'region'), 'Left Insular Cortex');
// The head does not load: a message and a second try.
const broken = await browser.newPage();
await broken.route(/assets\/explorer\//, (r) => r.abort());
await broken.goto(URL_);
await broken.click('[data-start]:enabled');
await broken.waitForSelector('[data-failed]:visible');
await broken.unroute(/assets\/explorer\//);
await broken.click('[data-start]:enabled');
await settled(broken);
// One electrode does not load: the numbers stay empty, and a second try brings them.
await broken.route(/electrodes\/C4\.bin/, (r) => r.abort());
await broken.locator('.cap__site', { hasText: /^C4$/ }).click();
await broken.waitForSelector('[data-status] button');
assert.equal(await text(broken, 'ti'), '–');
if (shots) await broken.screenshot({ path: `${shots}/${engine}-failed.png` });
await broken.unroute(/electrodes\/C4\.bin/);
await broken.click('[data-status] button');
await settled(broken);
// Time of one full update.
console.log('ms per compute', await broken.evaluate(async () => {
  const f = await (await import(document.documentElement.dataset.baseurl + '/assets/js/explorer/field.js')).openField(document.documentElement.dataset.baseurl + '/assets/explorer/mni152/');
  await Promise.all(['F7', 'CP5', 'AF7', 'P3'].map(f.load));
  const t = performance.now();
  for (let i = 0; i < 10; i++) f.compute({ pairs: [{ plus: 'F7', minus: 'CP5', mA: 1 }, { plus: 'AF7', minus: 'P3', mA: 1 }], quantity: 'ti_max' });
  return Math.round((performance.now() - t) / 10);
}));
// The browser drops the graphics: said, and brought back as it was.
for (let i = 0; i < Number(process.env.LOST ?? 2); i++) {
  await broken.evaluate(() => document.querySelector('[data-view]').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext());
  await broken.waitForSelector('[data-lost]:visible');
  await broken.click('[data-again]');
  await broken.waitForSelector('[data-lost]', { state: 'hidden' });
  // At once, not after a while: the message goes only when the field is there.
  assert.ok((await colours(broken, await shot(broken), [...Array(30)].map((_, k) => [0.05 + k * 0.014, 0.25]))).some((c) => { const [r, , b] = c.split(','); return Math.abs(b - r) > 20; }), `the field is back, time ${i + 1}`);
}
if (process.env.LOST) console.log('graphics lost and back:', process.env.LOST);
// A USB device: offered at ?usb only; its lines set the montage, also cut across packets, and a bad one changes nothing.
assert.equal(await page.isVisible('[data-usb]'), false);
assert.equal(await page.getAttribute('[data-current]', 'max'), '2');
const wired = await browser.newPage();
await wired.addInitScript(() => {
  const waiting = [], sent = [];
  const pass = () => { while (waiting.length && sent.length) { const next = sent.shift(), [yes, no] = waiting.shift(); if (next) yes({ status: 'ok', data: next }); else no(new DOMException('gone', 'NetworkError')); } };
  window.usbSend = (text) => { sent.push(text && new TextEncoder().encode(text)); pass(); };
  const alternate = { interfaceClass: 0xff, endpoints: [{ direction: 'out', endpointNumber: 1 }, { direction: 'in', endpointNumber: 2, packetSize: 64 }] };
  const device = {
    configuration: null, async open() {}, async claimInterface(n) { if (n !== 3) throw new Error('interface'); },
    async selectConfiguration() { this.configuration = { interfaces: [{ interfaceNumber: 3, alternate }] }; },
    transferIn: (n) => new Promise((yes, no) => { if (n !== 2) no(new Error('endpoint')); waiting.push([yes, no]); pass(); }),
  };
  Object.defineProperty(navigator, 'usb', { value: { requestDevice: async () => device } });
});
await wired.goto(`${URL_}?usb`);
await wired.click('[data-start]:enabled');
await settled(wired);
await wired.click('[data-usb]');
const send = (text) => wired.evaluate((t) => window.usbSend(t), text);
const set = async () => [await wired.locator('[data-slot] b').allInnerTexts(), await wired.locator('[data-milliamps]').allInnerTexts()];
const line = (plus, mA) => JSON.stringify({ pairs: [{ plus, minus: 'C4', mA }, { plus: 'F3', minus: 'P4', mA: 0.5 }] }) + '\n';
await send(line('C3', 1.5).slice(0, 30));
await send(line('C3', 1.5).slice(30));
await wired.waitForFunction(() => document.querySelector('[data-slot] b').textContent === 'C3');
await settled(wired);
const received = [['C3', 'C4', 'F3', 'P4'], ['1.50 mA', '0.50 mA']];
assert.deepEqual(await set(), received);
for (const bad of ['{\n', line('Nowhere', 1), line('C4', 1), line('C3', 20.5), line('C3', '1')]) {
  await wired.evaluate(() => { document.querySelector('[data-status]').textContent = ''; });
  await send(bad);
  await wired.waitForFunction(() => document.querySelector('[data-status]').textContent.startsWith('USB montage not shown'));
  assert.deepEqual(await set(), received, bad);
}
await send(line('C3', 20)); // more than the sliders have before a device is there
await wired.waitForFunction(() => document.querySelector('[data-milliamps]').textContent === '20.00 mA');
assert.equal(await wired.inputValue('[data-current]'), '20');
await settled(wired);
assert.deepEqual((await wired.evaluate(layout)).out, []);
await send(null);
await wired.waitForFunction(() => document.querySelector('[data-status]').textContent === 'USB disconnected');
assert.ok(await wired.isEnabled('[data-usb]'));
// No WebGL2: said before Start.
const plain = await browser.newPage();
await plain.addInitScript(() => { const get = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return t === 'webgl2' ? null : get.call(this, t, ...a); }; });
await plain.goto(URL_);
await plain.waitForSelector('[data-webgl]:visible');
console.log(engine, 'interaction ok');
await browser.close();
