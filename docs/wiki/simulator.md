---
layout: wiki
title: Simulator
permalink: /wiki/simulator/
---

The Simulator computes the temporal interference field of a montage on a subject's head, with the finite element method. Use it on a montage from your list, a [flex-search]({{ site.baseurl }}/wiki/flex-search/) or [ex-search]({{ site.baseurl }}/wiki/ex-search/) result, or electrodes you placed by hand; then measure the field with the [Analyzer]({{ site.baseurl }}/wiki/analyzer/).

## Run a simulation

1. Open the **Simulator** (⌘3). In a job row, choose the **Subject** and the **Source** (see [Montage sources](#montage-sources)).
2. For a saved montage, pick the **EEG net**, then the **Montage**; or press **New montage** to make one.
3. Set each channel's current on the row's second line. The electrodes, conductivity and output fields come from your defaults; change them for this job under its settings (see [Job settings](#job-settings)).
4. Press **Run simulation** (**Run N simulations** for several rows, one job each), and follow the job on [Jobs]({{ site.baseurl }}/wiki/jobs/).

A simulation assumes that the device delivers exactly the currents you set. The community site TI Stimulation has [protocols](https://www.tistimulation.com/docs/) for testing a stimulator's output and worksheets for a session with a participant.

## In the application

{% include figure.html src="/assets/imgs/v3/simulator-run-page.png" alt="The Simulator page: a job row on subject ernie with the net EEG10-10_UI_Jurak_2007 and the montage Thalamus, beside the Scene pane, which shows ernie's scalp from the left with the net's electrodes and the first pair in blue" caption="One row is one job, here ernie with a two-channel TI montage. The Scene pane draws the active row's electrodes on that subject's own head. The chips above it (E1+ FT7 · E1- P7) pick a channel; **Electrode names** and **Actual size** switch how the electrodes are drawn. The second pair is on the far side of the head." class="figure--wide" %}

- **Jobs**: one row per simulation, each with its own **Subject** and **Source**: `Montage`, `Flex result` or `Free-hand` (see [Montage Sources](#montage-sources)). Line 2 of a row lists its channels, each named by its two electrodes (`E1+ F3 · E1- F4`: channel k runs from electrode Ek+ to Ek-) with its own current field in mA. **Add job** adds a row; the copy button duplicates one.
- **TI or mTI**: not a control. It is read off the number of channels: 2 channels run standard TI, 4, 6, 8 … run mTI (see [How the Toolbox Detects mTI](#how-the-toolbox-detects-mti)).
- **Montages**: **New montage**, the pencil **Edit** on a Montage row, and **Manage montages**, which deletes saved montages and free-hand placements (see [Montage Sources](#montage-sources)). **New placement** opens the [free-hand placement editor]({{ site.baseurl }}/wiki/electrode-placement/).
- **Job settings**: electrodes, conductivity, output fields, the carrier-only control and output files, per job (see [Job settings](#job-settings)).
- **Scene pane**: shows what you last touched, marked by an accent tint and bar, on that job's own subject's head: a job (its row or any control in it, not its action buttons) with the electrodes its cells name and its channels, the **New montage** form with its net and channels, or the **New placement** form with its subject's head and positions. The pane draws the scalp and the electrodes, with no cortex, and the head hides electrodes round the back. Until the subject's head is ready the reference head stands in, and the line under the pane says so. Clicking a job while a form is open shows the job and keeps the form; clicking the form, or an electrode on the head, shows the form again; **Cancel** or **Save** returns to the job. **New montage**, **New placement** and **Edit** never discard an open draft.
- **Progress**: each job's progress and log are on [Jobs]({{ site.baseurl }}/wiki/jobs/).


## Montage sources {#montage-sources}

A job row's **Source** says where its electrodes come from:

<span id="1-montage-list"></span>

### Montage list

Named montages saved per EEG net. Pick the row's **EEG net**, then a **Montage**; the list shows only that net's montages.

- **Standard TI**: 2 channels (4 electrodes: E1+, E1-, E2+, E2-)
- **mTI**: an even number of 4 or more channels (8, 12, … electrodes)
- **New montage**: choose a net (it starts on the selected job's, if it has one), name the montage and fill its **Channels**: channel k is electrodes **Ek+** and **Ek-**. The Scene pane draws the form's net on the job's subject's head (a net that subject does not carry, such as a cap applied to another subject in [EEG caps]({{ site.baseurl }}/wiki/eeg-caps/), is reported as missing); clicking an electrode sets the highlighted slot, in the order E1+, E1-, E2+, E2- …, or the slot whose picker you last opened. Clicking a set electrode again clears it, an electrode already in one slot cannot be picked for another, and **Add 2 channels** extends the montage to mTI. With **Actual size** on, the set electrodes are drawn at the job's electrode size and the rest of the net stays pickable. Its polarity (TI or mTI) is shown, not chosen.
- **Edit**: the pencil on a Montage row opens that montage in the same editor, which can also delete it.
- **Manage montages**: delete saved montages (per net) and [free-hand placements]({{ site.baseurl }}/wiki/electrode-placement/) (per subject), one at a time or several at once. Existing simulation results are kept.

<span id="2-flex-mode"></span>

### Flex result

A finished [flex-search]({{ site.baseurl }}/wiki/flex-search/) run of the row's subject. Pick the **Flex run**, then its **Placement**:

- **Optimised (XYZ)**: the run's own free electrode positions, drawn on the subject's head.
- **An EEG net**: any of the subject's nets. The positions are mapped onto that net when you choose it (see [Electrode mapping]({{ site.baseurl }}/wiki/electrode-mapping/)).

The row starts with the run's own currents (its optimised current split when the ratio search ran), which you can edit. Flex-derived simulations keep a unique run ID in their folder name, while the table shows a short display name.

<span id="3-free-hand"></span>

### Free-hand

A placement you clicked onto the subject's scalp or typed in, saved per subject: pick the **Free-hand set**. **New placement** opens the [placement editor]({{ site.baseurl }}/wiki/electrode-placement/).

A free-hand placement belongs to the head model it was placed on: its coordinates are that subject's millimetres, and on another head they would land somewhere else on the scalp without any error. So a row only offers its own subject's placements, changing a row's subject clears its placement (a duplicated row too), and a plan step or an agent request that would run one placement on more than one subject is refused with *a free-hand placement belongs to one subject*. The same holds for a flex result's optimised (XYZ) positions. To simulate a similar placement on another subject, place it on that subject's head.

### Ex-search results and evaluated candidates

To simulate an [ex-search]({{ site.baseurl }}/wiki/ex-search/) result, open the run in **Results ▸ Evaluated candidates**, select a candidate and press **Use in Simulator**. This works for Ex and mEx runs as well as Flex runs. An Ex or mEx candidate arrives as a Montage row on its net with the candidate's currents; a Flex candidate arrives as a Flex row whose **Placement** can snap it to a net. Nothing runs until you press **Run simulation**.

### Available EEG nets {#available-eeg-nets}

Pre-processing places every EEG net in the image on the head model, so no manual registration step is needed; the same nets serve montages, flex-search electrode mapping and leadfield generation. A row lists the nets in the subject's `m2m_<id>/eeg_positions/`.

| Shipped by | Nets                                                                                                                                                    |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| TI-Toolbox | `GSN-HydroCel-128`, `GSN-HydroCel-185`, `GSN-HydroCel-256`, `BioSemi-64-10-10`, `BioSemi-128-A1`, `BioSemi-256-A1`                                      |
| SimNIBS    | `EEG10-10_UI_Jurak_2007`, `EEG10-10_Cutini_2011`, `EEG10-10_Neuroelectrics`, `EEG10-20_Okamoto_2004`, `EEG10-20_extended_SPM12`, `easycap_BC_TMS64_X21` |

To add a net to a head model that already exists, such as your own MNI cap, use the [EEG caps]({{ site.baseurl }}/wiki/eeg-caps/) panel instead of re-running pre-processing.


## Job settings

Open a job's settings with the row's settings button, or double-click the row. A new row starts from your defaults (see [Your defaults for new jobs](#your-defaults-for-new-jobs)); what you change here applies to that job only. **Reset to defaults** puts the job back on your defaults.

- **Electrodes**: **Shape** (Ellipse or Rectangle), **Dimensions** (width × height, mm) and **Gel thickness** (the saline layer between skin and the 2 mm rubber). Defaults: ellipse, 8 × 8 mm, 1 mm gel. The **?** beside **Electrodes** explains each, with a diagram and links to the SimNIBS electrode reference and Saturnino et al. 2015.
- **Conductivity**: the **Model** and, for the anisotropic models, its bounds (see [Conductivity and Anisotropy](#conductivity-and-anisotropy)). **Edit values…** overrides the per-tissue conductivities.
- **Output fields**: see [Output Fields](#output-fields) and [Carrier-only control](#carrier-only-control).
- **Output files**: **Write NIfTI volumes (one per field)** (off by default) also saves every output field as a 3-D NIfTI (see [Output Layout](#output-layout-and-cli)); **Also in MNI space**, its sub-option, writes their MNI-space copies and the T1 in MNI space; ticking it ticks **Write NIfTI volumes** too (MNI output is itself a NIfTI), and unticking **Write NIfTI volumes** unticks it. Without them the field mesh is the output: a voxel analysis or a group tool ([cluster permutation testing]({{ site.baseurl }}/wiki/cluster-permutation-testing/), [NIfTI group averaging]({{ site.baseurl }}/wiki/nifti-group-averaging/), [Nilearn visuals]({{ site.baseurl }}/wiki/nilearn-visuals/)) writes the NIfTI it reads when it first needs it (see [Fields computed on demand](#fields-computed-on-demand)). **Map fields to fsaverage** (off by default in the app; `map_to_fsavg` defaults to `True` in Python) projects the fields to fsaverage5 after simulation, for TI and mTI alike. The result is `fsaverage/sub-<id>_sim-<sim>_space-fsaverage5_fields.msh` in the simulation folder, a surface mesh you can open in the Viewer or Gmsh (see [Extensions]({{ site.baseurl }}/wiki/extension/)).

### Your defaults for new jobs

**Settings ▸ Simulator** holds the settings a new job starts with: the same controls as **Job settings**, with the same rules (carrier-only keeps only the carrier fields; **Also in MNI space** ticks **Write NIfTI volumes**). Changes apply at once (there is nothing to save) and are kept on this computer across restarts. A job without settings of its own follows them; a job you changed in its **Job settings** keeps its own values, as do jobs already queued or run. **Restore factory defaults** returns to the app's defaults listed above (ellipse, 8 × 8 mm, 1 mm gel, isotropic, `TI_max`, `hf_peak` and `hf_rms`, no NIfTIs, no fsaverage mapping). Agents that leave a field out get the app's defaults, not these; scripts get the config class's own defaults (see [Scripting]({{ site.baseurl }}/wiki/notebooks/#example-workflow)).


## TI and mTI {#simulation-modes}

### Unipolar mode {#unipolar-mode}

Standard two-channel TI: four electrodes (E1+ and E1-, E2+ and E2-), whose two channels run at slightly different frequencies to produce the envelope. You set one current per channel; each channel has an active and a return electrode. It uses the unipolar (TI) montages.

### Multipolar mode (mTI) {#multipolar-mode-mti}

Multipolar temporal interference (mTI) uses 8 or more electrodes: 4 or more channels (electrode pairs), beating in pairs at a common difference frequency, and the pairs' phase-aligned beats combine into one modulation envelope (Botzanowski et al. 2025). Channels and beating pairs are explained under [Quantities of Interest on the Field definitions page]({{ site.baseurl }}/wiki/field-definitions/#quantities-of-interest).

{% include figure.html src="/assets/imgs/mti/uti_mti_albantakis2026.png" alt="Unipolar vs multipolar TI: montage, peak HF field, and AM field" caption="Two channels at 8 mA each (top) against four channels at 5 mA each (bottom), aimed at the same deep target; left to right, the montage, the peak carrier field and the envelope. The multipolar montage gives up some intensity in the target (mean 1.00 against 1.45 V/m) for a more focal envelope (focality 1.40 against 1.17) at a lower current per channel. Adapted from [Albantakis and Tononi 2026](https://doi.org/10.1176/appi.ajp.20250873)." class="figure--paper" width="700" %}

An mTI montage has any even number of channels from 4 to 12 (8 to 24 electrodes), with one current per channel. It is for distributed stimulation, field steering and more complex targets, and uses the multipolar (mTI) montages.

For the envelope field math behind these quantities see [Envelope Math and Critical Values]({{ site.baseurl }}/wiki/field-definitions/#envelope-math-and-critical-values) on the Field definitions page.

#### How the toolbox detects mTI {#how-the-toolbox-detects-mti}

TI vs. mTI is not a setting: it is read off how many channels (electrode pairs) a montage has.

- **2 channels**: standard TI
- **4, 6, 8, 10 or 12 channels**: mTI (at most 12 channels, 24 electrodes)
- **A single channel or an odd number of channels** is rejected: every channel needs a beating partner. The error reads "Expected an even number of electrode pairs, at least 2 (2 = TI, 4 or more = mTI)".

Saved montages are kept per EEG net, with TI and mTI montages listed separately.

{% include figure.html src="/assets/imgs/simulator/multipolar.png" alt="An EEG cap diagram with eight ringed electrodes in four colours, one per channel" caption="A multipolar montage: 8 electrodes forming 4 channels in 2 beating pairs." class="figure--paper" width="480" %}

#### Channels and beating pairs

The assignment is always positional: each two consecutive electrodes in the montage compose a channel, and each two consecutive channels form a beating pair. For an 8-electrode montage that means channels 1 & 2 (E1±, E2±) are the first beating pair and channels 3 & 4 (E3±, E4±) the second — there is no wiring choice to make. On disk the mTI channel files are lettered (`TDCS_A` is channel 1, `TDCS_B` channel 2, …).

The carrier fields `hf_peak`/`hf_rms`/`hf_power_density` include every channel field, each on its own (no two channels share a frequency). Their math lives under [Carrier fields on the Field definitions page]({{ site.baseurl }}/wiki/field-definitions/#safety-metrics).



## Output fields {#output-fields}

The **Output fields** in a job's settings choose which volume-mesh fields are computed and written into the simulation's field mesh, for TI and mTI alike: `TI_max`, `hf_peak` and `hf_rms` (ticked by default), `TI_avg`, `TI_mix` and `hf_power_density`. `TI_mix` is defined for two-channel TI only: it cannot be ticked for an mTI job, and a script that asks for it with an mTI montage is refused. A simulation that saves `TI_mix` also writes `TI_mix_normal` on its central surface ([Square-law mixing]({{ site.baseurl }}/wiki/field-definitions/#mixing-ti)). At least one must be ticked ("Select at least one output field."). From Python the same choice is `SimulationConfig.output_fields`; left out (`None`), it is `["TI_max", "hf_peak", "hf_rms"]`, or `["hf_peak", "hf_rms"]` for a [carrier-only control](#carrier-only-control). `hf_peak` and `hf_rms` are what an analysis's carrier metrics read.

### Fields computed on demand

A field left unticked is not lost: when an analysis needs it (the **Field** you pick, or `hf_peak` and `hf_rms` for the carrier metrics), or a voxel analysis or group tool needs a NIfTI the simulation did not write, the job computes it from the simulation's channel meshes in `high_Frequency/mesh/`, with the same calculation the Simulator uses, saves it into the simulation (the field mesh and its central surface, or the NIfTI in `TI/niftis/`), and says so in one line in the job's output, for example:

```
hf_peak and hf_rms were not saved for L_Insula; computing them from the channel fields and saving them to L_Insula_TI.msh.
```

The next step finds it saved. A simulation that wrote NIfTIs (**Write NIfTI volumes**) gets the new field's NIfTIs too, in the spaces it wrote, so its NIfTIs stay one per mesh field; one that did not gets only the NIfTIs a voxel step reads. Everything is written to a hidden staging folder and moved into place, the field mesh last, so a job stopped midway leaves nothing half-written. Two exceptions, which refuse the job before it runs and say why: `hf_power_density` needs the conductivity of the original solve, which is not kept, so tick it before the run; and a carrier-only control has no `TI_max` or `TI_avg`. A simulation whose `high_Frequency/mesh/` channel meshes were deleted can no longer produce anything it did not save; NIfTIs it did save are still analysed.

## Carrier-only control (ΔF = 0) {#carrier-only-control}

A carrier-only control drives the two channels of a TI montage at the **same** frequency and in phase (e.g. 15,000 / 15,000 Hz instead of 15,000 / 15,010 Hz), so there is no interference beat. Use it for carrier-only or sham-style control conditions: the tissue receives the kHz carriers without an envelope.

Without a beat the two channel fields add coherently into one fixed field, so the carrier fields become $$\mathrm{hf\_peak} = \lVert \mathbf{E}_1 + \mathbf{E}_2 \rVert$$ and $$\mathrm{hf\_rms} = \lVert \mathbf{E}_1 + \mathbf{E}_2 \rVert / \sqrt{2}$$ (and `hf_power_density` is computed from $$\mathbf{E}_1 + \mathbf{E}_2$$) rather than the TI worst case $$\max(\lVert \mathbf{E}_1 + \mathbf{E}_2 \rVert, \lVert \mathbf{E}_1 - \mathbf{E}_2 \rVert)$$ (Cassarà et al. 2025, _Bioelectromagnetics_: Part I 46(2), e22542; Part II 46(1), e22536). The envelope fields `TI_max`, `TI_avg` and `TI_normal` are undefined and are not computed. The derivation and a worked example are under [Carrier-only controls on the Field definitions page]({{ site.baseurl }}/wiki/field-definitions/#carrier-only-controls).

- **In the application**: open a job's settings (the row's **Job settings** button) and tick **Carrier-only control (ΔF = 0, coherent carriers)** under _Output fields_. `hf_peak` and `hf_rms` are selected (`hf_power_density` may be ticked too), and `TI_max`/`TI_avg` are disabled while it is on. The checkbox is disabled for mTI (4 or more channels) montages; an mTI row seeded from a carrier-only job runs as ordinary mTI.
- **From Python or a JSON config**:

```python
from tit.sim import SimulationConfig, run_simulation

cfg = SimulationConfig(
    subject_id="101",
    montages=montages,              # two-channel TI montages only
    intensities=[1.0, 1.0],
    carrier_only=True,
    output_fields=["hf_peak", "hf_rms"],
)
run_simulation(cfg)
```

`SimulationConfig` rejects `carrier_only=True` with any envelope output field or with an mTI montage, and `POST /api/validate/sim` reports the same errors. The run records `carrier_only` and `output_fields` in `documentation/config.json`, so a result says how it was computed.


## Conductivity and anisotropy {#conductivity-and-anisotropy}

**Conductivity ▸ Model** in a job's settings (`conductivity` on `SimulationConfig`) selects one of four tissue conductivity models:

| Model             | Code     | What it is                                              |
| ----------------- | -------- | ------------------------------------------------------- |
| Scalar            | `scalar` | Isotropic, piecewise-constant (default)                 |
| Volume normalized | `vn`     | Normalized tensors scaled by tissue conductivity        |
| Direct            | `dir`    | Direct linear rescaling of diffusion tensor eigenvalues |
| Mean conductivity | `mc`     | Isotropic but spatially varying, from tensor volumes    |

`scalar` needs nothing and is what runs without DTI data; the other three need the subject's DTI tensor.

[Tissue conductivity]({{ site.baseurl }}/wiki/tissue-conductivity/) lists the default value of each tissue beside published ones.

The anisotropic models account for fiber orientation, giving more realistic modeling of white matter tracts. Two bounds apply to them, shown in the job's settings once an anisotropic model is chosen: **Max ratio** (`aniso_maxratio`, default 10, maximum ratio between eigenvalues) and **Max conductivity** (`aniso_maxcond`, default 2 S/m).

### DTI data preparation {#dti-data-preparation}

The TI-Toolbox provides integrated DTI processing: QSIPrep preprocesses the diffusion data and the DTI step fits the tensor with DIPY and writes it in the format SimNIBS reads. For anisotropic simulation, the following file must exist in the m2m directory:

```
derivatives/SimNIBS/sub-{id}/m2m_{id}/
└── DTI_coregT1_tensor.nii.gz    # 4D tensor (X, Y, Z, 6)
```

For complete DTI processing instructions, see the [Diffusion Processing]({{ site.baseurl }}/wiki/diffusion-processing/) documentation; for the underlying theory, see the [SimNIBS dwi2cond documentation](https://simnibs.github.io/simnibs/build/html/documentation/command_line/dwi2cond.html).

{% include figure.html src="/assets/imgs/simulator/dti_CC.png" alt="The brain cut in the midline with conductivity eigenvectors drawn as short lines, and a close-up of the corpus callosum" caption="Corpus callosum: the eigenvectors that scale conductivity follow its fibres across the midline." %}

## Output layout and CLI {#output-layout-and-cli}

```
derivatives/SimNIBS/sub-{ID}/Simulations/{montage}/
├── documentation/config.json            # provenance snapshot used by the report
├── high_Frequency/
│   ├── mesh/{sid}_TDCS_{k}_{cond}.msh, *_el_currents.geo   # each channel's SimNIBS field
│   ├── analysis/fields_summary.txt
│   └── niftis/                           # only with Write NIfTI volumes
├── TI/                                   # standard TI (2 channels)
│   ├── mesh/{montage}_TI.msh             # TI_max / TI_avg / hf_peak / hf_rms / hf_power_density (selected)
│   ├── mesh/surfaces/{montage}_TI_central.msh   # cortical surface: every field above + TI_normal
│   ├── niftis/                           # only with Write NIfTI volumes, or written on demand
│   └── montage_imgs/{montage}_highlighted_visualization.png
├── mTI/                                  # multipolar TI (4+ channels), instead of TI/
│   ├── mesh/{montage}_mTI.msh            # mTI_max in place of TI_max
│   ├── mesh/surfaces/{montage}_mTI_central.msh
│   ├── niftis/                           # as TI/niftis/
│   └── montage_imgs/                     # combined_montage_visualization.png
├── fsaverage/                            # only with Map fields to fsaverage
└── Analyses/                             # what the Analyzer writes
```

The field mesh `{montage}_TI.msh` (`{montage}_mTI.msh`) holds every saved field over every head tissue (tags 1–99 and 1001–1099: brain, CSF, skull, scalp and the rest), with the electrodes and gel removed. Its central surface `surfaces/{montage}_TI_central.msh` is the subject's cortical (central) surface, left then right hemisphere, with every saved field and `TI_normal` as node data; mesh analyses read it. With **Write NIfTI volumes (one per field)** (`map_to_vol`), every field of the field mesh is also written as one 3-D NIfTI for all of those head tissues and for their grey- and white-matter parts, `{mesh}_subject_{field}.nii.gz` (for example `grey_{montage}_TI_subject_hf_peak.nii.gz`), and each channel's `magnE` to `high_Frequency/niftis/`; the run fails if the NIfTIs are not exactly the mesh's fields. **Also in MNI space** (`map_to_mni`, which turns `map_to_vol` on) adds `{mesh}_MNI_MNI_{field}.nii.gz` and the T1 in MNI space. ROI inputs elsewhere in the toolbox accept either space, with automatic transformation between them.

The app runs each job as `simnibs_python -m tit.sim config.json` in the container; the same command works from a shell (see [Scripting]({{ site.baseurl }}/wiki/notebooks/#example-workflow) for the `SimulationConfig` fields).

## Report generation

Every simulated montage writes a simulation report, from the app, `run_simulation()` or a JSON config alike: the grey-matter envelope (voxelised from the field mesh when the run wrote no NIfTI; nothing extra is kept) and where its hot spot is, the montage on the EEG cap with its dose (on nets with a cap diagram; see [Montage Visualizer]({{ site.baseurl }}/wiki/montage_visualizer/)), and the envelope in three planes. Rebuild one without re-simulating with `simnibs_python -m tit.reporting.generators.simulation <project> <subject> <simulation>`. See [Reports]({{ site.baseurl }}/wiki/reports/).

## References

- Albantakis, L. and Tononi, G. (2026). Precision neuromodulation in psychiatry: focus on temporal interference stimulation. _American Journal of Psychiatry_. [doi:10.1176/appi.ajp.20250873](https://doi.org/10.1176/appi.ajp.20250873)
- Botzanowski, B. et al. (2025). Focal control of non-invasive deep brain stimulation using multipolar temporal interference. _Bioelectronic Medicine_ 11(1):7.
- Cassarà, A. M. et al. (2025). _Bioelectromagnetics_: Part I 46(2), e22542; Part II 46(1), e22536.
