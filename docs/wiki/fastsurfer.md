---
layout: wiki
title: FastSurfer and FreeSurfer
permalink: /wiki/fastsurfer/
---

FastSurfer segments a subject's brain into regions you can target; the optional FreeSurfer reconstruction adds cortical surfaces and finer thalamic, hippocampal and amygdala subregions. Both run as stages of [Pre-processing]({{ site.baseurl }}/wiki/pre-processing/).

## FastSurfer segmentation

TI-Toolbox runs segmentation-only mode (`--seg_only`) from the subject's T1w image, at the size of its smallest voxel side, kept
between 0.7 and 1 mm, the range FastSurfer supports. Plan for 8 GB of memory, or 16 GB when a voxel
side is below 0.8 mm.
It does not reconstruct cortical surfaces. CHARM and FastSurfer are independent stages after
input conversion; neither requires the other's output.

<details markdown="1">
<summary>In a script</summary>

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(["101"], run_fastsurfer=True)
```

</details>

<details markdown="1">
<summary>Files it writes</summary>

Results are written under `derivatives/fastsurfer/sub-<id>/mri/`:

- `aparc.DKTatlas+aseg.deep.mgz`: native parcellation.
- `aparc.DKTatlas+aseg.deep.nii.gz`: NIfTI copy for volume readers and the viewer.
- `aparc.DKTatlas+aseg.deep_labels.txt`: region-label sidecar.

</details>

## FreeSurfer reconstruction and subregions

Enable **FreeSurfer** on the Pre-processing page. In **Settings ▸ Pre-processing**, choose
full reconstruction (`recon-all`), thalamic nuclei, and/or hippocampal/amygdala subregions, then
press **Save pre-processing preferences**; unsaved choices are only a draft. All three are
selected by default. Subregions require a completed FreeSurfer reconstruction,
from this run or an existing result; FastSurfer's segmentation-only output is not sufficient.
No license setup is needed ([FreeSurfer license](#freesurfer-license)).

FreeSurfer runs in a temporary worker. The worker is removed when computation ends; the outputs and
downloaded image remain for reuse.
The T1-only subregion pipeline uses the upstream
[Python subregion tools](https://surfer.nmr.mgh.harvard.edu/fswiki/SubregionSegmentation).

FreeSurfer is refused unless the container has at least 16 GiB of memory available. The worker is a
`linux/amd64` image (size under [Requirements]({{ site.baseurl }}/installation/dependencies/)), so on Apple
Silicon `recon-all` runs emulated and is slow.

<details markdown="1">
<summary>In a script</summary>

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(
    ["101"],
    run_freesurfer=True,
    freesurfer_subregions=["thalamus", "hippo-amygdala"],
)
```

`recon-all` runs unless you pass `freesurfer_recon_all=False`, which adds the subregions to a reconstruction you already have. Without `freesurfer_subregions`, none are computed.

</details>

<details markdown="1">
<summary>Files it writes</summary>

Results are stored in `derivatives/freesurfer/sub-<id>/`, FreeSurfer's own subject folder. The parcellations are in its `mri/` folder:

- `aseg.mgz`, `aparc+aseg.mgz`, `aparc.DKTatlas+aseg.mgz` and `aparc.a2009s+aseg.mgz`: from `recon-all`.
- `ThalamicNuclei.mgz`: thalamic nuclei.
- `lh.hippoAmygLabels.mgz` and `rh.hippoAmygLabels.mgz`: hippocampal and amygdala subregions.

</details>

## Configure once, use across projects

