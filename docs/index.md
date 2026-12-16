---
layout: home
title: TI-Toolbox
description: TI-Toolbox plans temporal interference stimulation on a participant's own head, from the MRI to the electrodes, the field and the numbers, in one desktop app.
---

<section class="opening">
  <div class="opening__words">
    <h1>See where two fields meet, before anyone wears an electrode</h1>
    <p class="lead">TI-Toolbox plans temporal interference stimulation on your participant's own head. Start from an MRI, find out where the electrodes should go, simulate the field and measure it in the region you care about, in one desktop app.</p>
    <p class="actions">
      <a class="btn btn--primary" href="{{ '/installation/' | relative_url }}">Install TI-Toolbox</a>
      <a class="more" href="{{ '/wiki/' | relative_url }}">Read the guide</a>
    </p>
    <p class="fine">Free and open source, for macOS, Windows and Linux. It runs in Docker.</p>
  </div>

  <div class="scene-box" id="opening" data-file="{{ '/assets/demo/opening.bin' | relative_url }}?v={{ site.time | date: '%s' }}">
    {% include montage.html name="montage" %}
    <div class="scene">
      <img class="scene__still" src="{{ '/assets/imgs/home/opening.webp' | relative_url }}" width="1374" height="1400" alt="The SimNIBS example head cut open at the level of the thalamus, with two electrodes on each side of the scalp. The field of the two pairs is strongest deep inside, between the two thalami." fetchpriority="high">
      <canvas tabindex="0" role="img" aria-label="The same head in 3D. Drag it or use the arrow keys to turn it; click the brain to read a point."></canvas>
      <span class="scene__side" aria-hidden="true">L</span>
      <span class="scene__side" aria-hidden="true">R</span>
      <span class="scene__mark" aria-hidden="true"></span>
      <div class="scale" role="img" aria-label="Colour scale from 0.03 to 0.17 volts per metre">
        <span class="scale__ends"><span><span data-above hidden>≥ </span>0.17 V/m</span><span>0.03</span></span><span class="scale__bar"></span>
      </div>
    </div>
    <div class="reading">
      <p><strong data-value>0.17 V/m</strong> <span data-place>in the right thalamus, strongest on this cut</span></p>
      <button type="button" class="text-button" data-strongest hidden>Back to the strongest point</button>
    </div>
    {% include split.html seen="face" label="Share 2 mA between the pairs: the spot moves toward the one that gets less." %}
  </div>
</section>

<section class="steps" aria-labelledby="steps-title">
  <h2 id="steps-title">One head, from the scan to the answer</h2>
  <p class="steps__hint">Point at a part, or tap it, to see what goes in and what comes out.</p>
  {% include pipeline.html %}
</section>

<section class="beat" id="beat" aria-labelledby="beat-title">
  <div class="beat__words">
    <h2 id="beat-title">Two fast fields, one slow beat</h2>
    <p>Each pair drives its own fast current, here 2,000 Hz on the left and 2,010 Hz on the right. Near one pair its field drowns the other, and the sum hardly changes. Where both are equally strong, the sum swells and fades ten times a second.</p>
    <p>The toolbox maps the size of that swing everywhere in the head. <a href="{{ '/wiki/field-definitions/' | relative_url }}">How each field is defined</a></p>
  </div>
  <div class="beat__split">
    <div class="beat__map">
      {% include montage.html name="beat-montage" %}
      <div class="slice">
        <canvas tabindex="0" role="img" aria-label="The same cut from above, with the field in colour. Drag the point over the brain, or move it with the arrow keys."></canvas>
        <span class="beat__point" aria-hidden="true"></span>
        <span class="slice__side slice__side--l" aria-hidden="true">L</span>
        <span class="slice__side slice__side--r" aria-hidden="true">R</span>
      </div>
      {% include split.html seen="above" label="Share 2 mA between the pairs" %}
    </div>
    <div class="traces">
      <p class="chips">
        <button type="button" data-go="left">Near the left pair</button>
        <button type="button" data-go="strongest">Where they meet</button>
        <button type="button" data-go="right">Near the right pair</button>
      </p>
      <p class="traces__place" aria-live="polite">In <span data-says="place">the right thalamus</span></p>
      <figure>
        <figcaption><span class="pair pair--a">Left pair, 2,000 Hz</span> <span data-says="left"></span></figcaption>
        <svg viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--a" data-trace="left"/></svg>
      </figure>
      <figure>
        <figcaption><span class="pair pair--b">Right pair, 2,010 Hz</span> <span data-says="right"></span></figcaption>
        <svg viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--b" data-trace="right"/></svg>
      </figure>
      <figure class="traces__sum">
        <figcaption><span>Both together</span> <strong data-says="sum"></strong></figcaption>
        <svg viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave" data-trace="sum"/><path class="wave wave--envelope" data-trace="envelope"/></svg>
        <span class="traces__swing" aria-hidden="true"></span>
      </figure>
      <p class="fine">200 milliseconds. The fast waves are drawn with about an eighth of their cycles, so that you can see them.</p>
    </div>
  </div>
