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

## Defining the target {#defining-the-roi}

- **Sphere**: X / Y / Z and radius in subject or MNI space; several spheres run as separate analyses.
- **Atlas region**: cortical (surface atlases `DK40`, `a2009s`, `HCP_MMP1`) or subcortical (subject label volumes or the shipped MNI atlases); several regions combine into one ROI unless you untick **Combine regions into one ROI**.
- **NIfTI mask**: a `.nii`/`.nii.gz` in subject or MNI space; every positive voxel is in the target.
- **Tissue**: grey matter, white matter or both; voxel space only.

MNI targets are moved into each subject's anatomy automatically.

## Mesh or voxel

<div class="figures">
{% include figure.html src="/assets/imgs/v3/analyzer/analyzer_mesh_example.webp" alt="TI_max on the left insula (montage L_Insula): central-surface outlines on a sagittal T1 slice with the insula outlined in green, and the field-coloured central surface in 3-D" caption="**Mesh** reads the field on the grey-matter surface, weighting each node by its area (sizes in mm²). Use it for cortical targets and `TI_normal`; here, the left insula." %}
{% include figure.html src="/assets/imgs/v3/analyzer/analyzer_voxel_example.webp" alt="TI_max in the left hippocampus (montage LH2): grey-matter field on a coronal T1 slice with the hippocampus outlined in green, and a close-up of the field inside it" caption="**Voxel** reads the field on the subject's image grid inside the chosen tissue, weighting each voxel by its volume (sizes in mm³). Use it for deep structures; here, the left hippocampus." %}
</div>

<span id="statistics"></span><span id="outputs"></span>

## Results

Each run reports the target's mean, maximum and focality, percentiles and hot-spot sizes, and the carrier focality ratios, and writes a `results.csv`, the settings, an overlay and a TetraVox scene to `Analyses/<Mesh|Voxel>/<name>/`. Both are described on [Reading the results]({{ site.baseurl }}/wiki/analyzer-results/).

## Several subjects {#group-analysis}

Switch on **Combine into one group analysis** to run the same analysis over every row's subject.

- Every row must share the simulation, space, field and target; otherwise the run is refused with the difference named.
- MNI coordinates, masks and atlases are moved into each subject's anatomy; a group mask must be in MNI space.
- Several spheres, or uncombined regions, give one group job each.

```
derivatives/ti-toolbox/group_analysis/<simulation>_<space>_<target>_<YYYYMMDD>_<HHMMSS>/
├── group_summary.csv               # one row per subject plus an AVERAGE row
├── group_comparison.pdf            # 2×2 bars per subject: ROI mean, max, focality, normal mean
└── group_analysis_<timestamp>.log
```

## Good to know {#learn-more}

- <span id="mti-analyses"></span>Multipolar (mTI) simulations are analysed the same way; `TI_max` resolves to `mTI_max`.
- The fields a simulation can write are under [Simulator output fields]({{ site.baseurl }}/wiki/simulator/#output-fields); an analysis computes a field the simulation did not save, except `hf_power_density`, which must be ticked before the run (see [Fields computed on demand]({{ site.baseurl }}/wiki/simulator/#fields-computed-on-demand)).
- Ex-search scores its candidates with related metrics on the leadfield: see [Ex-search metrics]({{ site.baseurl }}/wiki/ex-search/#metrics).
- To read a field along the streamlines of a white-matter network instead of in a region, see [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/).
