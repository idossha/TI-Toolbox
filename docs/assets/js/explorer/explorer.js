// The Montage explorer page (/learn/montage/): two electrode pairs on a cap, their currents, and the field they
// make in the head. field.js holds the science, viewer.js the picture, slots.js the app's own rules for a pick.
import { volts } from '../home/field.js';
import { createCapMap } from './capmap.js';
import { openCloud } from './cloud.js';
import { openField } from './field.js';
import { createPlot } from './plot.js';
import { applyElectrodePick, electrodeSlotName, withSlot } from './slots.js';
import { MOST, connect, offered, parseMontage } from './usb.js';
import { open } from './viewer.js';

const START = { pairs: [['F7', 'CP5'], ['AF7', 'P3']], mA: [1, 1], at: [-38, 5, 0] }; // a montage the guide's ex-search page names; the crosshair, in MNI mm, is in the left insula
const NAMES = [0, 1, 2, 3].map((i) => electrodeSlotName(i).replace('-', '\u2212'));

const root = document.getElementById('montage');
const $ = (name) => root.querySelector(`[data-${name}]`);
const all = (name) => [...root.querySelectorAll(`[data-${name}]`)];
const say = (words) => { $('status').textContent = words; };
const minus = (n) => String(n).replace('-', '\u2212');
const press = (buttons, on) => buttons.forEach((b) => b.setAttribute('aria-pressed', String(b === on)));

let pairs = START.pairs, mA = [...START.mA], next = 0, quantity = 'ti_max', at = START.at; // `at` in the head's own mm
let cut = { axis: 2, side: -1 }, layout = 'grid';
let atlas = null, picked = null, region = null; // the region picked, and the one shown: that, or else the one under the crosshair
let field, cap, viewer, turn = 0, ready = false, waiting = 0, top = 0;
let least = 0; // V/m: weaker fields are hidden; at or under the scale's low end that changes nothing

const track = (input) => input.style.setProperty('--at', `${(100 * (input.value - input.min)) / (input.max - input.min)}%`); // _learn.scss fills the track with it
const url = (path) => new URL(path, document.baseURI).href;
const BASE = url(root.dataset.base);
let head = { id: 'mni152', base: 'mni152/' };
const heads = fetch(`${BASE}heads.json`).then((r) => (r.ok ? r.json() : [head]), () => [head]);
const whole = (i) => pairs[i].every(Boolean);

/** 1, 1.5, 2, 3, 4, 5, 6 or 8 times a power of ten, at least `v`. */
function round(v) {
  const ten = 10 ** Math.floor(Math.log10(v));
  return Number((ten * [1, 1.5, 2, 3, 4, 5, 6, 8, 10].find((n) => n * ten >= v * 0.999)).toPrecision(2));
}

function readout() {
  const here = ready ? field.at(at) : null;
  const value = (v, on) => (here && on ? volts(v) : '\u2013');
  $('ti').textContent = value(here?.tiMax, whole(0) && whole(1));
  $('e1').textContent = value(here?.e1, whole(0));
  $('e2').textContent = value(here?.e2, whole(1));
  $('position').textContent = field.toMni(at).map((v) => minus(Math.round(v))).join(', ');
  $('region').textContent = here ? here.region || 'Unlabelled' : ready ? 'Outside the brain' : '\u2013';
  if (!atlas) return;
  $('region').textContent = region ? named(region) : 'None in this atlas';
  const stats = ready && region !== null && drawn() ? field.regionStats(atlas, region) : null;
  $('mean').textContent = stats ? volts(stats.mean) : '\u2013';
  $('focality').textContent = stats ? stats.focality.toFixed(2) : '\u2013';
}

/** The crosshair and what follows it: the cut, the numbers, the region under it. */
function moved(byHand) {
  const mni = Math.round(field.toMni(at)[cut.axis]);
  const input = $('sweep'), { dims, affine } = field.manifest, k = cut.axis;
  input.min = Math.ceil(affine[k][3]);
  input.max = Math.floor(affine[k][3] + (dims[k] - 1) * affine[k][k]);
  input.value = at[k];
  track(input);
  input.setAttribute('aria-valuetext', `${'xyz'[k]} ${mni} millimeters`);
  $('sweep-at').textContent = `${'xyz'[k]} ${minus(mni)}`;
  if (atlas) choose(byHand ? field.regionAt(at, atlas) : picked); // a click picks; where there is no region it lets go
  readout();
}
const named = (id) => field.manifest.atlases.find((a) => a.id === atlas).regions.find((r) => r.id === id).name;
function choose(id) {
  picked = id;
  const under = field.regionAt(at, atlas);
  $('regions').value = id ?? '';
  if (region === (id ?? under)) return;
  viewer.setRegion(region = id ?? under);
  score();
}

