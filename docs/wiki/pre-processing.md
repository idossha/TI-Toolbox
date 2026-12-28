---
layout: wiki
title: Pre-processing
permalink: /wiki/pre-processing/
---

Pre-processing turns a subject's MRI into the head model that every simulation and search needs. You run it once per subject, before anything else.

## Run it

1. Put the subject's scans under `sourcedata/sub-<id>/` (see [Put the scans in place](#required-input-data-structure)). The subject then appears in the table as *not converted*; there is no "Add subject" button.
2. On **Pre-processing**, tick the subjects, then the stages you need. Every subject needs **Convert DICOM to NIfTI** (it also copies a NIfTI from `sourcedata/` into place; only a scan you put in `sub-<id>/anat/` yourself skips it) and **SimNIBS charm**; the other stages are optional.
3. Review the plan. It shows how the stages depend on each other and which outputs already exist; for those, choose whether to skip them or replace and rerun.
4. Press **Run preprocessing** (**Queue N jobs** for several subjects), and follow the jobs on [Jobs]({{ site.baseurl }}/wiki/jobs/): live progress, logs, cancelling and failures. The [Overview]({{ site.baseurl }}/wiki/overview/) shows which outputs each subject has.

{% include figure.html src="/assets/imgs/v3/preprocessing-page.png" alt="The Pre-processing page: a table of subjects with the outputs each has and ernie ticked, the structural and diffusion stages, Tractography among them, as checkboxes below, and an idle terminal beside them" caption="The subjects and what each already has on top, the structural and diffusion stages below. Each (i) explains its stage: what it reads, runs and writes." width="640" %}

