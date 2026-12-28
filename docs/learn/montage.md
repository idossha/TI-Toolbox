---
layout: page
title: Montage explorer
permalink: /learn/montage/
description: Place two electrode pairs on a 10-10 cap, set their currents and see TI max and each pair's electric field in a generic head, in the browser.
---

{%- assign v = site.time | date: '%s' -%}
{%- comment -%} The heads: those in docs/assets/explorer/ if this checkout has them, else the published ones (docs/README.md). {%- endcomment -%}
{%- assign here = site.static_files | where: 'path', '/assets/explorer/heads.json' -%}
{%- assign data = 'https://idossha.github.io/ti-toolbox-heads/v1/' -%}
{%- if here.size > 0 -%}{%- assign data = '/assets/explorer/' | relative_url -%}{%- endif -%}

<section class="lab is-live explorer" id="montage" data-base="{{ data }}" data-engine="{{ '/assets/vendor/tetravox/tetravox.js' | relative_url }}" aria-label="Montage explorer">
  <div class="explorer__panel" data-idle inert>
    <div class="explorer__montage">
      <div class="lab__bar explorer__bar">
        <span class="lab__label" data-status role="status"></span>
        <span class="explorer__buttons"><button type="button" data-usb title="Take the montage from a USB device" hidden>USB</button><button type="button" data-clear title="Take all electrodes off">Clear</button><button type="button" data-reset title="Back to the starting montage">Reset</button></span>
      </div>
      <svg class="cap" data-cap role="toolbar" aria-label="10-10 cap, nose up. Arrow keys move between electrodes, Enter places or removes one." viewBox="-117.0 -121.0 234.0 234.0"><path class="cap__head" d="M-11 -108L0 -119L11 -108M-109 -14q-8 14 0 28M109 -14q8 14 0 28"/><circle class="cap__head" r="109.0"/></svg>
      <div class="explorer__pairs">
        <button type="button" class="slot" data-slot="0"><span>E1+</span> <b></b></button>
        <button type="button" class="slot" data-slot="1"><span>E1−</span> <b></b></button>
        <input class="lab__time" type="range" min="0" max="2" step="0.05" value="1" data-current="0" aria-label="Pair 1 current">
        <output class="lab__value" data-milliamps></output>
        <button type="button" class="slot" data-slot="2"><span>E2+</span> <b></b></button>
        <button type="button" class="slot" data-slot="3"><span>E2−</span> <b></b></button>
        <input class="lab__time" type="range" min="0" max="2" step="0.05" value="1" data-current="1" aria-label="Pair 2 current">
        <output class="lab__value" data-milliamps></output>
      </div>
    </div>
    <div class="explorer__side">
      <div class="lab__segment" role="group" aria-label="Field shown">
        <button type="button" data-quantity="ti_max" aria-pressed="true">TI<sub>max</sub></button>
        <button type="button" data-quantity="pair1" aria-pressed="false">Pair 1</button>
        <button type="button" data-quantity="pair2" aria-pressed="false">Pair 2</button>
      </div>
      <div class="scale scale--wide">
        <span class="explorer__scale">
          <span class="scale__bar" aria-hidden="true"></span>
          <input type="range" data-threshold aria-label="Hide the field below" title="Drag to hide the field below a value">
          <output data-low aria-hidden="true">0.06</output>
        </span>
        <span>≥ <span data-top>0.6</span> V/m</span>
      </div>
      <dl class="explorer__readout" aria-label="At the crosshair">
        <div><dt>TI<sub>max</sub></dt><dd class="lab__value" data-ti></dd></div>
        <div><dt><span class="key key--a">Pair 1</span></dt><dd class="lab__value" data-e1></dd></div>
        <div><dt><span class="key key--b">Pair 2</span></dt><dd class="lab__value" data-e2></dd></div>
        <div class="is-line"><dt>MNI position</dt><dd class="lab__value" data-position></dd></div>
        <div class="is-line"><dt>Region</dt><dd data-region></dd></div>
      </dl>
      <div class="explorer__atlas lab__option" data-atlas>
        <select data-atlases aria-label="Atlas"><option value="">No atlas</option></select>
        <select data-regions aria-label="Region"></select>
        <button type="button" data-compare aria-expanded="false" aria-controls="cloud" title="Plot all montages for this region">Montages</button>
        <dl class="explorer__readout">
          <div><dt>Mean in region</dt><dd class="lab__value" data-mean></dd></div>
          <div><dt title="Mean in the region over the mean in all grey matter">Focality</dt><dd class="lab__value" data-focality></dd></div>
        </dl>
      </div>
    </div>
  </div>
  <div class="explorer__picture">
    <div class="lab__bar explorer__views" data-idle inert>
      <div class="lab__segment" role="group" aria-label="View">
        <button type="button" data-layout="grid" aria-pressed="true">2×2</button>
        <button type="button" data-layout="3d" aria-pressed="false">3D</button>
      </div>
      <select data-heads aria-label="Head" hidden></select>
      <div class="lab__segment" role="group" aria-label="Cut the 3D head">
        <button type="button" data-cut="2" aria-pressed="true">Axial</button>
        <button type="button" data-cut="0" aria-pressed="false">Sagittal</button>
        <button type="button" data-cut="1" aria-pressed="false">Coronal</button>
      </div>
      <input class="lab__time" type="range" step="1" data-sweep aria-label="Cut position">
      <output class="lab__clock" data-sweep-at></output>
      <button type="button" data-flip title="Keep the other side of the cut">Flip</button>
      <div class="explorer__opacity" role="group" aria-label="Opacity in 3D">
        <label>Skin <input class="lab__time" type="range" min="0" max="1" step="0.05" value="1" data-tissue="skin"></label>
        <label>Skull <input class="lab__time" type="range" min="0" max="1" step="0.05" value="1" data-tissue="skull"></label>
        <label>Brain <input class="lab__time" type="range" min="0" max="1" step="0.05" value="1" data-tissue="brain"></label>
      </div>
    </div>
    <div class="explorer__stage">
      <div class="explorer__view">
        <canvas data-view data-idle inert tabindex="0" role="img" aria-label="The head with the field. In a slice, click or drag to move the crosshair; arrow keys move it, Page Up and Page Down change the slice. In 3D, drag to turn and scroll to zoom."></canvas>
        <p data-lost role="alert" hidden>The 3D graphics stopped. <button type="button" data-again>Show again</button></p>
        <div class="explorer__intro" data-intro>
          <p>Starts with F7 to CP5 and AF7 to P3, 1&nbsp;mA each, and the crosshair in the left insula.</p>
          <p data-webgl hidden>This browser has no WebGL2, which the pictures of the head need.</p>
          <p data-failed role="alert" hidden>The head data did not load.</p>
          <button type="button" class="btn btn--primary" data-start disabled>Start</button>
          <noscript><p>The explorer needs JavaScript.</p></noscript>
        </div>
      </div>
      <figure class="plot explorer__cloud" id="cloud" data-cloud data-idle inert aria-label="All montages for the region" hidden>
        <div class="explorer__best">
          <label>Best by <select data-best aria-label="Load the best montage by" disabled>
            <option value="" disabled selected>Choose</option>
            <option value="strongest">Strength</option>
            <option value="mostFocal">Focality</option>
            <option value="composite">Strength × focality</option>
            <option value="composite2">Strength² × focality</option>
          </select></label>
          <output data-progress></output>
          <button type="button" data-shut aria-label="Close the plot" title="Close"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg></button>
        </div>
        <div class="plot__area" data-dots>
          <canvas role="img" aria-label="Every montage by strength in the region and focality, at 1 mA per pair. The ring is the current one."></canvas>
          <span class="search__ring" hidden></span>
          <p class="plot__empty" data-words></p>
        </div>
        <figcaption><span class="plot__y">Focality</span><span class="plot__x">Mean TI<sub>max</sub> in region, V/m at 1 mA per pair</span></figcaption>
      </figure>
    </div>
  </div>
</section>

<script type="module" src="{{ '/assets/js/explorer/explorer.js' | relative_url }}?v={{ v }}"></script>