function montage() {
  const slots = pairs.flat();
  cap.show(slots, NAMES);
  all('slot').forEach((b, i) => {
    b.setAttribute('aria-pressed', String(i === next));
    b.setAttribute('aria-label', `${NAMES[i]}, ${slots[i] || 'empty'}`);
    b.lastElementChild.textContent = slots[i] || '\u2013';
  });
  viewer.setElectrodes(field.manifest.electrodes.flatMap((e) => (slots.includes(e.name) ? [{ ...e, slot: slots.indexOf(e.name) }] : [])));
}

/** Whether the pairs that the shown quantity needs are complete. */
const drawn = () => (quantity === 'ti_max' ? whole(0) && whole(1) : whole(quantity === 'pair1' ? 0 : 1));

const range = () => [top / 10, top, Math.min(top, Math.max(top / 10, least))];
/** The scale's handle. What was chosen stays chosen, in V/m, also where the scale has moved past it for now. */
function scale() {
  const input = $('threshold'), [low, , from] = range(), step = top < 0.3 ? 0.001 : 0.01;
  Object.assign(input, { min: low, max: top, step, value: from });
  $('low').textContent = from > low ? from.toFixed(step < 0.01 ? 3 : 2) : Number(low.toPrecision(2));
  input.setAttribute('aria-valuetext', from > low ? `${$('low').textContent} volts per meter` : 'nothing hidden');
  input.parentNode.style.setProperty('--at', (from - low) / (top - low));
}

const terms = (currents) => pairs.map(([plus, minus], i) => ({ plus, minus, mA: currents[i] }));
/** The field for what is set; `fit` sets the colors' range anew. */
function compute(fit) {
  const given = terms(mA);
  const { values, p999 } = field.compute({ pairs: given.map((p, i) => (whole(i) ? p : { ...given[1 - i], mA: 0 })), quantity });
  if (p999 > 0 && fit(p999)) {
    top = round(p999);
    $('top').textContent = top;
    scale();
  }
  const shown = viewer.setField(drawn() ? values : null, range());
  readout();
  return shown;
}
const always = () => true, never = () => false;

async function change() {
  const mine = ++turn;
  ready = false;
  montage();
  root.setAttribute('aria-busy', 'false');
  if (!whole(0) && !whole(1)) {
    viewer.setField(null);
    readout();
    ring();
    return say(`Next: ${NAMES[next]}`);
  }
  root.setAttribute('aria-busy', 'true');
  say('Loading\u2026');
  try {
    await Promise.all(pairs.filter((p, i) => whole(i)).flat().map((name) => field.load(name)));
  } catch (error) {
    if (mine !== turn) return;
    console.warn(error);
    viewer.setField(null);
    readout();
    root.setAttribute('aria-busy', 'false');
    return fail('An electrode\u2019s field did not load.', change);
  }
  if (mine !== turn) return;
  root.setAttribute('aria-busy', 'false');
  ready = true;
  ring();
  compute(always);
  say(`Next: ${NAMES[next]}`);
}

function fail(words, again) {
  say(words);
  const retry = Object.assign(document.createElement('button'), { type: 'button', textContent: 'Try again' });
  retry.addEventListener('click', again);
  $('status').append(' ', retry);
}

