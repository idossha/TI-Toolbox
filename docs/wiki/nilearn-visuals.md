---
layout: wiki
title: Nilearn visuals
permalink: /wiki/nilearn-visuals/
---

Nilearn visuals averages the chosen simulations in MNI space and draws the result as two PDF figures for papers: a set of slices placed where the field is, and a glass brain. Use it for a group figure, or for one subject's field drawn in a standard space.

## Run it {#workflow-example}

### Basic group visualization {#basic-group-visualization}

1. **Open tool**: enable **Nilearn visuals** as an [optional tool]({{ site.baseurl }}/wiki/extension/), then select it under **Extensions** in the sidebar
2. **Configure Subjects**: use **Add pair** and choose a subject and a simulation for each row
3. **Set Parameters**:
   - **Sub-directory name**: `hippocampus_stimulation`
   - Cutoffs: leave both empty for the data-driven range
4. **Generate Images**: click **Generate images** to process

### Output structure {#output-structure}

Results are saved to `derivatives/ti-toolbox/nilearn_visuals/{sub-directory}/`: the two PDFs, the averaged field as a NIfTI, and a record of the settings.

## The panel {#user-interface}

### Subjects and simulations {#subject-simulation-selection}

The **Subjects** table holds the pairs that go into the group average, one **Subject** and one **Simulation** per row:

- **Add pair**: add a row, then pick its subject and one of that subject's simulations
- **Clear all**: reset the table to a single empty row

All rows run as one job, and a single row is enough. A row without a subject or without a simulation blocks the run.

### Output {#output-configuration}

- **Output ▸ Sub-directory name** (required): the folder created inside `derivatives/ti-toolbox/nilearn_visuals/` for this run's files

### Cutoffs {#threshold-settings}

- **Visualization parameters ▸ percentile checkbox** (_Give cutoffs as percentiles (0–100) of the field's non-zero voxels instead of V/m_): off, the cutoffs are in V/m; on, they are percentiles. Switching it clears both values, because a number typed in one unit means nothing in the other
- **Minimum cutoff**: field values below it are hidden. Empty means the 95th percentile of the averaged field's non-zero voxels
- **Maximum cutoff**: the top of the colour bar. Empty means the 99.9th percentile of the averaged field's non-zero voxels

Both cutoffs start empty, and each can be left empty on its own.

## Example results {#example-results}

The extension generates two high-resolution PDFs:

- **Multi-slice view** (`_multiple_views.pdf`): four axial, two coronal and two sagittal MNI slices at one scale, placed by the field at or above the minimum cutoff. The left of the brain is on the left, and the subtitle says what share of grey matter is shown
- **Glass brain** (`_glass_brain.pdf`): four views of the field

{% include figure.html src="/assets/imgs/nilearn-visuals/nilearn_visuals_multiple_views.png" alt="Eight brain slices with the strongest part of a simulated field in yellow to dark red, mostly in the left hemisphere" caption="The multi-slice view of an example simulation, with the default cutoffs (here 0.065–0.111 V/m)." class="figure--wide figure--paper" %}

{% include figure.html src="/assets/imgs/nilearn-visuals/nilearn_visuals_glass_brain.png" alt="Glass-brain view of a simulated field in four projections: left, coronal, right and axial" caption="The glass brain of another example simulation (`L_Insula`), with cutoffs of 0.07–0.12 V/m: the field projected through the whole brain. The grey part of the colour bar is the hidden range. The lines are Nilearn's brain outline." class="figure--wide figure--paper" %}

## Good to know {#file-format-requirements}

- **MNI-space NIfTIs are written when needed**: every simulation is read as its MNI-space field NIfTI. The job writes a missing one from the field mesh ([Fields computed on demand]({{ site.baseurl }}/wiki/simulator/#fields-computed-on-demand))
- **TI runs** read `TI/niftis/grey_{simulation_name}_TI_MNI_MNI_TI_max.nii.gz` from the simulation folder
- **mTI runs**, recognised by an `mTI/mesh/` folder, read `mTI/niftis/grey_{simulation_name}_mTI_MNI_MNI_mTI_max.nii.gz`
- **Mixing**: TI and mTI runs can be averaged together
- **Grid**: all pairs must be on the same voxel grid; otherwise the job names the subject that differs
- **Data Type**: Floating-point values representing field intensity in V/m