</section>

<section class="search" id="search" data-file="{{ '/assets/demo/search.bin' | relative_url }}?v={{ site.time | date: '%s' }}" aria-labelledby="search-title">
  <div class="search__words">
    <h2 id="search-title">Which four electrodes? Try them all</h2>
    <p>Those are three montages. 32 positions of an EEG10-10 cap make 107,880. Your browser can score every one of them on this head, the way the toolbox's <a href="{{ '/wiki/ex-search/' | relative_url }}">Ex-search</a> does.</p>
  </div>
  <div class="search__bar">
    <fieldset class="choices">
      <legend>Target</legend>
      <label><input type="radio" name="target" value="thalamus" checked><span>Thalamus</span></label>
      <label><input type="radio" name="target" value="hippocampus"><span>Left hippocampus</span></label>
      <label><input type="radio" name="target" value="insula"><span>Left insula</span></label>
    </fieldset>
    <button type="button" class="btn btn--primary" data-run>Score all 107,880</button>
    <p class="fine" data-status aria-live="polite">Loads 1.6 MB, then takes a few seconds.</p>
  </div>
  <div class="search__view">
    <figure class="plot">
      <div class="plot__area" data-plot>
        <img class="plot__still" src="{{ '/assets/imgs/home/search-cloud.webp' | relative_url }}" width="1568" height="930" alt="A cloud of 107,880 dots, one per montage, by strength and focality in the thalamus. The strongest montages are not the most focal ones." loading="lazy" data-stretch>
        <canvas aria-hidden="true"></canvas>
        <span class="plot__tick" data-y="1">1</span><span class="plot__tick" data-y="2">2</span>
        <span class="plot__tick" data-x="0.1">0.1</span><span class="plot__tick" data-x="0.2">0.2</span>
        <button type="button" class="search__above" data-montage="FT7 P7 FT8 P8" style="left: 36.1%; top: 48.8%">The montage above</button>
        <span class="search__ring" style="left: 72.6%; top: 55.9%" aria-hidden="true"></span>
      </div>
      <figcaption>
        <span class="plot__y">Focality: target over grey matter</span>
        <span class="plot__x">Strength: mean field in the target, V/m</span>
      </figcaption>
    </figure>
    <div class="search__result">
      <div class="slice" data-slice>
        <img class="slice__still" src="{{ '/assets/imgs/home/search-slice.webp' | relative_url }}" width="610" height="760" alt="The field of the best montage for the thalamus on a slice from above, with its four electrodes." loading="lazy">
        <img class="slice__still slice__still--before" src="{{ '/assets/imgs/home/search-before.webp' | relative_url }}" width="610" height="760" alt="The field of the thalamus montage above on the same slice, with its four electrodes." loading="lazy">
        <canvas role="img" aria-label="The field of the montage on a slice through the target, from above"></canvas>
        <span class="slice__side slice__side--l" aria-hidden="true">L</span>
        <span class="slice__side slice__side--r" aria-hidden="true">R</span>
      </div>
      <div class="scale scale--wide" role="img" aria-label="Colour scale from 0.04 to 0.30 volts per metre"><span>0.04</span><span class="scale__bar"></span><span>≥ 0.30 V/m</span></div>
      <p class="search__pairs"><span data-says="rank" data-before="The thalamus montage above">Best montage, the highest strength × focality</span> <strong data-says="pairs" data-before="FT7–P7 with FT8–P8">F3–O1 with Fz–P8</strong></p>
      <dl>
        <div><dt>Mean field in the target</dt><dd><span data-says="strength" data-before="0.10">0.20</span> V/m</dd></div>
        <div><dt>Times the grey matter's mean</dt><dd data-says="focality" data-before="1.48">1.31</dd></div>
      </dl>
    </div>
  </div>
  <p class="fine">Best means the highest strength times focality, the order in which Ex-search lists its results. To fit a web page, this model has 160 points in the target and 640 in the grey matter, with 1 mA in each pair; the app searches the whole head model of your participant. <a href="{{ '/wiki/flex-search/' | relative_url }}">Flex-search</a> is not tied to a cap: it places electrodes anywhere on the scalp.</p>