/** The picture, with everything the page already shows; again after the browser has dropped it. */
async function mount(name = picked && named(picked)) {
  const old = $('view'), canvas = old.cloneNode(), rotation = viewer?.rotation();
  old.replaceWith(canvas);
  viewer?.destroy();
  viewer = await open(canvas, url(root.dataset.engine), BASE + head.base, field.manifest);
  canvas.addEventListener('webglcontextlost', () => { if (canvas.isConnected) $('lost').hidden = false; }); // an old one is ended on purpose
  viewer.onCursor((to) => { at = to; moved(true); });
  viewer.setCursor(at);
  viewer.setCut(cut.axis, cut.side);
  viewer.setLayout(layout);
  if (rotation) viewer.turn(rotation);
  all('tissue').forEach((input) => viewer.setOpacity(input.dataset.tissue, input.valueAsNumber));
  viewer.surfaces.catch((error) => { console.warn(error); fail('The 3D head did not load.', () => mount()); });
  if (cap) { montage(); if (ready) await compute(never); }
  if (atlas) await show(atlas, name); // the atlas anew
  $('lost').hidden = true; // only now is there a picture again
}

async function start() {
  const button = $('start');
  button.disabled = true;
  button.textContent = 'Loading\u2026';
  $('failed').hidden = true;
  try {
    [head] = await heads;
    field = await openField(BASE + head.base);
    at = field.fromMni(START.at);
    await mount();
  } catch (error) {
    console.warn(error);
    $('failed').hidden = false;
    button.disabled = false;
    button.textContent = 'Try again';
    return;
  }
  cap = createCapMap($('cap'), field.manifest.electrodes, (name) => {
    ({ pairs, cursor: next } = applyElectrodePick(pairs, next, name));
    change();
  });
  all('idle').forEach((el) => { el.inert = false; });
  $('intro').remove();
  moved(false);
  change();
  atlases();
  root.querySelector('.cap__site[tabindex="0"]').focus({ preventScroll: true });
}

/** Another head, under the same montage, crosshair, view and atlas. The old head's data goes with its field and engine. */
async function wear(to) {
  const before = [head, field, at, atlas], plotted = comparing, mni = field.toMni(at), name = picked && named(picked);
  all('idle').forEach((el) => { el.inert = true; });
  say('Loading\u2026');
  turn++;
  try {
    const opened = await openField(BASE + to.base);
    [head, field, ready] = [to, opened, false];
    forget();
    plot.wait();
    at = field.fromMni(mni);
    atlases();
    await mount(name);
  } catch (error) {
    console.warn(error);
    if (field !== before[1]) {
      [head, field, at, atlas] = before;
      forget();
      atlases();
      if (plotted) compare(true);
      try { await mount(name); } catch (again) { console.warn(again); $('lost').hidden = false; }
    }
  }
  const failed = head !== to; // before the next change can begin
  $('heads').value = head.id;
  all('idle').forEach((el) => { el.inert = false; });
  moved(false);
  await change();
  if (failed && $('heads').value === head.id) fail(`${to.title} did not load.`, () => wear(to));
}
heads.then((list) => {
  if (list.length < 2) return;
  $('heads').append(...list.map((h) => new Option(h.title, h.id)));
  $('heads').hidden = false;
  $('heads').addEventListener('change', async (e) => { await wear(list.find((h) => h.id === e.target.value)); e.target.focus(); });
});

