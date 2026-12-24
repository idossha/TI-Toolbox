// The opened head in WebGL2: the skin below a target's cut, scan and field on the cut, the target's
// electrodes. Lengths are mm in the head's frame (x to its right, y to its front, z up); a cut's own
// frame has x to the right, y to the front along the cut, z up from it.
import { COVER, FADE as SHOWN, INFERNO } from './field.js';

const PAIR = [
  [0.18, 0.48, 1.0],
  [0.95, 0.73, 0.06],
];
const SKIN = [0.62, 0.65, 0.7];
const HOUSING = [0.1, 0.1, 0.11];
// The stimulation electrode, real size, as a profile of revolution (radius, height above the skin):
// a housing 12.6 mm across and 2.2 mm high, a skirt 1.5 mm into the skin so that it never floats,
// and inside the housing a back domed 0.35 mm.
const RING = [[6.3, -1.5], [6.3, 2.2], [4.3, 2.2], [4.3, 1.2]];
const BACK = Array.from({ length: 7 }, (_, i) => [4.3 * (1 - i / 6), 1.2 + 0.35 * (1 - (1 - i / 6) ** 2)]);
// A change of target, in parts of its time. The lower of the two cuts is the floor of the open head
// all the while: going down, the upper cut fades out and the skin's edge comes down after it; going
// up, the edge rises first and the upper cut fades in on it, so that no cut floats over the skin.
const DOWN = { fade: [0, 0.35], travel: [0.2, 1] };
const UP = { fade: [0.65, 1], travel: [0, 0.8] };

const VERTEX = `in vec3 at, normal; uniform mat4 P, V; out vec3 n, p, w;
void main() { vec4 q = V * vec4(at, 1.); p = q.xyz; n = mat3(V) * normal; w = at; gl_Position = P * q; }`;
const SURFACE = `in vec3 n, p, w; uniform vec3 base; uniform vec4 clip; uniform vec2 low; uniform float cover; out vec4 o;
void main() {
  if (dot(clip.xyz, w) > clip.w) discard;
  vec3 N = normalize(n), v = normalize(-p);
  if (dot(N, v) < 0.) N = -N;
  float key = max(dot(N, normalize(vec3(-.45, .75, .6))), 0.), fill = max(dot(N, normalize(vec3(.8, .1, .35))), 0.);
  vec3 c = base * (.34 + .2 * (.5 + .5 * N.y) + .56 * key + .16 * fill);
  float a = cover * smoothstep(low.x, low.y, w.z);
  o = vec4(c * a, a);
}`;
const FLAT = `in vec2 at; uniform mat4 P, V, M; out vec2 p; void main() { p = at; gl_Position = P * V * M * vec4(at, 0., 1.); }`;
const CUT = `in vec2 p; uniform sampler2D scan, blue, yellow, inside, colours;
uniform vec3 scanAt, fieldAt; uniform vec2 scanSize, fieldSize, current, range, fade; uniform float cover, show; out vec4 o;
float envelope(float aa, float bb, float ab) {
  float low = min(aa, bb), d = abs(ab);
  return 2. * sqrt(low <= d ? low : (aa * bb - d * d) / (aa + bb - 2. * d));
}
void main() {
  vec2 s = (vec2(p.x - scanAt.x, scanAt.y - p.y) / scanAt.z + .5) / scanSize;
  vec2 f = (vec2(p.x - fieldAt.x, fieldAt.y - p.y) / fieldAt.z + .5) / fieldSize;
  vec3 a = texture(blue, f).xyz * current.x, b = texture(yellow, f).xyz * current.y;
  float e = envelope(dot(a, a), dot(b, b), dot(a, b));
  float in_ = smoothstep(.35, .65, texture(inside, f).r);
  vec3 hot = texture(colours, vec2((clamp((e - range.x) / (range.y - range.x), 0., 1.) * 255. + .5) / 256., .5)).rgb;
  o = vec4(mix(vec3(texture(scan, s).r * .94), hot, cover * in_ * smoothstep(fade.x, fade.y, e)), 1.) * show;
}`;
const LINE = `in vec3 at; uniform mat4 P, V, M; void main() { gl_Position = P * V * M * vec4(at, 1.); }`;
const PLAIN = `uniform vec4 colour; out vec4 o; void main() { o = vec4(colour.rgb * colour.a, colour.a); }`;

