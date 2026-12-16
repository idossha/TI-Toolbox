// The opened head in WebGL2: skin below the cut, scan and field on the cut, a montage's electrodes.
// Lengths are mm in the cut's frame: x to the head's right, y to its front, z up from the cut.
import { COVER, FADE, INFERNO, RANGE } from './field.js';

const PAIR = [
  [0.18, 0.48, 1.0],
  [0.95, 0.73, 0.06],
];
const SKIN = [0.62, 0.65, 0.7];

const VERTEX = `in vec3 at, normal; uniform mat4 P, V; out vec3 n, p; out float z;
void main() { vec4 q = V * vec4(at, 1.); p = q.xyz; n = mat3(V) * normal; z = at.z; gl_Position = P * q; }`;
const SURFACE = `in vec3 n, p; in float z; uniform vec3 base; uniform float cover; out vec4 o;
void main() {
  vec3 N = normalize(n), v = normalize(-p);
  if (dot(N, v) < 0.) N = -N;
  float key = max(dot(N, normalize(vec3(-.45, .75, .6))), 0.), fill = max(dot(N, normalize(vec3(.8, .1, .35))), 0.);
  vec3 c = base * (.34 + .2 * (.5 + .5 * N.y) + .56 * key + .16 * fill);
  float a = cover * smoothstep(-112., -64., z);
  o = vec4(c * a, a);
}`;
const FLAT = `in vec2 at; uniform mat4 P, V; out vec2 p; void main() { p = at; gl_Position = P * V * vec4(at, 0., 1.); }`;
const CUT = `in vec2 p; uniform sampler2D scan, left, right, inside, colours;
uniform vec3 scanAt, fieldAt; uniform vec2 scanSize, fieldSize, current, range, fade; uniform float cover; out vec4 o;
float envelope(float aa, float bb, float ab) {
  float low = min(aa, bb), d = abs(ab);
  return 2. * sqrt(low <= d ? low : (aa * bb - d * d) / (aa + bb - 2. * d));
}
void main() {
  vec2 s = (vec2(p.x - scanAt.x, scanAt.y - p.y) / scanAt.z + .5) / scanSize;
  vec2 f = (vec2(p.x - fieldAt.x, fieldAt.y - p.y) / fieldAt.z + .5) / fieldSize;
  vec3 a = texture(left, f).xyz * current.x, b = texture(right, f).xyz * current.y;
  float e = envelope(dot(a, a), dot(b, b), dot(a, b));
  float in_ = smoothstep(.35, .65, texture(inside, f).r);
  vec3 hot = texture(colours, vec2((clamp((e - range.x) / (range.y - range.x), 0., 1.) * 255. + .5) / 256., .5)).rgb;
  o = vec4(mix(vec3(texture(scan, s).r * .94), hot, cover * in_ * smoothstep(fade.x, fade.y, e)), 1.);
}`;
const LINE = `in vec3 at; uniform mat4 P, V; void main() { gl_Position = P * V * vec4(at, 1.); }`;
const PLAIN = `uniform vec4 colour; out vec4 o; void main() { o = vec4(colour.rgb * colour.a, colour.a); }`;

const sub = (a, b) => a.map((x, i) => x - b[i]);
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => a.map((x) => x / (Math.hypot(...a) || 1));

/** Where the camera stands: `turn` degrees around the head from behind, `lift` degrees up. */
const CENTRE = [0, 3, -31];
const DISTANCE = 900;
const HALF_HEIGHT = 116;

