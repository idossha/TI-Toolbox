---
layout: wiki
title: Network renders
permalink: /wiki/tractography-renders/
---

Renders a simulation's white-matter network as a PNG figure, with an optional MP4 turntable and Blender scene. It needs a simulation of a subject with [tractography]({{ site.baseurl }}/wiki/tractography/); without it, the tab says what to run. Colour shows fibre direction or `TI_max` along the fibres; the numbers it records are defined in [The quantities]({{ site.baseurl }}/wiki/tractography-analysis/#the-quantities).

<div class="figures">
{% include figure.html src="/assets/imgs/tract-renders/direction-anterior.webp" alt="A dark, see-through head seen from the front, with electrodes on both sides. Streamlines run from both thalami, in the middle, up and out into the cortex of each hemisphere, colored green, blue, violet and red by their direction." caption="**Fibre direction (RGB)**: red left–right, green front–back, blue up–down." %}
{% include figure.html src="/assets/imgs/tract-renders/ti_max-anterior.webp" alt="The same head and streamlines from the front, colored from purple through pink to yellow by TI_max; yellow stretches lie low and to the sides." caption="**TI_max** along each fibre, purple 0 to yellow 0.69 V/m." %}
</div>

The anterior panel of the two colourings of one subject's posterior thalamocortical preset (1,407 streamlines) for one simulation. The glowing regions are the network's ends: both thalami and its cortical regions, brighter where more streamlines end.

## Run it

Open **Extensions ▸ 3D visual exporter ▸ Networks**, choose the subject, simulation and network, then press **Run export**. A simulation not yet [assessed]({{ site.baseurl }}/wiki/tractography-analysis/#assess-a-simulation) is assessed first, and the render waits for it.

### More ways to choose

Besides a preset, by region and by connection ([Choosing a network]({{ site.baseurl }}/wiki/tractography-targets/#choosing-a-network)), a render can take:

- **Strongest here**: the top N connections of this simulation in a metric you name. None is preselected.
- **Your own file**: a TRX, TCK or TRK made for this head model, in its world coordinates in millimetres. Coordinates are never converted, and a file with no streamlines or under 95 % of its points in the head model's brain is refused. These checks cannot prove the file was made for this subject.

### Options

- **Colour by**: **Fibre direction (RGB)**, the local tangent, or **TI_max** along each fibre. Tick both for one image each in one run.
- **Turntable video** and **Export .blend**, each off until you ask for it.
- **Quality**: **Fast preview** to check a choice, then **Final**.
- **Setup** lists what the render will use, with a reason for each, and replaces any one value.
- **Layers ▸ Cortex** hides the cortex in the pane only, not in the render.

## What you get

One folder per run, shown in the **Renders** tab:

```
visual_exports/sub-<id>/<sim>/networks/<datetime>/
  ti_max.png  direction.png
  ti_max_turntable.mp4  direction_turntable.mp4
  network.blend
  network.json
```

Each figure holds four panels and no text: lateral, superior, anterior and posterior. `network.json` holds the numbers, including the streamlines drawn, the colour range, the median `TI_max`, `ti_along` and `align_index`, and the config to render it again: `simnibs_python -m tit.blender network.json ti_max`.
