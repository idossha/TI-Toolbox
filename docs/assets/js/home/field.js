// What the home page's scenes share: reading a demo file, the envelope, and the field's colours.

const TYPES = { u1: Uint8Array, u2: Uint16Array, i2: Int16Array };

/** Reads a file written by dev/build_site_demo.py: its header and its arrays. */
export async function load(url) {
  const file = await fetch(url);
  if (!file.ok) throw new Error(url + ': ' + file.status);
  const buffer = await new Response(
    file.body.pipeThrough(new DecompressionStream('deflate-raw'))
  ).arrayBuffer();
  const size = new DataView(buffer).getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, size)));
  const data = {};
  for (const [name, a] of Object.entries(head.arrays)) {
    data[name] = new TYPES[a.type](buffer, 4 + size + a.at, a.shape.reduce((n, d) => n * d));
  }
  return { head, data };
}

/**
 * TI_max of two fields, from their squared lengths and their dot product:
 * the largest envelope over all directions, as tit/calc.py computes it (envelope_max, K = 1).
 */
export function envelope(aa, bb, ab) {
  const low = Math.min(aa, bb);
  const d = Math.abs(ab);
  return 2 * Math.sqrt(low <= d ? low : (aa * bb - d * d) / (aa + bb - 2 * d));
}

/**
 * [A, B] along the direction in which their envelope swings most. The weaker has half of TI_max
 * there and the stronger at least that, so that a + b - |a - b|, peak to trough, is TI_max.
 */
export function alongBeat(aa, bb, ab) {
  const low = Math.min(aa, bb);
  const d = Math.abs(ab);
  const half = envelope(aa, bb, ab) / 2;
  const strong = low > 0 && low <= d ? d / Math.sqrt(low) : half;
  return aa < bb ? [half, strong] : [strong, half];
}

// V/m. The colours run from LOW to each target's strongest value; the field fades in over FADE, so
// the weakest part stays scan.
export const LOW = 0.03;
export const FADE = [0.045, 0.085];
export const COVER = 0.92;

/** Inferno, 256 colours (matplotlib). */
export const INFERNO = Uint8Array.from(
  atob(
    'AAAEAQAFAQEGAQEIAgEKAgIMAgIOAwIQBAMSBAMUBQQXBgQZBwUbCAUdCQYfCgciCwckDAgmDQgpDgkrEAktEQowEgoyFAs0FQs3Fgs5GAw8GQw+GwxBHAxDHgxFHwxIIQxKIwxMJAxPJgxRKAtTKQtVKwtXLQtZLwpbMQpcMgpeNApfNglhOAliOQljOwlkPQllPglmQApnQgpoRApoRQppRwtqSQtqSgxrTAxrTQ1sTw1sUQ5sUg5tVA9tVQ9tVxBuWRBuWhFuXBJuXRJuXxNuYRNuYhRuZBVuZRVuZxZuaRZuahdubBhubRhubxlucRluchpudBpudRtudxxteBxteh1tfB1tfR5tfx5sgB9sgiBshCBrhSFrhyFriCJqiiJqjCNpjSNpjyRpkCVokiVokyZnlSZnlydmmCdmmihlmylknSlknypjoCpjoitioyxhpSxgpi1gqC5fqS5eqy9erTBdrjBcsDFbsTJaszJatDNZtjRYtzVXuTVWujZVvDdUvThTvzlSwDpRwTpQwztPxDxOxj1Nxz5MyD9LykBKy0FJzEJIzkNHz0RG0EVF0kZE00dD1EhC1UpB10s/2Ew+2U092k4821A73VE63lI431M34FU24VY14lc041kz5Fox5Vww5l0v514u6GAt6WEr6mMq62Qp62Yo7Gcm7Wkl7mok72wj724h8G8g8XEf8XMd8nQc83Yb83gZ9HkY9XsX9X0V9n4U9oAT94IS94QQ+IUP+IcO+IkM+YsL+YwK+Y4J+pAI+pIH+pQH+5YG+5cG+5kG+5sG+50H/J8H/KEI/KMJ/KUK/KYM/KgN/KoP/KwR/K4S/LAU/LIW/LQY+7Ya+7gd+7of+7wh+74j+sAm+sIo+sQq+sYt+ccv+cky+cs1+M03+M8699E999NA9tVD9tdG9dlJ9dtM9N1P9N9T9OFW8+Na8+Vd8uZh8uhl8upp8ext8e1x8e918fF58vJ98vSC8/WG8/aK9PiO9fmS9vqW+Pua+fyd+v2h/P+k'
  ),
  (c) => c.charCodeAt(0)
);

export function smoothstep(lo, hi, x) {
  const t = Math.min(1, Math.max(0, (x - lo) / (hi - lo)));
  return t * t * (3 - 2 * t);
}

/** "0.17 V/m" */
export const volts = (v) => `${v.toFixed(2)}\u00a0V/m`; // the number and its unit on one line
