---
layout: about
title: Publications
permalink: /publications/
description: Studies and papers that use or describe TI-Toolbox, and how to cite it.
---

Studies and papers that use or describe TI-Toolbox, newest first. <a class="pubs__jump" href="#how-to-cite">How to cite</a>

<div class="pubs">
<section class="pubs__list" aria-labelledby="work-that-used-ti-toolbox">
<h2 class="sr-only" id="work-that-used-ti-toolbox">Work that used TI-Toolbox</h2>
<ul class="pub-list">
{%- for paper in site.data.publications %}
<li>
<p class="pub-list__topic">{{ paper.topic }}</p>
<div>
<h3><a href="{{ paper.url }}">{{ paper.title }}</a></h3>
<p>{{ paper.authors }}</p>
<p><cite>{{ paper.venue }}</cite>{% if paper.details %} {{ paper.details }}{% endif %}, {{ paper.year }}, {{ paper.kind }}</p>
</div>
</li>
{%- endfor %}
</ul>
<p>Used TI-Toolbox in your work? <a href="https://github.com/idossha/TI-Toolbox">Open an issue or a pull request on GitHub</a> to be listed.</p>
</section>
<aside class="cite-it" aria-labelledby="how-to-cite">
<h2 id="how-to-cite">How to cite</h2>
<p data-citation>Haber, I., Jackson, A., Thielscher, A., Hai, A., &amp; Tononi, G. (2026). <span style="white-space: nowrap">TI-Toolbox</span>: An open-source software for temporal interference stimulation research. <cite>Brain Stimulation</cite>, 19(1), 103016. <a href="https://doi.org/10.1016/j.brs.2025.103016">https://doi.org/10.1016/j.brs.2025.103016</a></p>
<pre data-bibtex>@article{haber2026titoolbox,
  title   = {TI-Toolbox: An Open-Source Software for Temporal Interference Stimulation Research},
  author  = {Haber, Ido and Jackson, Aksel and Thielscher, Axel and Hai, Aviad and Tononi, Giulio},
  journal = {Brain Stimulation},
  volume  = {19},
  number  = {1},
  pages   = {103016},
  year    = {2026},
  doi     = {10.1016/j.brs.2025.103016}
}</pre>
<p>To name the version you used, add its <a href="https://doi.org/10.5281/zenodo.21627945">Zenodo archive</a>. Reference managers can read <a href="https://github.com/idossha/TI-Toolbox/blob/main/CITATION.cff"><code>CITATION.cff</code></a>.</p>
</aside>
</div>

<script>
// Two copy buttons instead of the BibTeX block; without JavaScript both texts stand there to select.
(function () {
  var citation = document.querySelector('[data-citation]');
  var bibtex = document.querySelector('[data-bibtex]');
  if (!navigator.clipboard) return;
  var row = document.createElement('p');
  row.className = 'cite-it__copy';
  [['Copy citation', citation], ['Copy BibTeX', bibtex]].forEach(function (pair) {
    var button = document.createElement('button');
    button.type = 'button';
    button.textContent = pair[0];
    button.addEventListener('click', function () {
      navigator.clipboard.writeText(pair[1].textContent.trim()).then(function () {
        button.textContent = 'Copied';
        setTimeout(function () { button.textContent = pair[0]; }, 2000);
      }, function () {
        // The browser refused: the text stands there, selected, to be copied by hand.
        pair[1].hidden = false;
        getSelection().selectAllChildren(pair[1]);
      });
    });
    row.append(button);
  });
  bibtex.hidden = true;
  bibtex.before(row);
})();
</script>
