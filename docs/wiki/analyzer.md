---
layout: wiki
title: Analyzer
permalink: /wiki/analyzer/
---

The Analyzer answers two questions about a simulated montage: how strong is the TI field in your target, and how focal is it compared with the rest of the brain? Run it after the [Simulator]({{ site.baseurl }}/wiki/simulator/), on one subject or on a group.

<span id="quantities-of-interest"></span><span id="safety-metrics"></span>

## Run an analysis

1. Open the **Analyzer**. In a row, choose the **Subject**, the **Simulation**, the **Space** (mesh or voxel, see [Mesh or voxel](#mesh-or-voxel)) and the **Field**.
2. Open the row's **Job settings** and pick the target (see [Defining the target](#defining-the-roi)).
3. Press **Run analysis** (**Queue N jobs** when the rows make several), and follow the jobs on [Jobs]({{ site.baseurl }}/wiki/jobs/).
4. Read the numbers in [Results]({{ site.baseurl }}/wiki/results/); [Reading the results]({{ site.baseurl }}/wiki/analyzer-results/) explains each one.

What each field (`TI_max`, `TI_normal`, `hf_peak`, …) means and how it is computed is on [Field definitions]({{ site.baseurl }}/wiki/field-definitions/).

<details markdown="1">
<summary>In a script</summary>

```python
from tit.analyzer import Analyzer

analyzer = Analyzer(subject_id="101", simulation="L_Insula", space="mesh")
result = analyzer.analyze_cortex(atlas="DK40", region="lh.insula", visualize=True)
print(result.roi_mean, result.roi_max, result.roi_focality)
```

Save it as a script and run it with `simnibs_python` in the container. With no `field` it reads `TI_max`; pass another name, such as `Analyzer(..., field="hf_peak")`. `visualize=True` also writes the overlay, scene and histogram, which the app always does.

Each kind of target has its own method:

| Target | Method |
|---|---|
| Sphere, or several joined into one | `analyze_sphere(center, radius)`, `analyze_spheres(spheres)` |
| Cortical region | `analyze_cortex(atlas, region)` |
| Subcortical region | `analyze_subcortical(atlas, region)` |
| NIfTI mask | `analyze_mask(mask_path)` |

All but `analyze_cortex` take `coordinate_space`: `"subject"` (the default) or `"MNI"`. For a deep structure, use `space="voxel"`. There, `tissue_type` is `"GM"` (the default), `"WM"` or `"both"`.

</details>

## Defining the target {#defining-the-roi}

- **Sphere**: X / Y / Z and radius in subject or MNI space; several spheres run as separate analyses.
- **Atlas region**: cortical (surface atlases `DK40`, `a2009s`, `HCP_MMP1`) or subcortical (subject label volumes or the shipped MNI atlases); several regions combine into one ROI unless you untick **Combine regions into one ROI**.
- **NIfTI mask**: a `.nii`/`.nii.gz` in subject or MNI space; every positive voxel is in the target.
- **Network**: the streamlines between brain regions, from the subject's [tractography]({{ site.baseurl }}/wiki/tractography/). The fields are read along the fibres, so space, field and tissue do not apply: see [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/#assess-a-simulation).
- **Tissue**: grey matter, white matter or both; voxel space only.

MNI targets are moved into each subject's anatomy automatically.

## Mesh or voxel

<div class="figures">
{% include figure.html src="/assets/imgs/v3/analyzer/analyzer_mesh_example.webp" alt="TI_max on the left insula (montage L_Insula): central-surface outlines on a sagittal T1 slice with the insula outlined in green, and the field-coloured central surface in 3-D" caption="**Mesh** reads the field on the grey-matter surface, weighting each node by its area (sizes in mm²). Use it for cortical targets and `TI_normal`; here, the left insula." %}
{% include figure.html src="/assets/imgs/v3/analyzer/analyzer_voxel_example.webp" alt="TI_max in the left hippocampus (montage LH2): grey-matter field on a coronal T1 slice with the hippocampus outlined in green, and a close-up of the field inside it" caption="**Voxel** reads the field on the subject's image grid inside the chosen tissue, weighting each voxel by its volume (sizes in mm³). Use it for deep structures; here, the left hippocampus." %}
</div>

<span id="statistics"></span><span id="outputs"></span>

## Results

Each run reports the target's mean, maximum and focality, percentiles and hot-spot sizes, and the carrier focality ratios, and writes a `results.csv`, the settings, an overlay and a TetraVox scene to `Analyses/<Mesh|Voxel>/<name>/`. Both are described on [Reading the results]({{ site.baseurl }}/wiki/analyzer-results/). A network has its own quantities and files, in `tract/`: see [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/#assess-a-simulation).

## Several subjects {#group-analysis}

Switch on **Combine into one group analysis** to run the same analysis over every row's subject.

- Every row must have a subject and a simulation, and at least two subjects are needed. Rows must share the simulation, space, field and target; otherwise the run is refused with the difference named.
- MNI coordinates, masks and atlases are moved into each subject's anatomy; a group's spheres and masks must be in MNI space.
- Several spheres, or uncombined regions, give one group job each.
- A **network** is compared by its definition, which each subject resolves on their own fibers: see [Compare a network across subjects]({{ site.baseurl }}/wiki/tractography-analysis/#compare-subjects).

The run writes a table with one row per subject and their average, and a figure comparing the subjects, to `derivatives/ti-toolbox/group_analysis/`.

<details markdown="1">
<summary>In a script</summary>

```python
from tit.analyzer import run_group_analysis

group = run_group_analysis(
    subject_ids=["101", "102", "103"],
    simulation="L_Insula",
    space="mesh",
    analysis_type="cortical",
    atlas="DK40",
    region="lh.insula",
    visualize=True,
)
print(group.summary_csv_path)
print(group.subject_results["101"].roi_mean)
```

`analysis_type` is `"spherical"` (the default), `"cortical"`, `"subcortical"` or `"mask"`. A sphere or a mask needs `coordinate_space="MNI"`, because one target serves every subject.

</details>

<details markdown="1">
<summary>Files it writes</summary>

In `derivatives/ti-toolbox/group_analysis/<simulation>_<space>_<target>_<date>_<time>/`; another field or tissue adds its name after the target.

| File | What it is |
|---|---|
| `group_summary.csv` | One row per subject, then their average |
| `group_comparison.pdf` | The target's mean, maximum and focality in each subject, with the group mean and one standard deviation |
| `group_analysis_<date>_<time>.log` | The run's log |

Each subject's own analysis is also written, to that subject's [analysis folder]({{ site.baseurl }}/wiki/analyzer-results/#outputs).

</details>

## Good to know {#learn-more}

- <span id="mti-analyses"></span>Multipolar (mTI) simulations are analysed the same way; `TI_max` resolves to `mTI_max`.
- The fields a simulation can write are under [Simulator output fields]({{ site.baseurl }}/wiki/simulator/#output-fields). An analysis can compute most fields the simulation did not save: see [Fields computed on demand]({{ site.baseurl }}/wiki/simulator/#fields-computed-on-demand).
- Ex-search scores its candidates with related metrics on the leadfield: see [Ex-search metrics]({{ site.baseurl }}/wiki/ex-search/#metrics).
