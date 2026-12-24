// The story's film: one shot in two H.264 files, played forward and played backward
// (dev/build_site_films.py story). Each frame holds the picture's colour, multiplied by its alpha, above
// that alpha as grey; WebGL lays it onto the transparent canvas, so one file serves both themes and the
// browser decodes it off the main thread. The film plays on its own clock and comes to rest on the step's
// still, which the canvas draws too: the still in the page then takes over without a change.
const DEPART = 160; // ms from a still into the film
const ARRIVE = 12; // frames in which the film turns into the still it comes to rest on
const CUT = 220; // ms from what was drawn into the film, where the film jumps or turns round
const STALL = 1500; // ms without a frame after which a crossing gives way to its step's still; the second time, for good

const VERTEX = `attribute vec2 p;
varying vec2 uv;
void main() { uv = vec2(p.x + 1.0, 1.0 - p.y) / 2.0; gl_Position = vec4(p, 0.0, 1.0); }`;
// mix(mix(held, film, cut), still, arrive), all premultiplied. `seam`, half a texel of the file's height,
// keeps the colour's samples out of the alpha's half and the alpha's out of the colour's.
const FRAGMENT = `precision mediump float;
varying vec2 uv;
uniform sampler2D held, live, still;
uniform float heldFilm, cut, arrive, seam;
vec4 film(sampler2D t) {
  vec3 c = texture2D(t, vec2(uv.x, min(uv.y * 0.5, 0.5 - seam))).rgb;
  float a = texture2D(t, vec2(uv.x, max(0.5 + uv.y * 0.5, 0.5 + seam))).g;
  return vec4(min(c, vec3(a)), a);
}
void main() {
  vec4 was = heldFilm > 0.5 ? film(held) : texture2D(held, uv);
  gl_FragColor = mix(mix(was, film(live), cut), texture2D(still, uv), arrive);
}`;

async function open(url) {
  const reply = await fetch(url);
  if (!reply.ok) throw new Error(`${url}: ${reply.status}`);
  const video = document.createElement('video');
  Object.assign(video, { muted: true, defaultMuted: true, playsInline: true, disableRemotePlayback: true, preload: 'auto', src: URL.createObjectURL(await reply.blob()) });
  await new Promise((done, fail) => {
    video.addEventListener('loadeddata', done, { once: true });
    video.addEventListener('error', () => fail(video.error), { once: true });
  });
  return video;
}

/** Linear between knots, `xs` rising. */
function along(x, xs, ys) {
  let k = 1;
  while (k < xs.length - 1 && x > xs[k]) k++;
  return ys[k - 1] + ((ys[k] - ys[k - 1]) * (x - xs[k - 1])) / (xs[k] - xs[k - 1]);
}

/**
 * Loads the film that `root` names (data-film: frames a second, each step's frame in both files and the
 * knots between their frames; data-ahead and data-back: the files) onto `canvas`, with `stills`, the
 * steps' pictures. Rejects where the browser cannot play it. `film.go(i)` crosses to step i,
 * `film.stand(i)` is there at once; `film.onframe(frame)` follows each frame drawn (its number in the
 * forward file), `film.onrest(i, still)` each rest, `still` false where the film came to rest before
 * that picture had loaded: the canvas then keeps the film's frame. `film.onquit()` says the film has
 * stopped for good (a refused play, a second stall, a lost WebGL context): the stills take over.
 */
