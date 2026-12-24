---
layout: page
title: Field vectors
permalink: /learn/vectors/
description: Two electrode pairs' fields at one point as vectors you can move. Their sum over time, the beat along any direction, TI max, TI normal and hf peak, for TI and for a carrier-only control.
---

{%- assign v = site.time | date: '%s' -%}

Two fields of a TI montage at one point, as vectors you can move.

<section class="lab" id="vectors" data-file="{{ '/assets/demo/opening-thalamus.bin' | relative_url }}?v={{ v }}" aria-label="Field vector lab">
  <div class="lab__bar">
    <div class="lab__segment" role="group" aria-label="Stimulation">
      <button type="button" data-mode="ti" aria-pressed="true">TI (Δf &gt; 0)</button>
      <button type="button" data-mode="co" aria-pressed="false">Carrier-only (Δf = 0)</button>
    </div>
    <button type="button" class="lab__play" data-play aria-pressed="false">Play</button>
    <label class="lab__option">Speed <select id="lab-speed"><option value="0.1">0.1×</option><option value="0.25">0.25×</option><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="2">2×</option></select></label>
    <label class="lab__option"><input type="checkbox" id="lab-spin-n"> Rotate n</label>
    <label class="lab__option"><input type="checkbox" id="lab-spin-e"> <span>Rotate E<sub>1</sub>, E<sub>2</sub></span></label>
    <input class="lab__time" id="lab-time" type="range" min="0" max="1000" step="1" value="0" aria-label="Time">
    <output class="lab__clock" data-lab="time-label" for="lab-time"></output>
  </div>
  <div class="lab__bar lab__presets" role="group" aria-label="Examples">
    <span class="lab__label" aria-hidden="true">Examples</span>
    <button type="button" data-preset="study" aria-pressed="true">Unequal, oblique</button>
    <button type="button" data-preset="eqpar" aria-pressed="false">Equal, parallel</button>
    <button type="button" data-preset="uneqpar" aria-pressed="false">Unequal, parallel</button>
    <button type="button" data-preset="orth" aria-pressed="false">Equal, orthogonal</button>
    <button type="button" data-preset="opp" aria-pressed="false">Opposed (120°)</button>
    <button type="button" data-preset="miss" aria-pressed="false">n misses n*</button>
    <button type="button" data-preset="head" aria-pressed="false">Example head, left thalamus</button>
    <span class="lab__label" data-status role="status"></span>
  </div>
  {% include learn/still.html name="vectors" w="2304" h="1178" alt="Two field vectors E1 and E2 from one origin, the beat along every direction as a lobe, its largest along n*, a direction n, the lines along E1 + E2 and E1 - E2, and beside them, over two beats, the field along n* with its envelope and the envelope along n, a shaded band from the trough to the top of each envelope with a bracket giving its height, TI max and TI normal, the dashed hf peak line above both, sentences saying what the trace shows, and the readouts TI normal, TI max and hf peak." %}
  <div class="lab__grid">
    <div class="lab__pane">
      <svg class="lab__vectors" data-lab="vectors" viewBox="0 0 440 440" tabindex="0" role="img" aria-label="E1, E2 and the direction n. Drag a tip, or press 1, 2 or n and then the arrow keys."></svg>
      <p class="lab__legend"><span class="key key--a">E<sub>1</sub></span> <span class="key key--b">E<sub>2</sub></span> <span class="key key--most" data-only="ti">E<sub>AM</sub>(n) lobe, largest along n*</span> <span class="key key--hf" data-only="ti">envelope's top</span> <span class="key key--n">n</span> <span class="key key--sum">E(t) and its path</span></p>
      <div class="lab__foot"><details class="lab__hint"><summary>Moving the vectors</summary><p>Drag near the tip of E<sub>1</sub>, E<sub>2</sub> or the n handle; Shift snaps to 15°. Keyboard: focus the picture, press 1, 2 or n, then the arrow keys. |E<sub>1</sub>|&nbsp;+&nbsp;|E<sub>2</sub>| goes up to the outer ring's value (1&nbsp;V/m; 0.15&nbsp;V/m for the example head), the range of the picture: nothing drawn is longer than that sum. Each field keeps at least a twentieth of it, so that its direction stays defined. Beside the numbers, a full bar is |E<sub>1</sub>|&nbsp;+&nbsp;|E<sub>2</sub>|.</p></details> <span>dots: along n, <span data-only="ti">n*</span><span data-only="co">E<sub>1</sub>+E<sub>2</sub></span></span></div>
    </div>
    <div class="lab__pane">
      <svg class="lab__trace" data-lab="trace" viewBox="0 0 440 260" role="img"></svg>
      <p class="lab__legend" data-lab="trace-legend"></p>
      <p class="lab__caption" data-lab="caption"></p>
      <div class="lab__readout" data-lab="readout" aria-live="off"></div>
      <p class="lab__angle" data-lab="angle"></p>
    </div>
  </div>
</section>

## What to look for {#reading}

- **Left, the vectors.** Drag E<sub>1</sub>, E<sub>2</sub> or the direction n. The orange lobe shows how strong the beat is in each direction. It is longest along n*.
- **Right, the field over two beats.** Each shaded band, with the bracket at its end, spans how far an envelope swings: TI<sub>max</sub> along n\*, and TI<sub>normal</sub> along n. The height of an envelope is not the value: along n it can peak higher than along n\* and still swing less, and where it does not swing there is no band and TI<sub>normal</sub> is 0.
- **The dashed line, hf<sub>peak</sub>,** is the largest the summed field gets in any direction. It can stand above both envelopes, because n* has the largest swing, not the highest peak.
- **Carrier-only** gives both pairs the same frequency, in phase. The two fields add into one, there is no beat, and only hf<sub>peak</sub> is left.

The carriers are drawn at 30 cycles per beat, far fewer than real kHz carriers have. The example head's fields are for 1&nbsp;mA in each pair. The picture lies in the plane of E<sub>1</sub> and E<sub>2</sub>, and n in it: TI<sub>max</sub> and hf<sub>peak</sub> are exact there, while a cortical normal tilted out of the plane by an angle τ has cos&nbsp;τ times the TI<sub>normal</sub> of its projection in the plane.

## The main formula {#equations}

Along a direction $$\hat{\mathbf{n}}$$, the beat is twice the smaller of the two fields' parts along it:

$$
E_{\mathrm{AM}}(\hat{\mathbf{n}}) = 2 \min\bigl(\lvert \mathbf{E}_1 \cdot \hat{\mathbf{n}} \rvert, \lvert \mathbf{E}_2 \cdot \hat{\mathbf{n}} \rvert\bigr)
$$

`TI_max` is its largest value over all directions, and `TI_normal` its value along the normal of the cortical surface. So the numbers always come in this order:

$$
\mathrm{TI}_{\mathrm{normal}} \le \mathrm{TI}_{\max} \le \mathrm{hf}_{\mathrm{peak}} \le \lVert \mathbf{E}_1 \rVert + \lVert \mathbf{E}_2 \rVert
$$

**For more detail,** [Field definitions]({{ '/wiki/field-definitions/' | relative_url }}#direction-ti) has every formula with its sources, including [the carrier fields]({{ '/wiki/field-definitions/' | relative_url }}#safety-metrics) and [carrier-only controls]({{ '/wiki/field-definitions/' | relative_url }}#carrier-only-controls). The lesson [Does field direction matter?]({{ '/learn/' | relative_url }}#direction) explains why direction counts.

<script type="module" src="{{ '/assets/js/learn/vectors.js' | relative_url }}?v={{ v }}"></script>
