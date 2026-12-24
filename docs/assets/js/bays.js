// The home page and the lessons stop in bays: every element with data-bay, the last one with all that
// follows it. One turn of the wheel, flick of a trackpad or press of a key goes to the next bay and
// lands exactly on it, however hard it was. A bay taller than the window scrolls freely between its two
// ends and stops there; the next turn leaves it. What moves in a bay waits for the landing (`landed`),
// or starts as the page sets off for it (`heading`).
// Where a finger scrolls, the browser's own snapping does this (_bays.scss). On a phone and with
// reduced motion the page scrolls as any other.
const on = matchMedia('(min-width: 901px) and (prefers-reduced-motion: no-preference) and (hover: hover)');
const GLIDE = 700; // ms from one bay to the next
const PAUSE = 180; // ms without a wheel event that end a turn
const IDLE = 160; // ms without a scroll after which a page left between two bays goes to one
const EDGE = 2; // px

let gliding = 0; // the frame asked for, while the page moves by itself
let waiting = [];
/** The bay the page is on its way to, or null. */
export let heading = null;

/** Resolves once the page is not on its way to a bay. */
export const landed = () => (gliding ? new Promise((go) => waiting.push(go)) : Promise.resolve());

export function startBays() {
  const bays = [...document.querySelectorAll('[data-bay]')];
  const header = document.querySelector('.site-header');
  if (!bays.length) return;

  /** The first and the last scroll position of each bay. */
  function ranges() {
    const top = header?.offsetHeight ?? 0;
    const most = document.documentElement.scrollHeight - innerHeight;
    const starts = bays.map((bay) => Math.min(Math.round(bay.getBoundingClientRect().top + scrollY - top), most));
    return starts.map((start, i) => [start, i + 1 < starts.length ? Math.max(start, starts[i + 1] - (innerHeight - top)) : most]);
  }
  /** The first and the last scroll position the turns stop at in bay i. The pipeline's strip has the height
   *  of its longest step (_run.scss): what a shorter one leaves empty under it takes no turn of its own. */
  function stops(i = here()) {
    const [start, end] = ranges()[i];
    const step = bays[i].querySelector('.run__step.is-on');
    const empty = step ? bays[i].getBoundingClientRect().bottom - step.getBoundingClientRect().bottom : 0;
    return [start, Math.max(start, Math.round(end - empty))];
  }
  const jump = (y) => scrollTo({ top: y, behavior: 'instant' });
  const clamp = (y, [start, end]) => Math.min(Math.max(y, start), end);
  /** The bay the middle of the window stands in. */
  function here(all = ranges()) {
    const y = scrollY + innerHeight / 2;
    return Math.max(all.findLastIndex(([start]) => start + (header?.offsetHeight ?? 0) <= y), 0);
  }

  // The rail at the side: a mark for each bay, the longer the nearer it is, that names it and goes there.
  const rail = document.createElement('nav');
  rail.className = 'rail';
  rail.setAttribute('aria-label', 'Parts of this page');
  const marks = bays.map((bay, i) => {
    const mark = document.createElement('button');
    mark.type = 'button';
    mark.setAttribute('aria-label', bay.dataset.bay);
    mark.innerHTML = '<span></span>';
    mark.firstChild.textContent = bay.dataset.bay;
    mark.addEventListener('click', () => {
      if (on.matches) glide(i, ([start]) => start);
      else bay.scrollIntoView({ block: 'start' });
    });
    rail.append(mark);
    return mark;
  });
  document.body.append(rail);
  let shown = -1;
  function show(i) {
    if (i === shown) return;
    shown = i;
    marks.forEach((mark, k) => {
      mark.dataset.far = String(Math.min(Math.abs(k - i), 3));
      if (k === i) mark.setAttribute('aria-current', 'true');
      else mark.removeAttribute('aria-current');
    });
  }
  show(here());
  addEventListener('scroll', () => show(here()), { passive: true });

  let at = null; // the bay the page rests in, how far into it, and where that is on the page
  function rest() {
    const all = ranges();
    const i = here(all);
    at = [i, scrollY - all[i][0], scrollY];
    document.documentElement.dataset.at = String(i);
  }
  function stop() {
    cancelAnimationFrame(gliding);
    gliding = 0;
    heading = null;
    const go = waiting;
    waiting = [];
    go.forEach((f) => f());
  }
  /** Glides to a place in bay i, worked out anew each frame: a picture may load on the way. */
  function glide(i, place) {
    stop();
    heading = bays[i];
    const from = scrollY;
    let start = 0;
    const step = (time) => {
      start ||= time;
      const t = Math.min((time - start) / GLIDE, 1);
      const x = t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
      jump(from + (place(ranges()[i]) - from) * x);
      if (t < 1) return void (gliding = requestAnimationFrame(step));
      rest();
      stop();
      ended = performance.now();
    };
    gliding = requestAnimationFrame(step);
  }
  /** To the next bay's first line, or back to the last one's end. */
  function leave(way) {
    const i = here() + way;
    if (i < 0 || i >= bays.length) return;
    glide(i, () => stops(i)[way > 0 ? 0 : 1]);
  }

  // Inside a tall bay the page follows the wheel, smoothly, as far as the bay's ends.
  let [aim, following] = [0, 0];
  function follow(by) {
    const range = stops();
    aim = clamp((following ? aim : scrollY) + by, range);
    let last = 0;
    const step = (time) => {
      const past = last ? Math.min(time - last, 50) : 16;
      last = time;
      const left = aim - scrollY;
      const move = left * (1 - Math.exp(-past / 60));
      if (Math.abs(left) <= 1.5) {
        jump(aim);
        following = 0;
        return rest();
      }
      // The browser may round a position to whole pixels: at least one each frame.
      jump(scrollY + Math.sign(left) * Math.max(Math.abs(move), 1));
      following = requestAnimationFrame(step);
    };
    if (!following) following = requestAnimationFrame(step);
  }
  /** Scrolls on by `by` px inside the bay; false at its end. */
  function within(by) {
    const range = stops();
    const y = following ? aim : scrollY;
    if (by > 0 ? range[1] - y <= EDGE : y - range[0] <= EDGE) return false;
    follow(by);
    return true;
  }

  // One turn of the wheel sends many events, and a trackpad goes on for a second after the fingers
  // have left it. Events are a new turn after a pause, when they grow again after fading, or when a wheel keeps
  // turning at one speed, notch after notch. Their own times count: a busy page gets them late.
  let [time, sizes, most, spent, ended, push] = [0, [], 0, false, 0, 0];
  function fresh(now, size) {
    const mean = sizes.reduce((sum, s) => sum + s, 0) / (sizes.length || 1);
    const notches = size >= 40 && size === sizes.at(-1) && now - ended > 250;
    const again = mean < 0.6 * most && size > 1.6 * mean + 6; // it had faded: one flick only speeds up at first
    const is = now - time > PAUSE || again || notches;
    if (now - time > PAUSE) push = 0;
    if (is) [sizes, most] = [[], 0];
    sizes = [...sizes.slice(-3), size];
    most = Math.max(most, size);
    time = now;
    return is;
  }
  /** Whether something under the pointer scrolls that way itself: a long line of code, a menu. */
  function scrolls(element, way) {
    for (let e = element; e && e !== document.body; e = e.parentElement) {
      if (e.scrollHeight <= e.clientHeight + 1 || !/auto|scroll/.test(getComputedStyle(e).overflowY)) continue;
      if (way > 0 ? e.scrollTop + e.clientHeight < e.scrollHeight - 1 : e.scrollTop > 0) return true;
    }
    return false;
  }
  const away = () => !on.matches || document.querySelector('dialog[open]');
  addEventListener('wheel', (e) => {
    if (away() || e.defaultPrevented || e.ctrlKey || e.shiftKey || Math.abs(e.deltaY) <= Math.abs(e.deltaX)) return;
    const by = e.deltaY * [1, 16, innerHeight][e.deltaMode];
    if (scrolls(e.target, Math.sign(by))) return;
    e.preventDefault();
    const is = fresh(e.timeStamp, Math.abs(by));
    if (gliding) return;
    if (is) spent = false;
    if (spent) return;
    const range = stops();
    if (within(by)) {
      spent = aim === (by > 0 ? range[1] : range[0]); // this turn ends at the bay's end
      if (spent) ended = performance.now(); // and so do the notches that follow at once
      return;
    }
    push += by;
    if (Math.abs(push) < 8) return; // a finger resting on the trackpad
    [spent, push] = [true, 0];
    leave(Math.sign(by));
  }, { passive: false });

  const page = () => 0.85 * innerHeight;
  const KEYS = { ArrowDown: () => 80, ArrowUp: () => -80, PageDown: page, PageUp: () => -page(), ' ': page };
  addEventListener('keydown', (e) => {
    const key = KEYS[e.key];
    if (!key || away() || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.target.closest?.('input, select, textarea, [contenteditable]') || (e.key === ' ' && e.target.closest?.('button, summary'))) return;
    if (scrolls(e.target, Math.sign(key()))) return;
    e.preventDefault();
    if (gliding) return;
    const by = e.key === ' ' && e.shiftKey ? -key() : key();
    if (!within(by)) leave(Math.sign(by));
  });

  // Left between two bays by the scroll bar, a link, a search in the page or the Tab key, the page goes
  // to the one in the middle of the window, or to the one that holds what Tab has reached.
  let [timer, held, focused] = [0, false, null];
  function settle() {
    if (away() || held || gliding || following) return;
    const all = ranges();
    const i = focused ?? here(all);
    focused = null;
    const y = clamp(scrollY, all[i]);
    if (Math.abs(y - scrollY) <= EDGE) return rest();
    glide(i, (range) => clamp(y, range));
  }
  const later = () => {
    clearTimeout(timer);
    timer = setTimeout(settle, IDLE);
  };
  addEventListener('scroll', later, { passive: true });
  addEventListener('pointerdown', () => (held = true), { passive: true });
  addEventListener('touchstart', () => (held = true), { passive: true });
  for (const type of ['pointerup', 'pointercancel', 'touchend', 'touchcancel', 'blur']) {
    addEventListener(type, (e) => {
      // A finger that scrolls the page ends its pointer at once, but rests on the screen.
      held = type.startsWith('pointer') && e.pointerType === 'touch';
      later();
    }, { passive: true });
  }
  // Released over the scroll bar, no pointerup comes.
  addEventListener('pointermove', (e) => {
    if (!held || e.buttons) return;
    held = false;
    later();
  }, { passive: true });
  addEventListener('focusin', (e) => {
    if (!e.target.matches(':focus-visible')) return;
    const i = bays.findLastIndex((bay) => bay.contains(e.target));
    focused = i < 0 ? null : i;
    later();
  });
  // A window that changes its size, or a picture that loads above, keeps the page in its bay.
  new ResizeObserver(() => {
    if (away() || at?.[2] !== scrollY || gliding || following) return;
    const range = ranges()[at[0]];
    jump(clamp(range[0] + at[1], range));
    at[2] = scrollY;
  }).observe(document.querySelector('.site-main'));
  later();
}