export async function loadFilm(root, canvas, stills) {
  const { fps, stops, back, knots } = JSON.parse(root.dataset.film);
  if (!document.createElement('video').canPlayType('video/mp4; codecs="avc1.640033"')) throw new Error('this browser plays no H.264');
  const gl = canvas.getContext('webgl', { premultipliedAlpha: true, antialias: false, depth: false });
  if (!gl) throw new Error('no WebGL');
  const files = await Promise.all([root.dataset.ahead, root.dataset.back].map(open));
  const frames = [stops, back]; // each step's frame in each file
  const ahead = knots.map(([f]) => f);
  const behind = knots.map(([, b]) => b);
  const into = [(f) => f, (f) => along(f, ahead, behind)]; // a forward frame's number in file 0 or 1
  const from = [(n) => n, (n) => along(n, [...behind].reverse(), [...ahead].reverse())];

  const program = gl.createProgram();
  for (const [type, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, text);
    gl.compileShader(s);
    gl.attachShader(program, s);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program) || 'no shader');
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const corner = gl.getAttribLocation(program, 'p');
  gl.enableVertexAttribArray(corner);
  gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0);
  const where = Object.fromEntries(['held', 'live', 'still', 'heldFilm', 'cut', 'arrive', 'seam'].map((n) => [n, gl.getUniformLocation(program, n)]));
  ['held', 'live', 'still'].forEach((n, unit) => gl.uniform1i(where[n], unit));
  gl.uniform1f(where.seam, 0.5 / files[0].videoHeight);
  const texture = () => {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return t;
  };
  const none = texture();
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
  const films = [texture(), texture()]; // the frame playing, and the one held while the film jumps or turns
  const pictures = new Map(); // step → its still as a texture
  /** The still of step i as a texture, or null while it has not loaded. */
  function picture(i) {
    const img = stills[i];
    if (!img.complete || !img.naturalWidth) return null;
    if (!pictures.has(i)) {
      const t = texture();
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      pictures.set(i, t);
    }
    return pictures.get(i);
  }
  // Each still goes to the graphics card while nothing plays, not in the middle of a crossing.
  const later = window.requestIdleCallback ?? setTimeout;
  stills.forEach((img, i) => (img.complete ? later(() => picture(i)) : img.addEventListener('load', () => later(() => picture(i)), { once: true })));

  const film = { onframe() {}, onrest() {}, onquit() {}, go, stand };
  let file = 0; // the file that plays
  let live = 0; // the texture it plays into
  let goal = -1; // the step it plays to, or -1 at rest
  let rest = 0; // the step it rests at
  let drawn = stops[0]; // the forward frame drawn last
  let held = null; // what the film comes out of: { texture, film, ms, since } (since: its first frame)
  let turn = 0; // counts the plans: a seek that ends late belongs to an old one

  /** Draws file frame `n` (forward frame `f`) out of what is held and into `still` by `arrive`. */
  function draw(f, n, arrive, still) {
    const cut = held ? (held.since === undefined ? 0 : Math.min((performance.now() - held.since) / held.ms, 1)) : 1;
    Object.assign(canvas.dataset, { frame: String(f), n: String(n), file: String(file), mix: cut === 1 && !(still && arrive) ? 'film' : 'mixed' });
    [held?.texture ?? none, films[live], still ?? none].forEach((t, unit) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, t);
    });
    gl.uniform1f(where.heldFilm, held?.film ? 1 : 0);
    gl.uniform1f(where.cut, cut);
    gl.uniform1f(where.arrive, still ? arrive : 0);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (cut === 1) held = null;
  }

  /** Both files at step i: a crossing either way starts there at once, from a key frame. */
  function park(i) {
    files.forEach((video, k) => {
      video.pause();
      video.currentTime = (frames[k][i] + 0.25) / fps;
    });
  }

  function frame(video, plan, time) {
    if (plan !== turn || goal < 0 || video !== files[file]) return; // an old plan, or come to rest by the file's end
    const n = Math.round(time * fps);
    const to = frames[file][goal];
    const done = n >= to;
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, films[live]);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, video); // RGBA: Chromium's copy on the GPU, 10 % faster here than RGB
    if (held && held.since === undefined) held.since = performance.now();
    const still = picture(goal);
    drawn = done ? stops[goal] : from[file](n);
    draw(drawn, n, done ? 1 : Math.max(0, 1 - (to - n) / ARRIVE), still);
    if (done) {
      clearTimeout(stalled);
      [rest, goal] = [goal, -1];
      park(rest);
      film.onrest(rest, Boolean(still));
      return;
    }
    film.onframe(drawn);
    watch(video, plan, n !== shown);
    shown = n;
  }
  let [stalled, shown, strikes] = [0, -1, 0];
  /** Where no frame comes for STALL ms, the step's still shows; the second time, the stills stay. */
  function arm(plan, due) {
    clearTimeout(stalled);
    stalled = setTimeout(() => {
      if (plan !== turn || goal < 0) return;
      // A seek is not a frame due, and a hidden tab draws none: neither is a broken decoder.
      if (due && !document.hidden && strikes++) quit();
      else stand(goal);
    }, STALL);
  }
  function watch(video, plan, moved = true) {
    // A decoder that stops (one that claims H.264 and plays none) leaves the step's still, not a frozen frame.
    if (moved) arm(plan, true);
    if (video.requestVideoFrameCallback) video.requestVideoFrameCallback((now, meta) => frame(video, plan, meta.mediaTime));
    else requestAnimationFrame(() => frame(video, plan, video.currentTime));
  }
  // A file's last frame may come without a callback: its end is that frame.
  files.forEach((video) => video.addEventListener('ended', () => goal >= 0 && frame(video, turn, video.duration)));

  /** Plays file `way` (0 forward, 1 backward) from forward frame `at` to step `goal`. */
  async function play(way, at, plan) {
    const video = files[way];
    const n = into[way](at);
    if (way !== file || Math.abs(video.currentTime * fps - 0.25 - n) > 0.5) {
      files[file].pause();
      arm(plan, false); // a seek that never ends
      video.currentTime = (n + 0.25) / fps;
      await new Promise((done) => video.addEventListener('seeked', done, { once: true }));
      if (plan !== turn) return;
    }
    file = way;
    // Refused (Low Power Mode, an autoplay rule), it would be refused again: the stills stay. A pause cuts
    // a play short with AbortError, which is no refusal.
    await video.play().catch((error) => error.name !== 'AbortError' && quit());
    if (plan === turn) watch(video, plan);
  }

  /**
   * Crosses to step i from where the film is. Past a stop on the way, it jumps to the one before i;
   * but on its way to a step, it plays on to the next one.
   */
  function go(i) {
    if (i === (goal < 0 ? rest : goal)) return;
    const way = stops[i] > drawn ? 0 : 1;
    const on = goal >= 0 && way === file; // on its way, this way
    const between = stops.some((s, k) => !(on && k === goal) && (way ? s < drawn - 0.5 && s > stops[i] : s > drawn + 0.5 && s < stops[i]));
    if (on && !between) return void (goal = i);
    const plan = ++turn;
    const still = goal < 0 ? picture(rest) : null;
    // What shows now stays drawn, and the film comes out of it: the still at rest, else the frame playing.
    if (still) {
      held = { texture: still, film: false, ms: between ? CUT : DEPART };
      draw(drawn, frames[file][rest], 0, null);
      film.onframe(drawn);
    } else if (goal >= 0 && (between || way !== file)) {
      held = { texture: films[live], film: true, ms: CUT };
      live = 1 - live;
    }
    goal = i;
    play(way, between ? stops[i + (way ? 1 : -1)] : drawn, plan);
  }

  /** No more films this visit: nothing plays or waits, and the page shows its stills. */
  function quit() {
    ++turn;
    goal = -1;
    clearTimeout(stalled);
    files.forEach((video) => video.pause());
    film.onquit();
  }
  // A GPU reset leaves a canvas that draws nothing: the stills take over rather than a restored context.
  canvas.addEventListener('webglcontextlost', quit, { once: true });

  /** At step i at once, nothing played: where nobody sees the picture. */
  function stand(i) {
    ++turn;
    [rest, goal, held, drawn] = [i, -1, null, stops[i]];
    Object.assign(canvas.dataset, { frame: String(drawn), n: String(frames[file][i]) });
    park(i);
    film.onrest(i, true);
  }

  return film;
}