const sub = (a, b) => a.map((x, i) => x - b[i]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => a.map((x) => x / (Math.hypot(...a) || 1));
const mix = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
export const ease = (t, [from, to] = [0, 1]) => {
  const x = Math.min(1, Math.max(0, (t - from) / (to - from)));
  return x * x * (3 - 2 * x);
};

/** Where the camera stands: `turn` degrees around the head from behind, `lift` degrees up. */
const DISTANCE = 900;
const HALF_HEIGHT = 116;
// The skin fades out toward the mouth, mm up.
const LOW = [-94, -46];
const NOWHERE = [0, 0, 0, 1];

/** Returns null where WebGL2 is missing: the page keeps the still picture. `skin` is the first file's data. */
export function createHead(canvas, skin) {
  const gl = canvas.getContext('webgl2', { antialias: true });
  if (!gl) return null;

  const compile = (type, source) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, '#version 300 es\nprecision highp float;\n' + source);
    gl.compileShader(s);
    return s;
  };
  const program = (vertex, fragment) => {
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl.VERTEX_SHADER, vertex));
    gl.attachShader(p, compile(gl.FRAGMENT_SHADER, fragment));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(p) || 'the scene did not compile');
    }
    const at = {};
    return { p, u: (name) => (at[name] ??= gl.getUniformLocation(p, name)) };
  };
  const solid = program(VERTEX, SURFACE);
  const cut = program(FLAT, CUT);
  const line = program(LINE, PLAIN);

  const shape = (prog, attributes, index) => {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    let count = 0;
    for (const [name, values, size] of attributes) {
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, values, gl.STATIC_DRAW);
      const where = gl.getAttribLocation(prog.p, name);
      gl.enableVertexAttribArray(where);
      gl.vertexAttribPointer(where, size, gl.FLOAT, false, 0, 0);
      count = values.length / size;
    }
    if (index) {
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, index, gl.STATIC_DRAW);
    }
    gl.bindVertexArray(null);
    return (mode) => {
      gl.bindVertexArray(vao);
      if (index) gl.drawElements(mode, index.length, gl.UNSIGNED_SHORT, 0);
      else gl.drawArrays(mode, 0, count);
    };
  };

  const mm = (a) => Float32Array.from(a, (x) => x / 64);
  const skinAt = mm(skin.skin);
  const head = shape(solid, [['at', skinAt, 3], ['normal', normals(skinAt, skin.skinFaces), 3]], skin.skinFaces);

  const texture = (internal, w, h, format, type, pixels) => {
    const made = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, made);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, pixels);
    for (const side of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, side, gl.LINEAR);
    for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, side, gl.CLAMP_TO_EDGE);
    return made;
  };
  const colours = texture(gl.RGB8, 256, 1, gl.RGB, gl.UNSIGNED_BYTE, INFERNO);

  /** Everything a target draws, made once when its file has come. */
  const targets = {};
  function add(id, { head: h, data }) {
    const [scanH, scanW] = h.arrays.t1.shape;
    const [fieldH, fieldW] = h.arrays.labels.shape;
    const n = fieldW * fieldH;
    const [right, front, up] = h.axes;
    const edge = mm(data.rim);
    // The cut as z = c + s y, which blends from one target's to another's.
    const s = -up[1] / up[2];
    targets[id] = {
      head: h,
      centre: h.view.centre,
      plane: [s, h.origin[2] - s * h.origin[1]],
      M: new Float32Array([...right, 0, ...front, 0, ...up, 0, ...h.origin, 1]),
      scanSize: [scanW, scanH],
      fieldSize: [fieldW, fieldH],
      maps: {
        scan: texture(gl.R8, scanW, scanH, gl.RED, gl.UNSIGNED_BYTE, data.t1),
        inside: texture(gl.R8, fieldW, fieldH, gl.RED, gl.UNSIGNED_BYTE, data.inside.map((x) => x * 255)),
        ...Object.fromEntries(
          ['blue', 'yellow'].map((pair) => {
            const f = data[pair];
            const values = Float32Array.from({ length: n * 3 }, (_, k) => f[(k % 3) * n + ((k / 3) | 0)] * h.field.unit);
            return [pair, texture(gl.RGB16F, fieldW, fieldH, gl.RGB, gl.FLOAT, values)];
          })
        ),
      },
      face: shape(cut, [['at', mm(data.cap), 2]], data.capFaces),
      rim: shape(line, [
        ['at', Float32Array.from({ length: (edge.length / 2) * 3 }, (_, i) => (i % 3 < 2 ? edge[((i / 3) | 0) * 2 + (i % 3)] : 0.2)), 3],
      ]),
      // The target's outline on the cut, so that a visitor sees where it is.
      outline: h.outline.map((ring) => shape(line, [['at', Float32Array.from(ring.flatMap(([x, y]) => [x, y, 0.25])), 3]])),
      electrodes: ['blue', 'yellow'].flatMap((pair, i) =>
        h.pairs[pair].flatMap((name) => {
          const at = h.electrodes[name];
          const [foot, normal] = [at.slice(0, 3), at.slice(3)];
          return [
            [HOUSING, revolve(RING, foot, normal)],
            [PAIR[i], revolve(BACK, foot, normal)],
          ].map(([colour, [p, q]]) => ({ colour, draw: shape(solid, [['at', p, 3], ['normal', q, 3]]) }));
        })
      ),
    };
  }

  let camera = null;
  function look({ turn, lift }, centre) {
    const a = (turn * Math.PI) / 180;
    const e = (lift * Math.PI) / 180;
    const back = [Math.cos(e) * Math.sin(a), -Math.cos(e) * Math.cos(a), Math.sin(e)];
    const right = unit(cross([0, 0, 1], back));
    const up = cross(back, right);
    const eye = centre.map((c, i) => c + back[i] * DISTANCE);
    const f = DISTANCE / HALF_HEIGHT;
    const aspect = canvas.width / canvas.height;
    // A canvas narrower than the head is wide shows the whole head, smaller.
    const zoom = f * Math.min(1, aspect / 0.98);
    const [near, far] = [DISTANCE - 300, DISTANCE + 300];
    camera = {
      eye, right, up, back, zoom, aspect,
      V: new Float32Array([0, 1, 2].flatMap((i) => [right[i], up[i], back[i], 0]).concat([-dot(right, eye), -dot(up, eye), -dot(back, eye), 1])),
      P: new Float32Array([zoom / aspect, 0, 0, 0, 0, zoom, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0]),
    };
  }

  let shown = null;
  return {
    add,
    /**
     * Draws `view.target` with the colour scale from `view.low` to the target's strongest value;
     * while `view.from` is set, the change from that target, `view.t` of the way.
     */
    draw(view) {
      const ratio = Math.min(devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth * ratio);
      const h = Math.round(canvas.clientHeight * ratio);
      if (!w || !h) return;
      if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
      const to = (shown = targets[view.target]);
      const from = view.from && view.t < 1 ? targets[view.from] : null;
      const t = from ? view.t : 1;
      look(view, from ? mix(from.centre, to.centre, ease(t)) : to.centre);
      const rises = from && to.plane[1] > from.plane[1];
      const { fade, travel } = rises ? UP : DOWN;
      const [s, c] = from ? mix(from.plane, to.plane, ease(t, travel)) : to.plane;

      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      const use = (prog) => {
        gl.useProgram(prog.p);
        gl.uniformMatrix4fv(prog.u('P'), false, camera.P);
        gl.uniformMatrix4fv(prog.u('V'), false, camera.V);
      };

      use(solid);
      gl.uniform1f(solid.u('cover'), 1);
      gl.uniform3fv(solid.u('base'), SKIN);
      gl.uniform4f(solid.u('clip'), 0, -s, 1, c);
      gl.uniform2fv(solid.u('low'), LOW);
      head(gl.TRIANGLES);

      // A target, how much of its cut shows, and how much of its electrodes; the lower cut first.
      const upper = ease(t, fade);
      const shows = [[to, rises ? upper : 1, ease(t, [0.5, 1])]];
      if (from) shows[rises ? 'unshift' : 'push']([from, rises ? 1 : 1 - upper, 1 - ease(t, [0, 0.5])]);
      for (const [target, show, worn] of shows) {
        use(cut);
        gl.uniformMatrix4fv(cut.u('M'), false, target.M);
        Object.entries({ ...target.maps, colours }).forEach(([name, map], i) => {
          gl.activeTexture(gl.TEXTURE0 + i);
          gl.bindTexture(gl.TEXTURE_2D, map);
          gl.uniform1i(cut.u(name), i);
        });
        const { scan, field, top } = target.head;
        gl.uniform3f(cut.u('scanAt'), scan.x, scan.y, scan.step);
        gl.uniform3f(cut.u('fieldAt'), field.x, field.y, field.step);
        gl.uniform2fv(cut.u('scanSize'), target.scanSize);
        gl.uniform2fv(cut.u('fieldSize'), target.fieldSize);
        gl.uniform2f(cut.u('current'), 1 + view.split, 1 - view.split);
        gl.uniform2f(cut.u('range'), view.low, top);
        gl.uniform2fv(cut.u('fade'), SHOWN);
        gl.uniform1f(cut.u('cover'), COVER);
        gl.uniform1f(cut.u('show'), show);
        target.face(gl.TRIANGLES);

        use(line);
        gl.uniformMatrix4fv(line.u('M'), false, target.M);
        gl.uniform4f(line.u('colour'), ...SKIN.map((v) => v * 1.35), show * worn);
        target.rim(gl.LINE_STRIP);
        gl.uniform4f(line.u('colour'), 1, 1, 1, 0.85 * show);
        for (const ring of target.outline) ring(gl.LINE_LOOP);

        // Each electrode twice: as it is, and faintly through the head where the head hides it.
        use(solid);
        gl.uniform4fv(solid.u('clip'), NOWHERE);
        gl.uniform2f(solid.u('low'), -1e4, 1 - 1e4);
        for (const [depth, cover] of [[gl.LESS, 1], [gl.GREATER, 0.22]]) {
          gl.depthFunc(depth);
          gl.depthMask(depth === gl.LESS);
          gl.uniform1f(solid.u('cover'), cover * worn);
          for (const e of target.electrodes) {
            gl.uniform3fv(solid.u('base'), e.colour);
            e.draw(gl.TRIANGLES);
          }
        }
        gl.depthFunc(gl.LESS);
        gl.depthMask(true);
      }
    },

    /** A point of the shown cut's frame in CSS pixels from the canvas's top left corner. */
    project([x, y, z]) {
      const { origin, axes } = shown.head;
      const d = sub(origin.map((o, i) => o + axes[0][i] * x + axes[1][i] * y + axes[2][i] * z), camera.eye);
      const depth = -dot(d, camera.back);
      return [
        (1 + (dot(d, camera.right) * camera.zoom) / camera.aspect / depth) * 0.5 * canvas.clientWidth,
        (1 - (dot(d, camera.up) * camera.zoom) / depth) * 0.5 * canvas.clientHeight,
      ];
    },

    /** The point of the shown cut under a CSS pixel, in the cut's frame. */
    pick(px, py) {
      const { origin, axes } = shown.head;
      const x = ((px / canvas.clientWidth) * 2 - 1) * (camera.aspect / camera.zoom);
      const y = (1 - (py / canvas.clientHeight) * 2) / camera.zoom;
      const ray = [0, 1, 2].map((i) => camera.right[i] * x + camera.up[i] * y - camera.back[i]);
      const t = dot(sub(origin, camera.eye), axes[2]) / dot(ray, axes[2]);
      const at = sub(camera.eye.map((e, i) => e + ray[i] * t), origin);
      return [dot(at, axes[0]), dot(at, axes[1])];
    },
  };
}

