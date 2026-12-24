---
layout: wiki
title: Results
permalink: /wiki/results/
---

**Results** (⌘6) lists everything a job wrote for a subject, and is the one place in the app to browse outputs. Come here to see a finished simulation, search, analysis or report, and to open it in the viewer.

1. Pick a subject on the left, or **Group**, pinned at the bottom, for the project-level outputs: group statistics, Nilearn visuals and group analyses.
2. Select an output in the tree. Its details open on the right, even when that pane was collapsed.
3. Press **Open in viewer**, at the foot of the preview pane, to open the selection in [TetraVox]({{ site.baseurl }}/wiki/visualizers/).

{% include figure.html src="/assets/imgs/v3/results-page.png" alt="The Results page: a subject selected, its simulations, flex and ex runs, analyses and reports listed, and a simulation's details, montage figure and field files in the preview pane" caption="The subject list, the outputs tree with a badge for each type, and the preview pane for the selected simulation." class="figure--wide" %}

## On disk

Nothing here is a database: the tree is the BIDS derivatives tree, read at the moment you look:

```
derivatives/SimNIBS/sub-<id>/
├── m2m_<id>/                      # head model; eeg_positions/, ROIs/ and masks/ inside it
├── leadfields/                    # one per EEG net, for ex-search
├── forward/                       # EEG forward models
├── tractography/                  # tractogram, network, network rankings
├── Simulations/<name>/            # one simulation (below)
├── flex-search/<run>/             # flex_meta.json, optimised positions, mappings,
│                                  #   candidate_history/ (evaluated candidates)
├── ex-search/<run>/               # run_config.json, final_output.csv and figures
└── m-ex-search/<run>/             # the same for the multipolar (mTI) search

derivatives/
├── fastsurfer/sub-<id>/           # FastSurfer segmentation
├── freesurfer/sub-<id>/           # FreeSurfer reconstruction
├── qsiprep/sub-<id>/              # preprocessed diffusion data
├── qsirecon/sub-<id>/             # optional QSIRecon outputs
└── ti-toolbox/
    ├── reports/sub-<id>/          # generated reports
    ├── logs/sub-<id>/             # per-run logs
    ├── tissue_analysis/sub-<id>/  # Tissue analyzer
    ├── visual_exports/sub-<id>/   # 3D visual exporter and network renders
    ├── group_analysis/<run>/      # Analyzer, several subjects
    ├── stats/<type>/<name>/       # permutation testing
    ├── nifti_average/<name>/      # group averaging
    └── nilearn_visuals/<name>/    # Nilearn visuals
```

An ex or mex `<run>` folder is named after the run name you gave, or a timestamp when you gave none.

What the files in a folder mean is on the page of the step that writes them: [Pre-processing]({{ site.baseurl }}/wiki/pre-processing/#the-stages) and its stages, [Flex-search]({{ site.baseurl }}/wiki/flex-search/#results), [Ex-search]({{ site.baseurl }}/wiki/ex-search/#files), [Reading the results]({{ site.baseurl }}/wiki/analyzer-results/#outputs) for one analysis and [Analyzer]({{ site.baseurl }}/wiki/analyzer/#group-analysis) for a group, [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/#assess-a-simulation), [Blender and 3D export]({{ site.baseurl }}/wiki/blender/#supported-modes), [Permutation testing]({{ site.baseurl }}/wiki/cluster-permutation-testing/#output-structure), [Group averaging]({{ site.baseurl }}/wiki/nifti-group-averaging/#output-structure), [Nilearn visuals]({{ site.baseurl }}/wiki/nilearn-visuals/#output-structure) and [Reports]({{ site.baseurl }}/wiki/reports/).

### A simulation's folder {#simulation-folder}

```
derivatives/SimNIBS/sub-<id>/Simulations/{montage}/
├── documentation/config.json            # provenance snapshot used by the report
├── high_Frequency/
│   ├── mesh/{sid}_TDCS_{k}_{cond}.msh, *_el_currents.geo   # each channel's SimNIBS field
│   ├── analysis/fields_summary.txt
│   └── niftis/                           # only with Write NIfTI volumes
├── TI/                                   # standard TI (2 channels)
│   ├── mesh/{montage}_TI.msh             # the selected output fields
│   ├── mesh/surfaces/{montage}_TI_central.msh   # cortical surface: every field above + TI_normal
│   ├── niftis/                           # only with Write NIfTI volumes, or written on demand
│   └── montage_imgs/{montage}_highlighted_visualization.png
├── mTI/                                  # multipolar TI (4+ channels), instead of TI/
│   ├── mesh/{montage}_mTI.msh            # mTI_max in place of TI_max
│   ├── mesh/surfaces/{montage}_mTI_central.msh
│   ├── niftis/                           # as TI/niftis/
│   └── montage_imgs/                     # combined_montage_visualization.png
├── fsaverage/                            # only with Map fields to fsaverage
├── tract/                                # the fields along a network's streamlines
└── Analyses/{Mesh,Voxel}/<name>/         # one analysis each
```

The field mesh `{montage}_TI.msh` (`{montage}_mTI.msh`) holds every saved field over every head tissue (tags 1–99 and 1001–1099: brain, CSF, skull, scalp and the rest), with the electrodes and gel removed. Its central surface `surfaces/{montage}_TI_central.msh` is the subject's cortical (central) surface, left then right hemisphere, with every saved field and `TI_normal` as node data; mesh analyses read it. With **Write NIfTI volumes (one per field)** (`map_to_vol`), every field of the field mesh is also written as one 3-D NIfTI for all of those head tissues and for their grey- and white-matter parts, `{mesh}_subject_{field}.nii.gz` (for example `grey_{montage}_TI_subject_hf_peak.nii.gz`), and each channel's `magnE` to `high_Frequency/niftis/`; the run fails if the NIfTIs are not exactly the mesh's fields. **Also in MNI space** (`map_to_mni`, which turns `map_to_vol` on) adds `{mesh}_MNI_MNI_{field}.nii.gz` and the T1 in MNI space.

## Evaluated candidates

A flex, ex or mex run's **Evaluated candidates** section lists the candidates the optimizer
scored; **Use in Simulator** turns one into an editable Simulator draft (see
[Flex-search: Results]({{ site.baseurl }}/wiki/flex-search/#results)). Flex metrics use the
declared ROI and non-ROI, whereas ex-search's recorded whole-gray-matter mean includes the target,
so the two are not the same region definition. Final simulated fields can differ from the
optimizer's estimates.

A two-channel ex-search run also has **Rank on a network**, which scores its montages along a
white-matter network: see [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run).