// The atlas: its regions over the head, and the mean and focality of the one under the crosshair or picked by name.
function atlases() {
  const list = field.regionStats ? field.manifest.atlases ?? [] : [];
  $('atlas').hidden = !list.length;
  $('atlases').replaceChildren($('atlases').options[0], ...list.map((a) => new Option(a.title, a.id)));
  if (!list.some((a) => a.id === atlas)) [atlas, picked, region] = [null, null, null];
  if (!atlas && comparing) compare(false);
  $('atlases').value = atlas ?? '';
  $('atlas').classList.toggle('is-on', Boolean(atlas));
}
async function show(id, name) {
  const info = field.manifest.atlases.find((a) => a.id === id), current = () => $('atlases').value === id;
  $('regions').disabled = true;
  try {
    if (info) await field.loadAtlas(id);
    if (!current()) return; // another was chosen meanwhile
    await viewer.setAtlas(info ? field.atlasVolume(id) : null, info?.regions);
    if (!current()) return;
  } catch (error) {
    if (!current()) return;
    console.warn(error);
    $('atlases').value = atlas ?? '';
    $('regions').disabled = false;
    return fail('The atlas did not load.', () => { $('atlases').value = id; show(id); });
  }
  atlas = info ? id : null;
  region = undefined;
  $('atlas').classList.toggle('is-on', Boolean(info));
  if (info) {
    $('regions').replaceChildren(new Option('At crosshair', ''), ...[...info.regions].sort((a, b) => a.name.localeCompare(b.name, 'en', { numeric: true })).map((r) => new Option(r.name, r.id)));
    $('regions').disabled = false;
    choose(info.regions.find((r) => r.name.toLowerCase() === name?.toLowerCase())?.id ?? null);
  }
  else {
    picked = null; // or a change of head would look for it in no atlas
    if (comparing) compare(false);
  }
  readout();
}
$('atlases').addEventListener('change', (e) => show(e.target.value));
$('regions').addEventListener('change', (e) => {
  if (e.target.value) {
    picked = Number(e.target.value);
    at = middle(field.atlasVolume(atlas), picked);
    viewer.setCursor(at);
  } else picked = null;
  moved(false);
});
/** The place in a region that is nearest its middle, in mm: the middle itself can lie outside it. */
function middle({ dims, affine, data }, id) {
  const place = (i) => [i % dims[0], Math.floor(i / dims[0]) % dims[1], Math.floor(i / dims[0] / dims[1])];
  const mean = [0, 0, 0];
  let n = 0, best = 0, least = Infinity;
  for (let i = data.indexOf(id); i >= 0; i = data.indexOf(id, i + 1), n++) place(i).forEach((v, k) => { mean[k] += v; });
  for (let i = data.indexOf(id); i >= 0; i = data.indexOf(id, i + 1)) {
    const d = place(i).reduce((sum, v, k) => sum + (v - mean[k] / n) ** 2, 0);
    if (d < least) [least, best] = [d, i];
  }
  return place(best).map((v, k) => affine[k][3] + v * affine[k][k]);
}

// The plot of all montages for the region shown. They are scored only while it is open.
let comparing = false, cloud = null, resting = 0, dot = null; // the dot taken last
const plot = createPlot($('cloud'), { onPick(m, strength, focality) {
  [pairs, next] = [cloud.montage(m).map(({ plus, minus }) => [plus, minus]), 0]; // the currents stay
  dot = { pairs, region, atlas, field, strength, focality };
  change();
} });
/**
 * This montage among the others: as they are, at 1 mA in each pair. The next compute() puts the set currents back.
 * The dots come from a sample of the voxels and lie about 1 % off; the ring of a dot just taken is on that dot.
 */
function ring() {
  if (!comparing) return;
  if (!ready || !region || !whole(0) || !whole(1)) return plot.ring(null);
  if (dot?.pairs === pairs && dot.region === region && dot.atlas === atlas && dot.field === field) return plot.ring(dot.strength, dot.focality);
  field.compute({ pairs: terms([1, 1]), quantity: 'ti_max' });
  const { mean, focality } = field.regionStats(atlas, region);
  plot.ring(mean, focality);
}
/** Anew for another region, once the crosshair rests. */
function score() {
  clearTimeout(resting);
  if (!comparing) return;
  if (ready) { ring(); compute(never); }
  if (!region) return plot.say('No region at the crosshair');
  plot.wait();
  resting = setTimeout(async () => {
    const asked = [cloud ??= openCloud(field), region], current = () => comparing && cloud === asked[0] && region === asked[1];
    try {
      await cloud.score(atlas, region, (picture) => { if (current()) plot.show(picture); });
    } catch (error) {
      if (!current()) return;
      console.warn(error);
      forget();
      const again = Object.assign(document.createElement('button'), { type: 'button', textContent: 'Try again' });
      again.addEventListener('click', score);
      plot.say('The montages did not load. ', again);
    }
  }, 250);
}
/** Ends the workers, with what they keep of this head. */
function forget() { clearTimeout(resting); cloud?.close(); cloud = null; }
function compare(on) {
  comparing = on;
  $('cloud').hidden = !on;
  $('compare').setAttribute('aria-expanded', String(on));
  if (!on) forget();
  score();
}
$('compare').addEventListener('click', () => compare(!comparing));
$('shut').addEventListener('click', () => { compare(false); $('compare').focus(); });

