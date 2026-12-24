---
layout: wiki
title: Simulator
permalink: /wiki/simulator/
---

The Simulator computes the temporal interference field of a montage on a subject's head, with the finite element method. Use it on a montage from your list, a [flex-search]({{ site.baseurl }}/wiki/flex-search/) or [ex-search]({{ site.baseurl }}/wiki/ex-search/) result, or electrodes you placed by hand; then measure the field with the [Analyzer]({{ site.baseurl }}/wiki/analyzer/).

## Run a simulation

1. Open the **Simulator** (⌘3). Each row is one job. Choose its **Subject** and its **Source** (see [Montage sources](#montage-sources)).
2. For a saved montage, pick the **EEG net**, then the **Montage**. To make one, press **New montage**.
3. Set each channel's current, in mA, on the row's second line. Electrodes, conductivity and output fields come from your defaults; change them for this job in its [settings](#job-settings).
4. Press **Run simulation** and follow it on [Jobs]({{ site.baseurl }}/wiki/jobs/). To run several, press **Add job** for each, or duplicate a row with its copy button.

{% include figure.html src="/assets/imgs/v3/simulator-run-page.png" alt="The Simulator page: a job row on subject ernie with the net EEG10-10_UI_Jurak_2007 and the montage Thalamus, beside the Scene pane, which shows ernie's scalp from the left with the net's electrodes and the first pair in blue" caption="One row is one job, here ernie with a two-channel TI montage. The Scene pane draws the active row's electrodes on that subject's own head. The chips above it (E1+ FT7 · E1- P7) pick a channel; **Electrode names** and **Actual size** switch how the electrodes are drawn. The second pair is on the far side of the head." class="figure--wide" %}

### The Scene pane {#scene-pane}

The pane shows whatever you last touched, marked by a colored bar: a job with its electrodes and channels, or an open **New montage** or **New placement** form. It draws the scalp and electrodes without the cortex, and the head hides electrodes on its far side. Until the subject's head is ready, a reference head stands in, and the line under the pane says so.

Clicking a job while a form is open shows the job and keeps your draft. Click the form to return to it.

### Your device's output {#device-output}

A simulation assumes that your device delivers exactly the currents you set. The community site TI Stimulation has [protocols](https://www.tistimulation.com/docs/) for testing a stimulator's output and worksheets for a session with a participant.

## Montage sources {#montage-sources}

| Source | Where the electrodes come from | What to pick |
|---|---|---|
| **Montage** | A named montage you saved for an EEG net | The net, then the montage |
| **Flex result** | A finished [flex-search]({{ site.baseurl }}/wiki/flex-search/) of this subject | The run, then its **Placement**: the optimized positions, or an EEG net to [map them onto]({{ site.baseurl }}/wiki/electrode-mapping/) |
| **Free-hand** | Positions you [placed on this subject's scalp]({{ site.baseurl }}/wiki/electrode-placement/) | The saved set |

### Montage list

Montages are saved per EEG net, and the list shows only those for the net you picked.

- **New montage**: choose a net, name the montage, and click electrodes on the head in channel order: E1+, E1-, E2+, E2-. Channel k runs from electrode Ek+ to Ek-. Click a set electrode again to clear it; each electrode can be used once. **Add 2 channels** extends the montage to mTI.
- **Edit**: the pencil on a row opens its montage in the same editor, where you can also delete it.
- **Manage montages**: delete saved montages and free-hand placements, one or several at a time. Finished simulations are kept.

With **Actual size** on, the electrodes you set are drawn at the job's electrode size.

### Flex result

**Placement** decides which positions are simulated:

- **Optimised (XYZ)**: the run's own free positions, drawn on the subject's head.
- **An EEG net**: the nearest sites of a real net, mapped when you choose it (see [Electrode mapping]({{ site.baseurl }}/wiki/electrode-mapping/)).

The row starts with the run's own currents, including its optimized split if the ratio search ran. You can edit them.

### Free-hand

**New placement** opens the [placement editor]({{ site.baseurl }}/wiki/electrode-placement/), where you click positions on the scalp or type them in. Placements belong to one subject, so changing a row's subject clears its placement.

### From a search's candidates {#ex-search-results-and-evaluated-candidates}

To simulate an [ex-search]({{ site.baseurl }}/wiki/ex-search/) result, or any other montage a search tried, open the run in **Results ▸ Evaluated candidates**, select one and press **Use in Simulator**. An ex-search candidate arrives as a Montage row with its currents filled in; a flex-search candidate arrives as a Flex row, whose **Placement** can move it to a net. Nothing runs until you press **Run simulation**.

### Available EEG nets {#available-eeg-nets}

Pre-processing places every shipped EEG net on the head, so you don't need to register one yourself. A row lists the nets in the subject's `m2m_<id>/eeg_positions/`. [EEG caps]({{ site.baseurl }}/wiki/eeg-caps/) lists them and shows how to add your own.

## Job settings

Open a job's settings with the button on its row, or double-click the row. What you change applies to that job only; **Reset to defaults** undoes it.

| Setting | Default | What it does |
|---|---|---|
| **Electrodes** | Ellipse, 8 × 8 mm, 1 mm gel | Shape (ellipse or rectangle), width × height, and the gel layer between the skin and the 2 mm rubber |
| **Conductivity** | Scalar | How tissue conducts (see [Conductivity](#conductivity-and-anisotropy)) |
| **Output fields** | `TI_max`, `hf_peak`, `hf_rms` | Which fields are saved (see [Output fields](#output-fields)) |
| **Write NIfTI volumes** | Off | Also saves each field as a 3D image, and **Also in MNI space** adds MNI copies |
| **Map fields to fsaverage** | Off | Also saves the fields on a surface shared by all subjects (see [below](#fsaverage-mapping)) |

Without NIfTI volumes, the field mesh is the output. A voxel analysis or a group tool writes the NIfTI it needs when it first needs it (see [Fields computed on demand](#fields-computed-on-demand)).

### Your defaults for new jobs

**Settings ▸ Simulator** holds the settings a new job starts with. Changes apply at once and stay on this computer. Jobs you changed yourself, and jobs already queued or run, keep their own values. **Restore factory defaults** returns to the table above. Scripts don't use these defaults; they have [their own]({{ site.baseurl }}/wiki/notebooks/#example-workflow).

## TI and mTI {#simulation-modes}

**Standard TI** uses two channels, so four electrodes. **Multipolar TI (mTI)** uses four or more channels, whose beating pairs combine into one envelope (Botzanowski et al. 2025). Use it for distributed stimulation, field steering and more complex targets. [Field definitions]({{ site.baseurl }}/wiki/field-definitions/#more-carriers-mti) gives the envelope's formula.

{% include figure.html src="/assets/imgs/mti/uti_mti_albantakis2026.png" alt="Unipolar vs multipolar TI: montage, peak HF field, and AM field" caption="Two channels at 8 mA each (top) against four channels at 5 mA each (bottom), aimed at the same deep target; left to right, the montage, the peak carrier field and the envelope. The multipolar montage gives up some intensity in the target (mean 1.00 against 1.45 V/m) for a more focal envelope (focality 1.40 against 1.17) at a lower current per channel. Adapted from [Albantakis and Tononi 2026](https://doi.org/10.1176/appi.ajp.20250873)." class="figure--paper" width="700" %}

### How the toolbox detects mTI {#how-the-toolbox-detects-mti}

TI or mTI is not a setting: the number of channels decides.

- **2 channels**: standard TI.
- **4, 6, 8, 10 or 12 channels**: mTI, with at most 24 electrodes.
- **One channel, or an odd number**: refused, because every channel needs a partner to beat with.

### Channels and beating pairs {#channels-and-beating-pairs}

The order of the electrodes sets the pairing. Each two electrodes in a row make a channel, and each two channels in a row make a [beating pair]({{ site.baseurl }}/wiki/field-definitions/#quantities-of-interest). With 8 electrodes, channels 1 and 2 beat together, and so do channels 3 and 4.

{% include figure.html src="/assets/imgs/simulator/multipolar.png" alt="An EEG cap diagram with eight ringed electrodes in four colours, one per channel" caption="A multipolar montage: 8 electrodes forming 4 channels in 2 beating pairs." class="figure--paper" width="480" %}

## Output fields {#output-fields}

These choose which fields are computed and saved in the simulation's field mesh. At least one must be ticked. [Field definitions]({{ site.baseurl }}/wiki/field-definitions/) gives each one's formula.

| Field | What it is | Default |
|---|---|---|
| `TI_max` | The envelope along its strongest direction | On |
| `hf_peak` | The peak carrier field | On |
| `hf_rms` | The RMS carrier field over time | On |
| `TI_avg` | The envelope averaged over directions | Off |
| `TI_mix` | The square-law mixing amplitude, for two-channel TI only | Off |
| `hf_power_density` | The power the carriers deposit in tissue | Off |

The Analyzer's carrier metrics read `hf_peak` and `hf_rms`.

### Fields computed on demand

You can leave a field or a NIfTI out and still use it later. When an analysis needs one, the job computes it from the simulation's channel meshes, saves it into the simulation and says so in its log. The next step finds it saved. Three limits:

- `hf_power_density` can't be added later, so tick it before you run. It needs the conductivity of every part of the head as it was solved, and the run record keeps only the settings: the model, its limits and the values you changed.
- The channel meshes, in `high_Frequency/mesh/`, must still be there.
- A carrier-only control has no `TI_max` or `TI_avg` to compute.

### Map fields to fsaverage {#fsaverage-mapping}

Projects the fields to the fsaverage5 surface after the simulation, for TI and mTI alike. That surface is the same for every subject, so it suits group statistics on the cortex. The result goes in the simulation's `fsaverage/` folder and opens in the Viewer or Gmsh.

<details markdown="1">
<summary>In a script: map a simulation you already have, and draw it</summary>

In Python, `map_to_fsavg` is on by default. To map outputs that already exist, without rerunning the simulation:

```python
from tit import get_path_manager
from tit.source.config import FsavgMapConfig
from tit.source.fsaverage import project_fields_to_fsaverage

get_path_manager()  # auto-detects the project inside the container (/mnt/<name>)
results = project_fields_to_fsaverage(
    [("101", "L_Insula")],
    FsavgMapConfig(fields=("TI_max", "TI_normal"), fsaverage_spacing=5),
)
```

Save it as a script and run `simnibs_python map_fields.py`. Each projection is written as `Simulations/<sim>/fsaverage/sub-<id>_sim-<sim>_space-fsaverage<N>_fields.msh`: the left hemisphere, then the right, with each field as one value per vertex. A `.json` file beside it records the subject, simulation and fields. To read the values and draw them on the inflated cortex:

```python
from simnibs.mesh_tools import mesh_io
from tit.plotting.nilearn import render_fsaverage_map

mesh = mesh_io.read_msh(path)
ti_max = mesh.field["TI_max"].value  # one value per fsaverage vertex, lh then rh
render_fsaverage_map(ti_max, 5, cmap="inferno", out_path="ti_max.pdf")
```

</details>

## Carrier-only control (ΔF = 0) {#carrier-only-control}

A carrier-only control drives both channels of a TI montage at the **same** frequency and in phase, for example 15,000 / 15,000 Hz instead of 15,000 / 15,010 Hz. The tissue receives the kHz carriers without a beat, which makes it useful as a control or sham-style condition.

Without a beat there is no envelope, so `TI_max`, `TI_avg` and `TI_normal` are undefined and not computed. The two channels add into one field, and the [carrier fields]({{ site.baseurl }}/wiki/field-definitions/#carrier-only-controls) are computed from their sum.

In a job's settings, tick **Carrier-only control (ΔF = 0, coherent carriers)** under **Output fields**. It selects `hf_peak` and `hf_rms`, and is not available for mTI montages.

<details markdown="1">
<summary>In a script</summary>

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

`SimulationConfig` refuses `carrier_only=True` with an envelope field or an mTI montage. The run records the choice in `documentation/config.json`.

</details>

## Conductivity {#conductivity-and-anisotropy}

| Model | In scripts | What it is |
|---|---|---|
| **Scalar** | `scalar` | One value per tissue, the same in every direction |
| **Volume normalized** | `vn` | Follows fiber direction, scaled to each tissue's value |
| **Direct** | `dir` | Follows fiber direction, scaled straight from the diffusion tensor |
| **Mean conductivity** | `mc` | Varies from place to place, but not with direction |

Scalar works for every subject. The other three read `DTI_coregT1_tensor.nii.gz` in the head model folder, which [QSIPrep and QSIRecon]({{ site.baseurl }}/wiki/diffusion-processing/) makes from a diffusion scan. `vn` and `dir` account for fiber orientation, which models white matter more realistically. These models add two limits: **Max ratio** (default 10), the largest ratio between a tensor's eigenvalues, and **Max conductivity** (default 2 S/m).

{% include figure.html src="/assets/imgs/simulator/dti_CC.png" alt="The brain cut in the midline with conductivity eigenvectors drawn as short lines, and a close-up of the corpus callosum" caption="Corpus callosum: the eigenvectors that scale conductivity follow its fibres across the midline." %}


**Edit values…** changes a tissue's conductivity. [Tissue conductivity]({{ site.baseurl }}/wiki/tissue-conductivity/) compares the defaults with published values.

## What you get {#output-layout-and-cli}

Each job writes [a simulation folder]({{ site.baseurl }}/wiki/results/#simulation-folder) and a [report]({{ site.baseurl }}/wiki/reports/#the-five-reports). Measure the field with the [Analyzer]({{ site.baseurl }}/wiki/analyzer/).

The app runs each job as `simnibs_python -m tit.sim config.json` in the container, and the same command works from a shell. [Notebooks and scripts]({{ site.baseurl }}/wiki/notebooks/#example-workflow) shows how to run simulations from Python.

## References

{% include ref-list.html keys="botzanowski2025,albantakis2026" %}
