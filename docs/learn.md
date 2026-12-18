---
layout: home
title: How temporal interference (TI) works
permalink: /learn/
description: What temporal interference is, in short lessons with fields computed in real heads. Why the deep brain is hard to reach, how two fast currents make a slow beat, where it is strong, why each head differs and what nobody knows yet.
---

{%- assign v = site.time | date: '%s' -%}
{%- capture cut %}{{ '/assets/demo/opening-thalamus.bin' | relative_url }}?v={{ v }}{% endcapture -%}
{%- assign heads = "ernie,mni" | split: "," -%}
{%- capture doi %}<a href="https://doi.org/{% endcapture -%}

<section class="lesson lesson--first" id="slow" data-lesson="slow" data-file="{{ cut }}" aria-labelledby="slow-title">
  <div class="lesson__words">
    <h1 id="slow-title">How temporal interference (TI) works</h1>
    <p class="lead">Temporal interference (TI) aims to reach a place deep in the brain from outside the skull, with as little effect as possible on the brain above it. Two electric currents, each too fast for a neuron to follow, add up to a slow beat. Here it is in a real head, 25 times slower: near each pair of electrodes the field stays strong, and where both pairs are about equally strong it swells and fades.</p>
    <p>The white outline is the thalamus, a relay station for signals in the middle of the brain. The strength of a field is given in volts per meter (V/m).</p>
    <p class="fine">This page explains a research method. It is not medical advice and not advice to stimulate anyone.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--slice">
      {% include learn/still.html name="slow" w="826" h="930" alt="A cut through the example head at the level of the thalamus, seen from above, with a blue pair of electrodes on the left and a yellow pair on the right. Near each pair the field is strong; between them, where the beat is at its low, it almost vanishes." %}
      <div class="slice">
        <canvas role="img" aria-label="The same cut, live: the color shows how strong the field is at this moment."></canvas>
        <span class="slice__side slice__side--l" aria-hidden="true">L</span>
        <span class="slice__side slice__side--r" aria-hidden="true">R</span>
        <span class="lesson__point" data-point="meet" aria-hidden="true"><span>1</span></span>
        <span class="lesson__point" data-point="near" aria-hidden="true"><span>2</span></span>
      </div>
      {% include learn/scale.html of="The field now" top="0.17" over=true %}
    </div>
    <div class="lesson__live">
      <div class="lesson__time">
        <svg class="trace trace--time" viewBox="0 -100 1000 100" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--envelope" data-trace="meet"/><path class="wave" data-trace="near"/><line class="trace__now" data-trace="now" y1="-100" y2="0"/></svg>
        <input id="slow-time" type="range" min="0" max="300" step="1" value="250" aria-label="Time">
      </div>
      <div class="lesson__control">
        <p class="lesson__key" aria-hidden="true"><span class="key key--meet">1 where the pairs meet</span> <span class="key">2 beside the blue pair</span></p>
        <button type="button" class="lesson__play" data-play>Play again</button>
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="deep" data-lesson="deep" data-file="{{ '/assets/demo/learn-slice.bin' | relative_url }}?v={{ v }}" aria-labelledby="deep-title">
  <div class="lesson__words">
    <h2 id="deep-title">The deep brain is hard to reach</h2>
    <p>Most of the current never reaches the brain: skin and skull take about three quarters of it ({{ doi }}10.1038/s41467-018-02928-3">Vöröslakos 2018</a>). Turn one pair around the head, from one position of an EEG cap to the next, and watch the thalamus on this level slice. The field can peak deep, beside a fluid-filled ventricle, but none of the 496 pairs that 32 positions make is strongest in the thalamus. It gets at most 44&nbsp;% of the strongest field.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--slice">
      {% include learn/still.html name="deep" w="826" h="926" alt="A level slice through the example head's thalami with the field of one pair of electrodes, Fp2 and Oz. The field is strongest near the back of the brain, far from the outlined thalamus." %}
      <div class="slice">
        <canvas role="img" aria-label="The same slice, live, with the field of the pair chosen below."></canvas>
        <span class="slice__side slice__side--l" aria-hidden="true">L</span>
        <span class="slice__side slice__side--r" aria-hidden="true">R</span>
        <span class="lesson__point" data-point="top" aria-hidden="true"></span>
      </div>
      {% include learn/scale.html of="The field" top="0.39" %}
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <label for="deep-turn">Turn the pair around the head</label>
        <input id="deep-turn" type="range" min="0" max="16" step="1" value="0">
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="fast" data-lesson="fast" aria-labelledby="fast-title">
  <div class="lesson__words">
    <h2 id="fast-title">Fast currents pass a neuron by</h2>
    <p>A neuron's membrane charges slowly, like a capacitor behind a resistor. It follows a slow push but barely moves for one that reverses thousands of times a second. The picture is a simple passive model with a time constant of 16.5&nbsp;ms, measured in slices of human cortex ({{ doi }}10.7554/eLife.16553">Eyal 2016</a>). Strong kilohertz currents can still excite or block nerves ({{ doi }}10.1111/ner.12100">Kilgore 2014</a>).</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--traces">
      {% include learn/still.html name="fast" w="1218" h="510" alt="Two traces at 2,000 hertz: the current swings fully, the membrane's voltage hardly moves." %}
      <figure class="lesson__trace"><figcaption>The current, three cycles in <span data-says="window">1.5 ms</span></figcaption><svg class="trace" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave" data-trace="current"/></svg></figure>
      <figure class="lesson__trace"><figcaption>The membrane's voltage</figcaption><svg class="trace" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--membrane" data-trace="membrane"/></svg></figure>
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <label for="fast-frequency">Raise the frequency</label>
        <input id="fast-frequency" type="range" min="0" max="1" step="0.02" value="1">
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="beat" data-lesson="beat" aria-labelledby="beat-title">
  <div class="lesson__words">
    <h2 id="beat-title">Two fast currents make a slow beat</h2>
    <p>Add two currents of nearly the same frequency. Their peaks drift in and out of step, so the sum swells and fades as often as their frequencies differ: the beat. The sum still holds no slow current, only two fast ones. To feel the beat, a neuron must answer unevenly, more to a push one way than the other ({{ doi }}10.1016/j.cels.2020.10.004">Mirzakhalili 2020</a>); how, and in which cells, is still debated.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--traces">
      {% include learn/still.html name="beat" w="1218" h="736" alt="Two currents, 2,000 and 2,010 hertz, over 0.2 seconds. Their peaks drift out of step and back, so their sum swells and fades twice, outlined in orange." %}
      <figure class="lesson__trace"><figcaption>The first current, 2,000&nbsp;Hz</figcaption><svg class="trace trace--half" viewBox="0 -50 1000 100" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--a" data-trace="first"/></svg></figure>
      <figure class="lesson__trace"><figcaption>The second, <span data-says="second">2,010 Hz</span></figcaption><svg class="trace trace--half" viewBox="0 -50 1000 100" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--b" data-trace="second"/></svg></figure>
      <figure class="lesson__trace"><figcaption class="lesson__key">Both together <span class="key key--meet">the beat</span></figcaption><svg class="trace trace--whole" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave" data-trace="sum"/><path class="wave wave--envelope" data-trace="envelope"/></svg></figure>
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <label for="beat-second">The second current</label>
        <input id="beat-second" type="range" min="2000" max="2040" step="1" value="2010">
        <button type="button" class="lesson__play" data-listen>Listen</button>
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="weaker" data-lesson="weaker" data-file="{{ cut }}" aria-labelledby="weaker-title">
  <div class="lesson__words">
    <h2 id="weaker-title">The weaker field sets the beat</h2>
    <p>Walk through the brain from left to right, in a strip 13.5&nbsp;mm wide. The blue pair's field falls, the yellow pair's rises. Where both push along the same line, the total swings between their sum and their difference, so the beat is twice the weaker field. It peaks near where the two are equal. Share the current differently and the peak moves.</p>
    <p>That is the idea of TI: the beat can be strongest deep inside, where neither pair's own field is.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--chart">
      {% include learn/still.html name="weaker" w="1218" h="592" alt="Along a line through the brain from left to right: the blue pair's field falls, the yellow pair's rises, and the orange beat peaks near the middle where they are equal." %}
      <div class="profile" aria-hidden="true">
        <p class="lesson__key"><span class="key key--a">blue pair's field</span> <span class="key key--b">yellow pair's field</span> <span class="key key--meet">the beat</span></p>
        <div class="profile__area">
        <svg class="profile__plot" viewBox="0 0 1000 400" preserveAspectRatio="none">
          <g data-trace="ticks"></g>
          <path class="profile__beat" data-trace="beat"/>
          <path class="wave wave--a" data-trace="blue"/>
          <path class="wave wave--b" data-trace="yellow"/>
        </svg>
        <span class="profile__tick" data-tick="0.1">0.1 V/m</span>
        <span class="profile__tick" data-tick="0.2">0.2 V/m</span>
        </div>
        <p class="profile__ends"><span>Left</span><span data-middle>Middle</span><span>Right</span></p>
      </div>
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        {% include split.html seen="above" label="Share 2 mA between the pairs" %}
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="direction" data-lesson="direction" data-file="{{ cut }}" aria-labelledby="direction-title">
  <div class="lesson__words">
    <h2 id="direction-title">Direction counts</h2>
    <p>A field along a long neuron shifts the charge in its cell body; the same field across it barely does ({{ doi }}10.1113/jphysiol.2003.055772">Bikson 2004</a>). In the simplest picture, each neuron sees its own beat, made of the parts of the two fields along it. The toolbox maps the largest beat that any direction sees, called TI<sub>max</sub>. Turn the neuron.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--direction">
      {% include learn/still.html name="direction" w="1218" h="644" alt="A neuron in the right thalamus between the two pairs' fields, which point nearly front to back. Lying along them, it sees a large beat." %}
      <div class="direction__polar">
      <svg class="polar" viewBox="-130 -130 260 260" aria-hidden="true">
        <line class="polar__arrow polar__arrow--a" data-trace="blue"/>
        <line class="polar__arrow polar__arrow--b" data-trace="yellow"/>
        <path class="polar__petal" data-trace="petal"/>
        <text class="polar__name polar__name--petal" data-name="petal">the beat along each direction</text>
        <g class="neuron" data-trace="neuron">
          <path class="neuron__axon" d="M0 12 C1 40 -2 70 1 112 M0 64 C6 72 10 76 16 84"/>
          <path class="neuron__basal" d="M-8 9 C-18 14 -24 22 -32 24 M-24 21 C-28 28 -30 32 -36 36 M8 9 C18 13 26 18 33 18 M24 16 C28 22 31 27 34 32 M-3 12 C-6 22 -10 28 -14 34 M3 12 C7 21 9 26 13 30"/>
          <path class="neuron__apical" d="M0 -12 C1 -40 -2 -70 0 -104"/>
          <path class="neuron__branch" d="M0 -48 C-8 -56 -16 -60 -22 -70 M-16 -61 C-22 -62 -28 -60 -32 -62 M1 -66 C8 -74 12 -80 20 -86 M13 -79 C16 -84 15 -90 16 -96 M0 -86 C-5 -94 -10 -98 -14 -108 M0 -30 C7 -34 12 -36 18 -42"/>
          <path class="neuron__body" d="M0 -16 C4 -16 13 4 12 9 C11 13 -11 13 -12 9 C-13 4 -4 -16 0 -16 Z"/>
        </g>
        <circle class="polar__dot" data-trace="dot" r="4"/>
        <text class="polar__side" x="-126" y="4">L</text>
        <text class="polar__side" x="118" y="4">R</text>
      </svg>
      <p class="direction__key" aria-hidden="true"><span class="key key--a">blue pair's field</span> <span class="key key--b">yellow pair's field</span></p>
      </div>
      <figure class="lesson__trace direction__beat"><figcaption>The field along this neuron over two beats</figcaption><svg class="trace trace--tall" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><line class="direction__most" data-trace="most-top" x1="0" x2="1000"/><line class="direction__most" data-trace="most-bottom" x1="0" x2="1000"/><path class="profile__beat" data-trace="band"/></svg><p class="direction__key"><span class="key key--meet">this neuron</span> <span class="key key--most">the largest swing in this cut</span></p></figure>
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <label for="direction-angle">Turn the neuron</label>
        <input id="direction-angle" type="range" min="0" max="179" step="1" value="90">
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="heads" data-lesson="heads" data-file="{{ '/assets/demo/learn-heads.bin' | relative_url }}?v={{ v }}" aria-labelledby="heads-title">
  <div class="lesson__words">
    <h2 id="heads-title">No two heads are alike</h2>
    <p>Skull, fluid and folds differ from head to head, and so does the field. Which electrodes are used, and with how much current, is called a montage. In 25 modeled heads, with one fixed montage for each target, the share of the target above 0.1&nbsp;V/m ran from under 10&nbsp;% to over 80&nbsp;% ({{ doi }}10.1038/s41598-021-99749-0">von Conta 2021</a>). Compare the example head with an average of 152 people's scans (MNI152). These two agree on much the same best montage, but only a model of each can tell.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--heads">
      {% include learn/still.html name="heads" w="1218" h="808" alt="The example head and an average head side by side, each cut through the thalamus, with the beat of the same montage on one color scale." %}
      {%- for h in heads %}
      <figure class="heads__one" data-head="{{ h }}">
        <div class="slice">
          <canvas role="img" aria-label="The {% if h == 'ernie' %}example{% else %}average{% endif %} head, cut through the thalamus, with the beat in color."></canvas>
          <span class="slice__side slice__side--l" aria-hidden="true">L</span>
          <span class="slice__side slice__side--r" aria-hidden="true">R</span>
        </div>
        <figcaption><strong>{% if h == 'ernie' %}Example{% else %}Average{% endif %} head</strong> <span data-says="{{ h }}"></span></figcaption>
      </figure>
      {%- endfor %}
      {% include learn/scale.html of="The beat" top="0.25" over=true %}
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <fieldset class="lesson__choice">
          <legend>Montage</legend>
          <label><input type="radio" name="montage" value="0" checked><span>From the lessons above</span></label>
          <label><input type="radio" name="montage" value="1"><span>Best for the example head</span></label>
          <label><input type="radio" name="montage" value="2"><span>Best for the average head</span></label>
        </fieldset>
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" id="search" data-lesson="search" aria-labelledby="search-title">
  <div class="lesson__words">
    <h2 id="search-title">Finding a montage is a search</h2>
    <p>Two pairs from 32 positions can be chosen in 107,880 ways. On a level slice through the example head's thalami, only 269 of them, 0.2&nbsp;%, put the beat's strongest point in the thalamus, and each of those gives it a weaker beat than the best-scoring montage. <span class="nowrap">TI-Toolbox</span> scores them all for strength and focus, and simulates the result. <a href="{{ '/#search' | relative_url }}">Try the search on the home page</a></p>
    <p>Focus is what TI buys, not strength. The best montage gives these thalami a beat of 0.20&nbsp;V/m with 1&nbsp;mA in each pair, 1.3 times the average of the grey matter. One ordinary pair at the same 2&nbsp;mA can give them 0.23&nbsp;V/m, but only 1.1 times the average.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--film">
      <div class="search__picture">
        <img class="search__film" src="{{ '/assets/imgs/home/pipeline/ex-end.webp' | relative_url }}" data-film="{{ '/assets/imgs/home/pipeline/ex.webp' | relative_url }}" width="640" height="640" loading="lazy" alt="{{ site.data.pipeline.pictures.ex }}">
        {% include home/scale.html name="ex" class="scale--wide" %}
      </div>
    </div>
    <figcaption class="search__caption">Montages from a real search on the example head, from the worst to the best. The thalami are colored by the mean beat in them.</figcaption>
    <div class="lesson__live">
      <div class="lesson__control"><button type="button" class="lesson__play" data-play>Watch it again</button></div>
    </div>
  </figure>
</section>

<section class="lesson" id="known" aria-labelledby="known-title">
  <div class="lesson__words">
    <h2 id="known-title">What is known, and what is not</h2>
    <p>The beats people receive in deep targets are modeled at a few tenths of a volt per meter. Slow fields of that size can shift when neurons fire, but a beat is not a slow field: in monkeys, TI was about 80&nbsp;% weaker than other noninvasive stimulation ({{ doi }}10.1038/s41467-024-48962-2">Vieira 2024</a>). Both are far below the fields that make a resting neuron fire.</p>
    <p>Small studies in people report changes in deep-brain activity and behavior during TI, such as more accurate memories with the hippocampus as target ({{ doi }}10.1038/s41593-023-01456-8">Violante 2023</a>). A study aimed at the cortex found no difference between TI, ordinary alternating current and a control ({{ doi }}10.1016/j.cortex.2022.05.017">von Conta 2022</a>). Reviews call the evidence early and ask for larger controlled trials ({{ doi }}10.1088/1741-2552/ae0524">Mansourinezhad 2025</a>). In healthy volunteers, reported side effects have been mild, such as tingling or itching under the electrodes ({{ doi }}10.1016/j.brs.2025.10.023">Demchenko 2025</a>).</p>
  </div>
  <figure class="ruler" aria-labelledby="ruler-title">
    <figcaption id="ruler-title">Electric fields in volts per meter, on a logarithmic scale</figcaption>
    <div class="ruler__row">
      <p>TI beats in deep targets of people <span>modeled, checked in a cadaver; <a href="https://doi.org/10.1038/s41593-023-01456-8">Violante 2023</a></span></p>
      <div class="ruler__track"><span class="ruler__bar ruler__bar--beat" style="left: 7.5%; width: 17.5%"></span><span class="ruler__value" style="left: 25.0%">0.1 to 0.5</span></div>
    </div>
    <div class="ruler__row">
      <p>Slow fields that shift when neurons fire, awake monkeys <span>measured, disputed; <a href="https://doi.org/10.1126/sciadv.aaz2747">Johnson 2020</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 15.1%; width: 19.4%"></span><span class="ruler__value" style="left: 34.5%">0.2 to 1.2</span></div>
    </div>
    <div class="ruler__row">
      <p>Makes a resting neuron fire, rat brain slices <span>measured; <a href="https://doi.org/10.1016/j.brs.2009.03.007">Radman 2009</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 68.7%; width: 14.3%"></span><span class="ruler__value ruler__value--before" style="left: 68.7%">28 to 104</span></div>
    </div>
    <div class="ruler__row">
      <p>Makes a neuron fire with TI <span>modeled; <a href="https://doi.org/10.1088/1741-2552/acab30">Wang 2022</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 79.4%; width: 12.2%"></span><span class="ruler__value ruler__value--before" style="left: 79.4%">75 to 230</span></div>
    </div>
    <div class="ruler__axis" aria-hidden="true"><span style="left: 7.5%">0.1</span><span style="left: 32.5%">1</span><span style="left: 57.5%">10</span><span style="left: 82.5%">100</span></div>
  </figure>
</section>

<section class="lesson" id="tissues" aria-labelledby="tissues-title">
  <div class="lesson__words">
    <h2 id="tissues-title">How well each tissue conducts is uncertain</h2>
    <p>The fields in these lessons are computed, and the computation needs to know how well each tissue carries current. SimNIBS, the simulator TI-Toolbox uses, has one default value per tissue. The IT'IS database collects published values, and they differ widely: for grey matter the highest is about 14 times the lowest.</p>
    <p>The SimNIBS defaults fall inside the database's low-frequency range for every tissue here except the eye. So a simulated field is an estimate, and it is worth asking how much it changes when these values do. <a href="{{ '/wiki/tissue-conductivity/' | relative_url }}">See the numbers and how they change with frequency</a></p>
  </div>
  {% include tissue/comparison.html %}
</section>

<section class="learn-end" aria-labelledby="words-title">
  <div>
    <h2 id="words-title">Words to know</h2>
    <dl class="learn-words">
      <dt>Carrier</dt><dd>The fast current one electrode pair drives, such as 2,000&nbsp;Hz.</dd>
      <dt>Beat</dt><dd>The slow swell and fade where two carriers meet.</dd>
      <dt>TI<sub>max</sub></dt><dd>The largest swing of the field over one beat, in V/m.</dd>
      <dt>V/m</dt><dd>Field strength: how steeply the voltage changes in the tissue.</dd>
      <dt>Montage</dt><dd>Which electrodes pair up, and the current each pair carries.</dd>
      <dt>Focality</dt><dd>How much more of the beat the target gets than the brain.</dd>
      <dt>Head model</dt><dd>One person's tissues, built from an MRI, for simulation.</dd>
    </dl>
  </div>
  <div>
    <h2>Where to go next</h2>
    <ul class="learn-next">
      <li><a href="{{ '/installation/' | relative_url }}">Install TI-Toolbox</a></li>
      <li><a href="{{ '/wiki/' | relative_url }}">Read the guide</a></li>
      <li><a href="{{ '/wiki/field-definitions/' | relative_url }}">How each field is defined</a></li>
      <li><a href="{{ '/publications/' | relative_url }}">Studies that use the toolbox</a></li>
    </ul>
    <h3>Three things to read</h3>
    <ul class="learn-next">
      <li><a href="https://doi.org/10.1016/j.cell.2017.05.024">Grossman 2017</a>: where the idea comes from, with the physics and the first experiments, in mice.</li>
      <li><a href="https://doi.org/10.1088/1741-2552/ae0524">Mansourinezhad 2025</a>: what TI did in people, including what did not work.</li>
      <li><a href="https://doi.org/10.1016/j.cels.2020.10.004">Mirzakhalili 2020</a>: why the beat needs a nonlinear step, and what that means for side effects.</li>
    </ul>
  </div>
</section>

<script type="module" src="{{ '/assets/js/learn/learn.js' | relative_url }}?v={{ v }}"></script>
