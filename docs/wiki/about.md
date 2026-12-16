---
layout: about
title: About
permalink: /about/
---

TI-Toolbox is an open-source platform for temporal interference (TI) brain-stimulation research. It helps researchers explore how electrode placement and stimulation settings shape electric fields in the brain, bringing study planning, simulation, and analysis into one workflow.

Started as a side project in 2024, the toolbox supports both researchers new to TI modeling and experienced users working with larger studies. You can explore stimulation using standard head models or personalize a study with a participant's MRI.

## From a research question to results

- **Prepare your study** — organize imaging data and build head models that represent the anatomy you want to study.
- **Explore stimulation** — simulate electrode arrangements and visualize the resulting electric fields.
- **Find promising settings** — search for electrode placements and currents that focus stimulation on your region of interest.
- **Compare and communicate** — analyze target regions, compare results across participants, and create figures and reports.

Use the desktop interface to work through a study, or build on the same tools in scripts and notebooks when you need a custom workflow.

## Built for research

TI-Toolbox brings related modeling tasks together so you can spend more time on your research questions. Organized projects, reusable settings, and saved results help you revisit analyses and share your work with collaborators.

The project is developed openly on [GitHub](https://github.com/idossha/TI-toolbox), with contributions from the research community. Feedback, questions, and ideas help shape its development.

[Get started]({{ site.baseurl }}/installation/){: .btn .btn--primary}
[Read the guide]({{ site.baseurl }}/wiki/){: .btn .btn--secondary}
[Report an issue](https://github.com/idossha/TI-toolbox/issues){: .btn .btn--secondary}
{: .page-actions}

## Contributors

<div class="people">
  <div class="person">
    <img src="{{ '/assets/imgs/about/ido_profile.png' | relative_url }}" alt="Ido Haber" width="84" height="84" loading="lazy">
    <div>
      <h3>Ido Haber</h3>
      <p class="person__role">Lead developer and project founder</p>
      <p>PhD research assistant and software developer specializing in computational neurostimulation. Developed the idea and architecture for the TI-Toolbox.</p>
      <ul>
      <li>Project direction and software development</li>
      <li>Research workflows, user experience, and documentation</li>
      </ul>
      <p class="person__links"><a href="mailto:ihaber@wisc.edu">Email</a> <a href="https://github.com/idossha">GitHub</a></p>
    </div>
  </div>
  <div class="person">
    <img src="{{ '/assets/imgs/about/larissa_profile.jpg' | relative_url }}" alt="Larissa Albantakis" width="84" height="84" loading="lazy">
    <div>
      <h3>Larissa Albantakis</h3>
      <p class="person__role">Core contributor</p>
      <p>Larissa Albantakis, PhD is a computational neuroscientist and Assistant Professor of Computational Psychiatry at University of Wisconsin - Madison.</p>
      <ul>
      <li>Methods for modeling stimulation with multiple channels (mTI)</li>
      <li>Electrode search and visualization of candidate arrangements</li>
      </ul>
      <p class="person__links"><a href="mailto:albantakis@wisc.edu">Email</a> <a href="https://github.com/Albantakis">GitHub</a></p>
    </div>
  </div>
</div>

## Past contributors

<div class="people">
  <div class="person">
    <img src="{{ '/assets/imgs/about/aksel_profile.png' | relative_url }}" alt="Aksel Jackson" width="84" height="84" loading="lazy">
    <div>
      <h3>Aksel Jackson</h3>
      <p class="person__role">Core contributor</p>
      <p>Undergraduate research assistant and software developer focused on computational modeling, visualization, and analysis of electric field distributions.</p>
      <ul>
      <li>Visualizing and analyzing electric fields</li>
      <li>Project organization and software reliability</li>
      </ul>
      <p class="person__links"><a href="mailto:awjackson2@wisc.edu">Email</a> <a href="https://github.com/awjackson2">GitHub</a></p>
    </div>
  </div>
</div>

## Acknowledgments

TI-Toolbox builds on the work of the open-source neuroimaging community, including [SimNIBS](https://simnibs.github.io/simnibs/build/html/index.html), [FreeSurfer](https://surfer.nmr.mgh.harvard.edu/), [FastSurfer](https://github.com/Deep-MI/FastSurfer), [FSL](https://fsl.fmrib.ox.ac.uk/fsl/), [QSIPrep](https://qsiprep.readthedocs.io/), and [QSIRecon](https://qsirecon.readthedocs.io/). We thank their developers, the [BIDS](https://bids.neuroimaging.io/) community, and the contributors to the many scientific and visualization tools that support this work.

If you use TI-Toolbox in a publication, please [cite the software and its associated paper]({{ site.baseurl }}/publications/#how-to-cite), along with the underlying tools used in your study. The [Publications]({{ site.baseurl }}/publications/) page lists work that used TI-Toolbox.
