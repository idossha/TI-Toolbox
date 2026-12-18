---
layout: wiki
title: Tissue Analyzer
permalink: /wiki/tissue-analyzer/
---

Tissue analysis is a step of the pre-processing pipeline (`tit.pre.tissue_analyzer`), not an extension: tick **Pre-processing ▸ Structural ▸ Tissue analyzer** (off by default) and it runs in the same pre-processing run, after charm. It measures the volume and thickness of cerebrospinal fluid (CSF), bone and skin in the CHARM segmentation, in one pass over the label volume.

## Key Features

- **Multi-Tissue Support**: CSF, bone and skin, each with its own labels and analysis region
- **Volume**: tissue voxels times the voxel volume from the NIfTI header, in subject space
- **3D Thickness Analysis**: distance-transform thickness on the tissue's medial surface, summarised as median, interquartile range, mean, SD, range and 5th/95th percentiles (experimental)
- **One summary figure** for all tissues, a **thickness map** you can open in the viewer, a **JSON record** of every number and a **CSV table** of the same numbers for statistics across subjects

<div class="image-container">
  <img src="{{ site.baseurl }}/assets/imgs/tissue-analyzer/tissue-thickness.png" alt="The tissue analysis figure for subject LA: one row each for bone, CSF and skin, with axial, coronal and sagittal slices of the tissue coloured by thickness over the T1, a colour bar in millimetres and a histogram of the thickness values" style="width: 100%; max-width: 1000px;">
  <em>The figure the analyzer writes for subject LA (<code>tissue_thickness.png</code>). One row per tissue: its volume and thickness summary, then axial, coronal and sagittal slices drawn to scale over the subject's T1, in neurological orientation (subject left on image left), cut through the centre of all analysed tissue. Each tissue voxel takes the thickness of the nearest point of the tissue's medial surface; the colour bar runs from the thinnest value to the 95th percentile. Light grey is tissue outside the analysed region, and the dashed line is the region's inferior limit. The histogram pools the medial voxels in 0.1 mm bins, coloured on the same scale as the slices, from half a bin below the thinnest value to the 99.5th percentile; the panel states the maximum and the share of voxels beyond the axis. The line is the median and the grey bar along the top the interquartile range (never drawn narrower than one bin). When one bar is more than 2.5 times the next tallest, as the thinnest value often is, the axis is fitted to the others and that bar is cut at the top and labelled with its percentage.</em>
</div>

## Analysis Pipeline

### 1. Tissue Identification
- Load `labeling.nii.gz` once, in RAS voxel order (any storage order gives the same result)
- Take each tissue's labels (`TISSUE_CONFIGS`): bone 515 and 516, skin 511, CSF 24 and 520 plus the ventricles (4, 5, 14, 15, 43, 44, 72)
- Name the labels from `labeling_LUT.txt` beside the label volume, when it is there

### 2. Analysis Region
- The brain is FreeSurfer's cerebral cortex (labels 3 and 42) and brainstem (16)
- Each tissue is counted inside the brain's bounding box grown by a fixed padding: 30 voxels for bone, 40 for CSF, 35 for skin
- Slices below the brain's centre slice minus the padding are left out, so the neck and lower face do not count
- Without brain labels the whole volume counts

### 3. Measurement
- Volume, and thickness statistics over the medial voxels of the analysed region (below)
- Every tissue is logged as one line of the job's log, with the total time at the end

## Calculation Methodology

**Volume Calculation Methodology**

Volume is calculated by multiplying the number of tissue voxels in the analysis region by the volume of each voxel:

$$
V_{\text{tissue}} \; [\mathrm{cm}^3] = n_{\text{voxels}} \times v_{\text{voxel}} / 1000
$$

Where:
- **Number of tissue voxels** $$n_{\text{voxels}}$$: tissue voxels inside the analysis region
- **Voxel volume** $$v_{\text{voxel}}$$: product of the voxel dimensions from the NIfTI header, $$d_x \times d_y \times d_z$$ in mm³

**Thickness Calculation Methodology**

Thickness is calculated using a 3D Euclidean distance transform:

1. **Distance transform**: calculate the distance $$d$$ from each tissue voxel to the nearest voxel outside the tissue.
2. **Medial surface**: keep the voxels whose $$d$$ no neighbour exceeds, the middle of the tissue.
3. **Thickness**: $$t = 2d$$ on those medial voxels.

