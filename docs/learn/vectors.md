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
    <input class="lab__time" id="lab-time" type="range" min="0" max="1000" step="1" value="0" aria-label="Time, two beats">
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
  </div>
  {% include learn/still.html name="vectors" w="2304" h="1136" alt="Two field vectors E1 and E2 from one origin, the beat along every direction as a lobe, its largest along n*, a direction n, the lines along E1 + E2 and E1 - E2, and beside them the field along n* and along n over two beats with its envelopes, brackets measuring their swings TI max and TI normal, the largest |E(t)| in each carrier cycle reaching the dashed hf peak line, a sentence saying what the trace shows, and the readouts TI normal, TI max and hf peak." %}
  <div class="lab__grid">
    <div class="lab__pane">
      <svg class="lab__vectors" data-lab="vectors" viewBox="0 0 440 440" tabindex="0" role="img" aria-label="E1, E2 and the direction n. Drag a tip, or press 1, 2 or n and then the arrow keys."></svg>
      <p class="lab__legend"><span class="key key--a">E<sub>1</sub></span> <span class="key key--b">E<sub>2</sub></span> <span class="key key--most" data-only="ti">E<sub>AM</sub>(n) lobe, largest along n*</span> <span class="key key--hf" data-only="ti">|a| + |b|</span> <span class="key key--n">n</span> <span class="key key--sum">E(t)</span></p>
      <details class="lab__hint"><summary>Moving the vectors</summary><p>Drag near the tip of E<sub>1</sub>, E<sub>2</sub> or the n handle; Shift snaps to 15°. Keyboard: focus the picture, press 1, 2 or n, then the arrow keys. |E<sub>1</sub>|&nbsp;+&nbsp;|E<sub>2</sub>| goes up to the outer ring's value (1&nbsp;V/m; 0.15&nbsp;V/m for the example head), the range of the picture: nothing drawn is longer than that sum. Each field keeps at least a twentieth of it, so that its direction stays defined.</p></details>
    </div>
    <div class="lab__pane">
      <svg class="lab__trace" data-lab="trace" viewBox="0 0 440 260" role="img" aria-label="The field along n* and along n over two beats, and the largest |E(t)| in each carrier cycle, whose top is hf peak"></svg>
      <p class="lab__legend" data-lab="trace-legend"></p>
      <p class="lab__caption" data-lab="caption"></p>
      <div class="lab__readout" data-lab="readout" aria-live="off"></div>
      <p class="lab__angle" data-lab="angle"></p>
    </div>
  </div>
</section>

