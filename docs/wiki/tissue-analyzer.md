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

<details markdown="1">
<summary>In a script</summary>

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

The returned dictionary is the content of `tissue_analysis.json`. `tissues` chooses which of `bone`, `csf` and `skin` to analyze.

To run it with the other stages, pass `run_tissue_analysis=True` to [`run_pipeline`]({{ site.baseurl }}/wiki/pre-processing/#run-it), or set it in the JSON config for `simnibs_python -m tit.pre`.

</details>

## What you get

{% include figure.html src="/assets/imgs/tissue-analyzer/tissue-thickness.png" alt="The tissue analysis figure for the example head, ernie: one row each for bone, CSF and skin, with axial, coronal and sagittal slices of the tissue coloured by thickness over the T1, a colour bar in millimetres and a histogram of the thickness values" caption="`tissue_thickness.png` for the example head, ernie. Each row is one tissue: its slices colored by thickness, and a histogram of its thickness values with the median as a line and the interquartile range as a grey bar. The dashed line is the lower limit of the analyzed region; light grey is tissue outside it." class="figure--wide figure--paper" %}

You get this figure, every number as a table, and a thickness map in millimeters.

On **Results**, the subject's **Head model** group has a **Tissue analysis** entry with each tissue's volume and thickness, the figure, the files, and **Open in viewer** for the thickness map.

<details markdown="1">
<summary>Files it writes</summary>

In `derivatives/ti-toolbox/tissue_analysis/sub-<id>/`:

| File | Contents |
|---|---|
| `tissue_thickness.png` | The figure above |
| `tissue_analysis.csv` | Volume, voxel counts and thickness statistics, one row per tissue. The subject is in every row, so the tables of many subjects can be joined |
| `tissue_analysis.json` | The same numbers as a record, with the histogram and the method |
| `tissue_thickness.nii.gz` | The thickness map in millimeters, on the grid of the label volume; 0 outside the analyzed tissue |

`tissue_analysis.json` is written last, so a folder without it holds a run that did not finish; **Skip existing** treats such a folder as incomplete.

</details>

## How it is measured

**Volume** is the number of the tissue's voxels in the analyzed region times the volume of one voxel. CSF includes the ventricles.

$$
V = n_{\text{voxels}} \times v_{\text{voxel}}
$$

**Thickness** is read in the middle of the tissue, on its medial surface $$M$$. At each voxel $$x$$ there, it is twice the distance to the nearest voxel outside the tissue $$T$$:

$$
t(x) = 2\, d(x), \qquad d(x) = \min_{y \notin T} \lVert x - y \rVert, \qquad x \in M
$$

That is the diameter of the largest ball that fits inside the tissue at that place (Hildebrand and Rüegsegger, 1997, J Microsc 185:67-75). The statistics and the histogram use these medial voxels only.

**The thickness map and the figure's slices** give every other analyzed voxel the thickness of its nearest medial voxel; that fill is for display. `tissue_analysis.json` states the method and, for each tissue, its labels and the padding and lower limit of its analyzed region.

## Good to know

- **Thickness is experimental.** It is summarized as median, interquartile range, mean, SD, range and 5th and 95th percentiles.
- **The neck and lower face do not count.** Each tissue is measured in a box around the brain, down to the dashed line in the figure.
- **On a 1 mm grid thickness comes in steps** (2, 2.83, 3.46, 4 mm, …), so the histogram has gaps.
