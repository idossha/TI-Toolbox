// The story's film: one file of WebP frames (a little-endian uint32, a JSON header padded to 4 bytes,
// then the frames in order; dev/build_site_films.py writes it). Only the few frames around the one
// shown are decoded: all of them would take about 360 MB.
const KEEP = 10; // decoded frames kept on each side of the one shown
const AHEAD = 8; // and decoded ahead of it, the way the film plays
const SOFT = 3; // frames by which a blend reaches further, so that what comes or goes at once fades in or out

export async function loadFilm(url, canvas, ready) {
  const reply = await fetch(url);
  if (!reply.ok) throw new Error(`${url}: ${reply.status}`);
  const bytes = await reply.arrayBuffer();
  const size = new DataView(bytes).getUint32(0, true);
  const { width, height, stops, skip, sizes } = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 4, size)));
  const starts = [4 + size];
  sizes.forEach((s, i) => starts.push(starts[i] + s));
  if (starts.at(-1) > bytes.byteLength) throw new Error(`${url} is cut short`);
  // The canvas has the size of the stills (its width and height in the page), which stand in for the
  // frames they were made with: the film comes to rest on a still without a change of sharpness.
  const pen = canvas.getContext('2d');
  pen.imageSmoothingQuality = 'high';
  // The frames are mixed at their own size and scaled up once, the stills added at theirs.
  const mix = Object.assign(document.createElement('canvas'), { width, height }).getContext('2d');
  const rests = new Map(); // number → ImageBitmap of a still
  const frames = new Map(); // number → ImageBitmap, or null while it decodes
  let drawn = null;

  function want(i) {
    if (i < 0 || i >= sizes.length || frames.has(i)) return;
    frames.set(i, null);
    createImageBitmap(new Blob([new Uint8Array(bytes, starts[i], sizes[i])], { type: 'image/webp' })).then((frame) => {
      if (!frames.has(i)) return frame.close(); // the film has moved on
      frames.set(i, frame);
      ready();
    }, ready);
  }

  const frameAt = (i) => rests.get(i) ?? frames.get(i);

  /**
   * Draws the film at a frame position: the frames around it blended, the nearer the stronger. The
   * blend narrows toward a stop, where the still stands alone. Until all of them are decoded, what
   * stands there stays. Returns how many frames the drawn one is off, Infinity while nothing is drawn.
   * With `fade`, two frame numbers, what lies between them is not played: the one fades into the other.
   */
  function show(at, fade = null) {
    const way = drawn === null || at >= drawn ? 1 : -1;
    const [low, high] = fade ?? [Infinity, Infinity];
    const fading = at > low && at < high;
    const i = fading ? (way > 0 ? high : low) : Math.min(Math.floor(at), sizes.length - 1);
    for (const [k, frame] of frames) {
      if (Math.abs(k - i) > KEEP && !fade?.includes(k)) {
        frame?.close();
        frames.delete(k);
      }
    }
    const reach = 1 + Math.min(SOFT, ...stops.map((stop) => Math.abs(stop - at)));
    const blend = []; // [frame, weight]
    const most = at <= low ? Math.min(low, sizes.length - 1) : sizes.length - 1;
    for (let k = Math.max(Math.ceil(at - reach), 0); k <= Math.min(at + reach, most) && !fading; k++) {
      const weight = 1 - Math.abs(k - at) / reach;
      if (weight < 1e-6) continue;
      want(k);
      blend.push([frameAt(k), weight, rests.has(k)]);
    }
    for (const k of fade ?? []) {
      want(k);
      if (fading) blend.push([frameAt(k), k === low ? (high - at) / (high - low) : (at - low) / (high - low), rests.has(k)]);
    }
    for (let k = 1; k <= AHEAD; k++) want(way > 0 ? i + k : i + 1 - k);
    if (at === drawn) return 0;
    if (blend.some(([frame]) => !frame)) return drawn === null ? Infinity : Math.abs(at - drawn);
    // Added with 'lighter', the weighted frames are their exact mix, transparency too.
    const all = blend.reduce((sum, [, weight]) => sum + weight, 0);
    const add = (to, image, weight) => {
      to.globalAlpha = weight;
      to.drawImage(image, 0, 0, to.canvas.width, to.canvas.height);
    };
    for (const to of [mix, pen]) {
      to.globalCompositeOperation = 'source-over';
      to.clearRect(0, 0, to.canvas.width, to.canvas.height);
      to.globalCompositeOperation = 'lighter';
    }
    for (const [frame, weight, still] of blend) if (!still) add(mix, frame, weight / all);
    add(pen, mix.canvas, 1);
    for (const [frame, weight, still] of blend) if (still) add(pen, frame, weight / all);
    drawn = at;
    canvas.dataset.frame = at.toFixed(3);
    return 0;
  }
  return { stops, skip, show, rest: (stop, still) => rests.set(stops[stop], still) };
}
