---
layout: wiki
title: Network renders
permalink: /wiki/tractography-renders/
---

Renders a simulation's white-matter network as a PNG figure, with an optional MP4 turntable and Blender scene. It needs a simulation, and either the subject's [tractography]({{ site.baseurl }}/wiki/tractography/) or [your own file](#more-ways-to-choose). A subject with neither is offered the tractography step. Colour shows fibre direction or `TI_max` along the fibres; the numbers it records are defined in [The quantities]({{ site.baseurl }}/wiki/tractography-analysis/#the-quantities).

<figure class="figure"><video controls loop muted playsinline preload="none" width="800" height="800" style="width: 560px" aria-label="A see-through brain turns once. Streamlines run from both thalami to the cortex at the back, first colored by direction, then from purple to yellow by TI_max, brightest beside the thalami." poster="{{ '/assets/videos/network-turn_poster.webp' | relative_url }}" src="{{ '/assets/videos/network-turn.mp4' | relative_url }}"></video><figcaption>One subject's posterior thalamocortical preset: first by fibre direction (red left–right, green front–back, blue up–down), then by <code>TI_max</code> of one simulation, purple 0 to yellow 0.69 V/m. The glow marks where the streamlines end.</figcaption></figure>

## Run it

Open **Extensions ▸ 3D visual exporter ▸ Networks**, choose the subject, simulation and network, then press **Run export**. A network not yet [measured]({{ site.baseurl }}/wiki/tractography-analysis/#assess-a-simulation) in this simulation is measured first, and the render waits for it. One that is [out of date or not confirmed]({{ site.baseurl }}/wiki/tractography-analysis/#up-to-date) is measured again under its name and replaced, after you confirm. The new measurement gets a number, as in `<name>_2`, only when the automatic name belongs to an up-to-date network with other connections.

<details markdown="1">
<summary>In a script</summary>

```python
from tit.blender import TractVisualConfig, run_tract
from tit.tract import AssessConfig, Selection, run_assess

network = Selection(
    name="thalamus_insula_lh",
    kind="edges",
    regions=["Left-Thalamus-Proper"],
    pairs=[["Left-Thalamus-Proper", "lh.insula"]],
)
run_assess("101", AssessConfig(simulations=["L_Insula"], selections=[network]))

folder = run_tract(TractVisualConfig(
    subject_id="101",
    simulation_name="L_Insula",
    selection=network,
    metric=TractVisualConfig.Metric.DIRECTION,
    extra_metrics=[TractVisualConfig.Metric.TI_MAX],
    turntable=False,                # True adds the video
    export_blend=False,             # True adds the Blender scene
    quality=TractVisualConfig.Quality.PREVIEW,
    web=False,
    connectome=False,
))
print(folder)
```

`regions` are the ones the render lights. With `web` and `connectome` left on, their default, the folder also gets an interactive `tract_viewer.html` and, when the simulation's whole tractogram has an up-to-date measurement, the connectome matrices as figures.

</details>

### More ways to choose

Besides a preset, by region and by connection ([Choosing a network]({{ site.baseurl }}/wiki/tractography-targets/#choosing-a-network)), a render can take:

- **Strongest here**: the top N connections of this simulation in a metric you name. None is preselected. The first time in a simulation, and when that measurement is [out of date]({{ site.baseurl }}/wiki/tractography-analysis/#up-to-date), press **Measure every connection**: one job reads the fields along the whole tractogram, which takes several minutes.
- **Your own file**: a TRX, TCK or TRK made for this head model, in its world coordinates in millimetres. Coordinates are never converted, and a file with no streamlines or under 95 % of its points in the head model's brain is refused. These checks cannot prove the file was made for this subject.

### Options

- **Colour by**: **Fibre direction (RGB)**, the local tangent, or **TI_max** along each fibre. Tick both for one image each in one run.
- **Figure** is the four-panel image, on by default. **Turntable video** and **Export .blend** are each off until you ask for them.
- **Quality**: **Fast preview** to check a choice, then **Final**.
- **Setup** lists what the render will use and replaces any one value. Rest the pointer on a value to read why it was picked.
- **Layers ▸ Cortex** hides the cortex in the pane only, not in the render.

## What you get

One folder per run in `visual_exports/sub-<id>/<sim>/networks/`, shown in the **Renders** tab, with the outputs you ticked.

Each figure holds four panels and no text: lateral, superior, anterior and posterior. The numbers are in `network.json` beside it.

<details markdown="1">
<summary>Files it writes</summary>

In `derivatives/ti-toolbox/visual_exports/sub-<id>/<sim>/networks/<date>_<time>/`:

| File | What it is |
|---|---|
| `direction.png`, `ti_max.png` | The figure in each color you ticked |
| `direction_turntable.mp4`, `ti_max_turntable.mp4` | The turntable video, when you asked for it |
| `network.blend` | The Blender scene, when you asked for it |
| `network.json` | The numbers and the settings |

`network.json` includes the streamlines drawn, the colour range, the median `TI_max`, `ti_along` and `align_index`, and the config to render it again: `simnibs_python -m tit.blender network.json ti_max`.

</details>
