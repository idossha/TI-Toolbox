---
layout: wiki
title: Network renders
permalink: /wiki/tractography-renders/
---

Renders a simulation's white-matter network as a PNG figure, with an optional MP4 turntable and Blender scene. It needs a simulation of a subject with [tractography]({{ site.baseurl }}/wiki/tractography/); without it, the tab says what to run. Colour shows fibre direction or `TI_max` along the fibres; the numbers it records are defined in [The quantities]({{ site.baseurl }}/wiki/tractography-analysis/#the-quantities).

<figure class="figure"><video controls loop muted playsinline preload="none" width="800" height="800" style="width: 560px" aria-label="A see-through brain turns once. Streamlines run from both thalami to the cortex at the back, first colored by direction, then from purple to yellow by TI_max, brightest beside the thalami." poster="{{ '/assets/videos/network-turn_poster.webp' | relative_url }}" src="{{ '/assets/videos/network-turn.mp4' | relative_url }}"></video><figcaption>One subject's posterior thalamocortical preset: first by fibre direction (red left–right, green front–back, blue up–down), then by <code>TI_max</code> of one simulation, purple 0 to yellow 0.69 V/m. The glow marks where the streamlines end.</figcaption></figure>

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