The algorithm uses scipy's `distance_transform_edt()` with voxel spacing sampling to account for anisotropic voxel dimensions. On the medial surface, $$d$$ is the radius of the largest ball that fits inside the tissue there, so twice it is the full thickness of the tissue at that location (the maximal-sphere definition of Hildebrand and Rüegsegger, 1997, J Microsc 185:67-75). Distances are measured in the whole tissue; the analysis region only decides which medial voxels are pooled. On a 1 mm grid the distances can only be $$\sqrt{k}$$ mm for whole numbers $$k$$, so the thickness takes the values $$2\sqrt{k}$$ mm (2, 2.83, 3.46, 4, ...). Below 20 mm these are more than 0.1 mm apart, so each of them gets a histogram bar of its own. On a finer or unequal grid there are more distinct values, and neighbouring ones can share a bin. When the range would need more than 200 bins of 0.1 mm, the bins widen equally.

The thickness map and the figure give every analysed voxel the thickness of its nearest medial voxel; that fill is for display, and the statistics use the medial voxels only.

## Output Files

### Analysis Results

Results are written to `derivatives/ti-toolbox/tissue_analysis/sub-<id>/`:

```
derivatives/ti-toolbox/tissue_analysis/sub-<id>/
├── tissue_analysis.json      # Every number: per tissue labels, voxel counts, volume (cm³),
│                             # thickness statistics and histogram (mm), method and units
├── tissue_analysis.csv       # The same numbers as a table: one row per tissue
├── tissue_thickness.png      # The summary figure above
└── tissue_thickness.nii.gz   # Thickness (mm) on the label volume's grid; 0 outside the
                              # analysed tissue
```

`tissue_analysis.json` is written last, so a folder without it holds a run that did not finish; **Skip existing** treats such a folder as incomplete.

`tissue_analysis.csv` has one header line and one row per tissue, with the columns `subject_id`, `tissue`, `labels` (label numbers joined by `;`), `voxels_total`, `voxels_kept`, `volume_cm3`, `thickness_mean_mm`, `thickness_sd_mm`, `thickness_median_mm`, `thickness_q1_mm`, `thickness_q3_mm`, `thickness_min_mm`, `thickness_max_mm`, `thickness_p5_mm`, `thickness_p95_mm`, `voxel_size_mm` (for example `1x1x1`) and `toolbox_version`. The values are the record's, written in full precision. A tissue with no voxels in the analysed region has empty thickness cells. Every row carries the subject, so the tables of a whole project stack into one:

```python
import glob, pandas as pd
df = pd.concat(map(pd.read_csv, sorted(glob.glob("derivatives/ti-toolbox/tissue_analysis/sub-*/tissue_analysis.csv"))))
```

They appear on the **Results** page as **Tissue analysis** in the subject's **Head model** group: a table of each tissue's volume, median thickness with its interquartile range, and mean ± SD, the figure, the files (summary table, JSON record, thickness map), and **Open in viewer** for the thickness map. The job's **Artifacts** tab lists them.

A folder written by an earlier version holds one `<tissue>_analysis/` folder per tissue (a text report and PNG/PDF figures). A new run leaves those files in place, and the Results page shows their figures until the folder holds a `tissue_analysis.json`. Running the step again with **Replace** deletes the whole folder, old files included, and writes the four files above.

## Data Requirements

### Input NIfTI Files
- **Segmentation**: `labeling.nii.gz`, charm's tissue labels
- **Label names**: `labeling_LUT.txt` beside it (optional; without it the record lists label numbers only)
- **Anatomy for the figure**: the head model's `T1.nii.gz`, when it is on the label volume's grid (otherwise the figure draws the head's outline)

### Directory Structure
```
derivatives/
└── SimNIBS/
    └── sub-XX/
        └── m2m_XX/
            ├── T1.nii.gz                # Anatomy under the figure's slices
            ├── segmentation/
            │   ├── labeling.nii.gz      # Input segmentation (CHARM output)
            │   └── labeling_LUT.txt     # Label names (optional)
            └── ...
```

## Usage Workflow

### Python Usage

There is no standalone command; run it through the pre-processing pipeline (`run_tissue_analysis=True` in the JSON config for `simnibs_python -m tit.pre`, or **Pre-processing ▸ Structural ▸ Tissue analyzer** in the app) or call it directly:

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

## Configuration Options

The label numbers and padding of each tissue are fixed in `TISSUE_CONFIGS` in
`tit/pre/tissue_analyzer.py`; the app offers no settings, and `run_tissue_analysis(tissues=...)`
only chooses which of `bone`, `csf` and `skin` to analyze. The record states the padding and the
inferior limit used for each tissue.
