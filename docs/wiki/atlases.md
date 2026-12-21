---
layout: wiki
title: Brain atlases
permalink: /wiki/atlases/
---

An atlas names the regions you can pick as a target. This page says which atlases TI-Toolbox
offers, where each comes from and how to cite it, and shows six of them: choose an atlas, then a
row of its region table to move the crosshair to that region.

## Two kinds of atlas {#overview}

Atlases reach TI-Toolbox two different ways, and the distinction matters when you define an ROI:

- **[MNI-space atlases](#mni-space-atlases)** are _shipped with the toolbox_ as ready-to-use NIfTI volumes in `resources/atlas/`. They are the same seven volumes for every user, and SimNIBS transforms a selected label into your subject's space at run time.
- **[Subject-space atlases](#subject-space-atlases)** are _generated per subject_ during preprocessing by SimNIBS `charm`/`subject_atlas` and FastSurfer or optional FreeSurfer. Existing FreeSurfer outputs are also read. Nothing is shipped — they only exist once you have run the pipeline on a head model. The viewer below uses the `ernie` example subject so you can see what they look like.

Both families are queried through the same ROI picker used in flex-search, ex-search, and the analyzer.

|                          | MNI-space                  | Subject-space                            |
| ------------------------ | -------------------------- | ---------------------------------------- |
| Shipped with the toolbox | Yes, in `resources/atlas/` | No — generated per subject               |
| Same for every user      | Yes                        | No                                       |
| Produced by              | Bundled with TI-Toolbox    | `charm`, FastSurfer, optional FreeSurfer |

## Six atlases in the viewer {#viewer}

Click a slice to move the crosshair, or a row of the table to jump to that region's centre. The
viewer shows ernie's three atlases over ernie's own T1, and three MNI atlases over the MNI152
template.

<div class="atlas-viewer">
  <p class="atlas-controls">
    <label for="atlas-select">Atlas</label>
    <select id="atlas-select" class="atlas-select">
      <optgroup label="Subject (ernie)">
        <option value="subject:charm">CHARM tissue labeling</option>
        <option value="subject:dkt">Desikan-Killiany-Tourville (aparc.DKTatlas+aseg)</option>
        <option value="subject:a2009s">Destrieux (aparc.a2009s+aseg)</option>
      </optgroup>
      <optgroup label="MNI">
        <option value="mni:cit168">CIT168 Subcortical</option>
        <option value="mni:glasser">Glasser HCP-MMP1.0</option>
        <option value="mni:massp">MASSP Subcortical</option>
      </optgroup>
    </select>
  </p>
  <div class="atlas-canvas-wrap">
    <canvas id="atlas-canvas" width="640" height="640"></canvas>
    <button type="button" class="atlas-start">Show the slices<span>Downloads the viewer and one head, about 6 MB</span></button>
  </div>
  <p class="atlas-hint" aria-live="polite"></p>
  <div id="atlas-desc"></div>
  <p class="atlas-table-tools">
    <label class="sr-only" for="atlas-filter">Filter regions</label>
    <input type="search" id="atlas-filter" class="atlas-filter" placeholder="Filter regions by name or id">
    <span class="atlas-count" id="atlas-count"></span>
  </p>
  <div class="atlas-table-scroll">
    <table id="atlas-table"><thead></thead><tbody></tbody></table>
  </div>
</div>

<p class="atlas-no-webgl" hidden><strong>The viewer cannot start here.</strong> It needs WebGL 2, which this browser does not offer. The tables and descriptions below hold the same facts.</p>

## MNI-space atlases {#mni-space-atlases}

TI-Toolbox ships seven atlases as MNI-space NIfTI volumes. With **Target space** set to MNI, the 3D pane draws them on the MNI152 template and clicking a region adds it to the target: Harvard-Oxford cortical, Schaefer and Glasser as regions on the template's central surfaces (the pane opens on Harvard-Oxford cortical), and the sub-cortical atlases as surfaces of their own volumes, which **Explode** pulls apart. A region's outline on the surface comes from 1 mm voxels. Whichever way it is drawn, the target is the label volume.


| Atlas                                   | Regions | Native space                                     |
| --------------------------------------- | ------- | ------------------------------------------------ |
| CIT168 Subcortical (left/right)         | 32      | MNI152NLin2009cAsym                              |
| Glasser HCP-MMP1.0                      | 360     | FreeSurfer-conformed 256x256x256 1mm grid        |
| MASSP Subcortical                       | 31      | ICBM152 2009b nonlinear asymmetric, hi-res 0.5mm |
| Harvard-Oxford cortical, lateralized    | 96      | MNI152NLin6Asym, FSL 182x218x182 1mm grid        |
| Harvard-Oxford subcortical              | 21      | MNI152NLin6Asym, FSL 182x218x182 1mm grid        |
| Cerebellum-MNIfnirt (Diedrichsen 2009)  | 28      | MNI152NLin6Asym, FSL 182x218x182 1mm grid        |
| Schaefer 2018, 400 parcels / 7 networks | 400     | MNI152NLin6Asym, FSL 182x218x182 1mm grid        |

<section class="atlas-desc" data-atlas="mni:cit168" markdown="1">

**CIT168 Subcortical Atlas**

Pauli WM, Nili AN, Tyszka JM. A high-resolution probabilistic in vivo atlas of human subcortical brain nuclei. _Scientific Data_ 5:180063 (2018). doi:[10.1038/sdata.2018.63](https://doi.org/10.1038/sdata.2018.63).

The shipped volume is a **deterministic** label map, derived locally from the paper's probabilistic masks by winner-takes-highest-probability at a 0.05 minimum-probability threshold. The probability maps themselves are not shipped — only the resulting hard segmentation.

The published labeling is **bilateral** (16 labels, each covering a structure in both hemispheres). TI-Toolbox ships it **split at the midline** (x = 0 mm of its own template): 32 lateralized labels, where the paper's label k is `2k-1` (`Left-…`, x < 0) and `2k` (`Right-…`, x ≥ 0), made by `dev/build_lateralized_atlases.py`. Nothing else about the map changes. The viewer's region table lists all 32.

</section>

<section class="atlas-desc" data-atlas="mni:glasser" markdown="1">

**Glasser HCP-MMP1.0 Atlas**

Glasser MF, Coalson TS, Robinson EC, et al. A multi-modal parcellation of human cerebral cortex. _Nature_ 536(7615):171-178 (2016). doi:[10.1038/nature18933](https://doi.org/10.1038/nature18933).

360 labels (180 per hemisphere), using the atlas's native sparse indexing scheme: left-hemisphere regions are numbered 1-180, right-hemisphere regions 1001-1180. The shipped volume is natively on a FreeSurfer-conformed 256x256x256 1mm grid, **not** the 182x218x182 MNI152 grid, so it was resampled onto the template grid for the viewer.

</section>

<section class="atlas-desc" data-atlas="mni:massp" markdown="1">

**MASSP Subcortical Parcellation**

31 labels, natively at 0.5mm resolution in ICBM152 2009b nonlinear-asymmetric hi-res space — the highest native resolution of the shipped atlases. It was resampled onto the 1mm template grid for the viewer.

</section>

### Other shipped MNI atlases

These three are not in the viewer.

**Harvard-Oxford cortical and subcortical** (`HarvardOxford-cortl-maxprob-thr25-1mm.nii.gz`: FSL's lateralized cortical map, 96 labels = 48 structures x left/right, odd = left, even = right; `HarvardOxford-sub-maxprob-thr25-1mm.nii.gz`: 21 subcortical labels). FSL's own files, unmodified (NeuroDebian `fsl-harvard-oxford-cortical-lateralized-atlas` and `fsl-harvard-oxford-atlases`, both 5.0.7-2); ids = XML index + 1 as FSL's `maxprob` images encode them. The subcortical map labels thalamus, caudate, putamen, pallidum, hippocampus, amygdala, accumbens and brain stem per hemisphere, plus whole-hemisphere cortex / white matter and the ventricles (kept so the file is unmodified; they are not TI targets). Licence CC BY-SA 4.0: the FSL licence page states that "The Cerebellum and Harvard-Oxford atlases, whilst not being the property of Oxford, are released under the CC BY-SA 4.0 licence".

**Cerebellum-MNIfnirt** (`Cerebellum-MNIfnirt-maxprob-thr25-1mm.nii.gz`, 28 labels: lobules I-IV to X, left / right / vermis; FNIRT-normalised maximum-probability map at 25 %, 1 mm). Diedrichsen J, Balsters JH, Flavell J, Cussans E, Ramnani N. A probabilistic MR atlas of the human cerebellum. _NeuroImage_ 46(1):39-46 (2009). doi:[10.1016/j.neuroimage.2009.01.045](https://doi.org/10.1016/j.neuroimage.2009.01.045). CC BY-SA 4.0 by the same FSL sentence.

**Schaefer 2018, 400 parcels / 7 networks** (`Schaefer2018_400Parcels_7Networks_order_FSLMNI152_1mm.nii.gz` from ThomasYeoLab/CBIG, MIT, with CBIG's own LUT; 1-200 left, 201-400 right, named by Yeo 7-network membership, e.g. `7Networks_LH_Vis_1`). Schaefer A, Kong R, Gordon EM, Laumann TO, Zuo X-N, Holmes AJ, Eickhoff SB, Yeo BTT. Local-global parcellation of the human cerebral cortex from intrinsic functional connectivity MRI. _Cerebral Cortex_ 28(9):3095-3114 (2018). doi:[10.1093/cercor/bhx179](https://doi.org/10.1093/cercor/bhx179). Like Glasser it is a cortical parcellation distributed as a label volume, so you target it through the picker's **Subcortical** mode.

## Subject-space atlases {#subject-space-atlases}

These are **not shipped**. They are produced for each subject during preprocessing, and live under that subject's own derivatives:

- **SimNIBS `charm`** writes the tissue segmentation `m2m_{subject}/segmentation/labeling.nii.gz`, plus the surface parcellations `lh/rh.{subject}_DK40.annot`, `_a2009s.annot` and `_HCP_MMP1.annot`.
- **FastSurfer `--seg_only` (v3)** writes `aparc.DKTatlas+aseg.deep.mgz`. It does not produce thalamic nuclei or hippocampal/amygdala subregion atlases. See [FastSurfer / FreeSurfer]({{ site.baseurl }}/wiki/fastsurfer/#freesurfer-reconstruction-and-subregions).
- **Optional FreeSurfer `recon-all`** produces the volumetric parcellations `aparc.DKTatlas+aseg.mgz`, `aparc.a2009s+aseg.mgz`, `aparc+aseg.mgz` and `aseg.mgz`, with finer thalamic nuclei and hippocampal/amygdala subregions available as additional operations after reconstruction. Existing `ThalamicNuclei.v13.T1.mgz` and `lh/rh.hippoAmygLabels-T1.v22.mgz` outputs remain readable.

The Optimizer's and Analyzer's target pickers list exactly the files a subject has: a surface atlas appears once its `.annot` files exist, and only its regions that label at least one vertex are listed (charm's DK40 colour table has a `corpuscallosum` entry that labels none).

<div class="atlas-note" data-space="subject" markdown="1">

**Read the coordinates as subject space.** The centroid column here is in ernie's own scanner/world coordinates, **not** MNI. The same structure will sit at different coordinates in your own subject.

</div>

<section class="atlas-desc" data-atlas="subject:charm" markdown="1">

**CHARM Tissue Labeling**

Produced by SimNIBS `charm` as `m2m_{subject}/segmentation/labeling.nii.gz`, with its own `labeling_LUT.txt` alongside. This is the **tissue** segmentation the head model is built from — grey and white matter, CSF, skull, scalp and the rest — not a cortical parcellation. It is what the analyzer reads when you pick a tissue-level ROI in voxel space.

</section>

<section class="atlas-desc" data-atlas="subject:dkt" markdown="1">

**Desikan-Killiany-Tourville (aparc.DKTatlas+aseg)**

The DKT cortical parcellation combined with the `aseg` subcortical segmentation in one volume. By default FastSurfer writes it as `aparc.DKTatlas+aseg.deep`; optional FreeSurfer `recon-all` writes the equivalent `aparc.DKTatlas+aseg.mgz`, which is the volume shown here for `ernie`. Klein A, Tourville J. 101 labeled brain images and a consistent human cortical labeling protocol. _Frontiers in Neuroscience_ 6:171 (2012). doi:[10.3389/fnins.2012.00171](https://doi.org/10.3389/fnins.2012.00171).

Cortical labels use FreeSurfer's `1000+`/`2000+` convention (left/right hemisphere); subcortical structures keep their `aseg` ids below 100. This is one of the voxel atlases the analyzer offers.

</section>

<section class="atlas-desc" data-atlas="subject:a2009s" markdown="1">

**Destrieux (aparc.a2009s+aseg)**

Optional FreeSurfer `recon-all` output (FastSurfer's segmentation-only run does not write it) combining the Destrieux cortical parcellation with `aseg`. Destrieux C, Fischl B, Dale A, Halgren E. Automatic parcellation of human cortical gyri and sulci using standard anatomical nomenclature. _NeuroImage_ 53(1):1-15 (2010). doi:[10.1016/j.neuroimage.2010.06.010](https://doi.org/10.1016/j.neuroimage.2010.06.010).

The finest of the cortical parcellations here, splitting cortex into gyral (`G_`) and sulcal (`S_`) units. Cortical ids run in the `11100+`/`12100+` range.

</section>

## Targets in the 3D pane {#targets-in-the-3d-pane}

The Optimizer's Scene pane draws a target on one of these heads, and says which:

- **A cortical target in subject space**: the subject's own head, or the packaged reference head when the subject's head model has no copy of the atlas.
- **A subcortical target in subject space**: the reference head, because no head model carries a copy of a volumetric atlas.
- **A target in MNI space**: MNI152.
- **A volume only the subject has**, such as a mask under its head model's `masks/` folder: no surface exists for it on any head, so the pane shows the subject's own scalp without a brain and says so.

Cortex is drawn from the head's central surfaces (the midlayer between white matter and pial), and subcortical regions from their label volumes.

## Licence, attribution and citation

Atlases are other people's data. If you publish work that used one, cite it; if you redistribute
TI-Toolbox, these are the terms you are redistributing under. Each row is also machine-readable in
`resources/atlas/manifest.json`.

| Atlas                                 | Licence                                                                             | May be redistributed            | Cite                                                                                                                                                                 |
| ------------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CIT168 Subcortical                    | CC BY 4.0                                                                           | Yes                             | Pauli W. M., Nili A. N., Tyszka J. M. _Scientific Data_ 5:180063 (2018). [doi:10.1038/sdata.2018.63](https://doi.org/10.1038/sdata.2018.63)                          |
| MASSP 2021 Subcortical                | CC BY 4.0                                                                           | Yes                             | Bazin P.-L. et al. _eLife_ 9:e59430 (2020); atlas release [doi:10.21942/uva.19646328](https://doi.org/10.21942/uva.19646328)                                         |
| Glasser HCP-MMP1.0                    | WU-Minn HCP Open Access Data Use Terms                                              | Yes, **under those same terms** | Glasser M. F. et al. _Nature_ 536:171-178 (2016). [doi:10.1038/nature18933](https://doi.org/10.1038/nature18933)                                                     |
| Harvard-Oxford cortical / subcortical | CC BY-SA 4.0 ([FSL licence page](https://fsl.fmrib.ox.ac.uk/fsl/docs/license.html)) | Yes, share-alike                | Desikan R. S. et al. _NeuroImage_ 31:968-980 (2006); Frazier J. A. et al. _Am J Psychiatry_ 162:1256-1265 (2005); Makris N. et al. _Schizophr Res_ 83:155-171 (2006) |
| Cerebellum-MNIfnirt                   | CC BY-SA 4.0 (same FSL sentence)                                                    | Yes, share-alike                | Diedrichsen J. et al. _NeuroImage_ 46:39-46 (2009). [doi:10.1016/j.neuroimage.2009.01.045](https://doi.org/10.1016/j.neuroimage.2009.01.045)                         |
| Schaefer 2018 400/7                   | MIT (CBIG)                                                                          | Yes                             | Schaefer A. et al. _Cerebral Cortex_ 28:3095-3114 (2018). [doi:10.1093/cercor/bhx179](https://doi.org/10.1093/cercor/bhx179)                                         |
| MNI152 T1 1mm template                | MNI/McGill permissive (any purpose, without fee, keep the notice)                   | Yes                             | Copyright (C) 1993-2009 Louis Collins, McConnell Brain Imaging Centre, MNI, McGill University                                                                        |

Using Glasser also carries an acknowledgement: _"Data were provided [in part] by the Human
Connectome Project, WU-Minn Consortium (Principal Investigators: David Van Essen and Kamil Ugurbil;
1U54MH091657) funded by the 16 NIH Institutes and Centers that support the NIH Blueprint for
Neuroscience Research; and by the McDonnell Center for Systems Neuroscience at Washington
University."_

The full notices, with copyright holders, are in the repository's `NOTICE` file.

Every shipped atlas names **one hemisphere per label**, apart from true midline structures
(cerebellar vermis, brain stem, third and fourth ventricle, fornix). Picking "Left-Putamen" targets
the left putamen only; to target both, pick both.

<script type="application/json" id="atlas-data">{{ site.data.atlases | jsonify }}</script>
<script defer src="{{ '/assets/js/atlas-browser.js' | relative_url }}?v={{ site.time | date: '%s' }}"></script>
