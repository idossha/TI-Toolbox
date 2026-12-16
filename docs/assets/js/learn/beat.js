// Lesson 3: two currents of equal size at 2,000 Hz and at the slider's frequency, over half a second.
// The sum swells and fades at their difference: its envelope is 2 |cos(π Δf t)|. At these frequencies
// a cycle is narrower than a pixel, so the sum is drawn as the band its cycles fill (the page says so):
// drawn cycle by cycle, the columns would sample it unevenly and show notches that are not there.
const FIRST = 2000;
const WINDOW = 0.5; // s
const SAMPLES = 400;
const TONE = 330; // Hz, the lower of the two tones played on request
const LOUD = 0.05;
const PLAYS = 3; // s

export function start(root) {
  const slider = root.querySelector('input[type="range"]');
  const now = root.querySelector('[data-now]');
  const listen = root.querySelector('[data-listen]');
  const trace = (name) => root.querySelector(`[data-trace="${name}"]`);
  function show(second) {
    const d = second - FIRST;
    let top = '';
    let low = '';
    let band = '';
    for (let k = 0; k <= SAMPLES; k++) {
      const x = ((k / SAMPLES) * 1000).toFixed(1);
      const e = 2 * Math.abs(Math.cos(Math.PI * d * (k / SAMPLES) * WINDOW));
      top += `${k ? 'L' : 'M'}${x} ${(-e * 46).toFixed(1)}`;
      low += `${k ? 'L' : 'M'}${x} ${(e * 46).toFixed(1)}`;
      band = `L${x} ${(e * 46).toFixed(1)}` + band;
    }
    const sum = top + band + 'Z';
    trace('sum').setAttribute('d', sum);
    trace('envelope').setAttribute('d', top + low);
    slider.setAttribute('aria-valuetext', `${second.toLocaleString('en')} Hz`);
    now.textContent = d === 0
      ? `2,000 and 2,000 Hz: the two add up to one 2,000 Hz current that never swells or fades. There is no beat.`
      : `2,000 and ${second.toLocaleString('en')} Hz: the sum swells and fades ${d} time${d === 1 ? '' : 's'} a second. Each fast cycle is too narrow to see here; the band is a thousand of them.`;
  }
  slider.addEventListener('input', () => show(slider.valueAsNumber));
  show(slider.valueAsNumber);

  // Two quiet tones as far apart as the two currents, only after a press, for three seconds.
  let audio = null;
  listen.addEventListener('click', () => {
    audio ??= new AudioContext();
    const d = slider.valueAsNumber - FIRST;
    const end = audio.currentTime + PLAYS;
    const volume = audio.createGain();
    volume.gain.setValueAtTime(0, audio.currentTime);
    volume.gain.linearRampToValueAtTime(LOUD, audio.currentTime + 0.1);
    volume.gain.setValueAtTime(LOUD, end - 0.3);
    volume.gain.linearRampToValueAtTime(0, end);
    volume.connect(audio.destination);
    for (const f of [TONE, TONE + d]) {
      const tone = audio.createOscillator();
      tone.frequency.value = f;
      tone.connect(volume);
      tone.start();
      tone.stop(end);
    }
    listen.disabled = true;
    root.dataset.sounding = String(d);
    setTimeout(() => {
      listen.disabled = false;
      delete root.dataset.sounding;
    }, PLAYS * 1000);
  });
}