The two fields of a TI montage at one point, drawn as vectors from one origin in the plane they span. Drag the tips of E<sub>1</sub> and E<sub>2</sub>, or the direction n, and watch the summed field over two beats, the beat along n and TI<sub>max</sub>. The quantities are defined in the [field definitions]({{ '/wiki/field-definitions/' | relative_url }}); the lesson [Does field direction matter?]({{ '/learn/' | relative_url }}#direction) shows one state of this picture.

The plane of E<sub>1</sub> and E<sub>2</sub> holds every quantity drawn: TI<sub>max</sub> and hf<sub>peak</sub> are reached in it. hf<sub>peak</sub> is the largest magnitude of the summed field, \|E(t)\|, reached along E<sub>1</sub>&nbsp;+&nbsp;E<sub>2</sub> or E<sub>1</sub>&nbsp;−&nbsp;E<sub>2</sub>. The direction n* gives the largest swing of the envelope, not its highest peak, so the dashed hf<sub>peak</sub> line can stand above both envelopes of the trace; the light curve \|E(t)\| reaches it. The brackets right of the trace measure each envelope's swing, from its trough to its top: their length is TI<sub>max</sub> or TI<sub>normal</sub>. Over each beat the summed field turns, from along E<sub>1</sub>&nbsp;+&nbsp;E<sub>2</sub> (carriers in phase) to along E<sub>1</sub>&nbsp;−&nbsp;E<sub>2</sub> (in antiphase), the two faint lines of the vector picture; where they are about equal in length, \|E(t)\| barely changes and the beat is mostly a turn. The sentence under the trace says what it shows, from the numbers read out. The carriers are drawn at 30 cycles per beat, far fewer than the kHz carriers have. The example head's fields are those of the lesson, 1&nbsp;mA in each pair, laid into their own plane.

## Equations {#equations}

Along a unit direction $$\hat{\mathbf{n}}$$ the two fields are $$a = \mathbf{E}_1 \cdot \hat{\mathbf{n}}$$ and $$b = \mathbf{E}_2 \cdot \hat{\mathbf{n}}$$. With a beat at $$\Delta\omega$$, the envelope of their sum along $$\hat{\mathbf{n}}$$ and its swing are

$$
A_{\hat{\mathbf{n}}}(t) = \sqrt{a^2 + b^2 + 2ab\cos(\Delta\omega\, t)}, \qquad
E_{\mathrm{AM}}(\hat{\mathbf{n}}) = \max_t A_{\hat{\mathbf{n}}} - \min_t A_{\hat{\mathbf{n}}} = 2 \min\bigl(\lvert a \rvert, \lvert b \rvert\bigr)
$$

`TI_normal` is $$E_{\mathrm{AM}}$$ along one fixed direction, the normal of the cortical surface. `TI_max` is the largest over all directions; with $$m = \min(\lVert \mathbf{E}_1 \rVert, \lVert \mathbf{E}_2 \rVert)$$,

$$
\mathrm{TI}_{\max} = \max_{\hat{\mathbf{n}}} E_{\mathrm{AM}}(\hat{\mathbf{n}}) =
\begin{cases}
2m & \text{if } m \le \sqrt{\lvert \mathbf{E}_1 \cdot \mathbf{E}_2 \rvert} \\[6pt]
\dfrac{2 \lVert \mathbf{E}_1 \times \mathbf{E}_2 \rVert}{\min\bigl(\lVert \mathbf{E}_1 - \mathbf{E}_2 \rVert, \lVert \mathbf{E}_1 + \mathbf{E}_2 \rVert\bigr)} & \text{otherwise}
\end{cases}
$$

Along $$\hat{\mathbf{n}}$$ the summed carrier field peaks at $$\lvert a \rvert + \lvert b \rvert$$ over a beat, the dashed curve of the vector picture. The peak of the summed carrier field over time, `hf_peak`, is the largest $$\lvert a \rvert + \lvert b \rvert$$ over all directions, reached along $$\mathbf{E}_1 + \mathbf{E}_2$$ or $$\mathbf{E}_1 - \mathbf{E}_2$$. The three numbers the lab reads out are ordered, and none reaches $$\lVert \mathbf{E}_1 \rVert + \lVert \mathbf{E}_2 \rVert$$ unless the two fields are parallel:

$$
\mathrm{TI}_{\mathrm{normal}} \le \mathrm{TI}_{\max} \le \mathrm{hf}_{\mathrm{peak}} \le \lVert \mathbf{E}_1 \rVert + \lVert \mathbf{E}_2 \rVert
$$

## TI and carrier-only {#carrier-only}

With two different frequencies ($$\Delta f > 0$$) the carriers drift through every relative phase, so the summed carrier field reaches its largest magnitude, in V/m, when they are in phase or in antiphase, $$\mathrm{hf}_{\mathrm{peak}} = \max\bigl(\lVert \mathbf{E}_1 + \mathbf{E}_2 \rVert, \lVert \mathbf{E}_1 - \mathbf{E}_2 \rVert\bigr)$$, and `TI_max`, `TI_normal` and `TI_avg` are defined.

A carrier-only control runs both channels at one frequency, in phase ($$\Delta f = 0$$). The fields add into one fixed field at that frequency, $$\mathrm{hf}_{\mathrm{peak}} = \lVert \mathbf{E}_1 + \mathbf{E}_2 \rVert$$, and there is no beat, so the envelope fields are undefined. Choose Carrier-only above to see it.

## In the code {#in-the-code}

| Quantity | Function | Output field |
| --- | --- | --- |
| TI<sub>max</sub> | `tit.calc.envelope_max([E1, E2])`; `return_direction=True` also returns n* | `TI_max`, in the default `SimulationConfig.output_fields` |
| TI<sub>normal</sub> | `tit.calc.envelope([E1, E2], normals)` with the central-surface normals | `TI_normal`, on the central surface of every simulation with a beat |
| TI<sub>avg</sub> | `tit.calc.envelope_mean([E1, E2])`: the mean over all directions | `TI_avg`, opt-in |
| hf<sub>peak</sub> | `tit.calc.hf_peak([E1, E2])` | `hf_peak`, in the default output fields |
| Carrier-only | `SimulationConfig(carrier_only=True)`; the carrier fields then use `hf_peak(fields, coherent=True)` | the Simulator's "Carrier-only control (ΔF = 0, coherent carriers)"; envelope fields are refused |

The [Simulator page]({{ '/wiki/simulator/' | relative_url }}#carrier-only-control) describes the carrier-only control; the [field definitions]({{ '/wiki/field-definitions/' | relative_url }}) derive every field here.

## Sources {#sources}

<ul class="lab__sources">
  {%- assign keys = "grossman2017,rampersad2019,cassara2025a,cassara2025b" | split: "," -%}
  {%- for field in site.data.references -%}{%- for r in field.items -%}{%- if keys contains r.key %}
  <li><a href="https://doi.org/{{ r.doi }}">{{ r.by }}</a> {{ r.title }}. <cite>{{ r.in }}</cite></li>
  {%- endif -%}{%- endfor -%}{%- endfor %}
  <li><a href="https://doi.org/10.1016/j.compbiomed.2024.108697">Hirata 2024</a> Electric field envelope focality in superficial brain areas with linear alignment montage in temporal interference stimulation. <cite>Computers in Biology and Medicine</cite> Eq. 2 is the form of TI<sub>max</sub> above, which <code>tit.calc.envelope_max</code> evaluates.</li>
</ul>

More in [Key references]({{ '/learn/references/' | relative_url }}).

<script type="module" src="{{ '/assets/js/learn/vectors.js' | relative_url }}?v={{ v }}"></script>
