---
layout: home
title: How temporal interference (TI) works
permalink: /learn/
description: What temporal interference is, in short lessons with fields computed in real heads. Why the deep brain is hard to reach, how two fast currents make a slow beat, where it is strong, why each head differs and what nobody knows yet.
---

{%- assign v = site.time | date: '%s' -%}
{%- capture cut %}{{ '/assets/demo/opening-thalamus.bin' | relative_url }}?v={{ v }}{% endcapture -%}
{%- assign heads = "first,second" | split: "," -%}
{%- capture doi %}<a href="https://doi.org/{% endcapture -%}

<section class="lesson lesson--first" data-bay="What TI is" id="slow" data-lesson="slow" data-file="{{ cut }}" aria-labelledby="slow-title">
  <div class="lesson__words">
    <h1 id="slow-title">How temporal interference (TI) works</h1>
    <p class="lead">Temporal interference (TI) stimulation aims to reach deep brain regions from outside the skull. Two electrode pairs each apply an alternating electric field, at slightly different kilohertz frequencies. The amplitude of the summed field is modulated at the difference between the two frequencies: the beat. Near each electrode pair, one field dominates and there is little or no modulation. Where the two fields are similar in strength, the amplitude is strongly modulated.</p>
    <p>The white outline marks the thalamus, a deep structure that relays signals to the cortex. Field strength is given in volts per meter (V/m).</p>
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
        <p class="lesson__key" aria-hidden="true"><span class="key key--meet">1 at the peak of the beat</span> <span class="key">2 beside the blue pair</span></p>
        <button type="button" class="lesson__play" data-play>Play again</button>
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" data-bay="The deep brain is hard to reach" id="deep" data-lesson="deep" data-file="{{ '/assets/demo/learn-slice.bin' | relative_url }}?v={{ v }}" aria-labelledby="deep-title">
  <div class="lesson__words">
    <h2 id="deep-title">The deep brain is hard to reach</h2>
    <p>Most of the applied current never reaches the brain: skin and skull attenuate it by about three quarters ({{ doi }}10.1038/s41467-018-02928-3">Vöröslakos 2018</a>). Rotate one pair around the head, from one position of an EEG cap to the next, and observe the thalamus on this axial slice. The field can peak deep, beside a fluid-filled ventricle, but none of the 496 pairs that 32 positions allow is strongest in the thalamus, which receives at most 44&nbsp;% of the strongest field.</p>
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
        <label for="deep-turn">Rotate the pair around the head</label>
        <input id="deep-turn" type="range" min="0" max="16" step="1" value="0">
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" data-bay="A membrane dampens fast currents" id="fast" data-lesson="fast" aria-labelledby="fast-title">
  <div class="lesson__words">
    <h2 id="fast-title">A membrane dampens fast currents</h2>
    <p>A neuron's membrane charges slowly, like a capacitor behind a resistor. It follows a slowly varying current but responds little to one that reverses thousands of times per second. The figure uses a passive membrane model with a time constant of 16.5&nbsp;ms, measured in slices of human cortex ({{ doi }}10.7554/eLife.16553">Eyal 2016</a>). Real neurons also have active ion channels, so a dampened response does not mean no effect.</p>
    <p>In humans, kilohertz fields of about 2&nbsp;V/m with constant amplitude, and therefore no beat, increased the excitability of the motor cortex ({{ doi }}10.7554/eLife.92088">Labruna 2025</a>). Much stronger fields can excite nerves or block their conduction ({{ doi }}10.1111/ner.12100">Kilgore 2014</a>).</p>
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

<section class="lesson lesson--wide" data-bay="A slow beat" id="beat" data-lesson="beat" data-file="{{ cut }}" aria-labelledby="beat-title">
  <div class="lesson__words">
    <h2 id="beat-title">Two fast fields make a slow beat</h2>
    <p>Each electrode pair delivers a sinusoidal current at its own carrier frequency. The two fields drift in and out of phase, so the amplitude of their sum is modulated at the difference frequency: the beat. Close to one pair, its field is much stronger than the other, and the modulation is shallow. The toolbox maps the largest modulation at every point, TI<sub>max</sub> (<a href="{{ '/wiki/field-definitions/' | relative_url }}">definitions</a>).</p>
    <p>The sum contains no slow component, only the two carriers, as its power spectrum shows. A linear system, such as a passive membrane, cannot add a frequency, so a neuron must be nonlinear to respond to the beat. Rectification, for example, creates a component at the difference frequency ({{ doi }}10.1016/j.cels.2020.10.004">Mirzakhalili 2020</a>). By which mechanism neurons do so, and which ones, is still debated.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--beat">
      {% include learn/still.html name="beat" w="2384" h="744" alt="A cut through the example head with a point marked in the right thalamus. Beside it the two pairs' fields at that point, 2,000 and 2,010 hertz, over 0.2 seconds, and their sum, whose amplitude rises and falls twice, with its peak and its peak-to-trough modulation marked. Two power spectra: the sum has power only at 2,000 and 2,010 hertz; after rectification it also has power at 10 hertz and its multiples." %}
      <div class="beat__map">
        <div class="slice">
          <canvas tabindex="0" role="img" aria-label="The cut from above, with the beat in color. Drag the point over the brain, or move it with the arrow keys."></canvas>
          <span class="beat__point" aria-hidden="true"></span>
          <span class="slice__side slice__side--l" aria-hidden="true">L</span>
          <span class="slice__side slice__side--r" aria-hidden="true">R</span>
        </div>
        {% include learn/scale.html of="The beat" top="0.17" %}
      </div>
      <div class="lesson__trace traces">
        <figure><figcaption><span class="pair pair--a">Blue pair, 2,000&nbsp;Hz</span> <span data-says="blue"></span></figcaption><svg class="trace trace--half" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--a" data-trace="first"/></svg></figure>
        <figure><figcaption><span class="pair pair--b">Yellow pair, <span data-says="second">2,010&nbsp;Hz</span></span> <span data-says="yellow"></span></figcaption><svg class="trace trace--half" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><path class="wave wave--b" data-trace="second"/></svg></figure>
        <figure><figcaption><span>Sum of both fields at this point</span></figcaption>
          <div class="traces__plot" aria-hidden="true">
            <svg class="trace trace--whole" viewBox="0 -100 1000 200" preserveAspectRatio="none"><path class="wave" data-trace="sum"/><path class="wave wave--envelope" data-trace="envelope"/></svg>
            <span class="traces__line traces__zero"></span>
            <span class="traces__line traces__line--high"></span>
            <span class="traces__line traces__line--low"></span>
            <span class="traces__peak"></span>
            <span class="traces__swing"></span>
          </div>
          <div class="traces__sizes">
            <p><span>Peak <strong data-says="peak"></strong></span><br>zero to peak</p>
            <p><span>TI<sub>max</sub> <strong data-says="swing"></strong></span><br>the envelope, peak to trough</p>
          </div>
        </figure>
      </div>
      {%- comment %} Two spectra, 0 to 80 Hz and 1,980 to 2,060 Hz on one broken axis; the ticks stand where beat.js puts those places. {% endcomment %}
      {%- assign db = "0 dB:20,−20:60,−40:100" | split: "," %}
      {%- assign hz = "0:0,40:23.5,2000:64.75,2040 Hz:88.25" | split: "," %}
      <div class="spectra">
        <figure class="lesson__trace spectrum"><figcaption>Power spectrum of the sum, dB re 0.1&nbsp;V/m</figcaption>
          <div class="spectrum__plot" aria-hidden="true">
            <svg viewBox="0 0 1000 100" preserveAspectRatio="none" data-trace="spectrum-sum"></svg>
            {%- for tick in db %}{% assign t = tick | split: ":" %}<span class="spectrum__db" style="top: {{ t[1] }}%">{{ t[0] }}</span>{% endfor %}
            {%- for tick in hz %}{% assign t = tick | split: ":" %}<span class="spectrum__hz" style="left: {{ t[1] }}%">{{ t[0] }}</span>{% endfor %}
          </div>
        </figure>
        <figure class="lesson__trace spectrum"><figcaption>After rectification</figcaption>
          <div class="spectrum__plot" aria-hidden="true">
            <svg viewBox="0 0 1000 100" preserveAspectRatio="none" data-trace="spectrum-rectified"></svg>
            {%- for tick in db %}{% assign t = tick | split: ":" %}<span class="spectrum__db" style="top: {{ t[1] }}%">{{ t[0] }}</span>{% endfor %}
            {%- for tick in hz %}{% assign t = tick | split: ":" %}<span class="spectrum__hz" style="left: {{ t[1] }}%">{{ t[0] }}</span>{% endfor %}
          </div>
        </figure>
      </div>
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <p class="chips">
          <button type="button" data-go="blue">Near the blue pair</button>
          <button type="button" data-go="strongest">Strongest beat</button>
          <button type="button" data-go="yellow">Near the yellow pair</button>
        </p>
        <label for="beat-second">The yellow pair's frequency</label>
        <input id="beat-second" type="range" min="2000" max="2040" step="1" value="2010">
        <button type="button" class="lesson__play" data-listen>Listen</button>
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" data-bay="The weaker field sets the beat" id="weaker" data-lesson="weaker" data-file="{{ cut }}" aria-labelledby="weaker-title">
  <div class="lesson__words">
    <h2 id="weaker-title">The weaker field sets the beat</h2>
    <p>The plot follows a strip 13.5&nbsp;mm wide through the brain, from left to right. The blue pair's field decreases along it, and the yellow pair's increases. Where both fields point along the same line, the total varies between their sum and their difference, so the beat is twice the weaker field. It peaks near the point where the two are equal. Changing the current ratio shifts the peak.</p>
    <p>This is the principle of TI: the beat can be strongest deep in the brain, where neither pair's own field is strongest.</p>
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
        {% include split.html seen="above" label="Divide 2 mA between the pairs" %}
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" data-bay="Field direction" id="direction" data-lesson="direction" data-file="{{ cut }}" aria-labelledby="direction-title">
  <div class="lesson__words">
    <h2 id="direction-title">Does field direction matter?</h2>
    <p>For a direct current it does: a field along the axis of an elongated neuron polarizes its cell body, and the same field across it has little effect ({{ doi }}10.1113/jphysiol.2003.055772">Bikson 2004</a>). Whether direction matters as much for TI is an open question.</p>
    <p>With one electrode pair, the field at a point keeps to one axis. In TI the two fields usually point in different directions, here about 50° apart, so their sum rotates: it traces an ellipse in every fast cycle, and the direction in which it peaks swings during every beat. In model neurons, the fields needed for firing were similar with and without this rotation ({{ doi }}10.1088/1741-2552/acab30">Wang 2022</a>); for the much weaker fields used in humans, the role of direction is not known.</p>
    <p>TI<sub>max</sub> is the largest beat along any one direction. It describes the field, not the response of a neuron.</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--direction">
      {% include learn/still.html name="direction" w="1218" h="698" alt="A neuron in the left thalamus, seen from above, with the two pairs' fields about 50 degrees apart. Their sum traces ellipses that turn from front to back to left to right during a beat." %}
      <div class="direction__polar">
      <svg class="polar" viewBox="-130 -130 260 260" aria-hidden="true">
        <path class="polar__ghosts" data-trace="ghosts"/>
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
        <path class="polar__ellipse" data-trace="ellipse"/>
        <circle class="polar__dot" data-trace="dot" r="4"/>
        <text class="polar__side" x="-126" y="4">L</text>
        <text class="polar__side" x="118" y="4">R</text>
      </svg>
      <p class="direction__key" aria-hidden="true"><span class="key key--a">blue pair's field</span> <span class="key key--b">yellow pair's field</span> <span class="key key--sum">their sum over one beat</span></p>
      </div>
      <figure class="lesson__trace direction__beat"><figcaption>The field along this neuron over two beats</figcaption><svg class="trace trace--tall" viewBox="0 -100 1000 200" preserveAspectRatio="none" aria-hidden="true"><line class="direction__most" data-trace="most-top" x1="0" x2="1000"/><line class="direction__most" data-trace="most-bottom" x1="0" x2="1000"/><path class="profile__beat" data-trace="band"/><line class="trace__now" data-trace="now" y1="-100" y2="100"/></svg><p class="direction__key"><span class="key key--meet">this neuron</span> <span class="key key--most">the largest swing in this cut</span></p></figure>
    </div>
    <div class="lesson__live">
      <div class="lesson__control">
        <label for="direction-time">Time, two beats</label>
        <input id="direction-time" type="range" min="0" max="200" step="1" value="130">
      </div>
      <div class="lesson__control">
        <label for="direction-angle">Rotate the neuron</label>
        <input id="direction-angle" type="range" min="0" max="179" step="1" value="90">
      </div>
      <figcaption class="lesson__now" data-now></figcaption>
    </div>
  </figure>
</section>

<section class="lesson" data-bay="No two heads are alike" id="heads" data-lesson="heads" data-file="{{ '/assets/demo/learn-heads.bin' | relative_url }}?v={{ v }}" aria-labelledby="heads-title">
  <div class="lesson__words">
    <h2 id="heads-title">No two heads are alike</h2>
    <p>Two individuals are shown with the same electrode positions and the same current.</p>
    <p>The strength of the field varies between individuals, also for TI ({{ doi }}10.1038/s41598-021-99749-0">von Conta 2021</a>). Anatomy contributes to this, including the thickness of the cerebrospinal fluid ({{ doi }}10.1016/j.brs.2015.05.002">Laakso 2015</a>) and the skull ({{ doi }}10.1016/j.neuroimage.2015.01.033">Opitz 2015</a>). The same current therefore does not produce the same field in everyone, and estimating it requires an individual head model.</p>
    <p class="fine">Head models made from public scans: OpenNeuro {{ doi }}10.18112/openneuro.ds006445.v1.0.1">ds006445</a> (A) and {{ doi }}10.18112/openneuro.ds005664.v1.1.2">ds005664</a> (B).</p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--heads">
      {% include learn/still.html name="heads" w="1218" h="1012" alt="The heads of two people side by side, each cut through the thalamus, with the beat of the same electrodes on one color scale." %}
      {%- for h in heads %}
      <figure class="heads__one" data-head="{{ h }}">
        <div class="slice">
          <canvas role="img" aria-label="Head {% if h == 'first' %}A{% else %}B{% endif %}, cut through the thalamus, with the beat in color."></canvas>
          <span class="slice__side slice__side--l" aria-hidden="true">L</span>
          <span class="slice__side slice__side--r" aria-hidden="true">R</span>
        </div>
        <figcaption><strong>Head {% if h == 'first' %}A{% else %}B{% endif %}</strong> <span class="heads__strength">{% if h == 'first' %}0.10{% else %}0.12{% endif %} V/m</span> on average in the thalami, 1.4 times the grey matter</figcaption>
      </figure>
      {%- endfor %}
      {% include learn/scale.html of="The beat" top="0.25" over=true marks=true %}
    </div>
    <figcaption class="lesson__now">FT7–P7 with FT8–P8, 1&nbsp;mA in each pair of both heads. The main difference is in field strength.</figcaption>
  </figure>
</section>

<section class="lesson" data-bay="Finding a montage" id="search" data-lesson="search" aria-labelledby="search-title">
  <div class="lesson__words">
    <h2 id="search-title">Finding a montage is a search</h2>
    <p><span class="nowrap">TI-Toolbox</span> offers two search methods. Ex-search evaluates every montage on a set of cap positions: two pairs from 32 positions can be chosen in 107,880 ways. On an axial slice through the example head's thalami, only 269 of them, 0.2&nbsp;%, place the peak of the beat in the thalamus, and each of those produces a weaker beat there than the best-scoring montage. <a href="{{ '/#search' | relative_url }}">Try it on the home page</a></p>
    <p>Flex-search moves the electrodes freely over the scalp and solves the field for every placement it evaluates, so it can also use positions between those of the cap. <a href="{{ '/wiki/flex-search/' | relative_url }}">How it works</a></p>
  </div>
  <figure class="lesson__picture">
    <div class="lesson__stage lesson__stage--film">
      <div class="search__picture">
        <img class="search__film" src="{{ '/assets/imgs/home/pipeline/ex-end.webp' | relative_url }}" data-film="{{ '/assets/imgs/home/pipeline/ex.webp' | relative_url }}" width="640" height="640" loading="lazy" alt="{{ site.data.pipeline.pictures.ex }}">
        {% include home/scale.html name="ex" class="scale--wide" %}
      </div>
    </div>
    {%- capture ex %}Montages from a real search on the example head, from the lowest to the highest score. The thalami are colored by their mean beat, 0.03 to 0.20 V/m.{% endcapture %}
    {%- capture flex %}Placements from a real search on the example head, each better than the previous one. The thalami are colored by their mean beat, 0.08 to 0.25 V/m.{% endcapture %}
    <figcaption class="search__caption" data-caption>{{ ex }}</figcaption>
    <div class="lesson__live">
      <div class="lesson__control">
        <fieldset class="lesson__choice">
          <legend>Search</legend>
          {%- assign ways = "ex,flex" | split: "," %}
          {%- for w in ways %}
          {%- assign step = site.data.pipeline.steps | where: "id", w | first %}
          <label><input type="radio" name="search" value="{{ w }}"{% if w == 'ex' %} checked{% endif %} data-film="{{ '/assets/imgs/home/pipeline/' | append: w | append: '.webp' | relative_url }}" data-end="{{ '/assets/imgs/home/pipeline/' | append: w | append: '-end.webp' | relative_url }}" data-alt="{{ site.data.pipeline.pictures[w] }}" data-caption="{% if w == 'ex' %}{{ ex }}{% else %}{{ flex }}{% endif %}"><span>{{ step.name }}</span></label>
          {%- endfor %}
        </fieldset>
        <button type="button" class="lesson__play" data-play>Replay</button>
      </div>
    </div>
  </figure>
</section>

<section class="lesson" data-bay="What is known" id="known" aria-labelledby="known-title">
  <div class="lesson__words">
    <h2 id="known-title">What is known, and what is not</h2>
    <p>The field scales linearly with the current. With 1 to 2&nbsp;mA in each pair, the beat in deep targets is modeled at a few tenths of a volt per meter. The skin is less sensitive to kilohertz currents than to slow ones, which allows higher currents: 15&nbsp;mA in each pair has been tested in healthy adults ({{ doi }}10.3389/fnhum.2024.1484593">Wang 2024b</a>). At that current, the strongest montage would give the example head's thalami 3.3&nbsp;V/m on average, and more than 5 in places. Safe levels depend on the frequency and the electrodes ({{ doi }}10.1002/bem.22536">Cassarà 2025b</a>).</p>
    <p>The effect of a low-frequency field depends on its strength. A review places a bias of spike timing near 1&nbsp;V/m, the entrainment of a network at a few and an imposed rhythm near 10 ({{ doi }}10.1038/s41467-018-07233-7">Liu 2018</a>). A beat is not a low-frequency field: in monkeys, TI was about 80&nbsp;% weaker than other noninvasive stimulation ({{ doi }}10.1038/s41467-024-48962-2">Vieira 2024</a>), and in rat brain slices a beat needed 60&nbsp;V/m or more to modulate a gamma rhythm, where a 5&nbsp;Hz field needed 3 ({{ doi }}10.1016/j.brs.2020.11.007">Esmaeilpour 2021</a>).</p>
    <p>Small studies in humans report changes in deep-brain activity and behavior during TI, such as more accurate memories with the hippocampus as target ({{ doi }}10.1038/s41593-023-01456-8">Violante 2023</a>). A study aimed at the cortex found no difference between TI, ordinary alternating current and a control ({{ doi }}10.1016/j.cortex.2022.05.017">von Conta 2022</a>). Reviews call the evidence early and ask for larger controlled trials ({{ doi }}10.1088/1741-2552/ae0524">Mansourinezhad 2025</a>). In healthy volunteers, reported side effects have been mild, such as tingling or itching under the electrodes ({{ doi }}10.1016/j.brs.2025.10.023">Demchenko 2025</a>).</p>
  </div>
  <figure class="ruler" aria-labelledby="ruler-title">
    <figcaption id="ruler-title">Electric fields in volts per meter, on a logarithmic scale</figcaption>
    <div class="ruler__row">
      <p>TI beats in deep targets, 1 to 15&nbsp;mA in each pair <span>modeled; 1 to 2&nbsp;mA: <a href="https://doi.org/10.1038/s41593-023-01456-8">Violante 2023</a>, 5 to 15&nbsp;mA: thalami of the example head, mean</span></p>
      <div class="ruler__track"><span class="ruler__bar ruler__bar--beat" style="left: 7.5%; width: 38.0%"></span><span class="ruler__value" style="left: 45.5%">0.1 to 3.3</span></div>
    </div>
    <div class="ruler__row">
      <p>Low-frequency fields that shift spike timing, awake monkeys <span>measured, disputed; <a href="https://doi.org/10.1126/sciadv.aaz2747">Johnson 2020</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 15.1%; width: 19.4%"></span><span class="ruler__value" style="left: 34.5%">0.2 to 1.2</span></div>
    </div>
    <div class="ruler__row">
      <p>TI beats that alter spike timing, awake monkeys <span>neurons measured, field modeled; <a href="https://doi.org/10.1038/s41467-024-48962-2">Vieira 2024</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 22.6%; width: 4.4%"></span><span class="ruler__value" style="left: 27.0%">0.4 to 0.6</span></div>
    </div>
    <div class="ruler__row">
      <p>Firing threshold of resting neurons, rat brain slices <span>measured; <a href="https://doi.org/10.1016/j.brs.2009.03.007">Radman 2009</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 68.7%; width: 14.3%"></span><span class="ruler__value ruler__value--before" style="left: 68.7%">28 to 104</span></div>
    </div>
    <div class="ruler__row">
      <p>Beats that modulate gamma rhythms, rat brain slices <span>measured, carriers of 1 and 2&nbsp;kHz; <a href="https://doi.org/10.1016/j.brs.2020.11.007">Esmaeilpour 2021</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 77.0%; width: 3.1%"></span><span class="ruler__value ruler__value--before" style="left: 77.0%">60 to 80</span></div>
    </div>
    <div class="ruler__row">
      <p>Firing threshold with TI <span>modeled; <a href="https://doi.org/10.1088/1741-2552/acab30">Wang 2022</a></span></p>
      <div class="ruler__track"><span class="ruler__bar" style="left: 79.4%; width: 12.2%"></span><span class="ruler__value ruler__value--before" style="left: 79.4%">75 to 230</span></div>
    </div>
    <div class="ruler__axis" aria-hidden="true"><span style="left: 7.5%">0.1</span><span style="left: 32.5%">1</span><span style="left: 57.5%">10</span><span style="left: 82.5%">100</span></div>
  </figure>
</section>

<section class="lesson" data-bay="Tissue conductivity" id="tissues" aria-labelledby="tissues-title">
  <div class="lesson__words">
    <h2 id="tissues-title">Tissue conductivity is uncertain</h2>
    <p>Every field on this page is simulated, and the simulation requires the conductivity of each tissue. TI-Toolbox uses the defaults of SimNIBS, one value per tissue. Reported values differ widely: for grey matter the highest here is about 14 times the lowest, and a meta-analysis of human head tissue found large variation too ({{ doi }}10.1007/s10548-019-00710-2">McCann 2019</a>).</p>
    <p>Conductivity also changes with frequency ({{ doi }}10.1088/0031-9155/41/11/002">Gabriel 1996</a>). Simulations usually neglect this: they rest on the quasi-static approximation, in which each tissue is purely resistive, with one fixed conductivity ({{ doi }}10.1007/BF02476917">Plonsey 1967</a>, {{ doi }}10.1088/1741-2552/ad625e">Wang 2024</a>). A simulated field is therefore an estimate, and its sensitivity to these values should be considered ({{ doi }}10.1016/j.neuroimage.2018.12.053">Saturnino 2019</a>).</p>
  </div>
  {% include tissue/ranges.html %}
</section>

<section class="concepts" data-bay="Concepts and terms" id="concepts" aria-labelledby="concepts-title">
  <div class="words">
    <h2 id="concepts-title">Concepts and terms</h2>
    <p>Key terms as defined in the literature. To suggest a correction, <a href="https://github.com/idossha/TI-Toolbox/issues">open an issue</a>. The full definition of each field is in the <a href="{{ '/wiki/field-definitions/' | relative_url }}">field definitions</a>.</p>
  </div>
  {% include learn-concepts.html %}
</section>

<section class="references bay--last" data-bay="References" id="references" aria-labelledby="references-title">
  <div class="words">
    <h2 id="references-title">References</h2>
    <p>Selected starting points in each area that TI draws on, not a complete bibliography.</p>
  </div>
  {% include learn-references.html %}
  <p class="learn-next">Next: <a href="{{ '/installation/' | relative_url }}">install TI-Toolbox</a>, <a href="{{ '/wiki/' | relative_url }}">read the guide</a> or <a href="{{ '/publications/' | relative_url }}">see the studies that use it</a>. For hardware tests, protocols and recorded talks, visit the community site <a href="https://www.tistimulation.com/">TI Stimulation</a>.</p>
</section>

<script type="module" src="{{ '/assets/js/learn/learn.js' | relative_url }}?v={{ v }}"></script>