all('slot').forEach((b, i) => {
  b.addEventListener('click', () => {
    next = i;
    montage();
    say(`Next: ${NAMES[i]}`);
  });
  b.addEventListener('keydown', (e) => {
    if (e.key !== 'Delete' && e.key !== 'Backspace') return;
    e.preventDefault();
    pairs = withSlot(pairs, i, '');
    next = i;
    change();
  });
});
all('current').forEach((input, i) => {
  input.addEventListener('input', () => {
    mA[i] = input.valueAsNumber;
    currents();
    if (ready) waiting ||= requestAnimationFrame(() => { waiting = 0; if (ready) compute(never); });
  });
  // Let go of, a current that left the colors' range behind sets a new one; a smaller step keeps it and shows.
  input.addEventListener('change', () => { if (ready) compute((p999) => p999 > top || p999 < top / 2); });
});
function currents() {
  all('current').forEach((input, i) => {
    input.value = mA[i];
    track(input);
    input.setAttribute('aria-valuetext', `${mA[i].toFixed(2)} milliamperes`);
    all('milliamps')[i].textContent = `${mA[i].toFixed(2)} mA`;
  });
}
function showing(name) {
  quantity = name;
  press(all('quantity'), all('quantity').find((b) => b.dataset.quantity === name));
}
all('quantity').forEach((b) => b.addEventListener('click', () => {
  showing(b.dataset.quantity);
  if (ready) compute(always);
}));
all('tissue').forEach((input) => input.addEventListener('input', () => {
  track(input);
  viewer.setOpacity(input.dataset.tissue, input.valueAsNumber);
}));
all('layout').forEach((b) => b.addEventListener('click', () => {
  layout = b.dataset.layout;
  press(all('layout'), b);
  viewer.setLayout(layout);
}));
all('cut').forEach((b) => b.addEventListener('click', () => {
  press(all('cut'), b);
  const axis = Number(b.dataset.cut);
  cut = { axis, side: viewer.setCut(axis) };
  moved(false);
}));
$('threshold').addEventListener('input', (e) => {
  least = e.target.value === e.target.min ? 0 : e.target.valueAsNumber;
  scale();
  viewer.setRange(range());
});
$('flip').addEventListener('click', () => {
  cut.side *= -1;
  viewer.setCut(cut.axis, cut.side);
});
$('sweep').addEventListener('input', (e) => {
  at = at.map((v, k) => (k === cut.axis ? e.target.valueAsNumber : v));
  viewer.setCursor(at);
  moved(false);
});
$('again').addEventListener('click', async () => {
  $('again').disabled = true;
  try { await mount(); } catch (error) { console.warn(error); }
  $('again').disabled = false;
});
$('clear').addEventListener('click', () => { pairs = [['', ''], ['', '']]; next = 0; change(); });
$('reset').addEventListener('click', () => {
  [pairs, mA, next, at] = [START.pairs, [...START.mA], 0, field.fromMni(START.at)];
  showing('ti_max');
  least = 0;
  picked = null;
  viewer.setCursor(at);
  moved(false);
  currents();
  change();
  viewer.reset(); // the camera looks for the electrodes, so after them
});
// A montage from a USB device (usb.js) is taken as if set by hand, and can be changed by hand until the next one.
function receive(line) {
  let given;
  try {
    given = parseMontage(line, field.manifest.electrodes.map((e) => e.name));
  } catch (error) {
    console.warn(error);
    return say(`USB montage not shown: ${error.message}`);
  }
  [pairs, mA, next] = [given.map(({ plus, minus }) => [plus, minus]), given.map((p) => p.mA), 0];
  currents();
  if (!root.querySelector('.explorer__panel').inert) change(); // else a head is loading, and wear() ends with it
}
$('usb').hidden = !offered();
$('usb').addEventListener('click', async () => {
  $('usb').disabled = true;
  let read;
  try {
    read = await connect();
    all('current').forEach((input) => { input.max = MOST; });
    currents();
    say('USB connected');
    await read(receive);
  } catch (error) {
    if (error.name !== 'NotFoundError' || read) { // else the visitor chose no device
      console.warn(error);
      say(read ? 'USB disconnected' : 'The USB device did not open.');
    }
  }
  $('usb').disabled = false;
});
$('start').addEventListener('click', start);
currents();
all('tissue').forEach(track);
const able = Boolean(document.createElement('canvas').getContext('webgl2'));
$('webgl').hidden = able;
$('start').disabled = !able;