</section>

<section class="both" aria-labelledby="both-title">
  <div class="both__words">
    <h2 id="both-title">Click it, or script it</h2>
    <p>The app calls the same Python package that you can. Set up the first participant by hand, then loop over the rest.</p>
  </div>
  <div class="both__rows">
    <div class="both__app">
      {%- assign themes = "light,dark" | split: "," %}
      {%- for theme in themes %}
      <img class="only-{{ theme }}" src="{{ '/assets/imgs/home/app-simulator-' | append: theme | append: '.webp' | relative_url }}" width="1280" height="348" alt="A job in the Simulator: the head ernie, the cap EEG10-10, the montage Thalamus with its pairs FT7–P7 and FT8–P8, and 1 mA for each." loading="lazy">
      {%- endfor %}
    </div>
    <p>In the Simulator a row is a job: a head, a montage and its currents. <a href="{{ '/wiki/overview/' | relative_url }}">Tour the app</a></p>
    <div class="both__code">
{% highlight python %}
from tit import get_path_manager
from tit.sim import SimulationConfig, run_simulation
from tit.sim import load_montages, upsert_montage

get_path_manager("/path/to/your/project")
cap = "EEG10-10_UI_Jurak_2007.csv"
upsert_montage(
    eeg_net=cap,
    montage_name="Thalamus",
    electrode_pairs=[["FT7", "P7"], ["FT8", "P8"]],
    mode="U",
)

for subject in ["ernie"]:
    run_simulation(SimulationConfig(
        subject_id=subject,
        montages=load_montages(["Thalamus"], cap),
        intensities=[1.0, 1.0],
    ))
{% endhighlight %}
    </div>
    <p>The same job in Python, where a loop can run it for everyone in the study. <a href="{{ '/wiki/notebooks/' | relative_url }}">Notebooks and scripts</a></p>
  </div>
</section>

<section aria-labelledby="cite-title">
  <h2 id="cite-title">In the literature</h2>
  <div class="cite">
    <p>The toolbox is described in <cite>Brain Stimulation</cite>, and has been used in studies of sleep, of vision and of the method itself. <a href="{{ '/publications/' | relative_url }}">See the papers</a></p>
    <p>Haber, I., Jackson, A., Thielscher, A., Hai, A., &amp; Tononi, G. (2026). TI-Toolbox: An open-source software for temporal interference stimulation research. <cite>Brain Stimulation</cite>, 19(1), 103016. <a href="https://doi.org/10.1016/j.brs.2025.103016">doi.org/10.1016/j.brs.2025.103016</a></p>
  </div>
</section>

<section class="get" id="get" aria-labelledby="get-title">
  <h2 id="get-title">Get TI-Toolbox {{ site.data.downloads.version }}</h2>
  <div class="get__split">
    <div>
      <p>You need Docker, 32 GB of memory and 20 GB of free disk space. SimNIBS, FastSurfer and Blender come in one image, at fixed versions, so everyone in a study runs the same ones. Your project stays on your computer.</p>
      <p><a class="btn btn--primary" href="{{ '/installation/' | relative_url }}">Follow the quick start</a></p>
    </div>
    <dl class="files">
      {%- assign systems = "macOS,Windows,Linux" | split: "," %}
      {%- for system in systems %}
      <div data-system="{{ system | downcase }}">
        <dt>{{ system }}</dt>
        {%- for file in site.data.downloads.platforms %}
        {%- assign first = file.name | split: " " | first %}
        {%- if first == system %}
        {%- assign rest = file.name | remove_first: system | strip %}
        <dd><a href="{{ site.data.downloads.asset_base }}/{{ file.file }}">{% if rest == "" %}Installer{% else %}{{ rest }}{% endif %}</a></dd>
        {%- endif %}
        {%- endfor %}
      </div>
      {%- endfor %}
    </dl>
  </div>
  <div class="doors">
    <div>
      <h3>Use it</h3>
      <p>Open the example head, run a first simulation and look at the result.</p>
      <a href="{{ '/wiki/example-data/' | relative_url }}">Start with the example</a>
    </div>
    <div>
      <h3>Build on it</h3>
      <p>Script a study, add to the toolbox, or change the app and send it back.</p>
      <a href="{{ '/wiki/development/' | relative_url }}">For developers</a>
    </div>
  </div>
</section>

<script type="module" src="{{ '/assets/js/home/home.js' | relative_url }}?v={{ site.time | date: '%s' }}"></script>
<script defer src="{{ '/assets/js/downloads.js' | relative_url }}?v={{ site.time | date: '%s' }}"></script>
