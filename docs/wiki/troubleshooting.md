---
layout: wiki
title: Troubleshooting
permalink: /wiki/troubleshooting/
---

Known problems with Docker, your machine, your data and the tools the toolbox runs, each with its cause and a fix that was verified. Search the page (Ctrl/Cmd-F) for the text of your error.

Each entry was reproduced, or confirmed by the person who reported it, before a maintainer added it here with a link to the discussion. Assistants that use the [TI-Toolbox plugin]({{ site.baseurl }}/wiki/ai-assistant/) read this page too, through `search_wiki` and `read_wiki_page("troubleshooting")`, so a fix recorded here is one your assistant knows.

## Where are the logs

[Logging]({{ site.baseurl }}/wiki/logging/#where-are-the-logs) says where each run, each job and the desktop app write their logs. For
container problems, the [command-line launcher]({{ site.baseurl }}/installation/bash-cli/#stop-or-check-a-session)'s `--status` and `--logs` show the session.

## Desktop application

### What should happen when I close the app or switch projects?

Closing the desktop app stops the project's container. If jobs are running or queued, it asks
first; **Stop jobs and quit** cancels them. Project files are kept. To change projects without
quitting, use **Switch project** in Overview.

### Native TetraVox is not installed or does not open

Open **Settings ▸ Viewer** and use **Retry setup**, then retry opening the scene. A checksum mismatch means nothing was installed; retry the
verified download instead of unpacking an archive into the runtime directory yourself. Platforms
without an official package (for example Linux on arm64) report that TI-Toolbox has none. How the
managed copy is installed and updated, and what a browser session does instead, is on
[Viewer]({{ site.baseurl }}/wiki/visualizers/#setup).

## Docker

### Docker image store is corrupted — `blob sha256:… not found`

**Situation:** launching the toolbox (or any `docker images` call) after an interrupted pull, a full disk, or a reboot mid-download. Seen on Ubuntu / EC2.

**Error:**

```
Error response from daemon: rpc error: code = NotFound desc = blob sha256:9e03764f… expected at /var/lib/containerd/io.containerd.content.v1.content/blobs/sha256/…: not found
```

**Cause:** containerd's image metadata references a layer blob that no longer exists on disk. Metadata and blobs are written separately, so an interrupted pull or an out-of-space write leaves a dangling reference; every command that lists images then aborts. Not a toolbox bug.

**Fix:**

1. Check disk space first: `df -h /var/lib/docker` — a full disk is the usual trigger.
2. Try `sudo docker system prune -af && docker pull --platform linux/amd64 idossha/ti-toolbox:v3.1.3`.
3. If prune fails with the same error, reset the store (destroys *all* local images/containers/volumes — project data is untouched, it lives outside Docker):
   ```bash
   sudo systemctl stop docker docker.socket containerd
   sudo rm -rf /var/lib/docker /var/lib/containerd
   sudo systemctl start containerd docker
   ```
   then relaunch; the image is downloaded again.

**Source:** maintainer-verified, 2026-08-26.

### `unknown shorthand flag: 'f'` / `docker: unknown command: docker compose` / `ti-toolbox: install the Docker Compose plugin` (Windows)

**Applies to:** Windows, running the loader from a shell.

**Cause:** the `docker compose` v2 plugin is not available in that shell — Docker Desktop's WSL integration is off for the distro. `loader.sh` reports this as `ti-toolbox: install the Docker Compose plugin`.

**Fix:** **Docker Desktop ▸ Settings ▸ Resources ▸ WSL Integration** → enable your distro → Apply & Restart; verify with `docker compose version`. The desktop app is unaffected.

**Source:** [#65](https://github.com/idossha/TI-Toolbox/discussions/65).

### Docker not running, or the app cannot start its container

The desktop app shows one of these messages when it cannot start the project's container. A
first launch of a new version also downloads the image before the server starts, which can take
a while on a slow connection or a nearly full disk.

- **"Docker was not found on this machine…"** — install Docker Desktop (macOS/Windows) or Docker
  Engine (Linux). On Windows with Docker Desktop installed, update TI-Toolbox
  and check which `Docker endpoint` `main.log` names.
- **"Docker is installed but not running…"** — start Docker Desktop (`sudo systemctl start docker`
  on Linux), wait until it reports running, and try again.
- **"Permission denied talking to the Docker socket…"** — on Linux run
  `sudo usermod -aG docker $USER`, then log out and back in; on macOS restart Docker Desktop.
- **"This container engine is not supported yet. … Podman is not supported."** — install Docker
  Desktop or Docker Engine and make it the active engine.
- **"The TI-Toolbox image could not be downloaded…"** — check the connection and free disk space,
  or pull it by hand: `docker pull --platform linux/amd64 idossha/ti-toolbox:v3.1.3`.
- **"The container started but its server never answered"** — read the container log
  (`--logs`, see [Where are the logs](#where-are-the-logs)); low Docker memory is a common cause
  (see the next entry).
- **"…most likely busy rather than broken"** (attaching to a running container) — the server is
  busy with a cold scene build or a heavy job; wait and try again, or raise
  `TIT_STACK_ATTACH_HEALTH_TIMEOUT_MS`.
- **"The container exited while starting up"** — the text in brackets is the container's own
  reason. `exec format error` means the host cannot run the linux/amd64 image: on an arm64 Linux
  machine install emulation (`docker run --privileged --rm tonistiigi/binfmt --install amd64`, and
  expect it to be slow) or use an x86-64 machine.

Follow the [installation guide]({{ site.baseurl }}/installation/) for the matching image.

### CHARM killed / simulations slow — insufficient Docker memory

**Applies to:** macOS and Windows (Docker Desktop VM).

**Error:** `charm: line 2: … Killed` during meshing.

**Cause:** Docker Desktop's VM memory limit (not the machine's RAM) is too low; CHARM needs well over 8 GB.

**Fix:** **Docker Desktop ▸ Settings ▸ Resources ▸ Memory**: set it to the value under [Requirements]({{ site.baseurl }}/installation/dependencies/); close other heavy apps; then quit and reopen TI-Toolbox so it plans jobs with the new limit. Validate with `ernie`, downloaded from **Help ▸ Example data**. Then re-run the head-model (m2m) step.

**Related messages:** a job that needs more memory than the container has runs alone (see [Jobs]({{ site.baseurl }}/wiki/jobs/#how-many-cpus-jobs-may-use)), and its log says `needs about 16 GB of memory, more than the 7.8 GB this container has: it will run alone, once no other job is running, and may still run out of memory (give Docker more memory to avoid that)`. FreeSurfer refuses to start with `FreeSurfer requires at least 16 GiB of available container memory.`

**Source:** [#119](https://github.com/idossha/TI-Toolbox/discussions/119), [#121](https://github.com/idossha/TI-Toolbox/discussions/121), [Dependencies]({{ site.baseurl }}/installation/dependencies/).

### Preprocessing appears frozen for many hours

**Check progress:** open [Jobs]({{ site.baseurl }}/wiki/jobs/) to inspect the stage and live log. CHARM and FastSurfer can run for a long time, especially under emulation on Apple Silicon; a quiet interval alone does not establish that a job is stuck.

**Source:** [#93](https://github.com/idossha/TI-Toolbox/discussions/93).

## Your data

### macOS `._*` (AppleDouble) files in `sourcedata/`

**Cause:** macOS writes `._<name>` sidecars onto non-APFS media (USB drives, network shares). Inside the container they raise `Operation not permitted` on `stat`. The toolbox skips them, but they still pollute directories and confuse other tools.

**Fix:** `dot_clean -m sourcedata/` on the Mac, or `find sourcedata -name '._*' -delete`.

### Folder-name case: `CT/` vs `ct/`, `T1w/` vs `t1w/`

**Cause:** the container filesystem is case-sensitive; macOS and Windows are not, so two spellings that look like one folder on your machine are two folders in the container.

**Fix:** keep exactly one spelling per modality folder, matching the [pre-processing layout]({{ site.baseurl }}/wiki/pre-processing/).

### `recon-all` fails with `ERROR! FOV=282.000 > 256`

**Applies to:** optional FreeSurfer reconstruction, including resumed projects.

**Cause:** FreeSurfer's 256 mm field-of-view limit — typical for templates such as MNI152 or large-FOV clinical scans.

**Fix:** use an appropriately cropped/conformed input for FreeSurfer, preserving the intended anatomy. If your workflow does not need full reconstruction or subregions, select the recommended FastSurfer segmentation instead; see [Pre-processing]({{ site.baseurl }}/wiki/pre-processing/).

**Source:** [#94](https://github.com/idossha/TI-Toolbox/discussions/94).

### DWI has no `.bval`/`.bvec`, or the pre-flight rejects it

**Cause:** the DICOM series was not a diffusion acquisition (e.g. a 2-volume clinical b=0 scan), or the gradient table did not travel with the NIfTI.

**Fix:** the pre-flight checks that the table exists, parses, matches the NIfTI's volume count and has enough distinct b>100 directions. If it fails, QSIPrep cannot process the data either — verify the acquisition. Tip: in a QSIPrep log, count the `…_b0-NN.nii.gz` files listed by `gather_inputs` against `dim[4]` to see what the b-table actually contains.

### Bilateral target with a unipolar montage

Flex-search and ex-search accept a union of regions or spheres picked as one target, for example
the left and right hippocampus. A single two-channel TI montage still has one focal maximum, so a union target
trades focality between the sites; an mTI montage is the alternative.

**Source:** [#89](https://github.com/idossha/TI-Toolbox/discussions/89).

## Upstream tools (QSIPrep, QSIRecon, SimNIBS)

### QSIPrep crashes with `TypeError: must be real number, not NoneType` (TotalReadoutTime)

**Applies to:** every QSIPrep version since 2019, through 26.1.1; any DWI sidecar lacking `TotalReadoutTime`.

**Cause:** upstream bug in `qsiprep/interfaces/epi_fmap.py` — the value is read with a bare `.get()` and formatted into an FSL `acqp` line; the code path runs under `--hmc-model eddy` even with no fieldmap. Reported four times upstream, never fixed.

**Fix:** the toolbox pre-flight derives `TotalReadoutTime` or writes a provably inert fallback before the container starts. Manually: add `"TotalReadoutTime"` and `"PhaseEncodingDirection"` to `sub-<id>/dwi/sub-<id>_dwi.json`.

### QSIPrep stops at `synthseg` on an Apple Silicon Mac ("TensorFlow library was compiled to use AVX instructions")

**Applies to:** QSIPrep on any arm64 Docker host (M-series Macs), under Rosetta or QEMU emulation.

**Cause:** QSIPrep's anatomical workflow runs `mri_synthseg`, whose TensorFlow build requires AVX instructions; emulation does not provide them, so the node fails and the run stops.

**Fix:** run QSIPrep on an x86-64 machine and bring its output back: see [Platform]({{ site.baseurl }}/wiki/diffusion-processing/#platform). The toolbox refuses to start QSIPrep on an arm64 Docker host instead of failing mid-run.

### QSIRecon `dsi_studio_gqi` — `Cannot set the undefined 'plot_reports' attribute`

**Cause:** upstream QSIRecon bug in the connectivity node of its built-in `dsi_studio_gqi` spec.

**Fix:** nothing to do in TI-Toolbox. `dsi_studio_gqi` is the default spec, and the toolbox runs it through its own scalar-only recon YAML, which has no connectivity node and so avoids the bug. Running QSIRecon's built-in spec yourself can still hit it.

**Source:** [#81](https://github.com/idossha/TI-Toolbox/discussions/81).

### Ex-search needs a leadfield

Generate the leadfield of the *same EEG net* as the montage first: see [Leadfield and EEG net]({{ site.baseurl }}/wiki/ex-search/#prerequisites-leadfield-and-eeg-net).

### `TI_normal` cannot be analysed in voxel space

By design — `TI_normal` only exists on the cortical surface. Select *Space = mesh* for it; use `TI_max` (or `mTI_max`) for voxel analyses.

## Ask for help

If your problem is not here, ask on [GitHub Discussions](https://github.com/idossha/TI-Toolbox/discussions/categories/q-a) (Q&A); a confirmed toolbox bug then goes to [GitHub Issues](https://github.com/idossha/TI-Toolbox/issues). [Discord](https://discord.gg/KKdjJk8f) is there for quick questions. Include:

- your system and its version, and the TI-Toolbox version (**Help ▸ About**);
- the exact command or what you did in the app;
- the full text of the error, and the log that goes with it (see [Where are the logs](#where-are-the-logs)).

Remove session tokens and private project data before you share anything.
