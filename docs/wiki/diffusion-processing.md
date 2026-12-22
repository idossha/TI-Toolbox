---
layout: wiki
title: Diffusion (DTI) processing
permalink: /wiki/diffusion-processing/
---

TI-Toolbox turns diffusion-weighted imaging (DWI) into the tensor file SimNIBS uses for anisotropic conductivity, `DTI_coregT1_tensor.nii.gz`. [QSIPrep](https://qsiprep.readthedocs.io/) preprocesses the DWI; TI-Toolbox then fits the tensor itself with [DIPY](https://dipy.org/) and maps it into the head model with QSIPrep's own transforms. [QSIRecon](https://qsirecon.readthedocs.io/) is an optional extra for tractography, scalar maps and connectivity; the tensor does not need it.

### Platform

**QSIPrep needs an x86-64 (Intel/AMD) Docker host: Linux, Windows with Docker Desktop, or an Intel Mac.** It cannot run on Apple Silicon: its SynthSeg step uses TensorFlow built for AVX instructions, which emulation does not provide, and the run stops there. TI-Toolbox refuses to start QSIPrep on an arm64 Docker host and says so. On an Apple Silicon Mac, run QSIPrep on an x86-64 machine and copy `derivatives/qsiprep/sub-<id>/` into the project; the DTI step then runs anywhere. Run it on a copy of this project's BIDS data, because the DTI step assumes QSIPrep used the project's own `sub-<id>/anat/sub-<id>_T1w` (the file charm ran on) and stops if the m2m T1 is not on that file's grid.

## Pipeline overview

```
Raw BIDS DWI (+ reverse phase-encoding fieldmap, if acquired)
    |
    v
[ QSIPrep ]  -->  preprocessed DWI + gradient table (ACPC space), ACPC <-> T1w transforms
    |
    v
[ DTI step ]  -->  DIPY WLS tensor fit (b <= 1500)
    |             exact ACPC -> T1 transform chain (NCC check)
    |             trilinear resampling + tensor rotation + brain mask
    |             QC gate
    v
DTI_coregT1_tensor.nii.gz + DTI_coregT1_qc.json  -->  SimNIBS anisotropic simulation

[ QSIRecon ]  (optional)  -->  tractography / scalar maps / connectivity
```

### Requirements

- Raw DWI in BIDS format (`.nii.gz` + `.bval` + `.bvec` + `.json` sidecar with `PhaseEncodingDirection`). QSIPrep also needs `TotalReadoutTime`; when the sidecar lacks it, TI-Toolbox writes it into that sidecar before QSIPrep starts, derived from `EstimatedTotalReadoutTime` or `EffectiveEchoSpacing × (ReconMatrixPE − 1)`. With neither, it writes a 0.05 s placeholder only when the subject has no `fmap/` image and one phase-encoding direction, and otherwise stops and asks for the value.
- A T1w image, and the SimNIBS head model (`m2m` folder from charm) built from **that same T1w file**
- An x86-64 host for QSIPrep (above)

## Stage 1: QSIPrep

TI-Toolbox runs QSIPrep 26.2.0 with defaults chosen from your data, so most users never open the settings:

| Setting | Default | Why |
|---|---|---|
| Distortion correction | Always on (see below) | Uncorrected EPI distortion misplaces tensors near the frontal and temporal lobes |
| Unringing | `auto`: `rpg` when the DWI sidecar has `PartialFourier` < 1, else `mrdegibbs` | `mrdegibbs` assumes full k-space |
| Denoising | `dwidenoise` | MP-PCA, QSIPrep's recommended default |
| Head motion / eddy | `eddy` (FSL eddy inside QSIPrep) | stated explicitly |
| Reverse-PE method | `TOPUP` | stated explicitly |
| b=0 threshold | 100 s/mm² | stated explicitly |
| Output resolution | the DWI's native voxel size (finest axis, rounded to 0.1 mm) | no invented resolution |
| MNI normalization | off | only QSIRecon atlases need it |

### Distortion correction is mandatory

Starting from DICOMs, put the main DWI series in `sourcedata/sub-<id>/dwi/dicom/` and its short reverse phase-encoding scan (e.g. PA) in `sourcedata/sub-<id>/fmap/dicom/`. DICOM conversion writes the second as `fmap/sub-<id>_dir-PA_epi.nii.gz` (the `dir-` label follows its phase encoding) with its JSON sidecar and an `IntendedFor` naming the DWI, which is what the check below picks up. Two full diffusion series with opposite phase encoding go in `dwi/dicom/` together and become `dwi/sub-<id>_dir-AP_dwi` and `dwi/sub-<id>_dir-PA_dwi`. See [the input layout]({{ site.baseurl }}/wiki/pre-processing/#bids-format-requirements).

Before QSIPrep starts, TI-Toolbox looks at the subject's `fmap/` folder:

- A **reverse phase-encoding fieldmap** (`fmap/*_epi` whose `acq` label says `dwi`/`dti`, or with no `acq` label and the DWI's matrix, or whose `IntendedFor` already names the DWI) with a `PhaseEncodingDirection` opposite to the DWI's is used with **TOPUP**. If its sidecar lacks `IntendedFor` or `TotalReadoutTime`, TI-Toolbox writes them into that fieldmap's own JSON (the readout time is derived from `EstimatedTotalReadoutTime` or `EffectiveEchoSpacing × (ReconMatrixPE − 1)`). Nothing else in `fmap/` is touched, and a value that is already there is never overwritten.
- **DWI series with opposite phase encoding** in `dwi/` are used with TOPUP directly.
- **No fieldmap**: fieldmap-less **SyN** correction (`--sdc-fieldmapless-method syn --sdc-anat-reference invt1w`). SyN places its prior through the anatomical MNI transform, so MNI normalization is switched on for that run.
- **A DWI fieldmap that cannot be used** (no sidecar, no `PhaseEncodingDirection`, the same phase encoding as the DWI, or no readout time) is reported. If it is the only one, the run is refused with the reason instead of silently falling back; fix the sidecar, or move the fieldmap out of `fmap/` to accept SyN. When another usable fieldmap exists, the bad one is only logged.

The chosen mode is written to the preprocessing log (`Distortion correction: ...`).

### Advanced options

**Configure QSIPrep** keeps every option: output resolution (leave empty for native), denoising, unringing, BIDS validation, image tag and MNI normalization. An older tag gets the command line that version understands, so a study started on it can finish on it; settings you saved keep their tag until you change it. CPU, memory and OpenMP threads live in [Pre-processing settings]({{ site.baseurl }}/wiki/pre-processing/#pre-processing-settings).

### Running eddy on the GPU

Set `"use_gpu": true` in `qsiprep_config` to run FSL eddy on an NVIDIA GPU; it is off by default and has no control in the app yet. It needs the NVIDIA Docker runtime: a host without one is refused before QSIPrep starts, and eddy never falls back to the CPU. Only eddy moves to the GPU, on one CPU thread; every other step still uses your CPU and thread settings. CPU and GPU eddy are not numerically identical, so use one choice for every subject in a study.

### QSIPrep output used by TI-Toolbox

```
derivatives/qsiprep/sub-{id}/
├── anat/
│   ├── sub-{id}_from-ACPC_to-anat_mode-image_xfm.mat
│   ├── sub-{id}_space-ACPC_desc-preproc_T1w.nii.gz
│   └── sub-{id}_space-ACPC_desc-brain_mask.nii.gz
└── dwi/
    ├── sub-{id}_space-ACPC_res-1p7mm_desc-preproc_dwi.nii.gz
    ├── sub-{id}_space-ACPC_res-1p7mm_desc-preproc_dwi.b    # gradient table, scanner RAS
    └── sub-{id}_space-ACPC_res-1p7mm_desc-brain_mask.nii.gz
```

`res-1p7mm` is the output resolution, here 1.7 mm. QSIPrep before 26.2 leaves that part out; both forms are read. Keep one preprocessed DWI per subject: with two in the folder the DTI step stops.

**Using QSIPrep's gradients in other tools.** QSIPrep's preprocessed DWI is LPS+, and the `.bval`/`.bvec` beside it give directions along the image axes, not in FSL's convention. TI-Toolbox reads only the `.b`. Elsewhere:

- MRtrix3: use the `.b` (`mrconvert -grad sub-{id}_space-ACPC_res-1p7mm_desc-preproc_dwi.b`), not `-fslgrad` with the `.bvec`.
- FSL (`dtifit`, `bedpostx`): negate the first (x) row of the `.bvec` first. Read as it is, the table is mirrored left–right, although QSIPrep's documentation says FSL reads it correctly ([PennLINC/qsiprep#592](https://github.com/PennLINC/qsiprep/issues/592)).
- DIPY with the image's voxel axes, and DSI Studio's `.b_table.txt`, read QSIPrep's tables as written.

## Stage 2: the DTI step

1. **Fit.** DIPY `TensorModel`, weighted least squares, on the shells with b ≤ 1500 s/mm² (the diffusion tensor model holds there; higher shells bias it). QSIPrep's `.b` table is in scanner coordinates, so the fitted tensors are already in world orientation. At least six diffusion-weighted volumes are required.
2. **Transform chain.** The ACPC → T1 map is composed exactly from QSIPrep's files. For QSIPrep 26.1 and later it is the inverse of `from-ACPC_to-anat`. Up to 26.0, QSIPrep straightened a tilted T1w by rewriting its header, a step no transform file records, so that step is undone as well. The version is read from QSIPrep's own log. A rigid NCC registration of QSIPrep's ACPC T1 to the m2m T1 is run only as a check.
3. **Resampling.** Tensor components are interpolated trilinearly onto the m2m `T1.nii.gz` grid, normalised by the interpolated brain mask so edge voxels are not dragged towards zero, and every tensor is rotated with the transform. Voxels outside white matter, grey matter and CSF (charm labels 1–3, with white and grey matter dilated by two voxels) are zeroed.
4. **SimNIBS frame.** SimNIBS rotates stored tensors by $$M = A_{3\times3} / \lVert \text{columns} \rVert$$ (x flipped when $$\det M > 0$$) when it reads them. The file stores $$M^{-1} T_{\text{world}} M^{-\mathsf{T}}$$, so SimNIBS reads back exactly $$T_{\text{world}}$$.

### QC gate

The tensor is written only if every check passes; otherwise the step fails with the reasons and `DTI_coregT1_qc.json` records the numbers.

| Check | Threshold |
|---|---|
| NCC of QSIPrep's ACPC T1 against the m2m T1 under the chain | ≥ 0.90 |
| Mean brain displacement, chain vs NCC refinement | ≤ 1 mm |
| Positive-definite tensors | ≥ 99 % |
| White + grey matter voxels without a tensor | ≤ 5 % |
| Tensors outside the brain | 0 |
| White-matter median mean diffusivity | 0.5–1.1 × 10⁻³ mm²/s |

The step also refuses to run when the m2m `T1.nii.gz` is not on the grid of the raw T1w QSIPrep used (charm must have run on the same file), because the transform chain would not apply.

### Orientation checks

Two advisories warn in the report without blocking the tensor:

- **QSIPrep coordinate convention**: the step measures how well both ways of straightening a tilted T1w fit your images, and warns when the one that does not belong to the recorded QSIPrep version fits better by more than 0.25 mm.
- **QSIPrep version known to TI-Toolbox**: warns when QSIPrep is newer than 26.2 or its version is not recorded. Look at the registration and fibre-orientation figures before you use the tensor.

`DTI_coregT1_qc.json` also lists, under `frames`, the axis directions, voxel size and tilt of each image on the way, as the report's **Orientation and frames** table does: raw T1w, head-model T1, raw DWI, QSIPrep's T1w and DWI, and the tensor.

What to look for in the report, on the SimNIBS example subject ernie. First, QSIPrep's T1w against the head model's outlines, aligned (top) and misplaced (bottom, a 4.5° tilt handled the wrong way):

<img style="display: block; margin: 0 auto; width: 100%; height: auto; max-width: 640px;" src="{{ site.baseurl }}/assets/imgs/dti-orientation/t1-alignment.webp" alt="Three axial T1w slices with white and grey matter outlines: on the outlines in the top row, rotated and shifted off them in the bottom row">

Second, the fibre directions, correct (top) and with left and right flipped (bottom):

<img style="display: block; margin: 0 auto; width: 100%; height: auto; max-width: 640px;" src="{{ site.baseurl }}/assets/imgs/dti-orientation/fibre-lines-flip.webp" alt="Coronal T1w slice with fibre directions as lines: along the arch of the corpus callosum in the top row, cutting across it in the bottom row">

### Output

```
derivatives/SimNIBS/sub-{id}/m2m_{id}/
├── DTI_coregT1_tensor.nii.gz   # SimNIBS T1 grid, 4D (X, Y, Z, 6), mm²/s
└── DTI_coregT1_qc.json         # QC gate record
```

A QC report is written alongside, to `derivatives/ti-toolbox/reports/sub-<id>/dti_qc_<timestamp>.html`, and shown under **Results ▸ sub-… ▸ DTI QC report**. It holds the orientation of every image, QSIPrep's T1w against the head-model T1, FA on the T1, principal direction coloured on **world** axes (red = left-right, green = anterior-posterior, blue = superior-inferior) and drawn as lines, tensor statistics and the QC gate table. When you switch between the two T1 images only the brightness should change, and the lines should run along the bundles: a flipped axis makes them cross, while the colours stay the same. It is written even when the gate fails, so you can see why.

## Stage 3 (optional): QSIRecon

QSIRecon offers [over 20 reconstruction workflows](https://qsirecon.readthedocs.io/): MRtrix CSD tractography, DIPY DKI, NODDI, MAP-MRI, TORTOISE, DSI Studio and more. Select it only if you want those outputs. The preselected `dsi_studio_gqi` runs a trimmed spec (`resources/qsirecon_pipelines/dsi_studio_gqi_scalar.yaml`: GQI scalar maps, no tractography, no connectivity node, which also avoids QSIRecon's mandatory `--atlases` and a reporting bug in QSIRecon ≥ 1.2.0). Choosing connectivity atlases uses the upstream spec and requires a QSIPrep run with **MNI normalization** enabled.

## Usage

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(
    subject_ids=["001"],
    create_m2m=True,     # or an existing m2m built from the same T1w
    run_qsiprep=True,    # x86-64 host only
    extract_dti=True,
)
```

Then select an anisotropic conductivity model (`vn`, `dir` or `mc`) in the **Simulator**; it uses `DTI_coregT1_tensor.nii.gz`.

## Docker and resources

QSIPrep and QSIRecon run as sibling Docker containers spawned from the TI-Toolbox container (Docker-out-of-Docker). Expect QSIPrep to take one to several hours per subject on native x86-64 cores and to need 16 GB+ of RAM. The DTI step runs inside the TI-Toolbox container in a few minutes.

## References

- [QSIPrep documentation](https://qsiprep.readthedocs.io/)
- [QSIRecon documentation](https://qsirecon.readthedocs.io/)
- [DIPY](https://dipy.org/) — tensor fitting
- [SimNIBS dwi2cond](https://simnibs.github.io/simnibs/build/html/documentation/command_line/dwi2cond.html) — SimNIBS's own FSL-based workflow
- Cieslak et al. _QSIPrep: an integrative platform for preprocessing and reconstructing diffusion MRI data._ Nature Methods 18, 775–778 (2021). [doi:10.1038/s41592-021-01185-5](https://doi.org/10.1038/s41592-021-01185-5)
- Garyfallidis et al. _Dipy, a library for the analysis of diffusion MRI data._ Frontiers in Neuroinformatics 8, 8 (2014). [doi:10.3389/fninf.2014.00008](https://doi.org/10.3389/fninf.2014.00008)

## Related

- [Pre-Processing]({{ site.baseurl }}/wiki/pre-processing/)
- [Simulator]({{ site.baseurl }}/wiki/simulator/) — anisotropic conductivity

## Tractography

QSIPrep output can also feed whole-brain tractography and white-matter networks: see [Tractography]({{ site.baseurl }}/wiki/tractography/).