/** Returns null where WebGL2 is missing: the page keeps the still picture. */
export function createHead(canvas, { head, data }) {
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
  const skinAt = mm(data.skin);
  const skinNormal = normals(skinAt, data.skinFaces);
  const skin = shape(solid, [['at', skinAt, 3], ['normal', skinNormal, 3]], data.skinFaces);
  const face = shape(cut, [['at', mm(data.cap), 2]], data.capFaces);
  const edge = mm(data.rim);
  const rim = shape(line, [
    ['at', Float32Array.from({ length: (edge.length / 2) * 3 }, (_, i) => (i % 3 < 2 ? edge[((i / 3) | 0) * 2 + (i % 3)] : 0.2)), 3],
  ]);

  const texture = (internal, w, h, format, type, pixels) => {
    const made = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, made);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    gl.texImage2D(gl.TEXTURE_2D, 0, internal, w, h, 0, format, type, pixels);
    for (const side of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, side, gl.LINEAR);
    for (const side of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, side, gl.CLAMP_TO_EDGE);
    return made;
  };
  const [scanH, scanW] = head.arrays.t1.shape;
  const [fieldH, fieldW] = head.arrays.labels.shape;
  const scan = texture(gl.R8, scanW, scanH, gl.RED, gl.UNSIGNED_BYTE, data.t1);
  const inside = texture(gl.R8, fieldW, fieldH, gl.RED, gl.UNSIGNED_BYTE, data.inside.map((x) => x * 255));
  const colours = texture(gl.RGB8, 256, 1, gl.RGB, gl.UNSIGNED_BYTE, INFERNO);

  /** A montage's two fields and four electrodes, made when it is first shown. */
  const made = {};
  const montage = (id) =>
    (made[id] ??= {
      fields: ['left', 'right'].map((side) => {
        const pair = data[`${id}_${side}`];
        const n = fieldW * fieldH;
        const values = Float32Array.from({ length: n * 3 }, (_, k) => pair[(k % 3) * n + ((k / 3) | 0)] * head.field.unit);
        return texture(gl.RGB16F, fieldW, fieldH, gl.RGB, gl.FLOAT, values);
      }),
      electrodes: ['left', 'right'].flatMap((side, i) =>
        head.montages[id][side].map((name) => {
          const at = head.electrodes[name];
          const [p, n] = disc(at, outward(at, skinAt, skinNormal), 6, 4.5);
          return { colour: PAIR[i], draw: shape(solid, [['at', p, 3], ['normal', n, 3]]) };
        })
      ),
    });

  let camera = null;
  function look({ turn, lift }) {
    const a = (turn * Math.PI) / 180;
    const e = (lift * Math.PI) / 180;
    const back = [Math.cos(e) * Math.sin(a), -Math.cos(e) * Math.cos(a), Math.sin(e)];
    const right = unit(cross([0, 0, 1], back));
    const up = cross(back, right);
    const eye = CENTRE.map((c, i) => c + back[i] * DISTANCE);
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

  return {
    draw(view) {
      const ratio = Math.min(devicePixelRatio || 1, 2);
      const w = Math.round(canvas.clientWidth * ratio);
      const h = Math.round(canvas.clientHeight * ratio);
      if (!w || !h) return;
      if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
      look(view);
      const { fields, electrodes } = montage(view.montage);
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
      skin(gl.TRIANGLES);

      use(cut);
      const maps = { scan, left: fields[0], right: fields[1], inside, colours };
      Object.entries(maps).forEach(([name, map], i) => {
        gl.activeTexture(gl.TEXTURE0 + i);
        gl.bindTexture(gl.TEXTURE_2D, map);
        gl.uniform1i(cut.u(name), i);
      });
      gl.uniform3f(cut.u('scanAt'), head.scan.x, head.scan.y, head.scan.step);
      gl.uniform3f(cut.u('fieldAt'), head.field.x, head.field.y, head.field.step);
      gl.uniform2f(cut.u('scanSize'), scanW, scanH);
      gl.uniform2f(cut.u('fieldSize'), fieldW, fieldH);
      gl.uniform2f(cut.u('current'), 1 + view.split, 1 - view.split);
      gl.uniform2fv(cut.u('range'), RANGE);
      gl.uniform2fv(cut.u('fade'), FADE);
      gl.uniform1f(cut.u('cover'), COVER);
      face(gl.TRIANGLES);

      use(line);
      gl.uniform4f(line.u('colour'), ...SKIN.map((c) => c * 1.35), 1);
      rim(gl.LINE_STRIP);

      // Each electrode twice: as it is, and faintly through the head where the head hides it.
      use(solid);
      for (const e of electrodes) {
        gl.uniform3fv(solid.u('base'), e.colour);
        gl.uniform1f(solid.u('cover'), 1);
        e.draw(gl.TRIANGLES);
      }
      gl.depthFunc(gl.GREATER);
      gl.depthMask(false);
      for (const e of electrodes) {
        gl.uniform3fv(solid.u('base'), e.colour);
        gl.uniform1f(solid.u('cover'), 0.22);
        e.draw(gl.TRIANGLES);
      }
      gl.depthFunc(gl.LESS);
      gl.depthMask(true);
    },

    /** A point of the cut's frame in CSS pixels from the canvas's top left corner. */
    project(point) {
      const d = sub(point, camera.eye);
      const depth = -dot(d, camera.back);
      return [
        (1 + (dot(d, camera.right) * camera.zoom) / camera.aspect / depth) * 0.5 * canvas.clientWidth,
        (1 - (dot(d, camera.up) * camera.zoom) / depth) * 0.5 * canvas.clientHeight,
      ];
    },

    /** The point of the cut under a CSS pixel. */
    pick(px, py) {
      const x = ((px / canvas.clientWidth) * 2 - 1) * (camera.aspect / camera.zoom);
      const y = (1 - (py / canvas.clientHeight) * 2) / camera.zoom;
      const ray = [0, 1, 2].map((i) => camera.right[i] * x + camera.up[i] * y - camera.back[i]);
      const t = -camera.eye[2] / ray[2];
      return [camera.eye[0] + ray[0] * t, camera.eye[1] + ray[1] * t];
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

/** The scalp's outward direction around a point: the mean normal within 12 mm. */
function outward(point, at, normal) {
  let sum = [0, 0, 0];
  for (let i = 0; i < at.length; i += 3) {
    if (Math.hypot(at[i] - point[0], at[i + 1] - point[1], at[i + 2] - point[2]) > 12) continue;
    sum = sum.map((s, j) => s + normal[i + j]);
  }
  const n = unit(sum);
  return n[0] * point[0] + n[1] * point[1] < 0 ? n.map((x) => -x) : n;
}

/** A disc on the scalp, as triangles: `radius` wide and `height` tall, facing `up`. */
function disc(centre, up, radius, height, sides = 48) {
  const x = unit(cross([0, 0, 1], up));
  const y = cross(up, x);
  const around = (i) => {
    const a = (i / sides) * 2 * Math.PI;
    return x.map((v, j) => v * Math.cos(a) + y[j] * Math.sin(a));
  };
  const on = (i, level) => around(i).map((v, j) => centre[j] + v * radius + up[j] * level);
  const top = centre.map((v, j) => v + up[j] * height);
  const at = [];
  const normal = [];
  for (let i = 0; i < sides; i++) {
    const [a, b] = [around(i), around(i + 1)];
    const [p, q, r, s] = [on(i, -2), on(i + 1, -2), on(i + 1, height), on(i, height)];
    for (const [point, n] of [[p, a], [q, b], [r, b], [p, a], [r, b], [s, a], [top, up], [s, up], [r, up]]) {
      at.push(...point);
      normal.push(...n);
    }
  }
  return [new Float32Array(at), new Float32Array(normal)];
}
