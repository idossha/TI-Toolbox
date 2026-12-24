---
layout: wiki
title: Simulator
permalink: /wiki/simulator/
---

The Simulator computes the temporal interference field of a montage on a subject's head, with the finite element method. Use it on a montage from your list, a [flex-search]({{ site.baseurl }}/wiki/flex-search/) or [ex-search]({{ site.baseurl }}/wiki/ex-search/) result, or electrodes you placed by hand; then measure the field with the [Analyzer]({{ site.baseurl }}/wiki/analyzer/).

## Run a simulation

1. Open the **Simulator** (⌘3). Each row is one job. Choose its **Subject** and its **Source** (see [Montage sources](#montage-sources)).
2. For a saved montage, pick the **EEG net**, then the **Montage**. To make one, press **New montage**.
3. Set each channel's current, in mA, on the row's second line.
4. Press **Run simulation** and follow it on [Jobs]({{ site.baseurl }}/wiki/jobs/). To run several at once, press **Add job** first.

{% include figure.html src="/assets/imgs/v3/simulator-run-page.png" alt="The Simulator page: a job row on subject ernie with the net EEG10-10_UI_Jurak_2007 and the montage Thalamus, beside the Scene pane, which shows ernie's scalp from the left with the net's electrodes and the first pair in blue" caption="One row is one job, here ernie with a two-channel TI montage. The Scene pane draws the active row's electrodes on that subject's own head. The chips above it (E1+ FT7 · E1- P7) pick a channel; **Electrode names** and **Actual size** switch how the electrodes are drawn. The second pair is on the far side of the head. Until the subject's head is ready, the pane shows a reference head and says so." class="figure--wide" %}

A simulation assumes that your device delivers exactly the currents you set. The community site TI Stimulation has [protocols](https://www.tistimulation.com/docs/) for testing a stimulator's output.

## Montage sources {#montage-sources}

| Source | Where the electrodes come from | What to pick |
|---|---|---|
| **Montage** | A named montage you saved for an EEG net | The net, then the montage |
| **Flex result** | A finished [flex-search]({{ site.baseurl }}/wiki/flex-search/) of this subject | The run, then its **Placement**: the optimized positions, or an EEG net to [map them onto]({{ site.baseurl }}/wiki/electrode-mapping/) |
| **Free-hand** | Positions you [placed on this subject's scalp]({{ site.baseurl }}/wiki/electrode-placement/) | The saved set |

**To make a montage,** press **New montage**, choose a net, and click electrodes on the head in channel order: E1+, E1-, E2+, E2-. Click an electrode again to clear it. **Add 2 channels** makes it an mTI montage. **Manage montages** deletes saved ones; finished simulations are kept.

Every subject has the [EEG caps]({{ site.baseurl }}/wiki/eeg-caps/) that pre-processing fits to the head.

### From a search's candidates {#ex-search-results-and-evaluated-candidates}

To simulate an [ex-search]({{ site.baseurl }}/wiki/ex-search/) result, or any other montage a search tried, open the run in **Results ▸ Evaluated candidates**, select one and press **Use in Simulator**. It arrives as a new row with its currents filled in.

## Job settings

Open a job's settings with the button on its row. They apply to that job only; **Settings ▸ Simulator** sets what new jobs start with.

| Setting | Default | What it does |
|---|---|---|
| **Electrodes** | Ellipse, 8 × 8 mm, 1 mm gel | Shape, size and gel thickness |
| **Conductivity** | Scalar | How tissue conducts (see [Conductivity](#conductivity-and-anisotropy)) |
| **Output fields** | `TI_max`, `hf_peak`, `hf_rms` | Which fields are saved (see [Output fields](#output-fields)) |
| **Write NIfTI volumes** | Off | Also saves each field as a 3D image, and **Also in MNI space** adds MNI copies |
| **Map fields to fsaverage** | Off | Also saves the fields on a surface shared by all subjects (see [below](#fsaverage-mapping)) |

## TI and mTI {#simulation-modes}

You don't choose between TI and mTI: the number of channels decides.

- **2 channels** (4 electrodes) is standard TI.
- **4, 6, 8, 10 or 12 channels** is multipolar TI (mTI). Each two channels in a row form a [beating pair]({{ site.baseurl }}/wiki/field-definitions/#quantities-of-interest): 1 with 2, 3 with 4, and so on. All pairs combine into [one envelope]({{ site.baseurl }}/wiki/field-definitions/#more-carriers-mti).
- **One channel, or an odd number,** is refused, because every channel needs a partner.

{% include figure.html src="/assets/imgs/mti/uti_mti_albantakis2026.png" alt="Unipolar vs multipolar TI: montage, peak HF field, and AM field" caption="Two channels at 8 mA each (top) against four channels at 5 mA each (bottom), aimed at the same deep target; left to right, the montage, the peak carrier field and the envelope. The multipolar montage gives up some intensity in the target (mean 1.00 against 1.45 V/m) for a more focal envelope (focality 1.40 against 1.17) at a lower current per channel. Adapted from [Albantakis and Tononi 2026](https://doi.org/10.1176/appi.ajp.20250873)." class="figure--paper" width="700" %}

## Output fields {#output-fields}

[Field definitions]({{ site.baseurl }}/wiki/field-definitions/) explains each field. `TI_mix` is available for two-channel TI only.

### Fields computed on demand

You can leave a field or a NIfTI out and still use it later. When an analysis needs one, the job computes it from the simulation's channel meshes, saves it into the simulation and says so in its log. There are two limits:

- `hf_power_density` can't be added later. Tick it before you run.
- The channel meshes, in `high_Frequency/mesh/`, must still be there.

### Map fields to fsaverage {#fsaverage-mapping}

Writes the fields on the fsaverage5 surface, which is the same for every subject, for group statistics on the cortex. The file goes in the simulation's `fsaverage/` folder and opens in the Viewer. To map simulations you already have, [use a script]({{ site.baseurl }}/wiki/notebooks/#map-fields-to-fsaverage).

## Carrier-only control (ΔF = 0) {#carrier-only-control}

A control condition for a two-channel montage: both channels run at the same frequency and in phase, so the tissue gets the kHz carriers with no beat. Tick **Carrier-only control (ΔF = 0, coherent carriers)** in the job's settings.

Without a beat there is no envelope, so `TI_max` and `TI_avg` are turned off and the [carrier fields]({{ site.baseurl }}/wiki/field-definitions/#carrier-only-controls) are saved. A script does the same with [`carrier_only=True`]({{ site.baseurl }}/wiki/notebooks/#carrier-only-control).

## Conductivity {#conductivity-and-anisotropy}

| Model | In scripts | What it is |
|---|---|---|
| **Scalar** | `scalar` | One value per tissue, the same in every direction |
| **Volume normalized** | `vn` | Follows fiber direction, scaled to each tissue's value |
| **Direct** | `dir` | Follows fiber direction, scaled straight from the diffusion tensor |
| **Mean conductivity** | `mc` | Varies from place to place, but not with direction |

Scalar works for every subject. The other three need a [diffusion scan]({{ site.baseurl }}/wiki/diffusion-processing/), and add two limits to the settings: **Max ratio** (10) and **Max conductivity** (2 S/m).

**Edit values…** changes a tissue's conductivity. [Tissue conductivity]({{ site.baseurl }}/wiki/tissue-conductivity/) compares the defaults with published values.

## What you get {#output-layout-and-cli}

Each job writes [a simulation folder]({{ site.baseurl }}/wiki/results/#simulation-folder) and a [report]({{ site.baseurl }}/wiki/reports/#the-five-reports). Measure the field with the [Analyzer]({{ site.baseurl }}/wiki/analyzer/), or run simulations [from a script]({{ site.baseurl }}/wiki/notebooks/#example-workflow).

## References

{% include ref-list.html keys="botzanowski2025,albantakis2026" %}
