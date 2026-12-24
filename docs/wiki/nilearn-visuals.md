---
layout: wiki
title: Nilearn visuals
permalink: /wiki/nilearn-visuals/
---

Nilearn visuals averages the chosen simulations in MNI space and draws the result as two PDF figures for papers: a set of slices placed where the field is, and a glass brain. Use it for a group figure, or for one subject's field drawn in a standard space.

## Run it {#workflow-example}

1. Turn on **Nilearn visuals** as an [optional tool]({{ site.baseurl }}/wiki/extension/), then select it under **Extensions** in the sidebar.
2. In **Subjects**, press **Add pair** and choose a subject and a simulation for each row. All rows are averaged in one job, and a single row is enough.
3. Under **Output**, give a **Sub-directory name** for this run's files, such as `hippocampus_stimulation`.
4. Leave both cutoffs empty for a range taken from the data, or set your own (see [Cutoffs](#threshold-settings)).
5. Press **Generate images**.

## Cutoffs {#threshold-settings}

| Cutoff | What it does | Empty means |
|---|---|---|
| **Minimum** | Field values below it are hidden | 95th percentile of the averaged field's non-zero voxels |
| **Maximum** | The top of the color bar | 99.9th percentile of the same voxels |

They are in V/m, or in percentiles of the field's non-zero voxels when you tick the checkbox above them. Switching clears both, since a number in one unit means nothing in the other.

## What you get {#output-structure}

In `derivatives/ti-toolbox/nilearn_visuals/<sub-directory>/`: the two PDFs, the averaged field as a NIfTI, and a record of the settings.

- **Multi-slice view** (`_multiple_views.pdf`): four axial, two coronal and two sagittal MNI slices at one scale, placed by the field at or above the minimum cutoff. The left of the brain is on the left, and the subtitle says what share of grey matter is shown.
- **Glass brain** (`_glass_brain.pdf`): four views of the field projected through the whole brain.

{% include figure.html src="/assets/imgs/nilearn-visuals/nilearn_visuals_multiple_views.png" alt="Eight brain slices with the strongest part of a simulated field in yellow to dark red, mostly in the left hemisphere" caption="The multi-slice view of an example simulation, with the default cutoffs (here 0.065–0.111 V/m)." class="figure--wide figure--paper" %}

{% include figure.html src="/assets/imgs/nilearn-visuals/nilearn_visuals_glass_brain.png" alt="Glass-brain view of a simulated field in four projections: left, coronal, right and axial" caption="The glass brain of another example simulation (`L_Insula`), with cutoffs of 0.07–0.12 V/m: the field projected through the whole brain. The grey part of the colour bar is the hidden range. The lines are Nilearn's brain outline." class="figure--wide figure--paper" %}

## Good to know {#file-format-requirements}

- **Missing MNI files are made for you.** Each simulation is read as its MNI-space NIfTI, and the job writes a missing one from the field mesh ([Fields computed on demand]({{ site.baseurl }}/wiki/simulator/#fields-computed-on-demand)).
- **TI and mTI runs can be averaged together.** Both use `TI_max` in grey matter, in V/m.
- **All pairs must share one voxel grid**; otherwise the job names the subject that differs.
