---
layout: wiki
title: Tissue analyzer
permalink: /wiki/tissue-analyzer/
---

The tissue analyzer measures the volume and thickness of a subject's cerebrospinal fluid (CSF), bone and skin from the head model's segmentation. Use it to compare the tissues between the scalp and the brain across subjects.

## What you need

A head model. The analyzer reads, in `m2m_<id>/`:

- `segmentation/labeling.nii.gz`: charm's tissue labels.
- `segmentation/labeling_LUT.txt`: the labels' names (optional; without it the record lists label numbers only).
- `T1.nii.gz`: the anatomy under the figure's slices, when it is on the label volume's grid; otherwise the figure draws the head's outline.

## Run it

On **Pre-processing**, tick **Structural ▸ Tissue analyzer** (off by default). It runs in the same pre-processing run, after charm, and has no settings.

From a script, set `run_tissue_analysis=True` in the JSON config for `simnibs_python -m tit.pre`, or call it directly:

```python
import logging
from tit.pre import run_tissue_analysis

record = run_tissue_analysis(
    "/mnt/my_project", "ernie",
    tissues=("bone", "csf", "skin"),   # DEFAULT_TISSUES
    logger=logging.getLogger("tit.pre"),
)
for tissue in record["tissues"]:
    print(tissue["name"], tissue["volume_cm3"], tissue["thickness_mm"]["median"])
```

The returned dictionary is the content of `tissue_analysis.json`.

`tissues` chooses which of `bone`, `csf` and `skin` to analyze.

## What you get

{% include figure.html src="/assets/imgs/tissue-analyzer/tissue-thickness.png" alt="The tissue analysis figure for subject LA: one row each for bone, CSF and skin, with axial, coronal and sagittal slices of the tissue coloured by thickness over the T1, a colour bar in millimetres and a histogram of the thickness values" caption="`tissue_thickness.png` for subject LA. Each row is one tissue: its slices colored by thickness, and a histogram of its thickness values with the median as a line and the interquartile range as a grey bar. The dashed line is the lower limit of the analyzed region; light grey is tissue outside it." class="figure--wide figure--paper" %}

In `derivatives/ti-toolbox/tissue_analysis/sub-<id>/`: the figure, every number as a record (`tissue_analysis.json`) and as a table (`tissue_analysis.csv`), and a thickness map in millimeters (`tissue_thickness.nii.gz`).

On **Results**, the subject's **Head model** group has a **Tissue analysis** entry with each tissue's volume and thickness, the figure, the files, and **Open in viewer** for the thickness map.

<details markdown="1">
<summary>The table's columns, and stacking the subjects of a project</summary>

`tissue_analysis.csv` has one header line and one row per tissue, with the columns `subject_id`, `tissue`, `labels` (label numbers joined by `;`), `voxels_total`, `voxels_kept`, `volume_cm3`, `thickness_mean_mm`, `thickness_sd_mm`, `thickness_median_mm`, `thickness_q1_mm`, `thickness_q3_mm`, `thickness_min_mm`, `thickness_max_mm`, `thickness_p5_mm`, `thickness_p95_mm`, `voxel_size_mm` (for example `1x1x1`) and `toolbox_version`. The values are the record's, written in full precision. A tissue with no voxels in the analysed region has empty thickness cells. Every row carries the subject, so the tables of a whole project stack into one:

```python
import glob, pandas as pd
df = pd.concat(map(pd.read_csv, sorted(glob.glob("derivatives/ti-toolbox/tissue_analysis/sub-*/tissue_analysis.csv"))))
```

</details>

## Good to know

- **Thickness is experimental.** It is summarized as median, interquartile range, mean, SD, range and 5th and 95th percentiles.
- **The neck and lower face do not count.** Each tissue is measured in a box around the brain, down to the dashed line in the figure.
- **On a 1 mm grid thickness comes in steps** (2, 2.83, 3.46, 4 mm, …), so the histogram has gaps.
- `tissue_analysis.json` is written last, so a folder without it holds a run that did not finish; **Skip existing** treats such a folder as incomplete.

<details markdown="1">
<summary>How volume and thickness are measured</summary>

**Labels.** Bone is 515 and 516, skin 511, and CSF 24 and 520 plus the ventricles (4, 5, 14, 15, 43, 44, 72).

**Region.** The brain is the cerebral cortex (labels 3 and 42) and brainstem (16). Each tissue is counted inside the brain's bounding box grown by a fixed padding: 30 voxels for bone, 40 for CSF, 35 for skin. Slices below the brain's center slice minus the padding are left out. Without brain labels the whole volume counts. The labels and padding are fixed in `TISSUE_CONFIGS` in `tit/pre/tissue_analyzer.py`; the record states the padding and the lower limit used for each tissue.

**Volume** is the number of tissue voxels in the region times the volume of one voxel, from the NIfTI header:

$$
V_{\text{tissue}} \; [\mathrm{cm}^3] = n_{\text{voxels}} \times v_{\text{voxel}} / 1000
$$

**Thickness** comes from a 3D Euclidean distance transform:

1. **Distance transform**: calculate the distance $$d$$ from each tissue voxel to the nearest voxel outside the tissue.
2. **Medial surface**: keep the voxels whose $$d$$ no neighbor exceeds, the middle of the tissue.
3. **Thickness**: $$t = 2d$$ on those medial voxels.

The algorithm uses scipy's `distance_transform_edt()` with voxel spacing sampling to account for anisotropic voxel dimensions. On the medial surface, $$d$$ is the radius of the largest ball that fits inside the tissue there, so twice it is the full thickness of the tissue at that location (the maximal-sphere definition of Hildebrand and Rüegsegger, 1997, J Microsc 185:67-75). Distances are measured in the whole tissue; the analysis region only decides which medial voxels are pooled. On a 1 mm grid the distances can only be $$\sqrt{k}$$ mm for whole numbers $$k$$, so the thickness takes the values $$2\sqrt{k}$$ mm (2, 2.83, 3.46, 4, ...).

**Map and figure.** The thickness map and the figure's slices give every analyzed voxel the thickness of its nearest medial voxel; that fill is for display, and the statistics use the medial voxels only. The slices are drawn to scale with the subject's left on the image's left, cut through the center of all analyzed tissue, and their colors run from the thinnest value to the 95th percentile.

**Histogram.** It pools the medial voxels in 0.1 mm bins up to the 99.5th percentile, and the panel states the maximum and the share of voxels beyond the axis. Bins widen equally when more than 200 would be needed. A bar more than 2.5 times the next tallest is cut at the top and labeled with its percentage.

</details>
