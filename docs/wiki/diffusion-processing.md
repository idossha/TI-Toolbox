---
layout: wiki
title: QSIPrep and QSIRecon
permalink: /wiki/diffusion-processing/
---

Diffusion-weighted imaging (DWI) gives the tensor file SimNIBS needs for anisotropic conductivity, `DTI_coregT1_tensor.nii.gz`. You need it only if you want to simulate with an anisotropic conductivity model; the default model is isotropic.

[QSIPrep](https://qsiprep.readthedocs.io/) preprocesses the DWI; TI-Toolbox then fits the tensor itself with [DIPY](https://dipy.org/) and maps it into the head model with QSIPrep's own transforms. [QSIRecon](https://qsirecon.readthedocs.io/) is an optional extra for tractography, scalar maps and connectivity; the tensor does not need it. The toolbox's own [Tractography]({{ site.baseurl }}/wiki/tractography/) step does not need it either.

## Run it {#usage}

1. Put the DWI, and its reverse phase-encoding scan if you acquired one, under `sourcedata/sub-<id>/` (see [the input layout]({{ site.baseurl }}/wiki/pre-processing/#bids-format-requirements)), and convert it on **Pre-processing**.
2. Build the head model with charm from the same T1w, if the subject does not have one yet.
3. On **Pre-processing**, tick **QSIPrep** and **Extract DTI tensor**, and run them. On an Apple Silicon Mac, see [Platform](#platform) first.
4. In the [Simulator]({{ site.baseurl }}/wiki/simulator/), choose an anisotropic conductivity model (`vn`, `dir` or `mc`); it reads `DTI_coregT1_tensor.nii.gz`.

<details markdown="1">
<summary>In a script</summary>

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(
    subject_ids=["001"],
    create_m2m=True,     # leave out if you have an m2m built from the same T1w
    run_qsiprep=True,
    extract_dti=True,
)
```

</details>

## Before you start {#requirements}

- Raw DWI in BIDS format (`.nii.gz` + `.bval` + `.bvec` + `.json` sidecar with `PhaseEncodingDirection`). QSIPrep also needs `TotalReadoutTime`; when the sidecar lacks it, TI-Toolbox writes it into that sidecar before QSIPrep starts, derived from `EstimatedTotalReadoutTime` or `EffectiveEchoSpacing × (ReconMatrixPE − 1)`. With neither, it writes a 0.05 s placeholder only when the subject has no `fmap/` image and one phase-encoding direction, and otherwise stops and asks for the value.
- A T1w image, and the SimNIBS head model (`m2m` folder from charm) built from **that same T1w file**
- Docker with 16 GB or more of memory (see [Platform](#platform))

### Platform

QSIPrep runs on Linux, Windows and Mac through Docker. **On Apple Silicon, use QSIPrep 26.1 or later** (26.2.0 is the default): it runs under emulation, so it is slower, and Docker needs at least 16 GB of memory. TI-Toolbox refuses older versions there, because they need processor instructions that emulation lacks.

You can also run QSIPrep on another machine and copy `derivatives/qsiprep/sub-<id>/` into the project. Run it on a copy of this project's BIDS data, because the DTI step assumes QSIPrep used the project's own `sub-<id>/anat/sub-<id>_T1w` (the file charm ran on) and stops if the m2m T1 is not on that file's grid.

### Docker and resources

QSIPrep and QSIRecon run as sibling Docker containers spawned from the TI-Toolbox container (Docker-out-of-Docker). Expect QSIPrep to take one to several hours per subject (longer under emulation on Apple Silicon) and to need 16 GB+ of RAM. The DTI step runs inside the TI-Toolbox container in a few minutes.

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

[ Tractography ]  (optional, with the head model)  -->  tractogram + network
[ QSIRecon ]  (optional)  -->  tractography / scalar maps / connectivity
```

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

Where the DWI and its reverse phase-encoding scan go, and how they are named, is under [the input layout]({{ site.baseurl }}/wiki/pre-processing/#bids-format-requirements).

Before QSIPrep starts, TI-Toolbox looks at the subject's `fmap/` folder:

- A **reverse phase-encoding fieldmap** (`fmap/*_epi` whose `acq` label says `dwi`/`dti`, or with no `acq` label and the DWI's matrix, or whose `IntendedFor` already names the DWI) with a `PhaseEncodingDirection` opposite to the DWI's is used with **TOPUP**. If its sidecar lacks `IntendedFor` or `TotalReadoutTime`, TI-Toolbox writes them into that fieldmap's own JSON (the readout time is derived from `EstimatedTotalReadoutTime` or `EffectiveEchoSpacing × (ReconMatrixPE − 1)`). Nothing else in `fmap/` is touched, and a value that is already there is never overwritten.
- **DWI series with opposite phase encoding** in `dwi/` are used with TOPUP directly.
- **No fieldmap**: fieldmap-less **SyN** correction (`--sdc-fieldmapless-method syn --sdc-anat-reference invt1w`). SyN places its prior through the anatomical MNI transform, so MNI normalization is switched on for that run.
- **A DWI fieldmap that cannot be used** (no sidecar, no `PhaseEncodingDirection`, the same phase encoding as the DWI, or no readout time) is reported. If it is the only one, the run is refused with the reason instead of silently falling back; fix the sidecar, or move the fieldmap out of `fmap/` to accept SyN. When another usable fieldmap exists, the bad one is only logged.

The chosen mode is written to the preprocessing log (`Distortion correction: ...`).

<details markdown="1">
<summary>Advanced options, and eddy on the GPU</summary>

**Advanced options.** **Configure QSIPrep** keeps every option: output resolution (leave empty for native), denoising, unringing, BIDS validation, image tag and MNI normalization. An older tag gets the command line that version understands, so a study started on it can finish on it; settings you saved keep their tag until you change it. CPU, memory and OpenMP threads live in [Pre-processing settings]({{ site.baseurl }}/wiki/pre-processing/#pre-processing-settings).

**Running eddy on the GPU.** Set `"use_gpu": true` in `qsiprep_config` to run FSL eddy on an NVIDIA GPU; it is off by default and has no control in the app yet. It needs the NVIDIA Docker runtime: a host without one is refused before QSIPrep starts, and eddy never falls back to the CPU. Only eddy moves to the GPU, on one CPU thread; every other step still uses your CPU and thread settings. CPU and GPU eddy are not numerically identical, so use one choice for every subject in a study.

</details>

### QSIPrep output used by TI-Toolbox

TI-Toolbox reads the preprocessed data from `derivatives/qsiprep/sub-<id>/`. Keep one preprocessed DWI per subject: with two in the folder the DTI step stops.

<details markdown="1">
<summary>Files it writes</summary>

In `derivatives/qsiprep/sub-<id>/`, TI-Toolbox reads the preprocessed DWI with its `.b` gradient table, the preprocessed T1w, the brain masks and the ACPC-to-T1w transform. The DWI is `dwi/sub-<id>_space-ACPC_res-1p7mm_desc-preproc_dwi.nii.gz`.

`res-1p7mm` is the output resolution, here 1.7 mm. QSIPrep before 26.2 leaves that part out; both forms are read.

**Using QSIPrep's gradients in other tools.** QSIPrep's preprocessed DWI is LPS+, and the `.bval`/`.bvec` beside it give directions along the image axes, not in FSL's convention. TI-Toolbox reads only the `.b`. Elsewhere:

- MRtrix3: use the `.b` (`mrconvert -grad sub-{id}_space-ACPC_res-1p7mm_desc-preproc_dwi.b`), not `-fslgrad` with the `.bvec`.
- FSL (`dtifit`, `bedpostx`): negate the first (x) row of the `.bvec` first. Read as it is, the table is mirrored left–right, although QSIPrep's documentation says FSL reads it correctly ([PennLINC/qsiprep#592](https://github.com/PennLINC/qsiprep/issues/592)).
- DIPY with the image's voxel axes, and DSI Studio's `.b_table.txt`, read QSIPrep's tables as written.

</details>

## Stage 2: the DTI step

The DTI step fits the tensor from QSIPrep's output, moves it onto the head model's T1 grid and checks it before writing it.

<details markdown="1">
<summary>How the tensor is fitted and moved into the head model</summary>

1. **Fit.** DIPY `TensorModel`, weighted least squares, on the shells with b ≤ 1500 s/mm² (the diffusion tensor model holds there; higher shells bias it). QSIPrep's `.b` table is in scanner coordinates, so the fitted tensors are already in world orientation. At least six diffusion-weighted volumes are required.
2. **Transform chain.** The ACPC → T1 map is composed exactly from QSIPrep's files. For QSIPrep 26.1 and later it is the inverse of `from-ACPC_to-anat`. Up to 26.0, QSIPrep straightened a tilted T1w by rewriting its header, a step no transform file records, so that step is undone as well. The version is read from QSIPrep's own log; without one, the output is read as 26.1 or later. A rigid NCC registration of QSIPrep's ACPC T1 to the m2m T1 is run only as a check.
3. **Resampling.** Tensor components are interpolated trilinearly onto the m2m `T1.nii.gz` grid, normalised by the interpolated brain mask so edge voxels are not dragged towards zero, and every tensor is rotated with the transform. Voxels outside white matter, grey matter and CSF (charm labels 1–3, with white and grey matter dilated by two voxels) are zeroed.
4. **SimNIBS frame.** SimNIBS rotates stored tensors by $$M = A_{3\times3} / \lVert \text{columns} \rVert$$ (x flipped when $$\det M > 0$$) when it reads them. The file stores $$M^{-1} T_{\text{world}} M^{-\mathsf{T}}$$, so SimNIBS reads back exactly $$T_{\text{world}}$$.

</details>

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

The report warns, without blocking the tensor, when QSIPrep is newer than 26.2 or its version is not recorded. Look at the registration and fibre-orientation figures before you use the tensor.

`DTI_coregT1_qc.json` also lists, under `frames`, the axis directions, voxel size and tilt of each image on the way, as the report's **Orientation and frames** table does: raw T1w, head-model T1, raw DWI, QSIPrep's T1w and DWI, and the tensor.

What to look for in the report, on the SimNIBS example subject ernie. First, QSIPrep's T1w against the head model's outlines, aligned (top) and misplaced (bottom, a 4.5° tilt handled the wrong way):

<img style="display: block; margin: 0 auto; width: 100%; height: auto; max-width: 640px;" src="{{ site.baseurl }}/assets/imgs/dti-orientation/t1-alignment.webp" alt="Three axial T1w slices with white and grey matter outlines: on the outlines in the top row, rotated and shifted off them in the bottom row">

Second, the fibre directions, correct (top) and with left and right flipped (bottom):

<img style="display: block; margin: 0 auto; width: 100%; height: auto; max-width: 640px;" src="{{ site.baseurl }}/assets/imgs/dti-orientation/fibre-lines-flip.webp" alt="Coronal T1w slice with fibre directions as lines: along the arch of the corpus callosum in the top row, cutting across it in the bottom row">

### Output

The step writes the tensor into the head model folder, where the Simulator reads it. It also writes the [DTI QC report]({{ site.baseurl }}/wiki/reports/#the-five-reports), even when the gate fails, so you can see why. When you switch between its two T1 images only the brightness should change, and the fibre lines should run along the bundles: a flipped axis makes them cross, while the colours stay the same.

<details markdown="1">
<summary>Files it writes</summary>

In the head model folder, `derivatives/SimNIBS/sub-<id>/m2m_<id>/`:

- `DTI_coregT1_tensor.nii.gz`: the tensor on the T1 grid (six components, mm²/s).
- `DTI_coregT1_qc.json`: the checks' numbers.

</details>

## Stage 3 (optional): QSIRecon

QSIRecon offers [over 20 reconstruction workflows](https://qsirecon.readthedocs.io/): MRtrix CSD tractography, DIPY DKI, NODDI, MAP-MRI, TORTOISE, DSI Studio and more. Select it only if you want those outputs; network targets, network analysis and network renders use the [Tractography]({{ site.baseurl }}/wiki/tractography/) step instead. The preselected `dsi_studio_gqi` runs a trimmed spec (`resources/qsirecon_pipelines/dsi_studio_gqi_scalar.yaml`: GQI scalar maps, no tractography, no connectivity node, which also avoids QSIRecon's mandatory `--atlases` and a reporting bug in QSIRecon ≥ 1.2.0). Choosing connectivity atlases uses the upstream spec and requires a QSIPrep run with **MNI normalization** enabled.

<details markdown="1">
<summary>In a script</summary>

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(
    subject_ids=["001"],
    run_qsirecon=True,  # after QSIPrep
    qsi_recon_config={"recon_specs": ["amico_noddi"]},
)
```

`recon_specs` takes QSIRecon's own workflow names. For connectivity, add `"atlases"`, for example `["4S156Parcels"]`. The results are written under `derivatives/qsirecon/`.

</details>

## Good to know

[SimNIBS dwi2cond](https://simnibs.github.io/simnibs/build/html/documentation/command_line/dwi2cond.html) is SimNIBS's own FSL-based route to the same tensor file.

## References

{% include ref-list.html keys="garyfallidis2014,cieslak2021,qsiprep,qsirecon,dipy" %}
