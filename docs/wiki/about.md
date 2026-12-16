---
layout: about
title: About
permalink: /about/
description: Who builds TI-Toolbox, how to take part, and the open-source work it stands on.
---

TI-Toolbox is an open-source platform for temporal interference (TI) research. It started as a side project in 2024 and brings study planning, simulation and analysis into one workflow, for researchers new to TI modeling and for teams with larger studies.

<h2 class="sr-only" id="contributors">Contributors</h2>
<div class="people">
  <div class="person">
    <img src="{{ '/assets/imgs/about/ido.webp' | relative_url }}" alt="Ido Haber" width="320" height="320">
    <h3>Ido Haber</h3>
    <p class="person__role">Lead developer and project founder</p>
    <p>PhD research assistant and software developer specializing in computational neurostimulation. Developed the idea and architecture of the toolbox, and leads its software, workflows and documentation.</p>
    <p class="person__links"><a href="mailto:ihaber@wisc.edu">Email</a> <a href="https://github.com/idossha">GitHub</a></p>
  </div>
  <div class="person">
    <img src="{{ '/assets/imgs/about/larissa.webp' | relative_url }}" alt="Larissa Albantakis" width="320" height="320">
    <h3>Larissa Albantakis, PhD</h3>
    <p class="person__role">Core contributor</p>
    <p>Computational neuroscientist and Assistant Professor of Computational Psychiatry at the University of Wisconsin–Madison. Works on methods for stimulation with multiple channels (mTI), and on electrode search and its visualization.</p>
    <p class="person__links"><a href="mailto:albantakis@wisc.edu">Email</a> <a href="https://github.com/Albantakis">GitHub</a></p>
  </div>
  <div class="person">
    <img src="{{ '/assets/imgs/about/aksel.webp' | relative_url }}" alt="Aksel Jackson" width="320" height="320">
    <h3>Aksel Jackson</h3>
    <p class="person__role">Past core contributor</p>
    <p>Undergraduate research assistant and software developer focused on modeling, visualizing and analyzing electric fields. Also worked on the organization of the project and the reliability of the software.</p>
    <p class="person__links"><a href="mailto:awjackson2@wisc.edu">Email</a> <a href="https://github.com/awjackson2">GitHub</a></p>
  </div>
</div>

## Take part

The project is developed in the open on [GitHub](https://github.com/idossha/TI-toolbox), with contributions from the research community. Questions, ideas and fault reports shape it: [open an issue](https://github.com/idossha/TI-toolbox/issues). To add to the toolbox yourself, start with the [developer pages]({{ site.baseurl }}/wiki/development/).

## Cite it

If you use TI-Toolbox in a publication, please [cite the software and its paper]({{ site.baseurl }}/publications/#how-to-cite), along with the underlying tools used in your study. The [Publications]({{ site.baseurl }}/publications/) page lists work that used it.

## Acknowledgments

TI-Toolbox builds on the work of the open-source neuroimaging community, including [SimNIBS](https://simnibs.github.io/simnibs/build/html/index.html), [FreeSurfer](https://surfer.nmr.mgh.harvard.edu/), [FastSurfer](https://github.com/Deep-MI/FastSurfer), [FSL](https://fsl.fmrib.ox.ac.uk/fsl/), [QSIPrep](https://qsiprep.readthedocs.io/), and [QSIRecon](https://qsirecon.readthedocs.io/). We thank their developers, the [BIDS](https://bids.neuroimaging.io/) community, and the contributors to the many scientific and visualization tools that support this work.
