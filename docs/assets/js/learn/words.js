// Small pieces of text the lessons share.

/** "TI" with "max" as a subscript, as the page's words write it. */
export function tiMax() {
  const name = document.createElement('span');
  const sub = document.createElement('sub');
  sub.textContent = 'max';
  name.append('TI', sub);
  return name;
}