<details markdown="1">
<summary>In a script</summary>

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(
    ["101", "102"],              # one after the other
    convert_dicom=True,
    create_m2m=True,             # charm, then subject_atlas
    run_fastsurfer=True,
    skip_existing_outputs=True,  # or replace_existing_outputs=True
)
```

Every stage is off until you turn it on. The others are `run_freesurfer`, `run_tissue_analysis`, `run_qsiprep`, `extract_dti` and `run_qsirecon`. [Tractography]({{ site.baseurl }}/wiki/tractography/#from-a-script) has its own functions. Without a choice to skip or replace, a stage whose output exists stops the run.

The app runs the same steps as `simnibs_python -m tit.pre config.json`. The [scripting guide]({{ site.baseurl }}/wiki/notebooks/#example-workflow) continues from here to a simulation and its analysis.

</details>

## The stages

CHARM creates the head model required for simulations. Reconstruction, segmentation and diffusion processing are optional, depending on the outputs your workflow needs. Independent stages run side by side when their dependencies and the job scheduler's resource budget allow.

- **Convert DICOM to NIfTI**, or use a NIfTI you already have. Everything else starts here.
- **SimNIBS charm** builds the head model, then `subject_atlas` writes the subject's atlas. The [Tissue analyzer]({{ site.baseurl }}/wiki/tissue-analyzer/) runs on that head model.
- **FastSurfer segmentation**, or the optional **FreeSurfer** reconstruction, gives finer regions. FastSurfer reads the converted T1 and runs beside charm. See [FastSurfer and FreeSurfer]({{ site.baseurl }}/wiki/fastsurfer/).
- **QSIPrep** preprocesses a diffusion scan in its own container. **Extract DTI tensor** fits the conductivity tensor from its output with DIPY, and also needs the CHARM head model. See [QSIPrep]({{ site.baseurl }}/wiki/diffusion-processing/).
- **Tractography** tracks the whole brain from QSIPrep's output and the head model, and builds the network between atlas regions that the optimizers can target, the Analyzer can measure and the 3D visual exporter can draw. See [Tractography]({{ site.baseurl }}/wiki/tractography/).
- We also offer **QSIRecon**, for those who need other reconstructions of their diffusion data, such as NODDI, scalar maps or connectivity. See [QSIRecon]({{ site.baseurl }}/wiki/diffusion-processing/#stage-3-optional-qsirecon).

<div class="flow" role="group" aria-label="What the stages make, and from what">
<div class="flow__part">
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/nifti.webp" alt="Sagittal slice of the converted T1-weighted NIfTI" caption="The converted T1 NIfTI." class="to-right to-below" %}
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/charm.webp" alt="CHARM head mesh with translucent scalp and skull" caption="The CHARM head model." class="to-below" %}
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/fastsurfer.webp" alt="FastSurfer DKT parcellation over a coronal T1 slice" caption="FastSurfer's DKT regions." %}
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/atlas.webp" alt="Subject atlas outlined on an axial T1 slice" caption="The subject's atlas, from the head model." %}
</div>
<div class="flow__part">
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/qsiprep.webp" alt="QSIPrep preprocessed DWI reference (b0) slice" caption="QSIPrep's diffusion reference (b0)." class="to-right to-below" %}
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/dti.webp" alt="Direction-coloured FA map of the DTI tensor with principal-direction lines on an axial slice" caption="The DTI tensor, coloured by direction." %}
{% include figure.html src="/assets/imgs/v3/preprocess-workflow/tractography.webp" alt="A see-through brain from behind, with streamlines from both thalami up and back into the cortex, coloured by direction" caption="Tractography, here from the thalami to the posterior cortex." %}
</div>
</div>

<details markdown="1">
<summary>Files it writes</summary>

| Stage | Where, in the project |
|---|---|
| **Convert DICOM to NIfTI** | `sub-<id>/anat/`, `dwi/` and `fmap/`, under the names in [Folder layout](#bids-format-requirements) |
| **SimNIBS charm** | The head model, `derivatives/SimNIBS/sub-<id>/m2m_<id>/`: the mesh `<id>.msh`, the T1 `T1.nii.gz`, the tissues `final_tissues.nii.gz`, the labels `segmentation/labeling.nii.gz`, the surface atlases `segmentation/lh.<id>_DK40.annot` (also `rh`, `a2009s` and `HCP_MMP1`) and the EEG caps in `eeg_positions/`. charm's own report is copied to `derivatives/ti-toolbox/reports/sub-<id>/charm_report.html` |
| **FastSurfer**, **FreeSurfer** | `derivatives/fastsurfer/sub-<id>/` and `derivatives/freesurfer/sub-<id>/` ([files]({{ site.baseurl }}/wiki/fastsurfer/)) |
| **Tissue analyzer** | `derivatives/ti-toolbox/tissue_analysis/sub-<id>/` ([files]({{ site.baseurl }}/wiki/tissue-analyzer/#what-you-get)) |
| **QSIPrep**, **QSIRecon** | `derivatives/qsiprep/sub-<id>/` and `derivatives/qsirecon/` |
| **Extract DTI tensor** | `DTI_coregT1_tensor.nii.gz` and `DTI_coregT1_qc.json`, in the head model folder |
| **Tractography** | `derivatives/SimNIBS/sub-<id>/tractography/` ([files]({{ site.baseurl }}/wiki/tractography/#what-you-get)) |

Each subject's logs are in `derivatives/ti-toolbox/logs/sub-<id>/`.

</details>

## Put the scans in place {#required-input-data-structure}

### Folder layout {#bids-format-requirements}

The toolbox expects the raw scans in a BIDS (Brain Imaging Data Structure) source tree:

```
project_root/
└── sourcedata/
    └── sub-{subject_id}/
        ├── T1w/                # T1-weighted scan (→ anat/sub-{id}_T1w.nii.gz)
        │   └── dicom/          # Raw T1w DICOM files
        ├── T2w/                # Optional, same layout (→ anat/sub-{id}_T2w.nii.gz)
        ├── ct/                 # Optional CT (→ anat/sub-{id}_ct.nii.gz, a local non-BIDS extension)
        ├── dwi/                # Optional diffusion DICOMs (→ dwi/sub-{id}_dwi.nii.gz + .bval/.bvec/.json)
        └── fmap/               # Optional short reverse phase-encoding scan for the DWI, e.g. PA
                                #   (→ fmap/sub-{id}_dir-PA_epi.nii.gz + .json, + .bval/.bvec if written)