FastSurfer's and FreeSurfer's computation settings live in **Settings ▸ Pre-processing** and are user preferences, not project settings; the Pre-processing page keeps the subject and pipeline choices. How saving, threads and limits work is under [Pre-processing settings]({{ site.baseurl }}/wiki/pre-processing/#pre-processing-settings). You can enter a thread limit for each tool or clear it to return to automatic.

## GPU and licenses

### Enable Apple GPU

On an Apple Silicon Mac, choose **Enable Apple GPU** in **Settings ▸ Pre-processing** to run FastSurfer on the Mac's GPU.

<details markdown="1">
<summary>Setup, and turning it off</summary>

One dialog explains installation, project access and third-party software terms. Choose **Enable Apple GPU** in that dialog to authorize setup; Cancel makes no change. TI-Toolbox installs FastSurfer and its dependencies in your TI-Toolbox user directory. No administrator access or global Python installation is required.

The preference remains enabled across local projects and app restarts. TI-Toolbox reuses the installation and starts the worker for the current local project. Turn it off from the same Settings section. Disabling stops native computation; the installation remains available for later use.

Docker still manages the job: the Mac's GPU runs FastSurfer, and the results return to the project.

</details>

### Permissions

Each computation on the Mac's GPU runs in a macOS sandbox, limited to the open project and without network access.

<details markdown="1">
<summary>What the sandbox can read and write, and where the runtime is installed</summary>

Installation downloads software using your normal user permissions. During each computation, FastSurfer runs in a macOS sandbox: it may read the open project, its runtime and required system files, write its job staging and temporary files, and has no network access. Completed outputs are published into the project's FastSurfer derivatives directory.

A user-wide preference does not grant access to every project at once. Switching projects ends the old worker; the new worker is limited to the newly opened project. Remote connections and browser-only sessions do not install software on your Mac.

The managed runtime is under:

```text
~/Library/Application Support/ti-toolbox-desktop/runtimes/
```

</details>

### Other computers

With an NVIDIA GPU exposed to Docker, FastSurfer uses that GPU; without one it runs on the CPU.

<details markdown="1">
<summary>NVIDIA requirements, and the CPU fallback</summary>

On systems with a usable NVIDIA GPU exposed to Docker, FastSurfer prefers the container GPU. The image includes CUDA-enabled PyTorch; the host must supply compatible NVIDIA drivers and Docker GPU access. The launcher checks actual GPU computation before granting access to the project container. There is no Apple-native installation on Windows, Linux or Intel Macs.

If no GPU route is available, the job log explains the CPU fallback. An explicitly requested unavailable GPU fails instead of silently changing devices. FreeSurfer remains a separate optional pipeline; enabling Apple GPU accelerates FastSurfer, not FreeSurfer recon-all.

</details>

### FreeSurfer license

TI-Toolbox includes its FreeSurfer license and supplies it automatically. **You do not need to register, obtain a personal license or paste one into Settings.**

<details markdown="1">
<summary>Which tools receive it, overrides, and the license terms</summary>

The license is supplied to FreeSurfer, QSIPrep and QSIRecon. FastSurfer segmentation
(`--seg_only`) needs no license.

Providing a license to a tool is separate from running FreeSurfer reconstruction. The default
QSIPrep/QSIRecon pipeline does not require a completed FreeSurfer or FastSurfer run; see the
[diffusion guide]({{ site.baseurl }}/wiki/diffusion-processing/).

Existing script and cluster overrides remain supported: `FS_LICENSE` and the Apptainer runner's
`--fs-license` are optional. An existing stored license is also respected. No override is needed
for a standard installation.

All or portions of this licensed product (such portions are the "Software") have been obtained
under license from The General Hospital Corporation "MGH" and are subject to the following
terms and conditions:
[FreeSurfer Software License](https://github.com/idossha/TI-Toolbox/blob/main/tit/resources/freesurfer/TERMS.txt).
The complete terms and attribution notice are included with the bundled license.

</details>

### Third-party software and release source

FastSurfer is third-party software from Deep-MI. The Apple GPU installation is pinned to an official release and keeps its upstream license.

<details markdown="1">
<summary>Release source, warranty, and upstream guides</summary>

FastSurfer is third-party scientific software developed by Deep-MI. TI-Toolbox's managed
installation uses source pinned to an official FastSurfer release, not a development branch or
unofficial fork. The current integration uses [FastSurfer v2.5.4](https://github.com/Deep-MI/FastSurfer/releases/tag/v2.5.4).
Source archives, installer tooling and model checkpoints are checked against pinned SHA-256
checksums. Python dependencies are installed separately in the managed runtime. This is a
TI-Toolbox-managed setup, not the upstream macOS `.pkg` installer.

FastSurfer and its dependencies retain their upstream licenses. TI-Toolbox provides no warranty
for third-party software, its scientific accuracy or fitness for a particular purpose, and its
maintainers accept no responsibility for use of FastSurfer or its results. You are responsible for
reviewing the applicable licenses and validating outputs for your research. This notice does not
replace those licenses or override rights that applicable law does not allow to be excluded.

Consult the [official release notes](https://github.com/Deep-MI/FastSurfer/releases) for known
issues and the [upstream installation guide](https://deep-mi.org/FastSurfer/stable/overview/INSTALL.html)
for FastSurfer's own setup instructions. [Permissions](#permissions) describes TI-Toolbox's managed integration.

</details>
