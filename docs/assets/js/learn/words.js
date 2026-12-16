// Small pieces of text the lessons share.

/** "TI" with "max" as a subscript, as the page's words write it. */
export function tiMax() {
  const name = document.createElement('span');
  const sub = document.createElement('sub');
  sub.textContent = 'max';
  name.append('TI', sub);
  return name;
}

/** Writes the top of the color range a picture is painted with beside its scale. */
export function scaleTop(root, range) {
  root.querySelector('[data-top]').textContent = range[1].toFixed(2);
}