```

Each modality folder is searched recursively, so DICOM files placed directly in `T1w/` also work; the `dicom/` subfolder is the recommended layout. Each arrow (→) names the converted file, which lands under the project's `sub-{id}/` folder, outside `sourcedata/`.

<details markdown="1">
<summary>Diffusion scans with reverse phase encoding</summary>

Put the main DWI series (e.g. AP) in `dwi/dicom/` and the short reverse phase-encoding scan (b=0 volumes, or a few b=0 and b>0 volumes; e.g. PA) in `fmap/dicom/`. Conversion writes it as the BIDS "pepolar" fieldmap that [QSIPrep documents](https://qsiprep.readthedocs.io/en/latest/usage.html#siemens-reverse-phase-encoded-field-maps) for this case, and its JSON sidecar gets an `IntendedFor` naming the DWI (`"dwi/sub-{id}_dwi.nii.gz"`, relative to the subject folder, because QSIPrep does not read BIDS URIs there). The `dir-` label is the direction the phase encoding travels in the image (`AP`, `PA`, `LR`, `RL`, `SI` or `IS`), worked out from the sidecar's `PhaseEncodingDirection` and the image orientation; if either is missing, the file is left unnamed and the log says what to add. A fieldmap series that holds both polarities, such as GE's `epi_pepolar` sequence, is split by dcm2niix and each half is named by its own direction (`dir-AP` and `dir-PA`).

If instead you acquired the full diffusion series twice with opposite phase encoding, put both in `dwi/dicom/`: they are written as `dwi/sub-{id}_dir-AP_dwi.nii.gz` and `dwi/sub-{id}_dir-PA_dwi.nii.gz`, which QSIPrep pairs for TOPUP. A short reverse phase-encoding scan does not belong in `dwi/`: QSIPrep would preprocess it as a diffusion run and combine it with the main one.

</details>

### Supported input formats

A T1-weighted scan is required; a T2-weighted scan is recommended.

Each `sourcedata/` modality folder may hold:

- **DICOM files**, recognised by a `.dcm` or `.dicom` extension or, without one (Siemens `.IMA`,
  extensionless exports), by the marker inside the file.
- **Compressed DICOM archives** (`.zip`, `.tar`, `.tar.gz`, `.tgz`), each extracted to
  `extracted_archives/` beside it.
- **NIfTI files** (`.nii`, `.nii.gz`), copied to the converted name (a `.nii` is gzipped). If the
  folder also holds DICOMs, the DICOMs are converted and the NIfTI is ignored.

If a scan cannot be converted, the job stops and names its folder. A modality folder that holds only
other files (notes, say) is skipped with a line in the log, unless no modality folder holds a scan:
then the job stops too and names that folder.

### Where your scans may live

A NIfTI that already has its BIDS name needs no `sourcedata/` copy and no conversion. Put it in the
subject folder or in a session folder:

```
sub-{id}/anat/sub-{id}_T1w.nii.gz
sub-{id}/ses-01/anat/sub-{id}_ses-01_acq-mprage_run-1_T1w.nii.gz
sub-{id}/ses-01/dwi/sub-{id}_ses-01_dwi.nii.gz      # + .bval, .bvec, .json
sub-{id}/ses-01/fmap/sub-{id}_ses-01_dir-PA_epi.nii.gz
```

A scan is recognised by its folder and the end of its name, the same ones conversion writes:
`_T1w`, `_T2w` and `_ct` in `anat/`, `_dwi` in `dwi/` and `_epi` in `fmap/`, with either NIfTI
extension. Before the suffix, any of `ses-`, `acq-`, `run-` and the other BIDS entities may appear,
with letters and digits as labels. FLAIR is never used as a T2w. Files under `derivatives/`
and `sourcedata/`, hidden files and `._*` copies are not scans. A `.bval`, `.bvec` or `.json` may sit
beside the image or higher up (session, subject or project level); the nearest one is used.

The pipeline finds its T1w, T2w, diffusion and fieldmap inputs with
[pybids](https://github.com/bids-standard/pybids), the library fMRIPrep and QSIPrep read theirs
with. Session folders, `acq-`/`run-` names and a sidecar placed higher up need v3.2.0 or later, the
first version that uses it.

**When a subject has several candidates.** The plain `sub-{id}/anat/sub-{id}_T1w` is used without
asking, `.nii.gz` before `.nii`. Otherwise, with more than one T1w or T2w, nothing runs and the
error lists the candidates: in the app, **Input scans** shows one choice per scan type (for example
`ses-01 · acq-mprage`) and **Run** waits for it. QSIPrep receives the same choice.

**What Skip and Replace do.** *Skip* leaves every existing output alone. *Replace* first lists every
file and folder it will delete, then asks you to confirm; the deletion is permanent and the job log
names each path. Files you added inside a head model folder (`ROIs/`, `masks/`) are listed too. For
conversion, a modality's old file is replaced only after the new one has been written; if the source
cannot be converted, the old file stays and the stage stops with an error naming it. Raw scans that
have no `sourcedata/` files for their modality are never deleted, listed for deletion or overwritten,
whichever you choose; the dialog shows them under **Kept**.

<details markdown="1">
<summary>In a script: choose between several scans</summary>

Pass `bids_filters`, the shape of fMRIPrep's `--bids-filter-file`:

```python
from tit import get_path_manager
from tit.pre import run_pipeline