function normals(at, faces) {
  const n = new Float32Array(at.length);
  for (let i = 0; i < faces.length; i += 3) {
    const [a, b, c] = [faces[i] * 3, faces[i + 1] * 3, faces[i + 2] * 3];
    const u = [at[b] - at[a], at[b + 1] - at[a + 1], at[b + 2] - at[a + 2]];
    const v = [at[c] - at[a], at[c + 1] - at[a + 1], at[c + 2] - at[a + 2]];
    const f = cross(u, v);
    for (const k of [a, b, c]) for (let j = 0; j < 3; j++) n[k + j] += f[j];
  }
  return n;
}

/** A profile of (radius, height) turned around `up` at `foot`, as triangles with their normals. */
function revolve(profile, foot, up, sides = 48) {
  const x = unit(cross(Math.abs(up[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0], up));
  const y = cross(up, x);
  const at = [];
  const normal = [];
  for (let k = 0; k + 1 < profile.length; k++) {
    const [[r0, h0], [r1, h1]] = [profile[k], profile[k + 1]];
    const long = Math.hypot(r1 - r0, h1 - h0);
    const [out, rise] = [(h1 - h0) / long, (r0 - r1) / long];
    const point = (i, r, h) => {
      const a = (i / sides) * 2 * Math.PI;
      const d = x.map((v, j) => v * Math.cos(a) + y[j] * Math.sin(a));
      return [foot.map((f, j) => f + d[j] * r + up[j] * h), d.map((v, j) => v * out + up[j] * rise)];
    };
    for (let i = 0; i < sides; i++) {
      const [p, q, r, s] = [point(i, r0, h0), point(i + 1, r0, h0), point(i + 1, r1, h1), point(i, r1, h1)];
      for (const [position, n] of [p, q, r, p, r, s]) {
        at.push(...position);
        normal.push(...n);
      }
    }
  }
  return [new Float32Array(at), new Float32Array(normal)];
}
