// The story's film: one file of WebP frames (a little-endian uint32, a JSON header padded to 4 bytes,
// then the frames in order; dev/build_site_films.py writes it). Only the few frames around the one
// shown are decoded: all of them would take about 360 MB.
const KEEP = 6; // decoded frames kept on each side of the one shown

export async function loadFilm(url, canvas, ready) {
  const reply = await fetch(url);
  if (!reply.ok) throw new Error(`${url}: ${reply.status}`);
  const bytes = await reply.arrayBuffer();
  const size = new DataView(bytes).getUint32(0, true);
  const { width, height, stops, sizes } = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 4, size)));
  const starts = [4 + size];
  sizes.forEach((s, i) => starts.push(starts[i] + s));
  if (starts.at(-1) > bytes.byteLength) throw new Error(`${url} is cut short`);
  [canvas.width, canvas.height] = [width, height];
  const pen = canvas.getContext('2d');
  const frames = new Map(); // number → ImageBitmap, or null while it decodes
  let drawn = null;

  function want(i) {
    if (i < 0 || i >= sizes.length || frames.has(i)) return;
    frames.set(i, null);
    createImageBitmap(new Blob([new Uint8Array(bytes, starts[i], sizes[i])], { type: 'image/webp' })).then((frame) => {
      if (!frames.has(i)) return frame.close(); // the scroll has moved on
      frames.set(i, frame);
      ready();
    }, ready);
  }

  /** Draws the film at a frame position, two neighbours blended; false until both are decoded. */
  function show(at) {
    const i = Math.min(Math.floor(at), sizes.length - 1);
    const w = at - i;
    for (const [k, frame] of frames) {
      if (Math.abs(k - i) > KEEP) {
        frame?.close();
        frames.delete(k);
      }
    }
    for (let k = i - 1; k <= i + 2; k++) want(k);
    if (at === drawn) return true;
    const [a, b] = [frames.get(i), w ? frames.get(i + 1) : null];
    if (!a || (w && !b)) return false;
    // Added with 'lighter', the two weighted frames are their exact mix, transparency too.
    pen.globalCompositeOperation = 'copy';
    pen.globalAlpha = 1 - w;
    pen.drawImage(a, 0, 0);
    if (w) {
      pen.globalCompositeOperation = 'lighter';
      pen.globalAlpha = w;
      pen.drawImage(b, 0, 0);
    }
    drawn = at;
    canvas.dataset.frame = at.toFixed(3);
    return true;
  }
  return { stops, show };
}