get_path_manager("/mnt/my_project")  # your project path inside the container
run_pipeline(
    ["101"],
    create_m2m=True,
    bids_filters={"t1w": {"session": "01", "acquisition": "mprage"}},
)
```

Keys are `t1w`, `t2w`, `dwi` and `fmap`; an entity takes a label, an integer, a list of them, or
`None` for "must be absent". One filter applies to every subject of the run, and a filter that matches
nothing for a subject stops the run with the files that subject has.

</details>

## Head models and atlas alignment

The pipeline runs `subject_atlas` after CHARM to generate
atlas annotations. Head models are stored in `derivatives/SimNIBS/sub-<id>/m2m_<id>/`.

MNI/template and volume-atlas targets depend on the head model's transforms and registration
quality. If CHARM reports cropped anatomy or poor registration, inspect the input coverage before
using those targets. CHARM supplies whole-thalamus, whole-hippocampus and whole-amygdala labels;
finer subregions come from [FreeSurfer]({{ site.baseurl }}/wiki/fastsurfer/#freesurfer-reconstruction-and-subregions).

## Pre-processing settings

Open **Settings ▸ Pre-processing** for user-wide defaults. Changes apply to new jobs across
projects, not work already running. Edits to the thread, memory, FreeSurfer and CHARM controls are
a draft until you press **Save pre-processing preferences**. Automatic thread allocation follows
the [CPU limit]({{ site.baseurl }}/wiki/jobs/#how-many-cpus-jobs-may-use). Each control shows the available capacity; container limits and the job
scheduler still constrain execution.

{% include figure.html src="/assets/imgs/v3/settings-preprocessing.png" alt="Settings, Pre-processing tab: FastSurfer, FreeSurfer, SimNIBS CHARM and QSIPrep sections with thread controls" caption="**Settings ▸ Pre-processing**: each tool has its own thread controls." class="figure--wide" %}

- **FastSurfer / FreeSurfer:** thread controls, Apple GPU enablement and FreeSurfer operations.
  See the [surfer guide]({{ site.baseurl }}/wiki/fastsurfer/) for setup and permissions.
- **QSIPrep / QSIRecon:** CPU threads, OpenMP threads and memory limits. **Configure QSIPrep**
  and **Configure QSIRecon** open the same saved processing choices as the run page; saving either
  dialog remembers them across projects. The [diffusion guide]({{ site.baseurl }}/wiki/diffusion-processing/#stage-1-qsiprep) gives the defaults and
  what each choice does.
- **SimNIBS CHARM:** threads and an Advanced section for anatomical denoising, final segmentation
  resolution and scalp triangle size. Default values follow the installed settings. Scalp triangle
  size controls the scalp surface, not every volume element. Resolution changes affect the head
  model and computation time; configure them before generating a new model.

See the [CHARM configuration reference](https://simnibs.github.io/simnibs/build/html/documentation/command_line/charm.html)
for the upstream options.
