---
layout: wiki
title: Coming from v2
permalink: /wiki/legacy-v2/
---

TI-Toolbox v2 is deprecated. It used a PyQt desktop interface; the current guides describe the
v3 Electron application and job server. Do not use current setup or extension instructions as
instructions for a v2 installation.

If you still use v2, consult the [documentation saved with v2.5.0](https://github.com/idossha/TI-Toolbox/tree/v2.5.0/docs)
or the source at your installed version's tag. For the transition to v3, see the
[v3 version notes]({{ site.baseurl }}/releases/v3.0.0/).

## What replaced what

- **The PyQt window and X11** (XQuartz, VcXsrv): v3 is a desktop app and needs no X11 server.
- **Quick Notes** was a separate extension with an **Add Note** button and automatic timestamps. In v3 it is an [autosaving drawer]({{ site.baseurl }}/wiki/quick-notes/) with optional timestamp insertion.
- **Gmsh and Freeview** as external viewers: v3 opens [TetraVox]({{ site.baseurl }}/wiki/visualizers/).

## Historical Gmsh and Freeview views

The following captures document v2's external viewers. They are retained for identification of
older workflows and results, not as instructions for v3, which uses the native TetraVox application.

<div class="figures">
  {% include figure.html src="/assets/imgs/visualizers/visualizer_MRI_atlas.png" alt="v2 atlas mesh visualization" caption="Atlas meshes in the legacy external-viewer workflow." %}
  {% include figure.html src="/assets/imgs/visualizers/visualizer_MRI_ROI.png" alt="v2 ROI volume visualization" caption="An anatomical ROI overlay in the legacy workflow." %}
</div>

<div class="figures">
  {% include figure.html src="/assets/imgs/visualizers/visualizer_MRI_atlas_field.png" alt="v2 atlas and field visualization" caption="An electric-field overlay with an atlas in the legacy workflow." %}
  {% include figure.html src="/assets/imgs/visualizers/visualizer_MRI_ROI_field.png" alt="v2 ROI and field visualization" caption="An electric-field overlay restricted to a region of interest." %}
</div>

### Gmsh

<div class="figures">
  {% include figure.html src="/assets/imgs/visualizers/gmsh_launching.png" alt="Launching Gmsh from TI-Toolbox v2" caption="v2 launching Gmsh to display a head mesh with electric-field data." %}
  {% include figure.html src="/assets/imgs/visualizers/gmsh_tools_menu.png" alt="Gmsh tools menu" caption="The Gmsh tools menu used for clipping and element visibility." %}
</div>

{% include figure.html src="/assets/imgs/visualizers/gmsh_options_menu.png" alt="Gmsh display options" caption="The legacy Gmsh options for colour scales, ranges and general display settings." %}

### Freeview

<div class="figures">
  {% include figure.html src="/assets/imgs/visualizers/freeview_menu.png" alt="Freeview overlay menu" caption="Freeview overlay controls and atlas options from the v2 workflow." %}
  {% include figure.html src="/assets/imgs/visualizers/freeview_example.png" alt="Freeview electric-field overlay" caption="Freeview displaying an electric-field overlay on anatomical MRI." %}
</div>
