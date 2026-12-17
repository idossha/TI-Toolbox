---
layout: wiki
title: Tissue analyzer
permalink: /wiki/tissue-analyzer/
---

The tissue analyzer measures the volume and thickness of the CSF, bone and skin in a subject's head model, and draws a figure of each. It is a step of pre-processing that runs after charm, not an extension.

## Run it {#usage-workflow}

1. On **Pre-processing ▸ Structural**, tick **Tissue analyzer**. It is off by default.
2. Run pre-processing. The analyzer runs in the same run, after charm.
3. Open `derivatives/ti-toolbox/tissue_analysis/sub-<id>/` on disk. The results do not appear on the **Results** page or among the job's artifacts.

### Python usage

There is no standalone command. Run it through the pre-processing pipeline (`run_tissue_analysis=True` in the JSON config for `simnibs_python -m tit.pre`), or call it directly:

```python
import logging
from tit.pre import run_tissue_analysis

results = run_tissue_analysis(
    "/mnt/my_project", "ernie",
    tissues=("bone", "csf", "skin"),   # DEFAULT_TISSUES
    logger=logging.getLogger("tit.pre"),
)
```

## What it writes {#output-files}

For each tissue: its volume, from the labeled voxels in subject space; its thickness, with statistics (experimental); a thickness figure, with axial, coronal and sagittal cuts through the tissue's center of mass colored by thickness, and the distribution of thickness; and a methodology figure. Figures are saved as PNG and PDF.

{% include figure.html src="/assets/imgs/tissue-analyzer/ernie-bone-thickness.png" alt="The bone thickness figure for subject ernie: axial, coronal and sagittal cuts through the skull colored by its thickness over the head in gray, and the distribution of the thickness values with one line of statistics above it" caption="`bone_thickness.png` for ernie. Each bone voxel takes the thickness at the nearest point of the bone's middle surface, from dark blue (2 mm) to yellow (12.8 mm), over the head in light gray; the skull below the analysis region is a darker gray. In the axial cut the skull is about 4 mm thick at the sides, 6 mm at the front and 8 mm at the back. The distribution has one stem for each thickness a 1 mm grid can measure: median 4.5 mm, mean 5.0 ± 2.2 mm, over 389 cm³ of bone." class="figure--wide figure--paper" %}

```
derivatives/ti-toolbox/tissue_analysis/sub-<id>/
├── bone_analysis/
│   ├── bone_analysis.txt           # Volume (cm³), thickness statistics, labels analyzed
│   ├── bone_thickness.png          # Thickness in three views plus a histogram (PNG)
│   ├── bone_thickness.pdf          # Same figure (PDF)
│   ├── bone_methodology.png        # Brain reference regions and Z cutoff (PNG)
│   └── bone_methodology.pdf        # Same figure (PDF)
├── csf_analysis/                   # The same five files, csf_*
└── skin_analysis/                  # The same five files, skin_*
```

## How it works {#analysis-pipeline}

1. **Find the tissue.** Load the segmentation from the SimNIBS head model, take the tissue's mask from its label numbers, and read the label names from `labeling_LUT.txt` for the report.
2. **Keep the relevant part.** Find the brain's reference regions (cortex and brainstem), keep the tissue inside the brain's bounding box plus a fixed padding for each tissue, and drop the anatomy below a Z cutoff.
3. **Measure.** Count the voxels and compute the volume and the thickness (experimental), using the voxel size from the NIfTI header.
4. **Report.** Draw the thickness figure and the methodology figure (the brain reference regions and the Z cutoff), write a text report, and save the figures as PNG and PDF.

<details markdown="1">
<summary>How volume and thickness are calculated</summary>

**Volume** is the number of tissue voxels times the volume of one voxel:

$$
V_{\text{tissue}} \; [\mathrm{mm}^3] = n_{\text{voxels}} \times v_{\text{voxel}}
$$

where $$n_{\text{voxels}}$$ counts all voxels in the filtered tissue mask and $$v_{\text{voxel}} = d_x \times d_y \times d_z$$ is the product of the voxel dimensions from the NIfTI header (`header.get_zooms()[:3]`, in mm), so the volume is right at any scan resolution.

**Thickness** comes from a 3D Euclidean distance transform:

1. **Distance transform**: the distance $$d$$ from each tissue voxel to the nearest boundary (background).
2. **Medial surface**: the voxels whose $$d$$ no neighbour exceeds, the middle of the tissue.
3. **Thickness**: $$t = 2d$$ on those medial voxels.

The algorithm uses scipy's `distance_transform_edt()` with the voxel spacing, so anisotropic voxels are handled. On the medial surface, $$d$$ is the radius of the largest ball that fits inside the tissue there, so twice it is the full thickness at that point; the statistics and the histogram pool these medial voxels. On a 1 mm grid the distances can only be $$\sqrt{k}$$ mm for whole numbers $$k$$, so the thickness takes the values $$2\sqrt{k}$$ mm (2, 2.83, 3.46, 4, ...), and the histogram gives each its own bar.

</details>

## Good to know {#data-requirements}

- **Input.** The analyzer reads the charm segmentation, `m2m_<id>/segmentation/labeling.nii.gz` (NIfTI, `.nii` or `.nii.gz`). `labeling_LUT.txt` is optional but recommended; it is looked for in the same folder as the NIfTI or above it.
- **No settings.** The label numbers and padding of each tissue are fixed in `TISSUE_CONFIGS` in `tit/pre/tissue_analyzer.py`. The app offers no settings, and `run_tissue_analysis(tissues=...)` only chooses which of `bone`, `csf` and `skin` to analyze.
- **Logging.** It logs through the toolbox's shared logging utilities.
