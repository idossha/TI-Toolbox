---
layout: wiki
title: Flex-search
permalink: /wiki/flex-search/
---

Flex-search finds where to put the four electrodes of a TI montage anywhere on the subject's scalp, to best reach a target region. Use it when you are not tied to the positions of an EEG net; [Ex-search]({{ site.baseurl }}/wiki/ex-search/) is the alternative when you are.

## Run a search

1. Open the **Optimizer** page (⌘2) and set a job row's method to **Flex**, with the subject.
2. Open the row's settings and choose the **Target** (see [Choosing the target](#choosing-the-target)), then the goal under **Objective**. The other sections have defaults you can keep for a first run.
3. Press **Run search** (**Run N searches** for several rows), and follow the job on [Jobs]({{ site.baseurl }}/wiki/jobs/). A run solves the field once per candidate, so it takes a while; the **Solver** section shows how many solves it will need.
4. Open the finished run in **Results ▸ Evaluated candidates**, and send the one you want to the Simulator (see [Results](#results)).

<details markdown="1">
<summary>In a script</summary>

```python
from tit import get_path_manager
from tit.opt import FlexConfig, run_flex_search

get_path_manager("/path/to/your/project")

config = FlexConfig(
    subject_id="ernie",
    goal="mean",
    postproc="max_TI",
    current_mA=1.0,
    electrode=FlexConfig.ElectrodeConfig(shape="ellipse", dimensions=[8.0, 8.0]),
    roi=FlexConfig.SphericalROI(x=-37.0, y=-21.0, z=58.0, radius=10.0, use_mni=True),
    output_folder="motor_mean",  # the run's name; left out, the date and time
)
result = run_flex_search(config)
print(result.success, result.best_value, result.output_folder)
```

Check `result.success`: a run in which no placement could be scored returns `False` and raises no error. `best_value` is the score the solver minimized, so for `"mean"` it is the negated field, in V/m.

| In the app | In `FlexConfig` |
|---|---|
| **Objective** | `goal`: `"mean"`, `"max"`, `"focality"` or `"focality_tf"` |
| **Target** | `roi`: `SphericalROI`, `AtlasROI` (cortical) or `SubcorticalROI` (volume atlas or mask) |
| **Post-processing** | `postproc`: `"max_TI"`, `"dir_TI_normal"`, `"dir_TI_tangential"` or `"ti_along"` |
| **Fixed thresholds** | `thresholds="0.2,0.5"` |
| **Adaptive thresholds** | `mode="flex_adaptive"`, `adaptive=FlexConfig.AdaptiveFocalityConfig(roi_percentage=70, nonroi_percentage=30)` |
| **Multi-threshold** | `mode="flex_multi_threshold"`, `multi_threshold=FlexConfig.MultiThresholdConfig(roi_pcts=[70], nonroi_pcts=[20, 30, 40])` |
| **Intensity preference** | `intensity_weight` |
| **Current ratio ▸ Optimize** | `optimize_current_ratio=True` |
| **Run simulation with mapped electrodes** | `enable_mapping=True`, `eeg_net="EEG10-10_UI_Jurak_2007.csv"` |

A script has two more conductivity models than the app: `anisotropy_type="dir"` and `"mc"`. [Notebooks and scripts]({{ site.baseurl }}/wiki/notebooks/#example-workflow) shows this step in a whole study.

</details>

## What flex-search does

It moves two channels (four electrodes) over the valid scalp with differential evolution, solving the FEM for every candidate. The search is stochastic: a finished run is the best placement it evaluated, not a proven global optimum.

## In the application

{% include figure.html src="/assets/imgs/v3/flex-search-row.png" alt="An Optimizer job row with Method Flex, the EEG10-10_UI_Jurak_2007 net and the Threshold-based focality goal; its second line names both thalami and the adaptive goal" caption="A Flex job row: subject, method, net (or optimised positions) and goal. The second line sums up the target and the search." class="figure--wide" %}

A Flex job row has a **Target** and four form sections:

- **Objective**: goal, post-processing and, for the focality goals, the non-ROI, intensity preference and threshold mode.
- **Electrodes**: current, shape, size, gel, minimum distance and the current-ratio search.
- **Solver**: differential-evolution settings, conductivity model and the valid skin region.
- **After the search**: which simulations run on the winning placement.

<div class="figures">
{% include figure.html src="/assets/imgs/v3/flex-search-settings-target.png" alt="The Flex search dialog, top half: Target (Subcortical, aparc.DKTatlas+aseg.deep.nii.gz, both thalami, grey matter) and Objective (Threshold-based focality, max_TI, Non-ROI everything else, Adaptive thresholds with 20 % non-ROI and 80 % ROI share)" caption="The row's settings, top: both thalami as the target, and a focality goal." %}

{% include figure.html src="/assets/imgs/v3/flex-search-settings-solver.png" alt="The Flex search dialog, bottom half: Electrodes (current, shape, diameter, gel thickness, min distance, current ratio), Solver (differential-evolution and anisotropy settings, skin region) and After the search" caption="The same dialog, continued: Electrodes, Solver and After the search. The line under Solver counts the solves." %}
</div>

## Choosing the target

The **Target** picker has five modes:

- **Cortical**: regions from a FreeSurfer `.annot` atlas, chosen by name; regions from both hemispheres can be combined into one target.
- **Subcortical**: labels from a volumetric atlas in subject or MNI space, restricted to GM, WM or both.
- **Spherical**: one or more spheres (X/Y/Z and radius, mm) in subject or MNI coordinates.
- **NIfTI mask**: a local `.nii` / `.nii.gz`; positive voxels are the target, in subject or MNI space.
- **Network**: edges of the subject's white-matter network, as a mask: see [Network targets]({{ site.baseurl }}/wiki/tractography-targets/).

A sphere is evaluated on the cortical surface unless **Volumetric evaluation** is checked. For a deep target (amygdala, hippocampus, thalamus) leave it unchecked and the sphere scores the overlying cortex instead of the structure, so check it and pick the tissue for anything off the cortical ribbon.

The Scene pane follows the active job. Cortical and subcortical regions are drawn, and clicking a region adds it to the target or removes it. Which head they are drawn on is under [Targets in the 3D pane]({{ site.baseurl }}/wiki/atlases/#targets-in-the-3d-pane). Spherical and NIfTI-mask targets are not drawn in the pane: it offers **Open target in TetraVox** instead.

## Goals

Every goal scores the field chosen under **Post-processing**: `max_TI` (`TI_max`), `dir_TI_normal` (`TI_normal`) or `dir_TI_tangential` (the tangential envelope), each defined under [Direction]({{ site.baseurl }}/wiki/field-definitions/#direction-ti). The two directional fields need cortical regions or spheres evaluated on the surface: a volume has no surface to take a direction from.

A **Network** target adds **TI along the fibers** (`ti_along`, V/m): the envelope along each fiber of the network, scored on the fibers instead of in the mask's volume. It takes the mean or max goal: see [Score along the fibers]({{ site.baseurl }}/wiki/tractography-targets/#along-the-fibers).

**Mean TImax** maximizes the mean field in the ROI. **Max TImax** maximizes its 99.9th percentile, a robust peak.

**Threshold-free focality** concentrates the field in the ROI and keeps it out of the non-ROI without a field threshold. It scores the ratio of the mean ROI field to the mean non-ROI field:

$$
\texttt{focality\_tf} =
\frac{\operatorname{mean}\!\left( E_{\mathrm{ROI}} \right)^{\,1+w}}
     {\operatorname{mean}\!\left( E_{\text{non-ROI}} \right)}
$$

Larger is better. The exponent $$w$$ is **Intensity preference** (0 to 1, default 0): at 0 the score is a pure contrast, unchanged by scaling both regions equally; at 1 the ROI mean is squared, favouring a stronger target field while still penalizing spread. The mean ratio does not constrain isolated off-target hot spots, and empty, non-finite or degenerate non-ROI values are rejected rather than rewarded.

**Threshold-based focality** is SimNIBS's ROC goal: it rewards ROI coverage above an ROI threshold and penalizes non-ROI coverage above a non-ROI threshold. The thresholds are scoring targets, not enforced constraints, and a pair the target cannot reach leaves many candidates with identical scores.

## Threshold-based focality modes

Under **Threshold mode**:

- **Fixed thresholds**: enter them in V/m. One value is used as both the non-ROI maximum and the ROI minimum; two values are non-ROI maximum, ROI minimum (e.g. `0.2,0.5`).
- **Adaptive thresholds** (default): a first Mean TImax run finds the achievable ROI intensity, then a focality run uses thresholds at a share of it. Defaults: ROI 70 %, non-ROI 30 %.
- **Multi-threshold**: one Mean TImax calibration run, then one focality run per ROI × non-ROI pair of percentages. Defaults: ROI 70, non-ROI 20, 30, 40 (three runs). The form shows the number of combinations and the total cost.

**No field at all scores -41.4** (`best_value`, lower is better; the report shows it as 41.4, higher is better), so a montage is only useful below that. A strict pair can be unreachable, most often for a deep target: the field outside the target passes the non-ROI threshold almost everywhere, and the search settles on electrodes close together with almost no field in the target. When the winner is not at least 0.5 better than no field, the job log, `summary.txt`, the report, **Results** and the Simulator row say so, and a multi-threshold run marks each such pair. Raise the non-ROI threshold, lower the ROI threshold, or use **Threshold-free focality**.

{% include figure.html src="/assets/imgs/flex-search/focality_thresholds.png" alt="Focality of the best placement under three threshold choices: 50 % relative, 80 % relative and fixed, one line per case, with the mean and spread of each" caption="Focality of the best placement under each threshold choice, one line per case." class="figure--paper" width="420" %}

**Threshold choice changes the result.** Relative thresholds (50 % of the peak from a first Mean TImax pass) gave 75 % higher focality than fixed 0.1/0.3 V/m thresholds, while 80 % thresholds reduced it by 37 %. _Data from the supplementary information of the [TI-Toolbox reference](<https://www.brainstimjrnl.com/article/S1935-861X(25)00418-8/fulltext>)._

## Non-ROI

Both focality goals compare the ROI to a **Non-ROI**:

- **Everything else** (default): the complement of the ROI.
- **Specific region**: a second picker with the same modes except **Network**.

A specific region can be a different type from the ROI (for example a sphere ROI against a cortical atlas region); each is built as what it is. Non-ROI spheres keep their own Subject/MNI space and their own surface/volumetric setting. A volumetric non-ROI is evaluated on its **own tissue** setting, whatever the ROI's is.

## Which focality goal?

|                       | Threshold-based (ROC)                                                         | Threshold-free                                                  |
| --------------------- | ----------------------------------------------------------------------------- | --------------------------------------------------------------- |
| **Thresholds**        | Required (fixed, adaptive or multi-threshold)                                 | None                                                            |
| **What is scored**    | ROC separation of ROI and non-ROI at the chosen cutoffs                       | mean ROI field^(1 + w) / mean non-ROI field                     |
| **Failure mode**      | Flat scores when the threshold pair is unreachable, common at deep targets    | A clean separation can still mean a weak target field           |
| **Intensity trade-off** | Implicit in the thresholds                                                  | Explicit via the intensity preference                           |
| **Use when**          | You have a threshold you can defend and the target can reach                  | You do not want to commit to a threshold, or the target is deep |

Neither goal guarantees a dose. **Always read a focality score next to the ROI mean field it was computed on.** Both goals use the same ROI and non-ROI, so switching between them needs no change to the regions.

## Electrodes

Flex-search optimizes exactly **two channels** (E1+/E1- and E2+/E2-), a standard TI montage.

- **Current**: per channel, mA (app default 1 mA). Each channel injects +/− this current.
- **Shape**: **Ellipse** or **Rectangle**. SimNIBS supports circular electrodes here, so an ellipse must have equal dimensions; for unequal sides use a rectangle.
- **Dimensions (x, y)** and **Gel thickness**: default 8 × 8 mm, gel 1 mm (on 2 mm of rubber). The **?** beside **Electrodes** explains each parameter, with links to the SimNIBS electrode reference.
- **Min distance**: minimum distance between electrodes, default 5 mm.

## Current-ratio search

By default both channels carry the same current. With **Current ratio ▸ Optimize** checked, the search also chooses how a fixed **total** current is split between the channels:

- **Ratio total current**: blank means 2 × the electrode current.
- **Ratio levels** (default 21): grid density over 1:3 to 3:1, rounded up to an odd number so the 1:1 split is always included.
- Each channel then carries 25 % to 75 % of the total, i.e. 0.5× to 1.5× the configured current; choose the current so the 1.5× end is still a dose you intend to deliver.

The split is searched **jointly with placement**: every candidate is scored at its own best split, which costs a rescale of already-solved fields, not a new FEM solve. It works with every goal. The winning split is used in the final simulation and recorded as `current_split` in `flex_meta.json`.

**When to use it:** when placement is constrained (few or fixed electrodes), or to confirm 1:1. Otherwise leave it off (the default).

<details markdown="1">
<summary>What the current-ratio search buys, and what it costs</summary>

**What it buys: usually little.** In an exhaustive leadfield search of every EEG 10-10 montage at every split (2 heads, 4 targets, 4 mA total), the best 1:1 montage was already optimal or within 0.8 % for **Mean TImax**, and within 4 % for **Threshold-free focality** at **Intensity preference** 1. Winning splits were always near 1:1 (1.9:2.1 to 2.2:1.8). With each channel capped at a fixed current, 1:1 at the cap always won.

**Why.** The envelope is capped by the weaker channel, so the best split is the one that balances the two channels at the target. Placement already does that: the best montages are balanced at 1:1, so a split only rescues montages that start out unbalanced, and those rank lower to begin with.

**Caution.** With **Threshold-free focality** at **Intensity preference** 0, the score ignores overall strength, so an extreme split can raise the score while the target field falls (by up to 70 % in the study). Use **Intensity preference** 1 with the ratio search, and check the target field of the result.

**Cost.** It adds no FEM solves. Run time rises under 1 % with **Mean TImax** and about 20 % with **Threshold-free focality**, where every split is scored against the non-ROI. A matched-seed benchmark (ernie, left insula, 4-5 seeds) showed no worse placements, and the search is unchanged when the option is off.

</details>

## Solver

The cost line under the section reads `population × generations [× runs] [× sweeps] ≈ N solves`. CPU use is set globally under **Settings ▸ Project ▸ Execution** (CPU limit), not per job.

Several runs explore different starting populations; each run's best value is listed in `flex_meta.json` (`result.all_values`, with `result.best_run_index` for the winner) and gets its own row in the report.

{% include figure.html src="/assets/imgs/flex-search/multi-start.png" alt="Mean field in the ROI after one run and after the best of three runs, one line per case, with the mean and spread of each" caption="Mean ROI field after one run and after the best of three, one line per case." class="figure--paper" width="420" %}

**Multiple runs help modestly**: the best of several independent runs improved mean TImax by 4.18 % over a single run, at a proportional cost. _Data from the supplementary information of the [TI-Toolbox reference](<https://www.brainstimjrnl.com/article/S1935-861X(25)00418-8/fulltext>)._

## Valid skin region

Electrodes are only placed on the valid skin region. To see which electrodes of a net fall outside it, turn on **Solver ▸ Skin visualization ▸ Plot EEG net electrodes** and choose the net.

{% include figure.html src="/assets/imgs/flex-search/valid_skin.png" alt="A head from the top, front, right and left: allowed skin in green, EEG-net electrodes on it in blue, and those outside it in red" caption="Green is the valid skin. Red dots are EEG-net electrodes outside it, low on the head and around the face and ears." class="figure--wide figure--paper" %}

**Solver ▸ Skin region margin** (mm, default 0) grows (positive) or shrinks (negative) the SimNIBS valid region. With a positive margin, **Landmark exclusion ▸ Avoid eye/ear landmarks** (on by default) keeps zones around the fiducials (`Nz`, `LPA`, `RPA`) invalid. If the target needs positions outside the region, adjust the margin or use ex-search, which is not limited by it.

{% include figure.html src="/assets/imgs/flex-search/valid_skin_region_margins.webp" alt="The same head at margins of −20, 0, +20 and +40 mm. The valid skin, in green, grows from the top of the head down to the cheeks, while the skin round the eyes and ears stays out" caption="The valid region at margins of −20, 0, +20 and +40 mm." width="640" %}

## Anisotropy

**Solver ▸ Anisotropy type** is **Isotropic (scalar)** (default) or **Volume-normalized (vn)**, which needs the subject's DTI tensor (see [Diffusion processing]({{ site.baseurl }}/wiki/diffusion-processing/)). **Anisotropy max ratio** (default 10) and **Anisotropy max conductivity** (default 2 S/m) bound the tensors.

## After the search

- **Run final electrode simulation**: simulate the winning free placement (off by default).
- **Run simulation with mapped electrodes**: map the winner onto an **EEG net template** and simulate that montage. The mapping algorithm is described in [Electrode mapping]({{ site.baseurl }}/wiki/electrode-mapping/). A finished run can also be mapped later from the Simulator (below).

## Results

Open a finished run in **Results ▸ Evaluated candidates**. The table and its sort list show only the metrics the run recorded; a line under the sort names the ones it did not. Mean and max goals record ROI mean and ROI p99.9 only, so a run with either goal is sorted by the quantity its goal optimized (ROI mean for **Mean TImax**, ROI p99.9 for **Max TImax**), highest first, and plotted with that quantity horizontally and the other one on the **Vertical axis**. Focality goals also record the non-ROI mean and p95 and their ratio, and the plot defaults to ROI mean against that ratio. The **Objective** column is the value SimNIBS minimized: for the mean and max goals it is the negated ROI mean or ROI p99.9. Expand the preview pane for a side-by-side table and plot; narrower, the plot sits below the table. Selecting a row or point highlights the same candidate and updates the montage preview, with each channel's positive electrode labelled `+`. Outlined points are the frontier among the loaded candidates (up to 10,000), not a guaranteed global Pareto front. **Use in Simulator** sends the candidate to the [Simulator]({{ site.baseurl }}/wiki/simulator/#ex-search-results-and-evaluated-candidates), where it can be [snapped to a cap]({{ site.baseurl }}/wiki/electrode-mapping/#in-the-application).

**Report.** Every run writes a [flex-search report]({{ site.baseurl }}/wiki/reports/#the-five-reports).

<details markdown="1">
<summary>Files it writes</summary>

Each run has a folder, `derivatives/SimNIBS/sub-<id>/flex-search/<run>/`:

| File | Contents |
|---|---|
| `flex_meta.json` | The run's settings and result; the app reads it instead of parsing folder names |
| `electrode_positions.json` | The winning positions, in subject space |
| `candidate_history/<nn>/` | The candidates of each start: `candidates.csv` with the metrics, `candidate_geometry.jsonl` with the electrodes. A multi-threshold run has a `point_<nnn>/` folder per threshold pair |
| `summary.txt` | SimNIBS's summary |
| `valid_skin_region.png` | The skin where electrodes were allowed |
| `roi.tetravox.json` | An atlas or mask target on the subject's head, for the TetraVox app |
| `electrode_mapping_<net>.json` | The placement moved to an EEG net, once it is mapped (see [Electrode mapping]({{ site.baseurl }}/wiki/electrode-mapping/)) |
| `final_sim_*/`, `mapped_electrodes_simulation/` | The simulations chosen under **After the search** |
| `mean_calibration/` | The first Mean TImax run of an adaptive or multi-threshold search |
| `multi_threshold_results.json` | The score of every threshold pair |

`flex_meta.json` records the goal, post-processing, current, electrode, ROI and non-ROI, thresholds, intensity weight, current-ratio settings and chosen `current_split`, number of runs, minimum electrode distance, and the result (`success`, `best_value`, `best_run_index`, `all_values`, and `warning` when a threshold-based winner is no better than no field).

A new run into an existing folder replaces the earlier run's files.

</details>

## Example outputs

<div class="figures">
{% include figure.html src="/assets/imgs/flex-search/flex-search_flex-search.png" alt="Flex-search optimized electrode placement on a head seen from above, with the cortex coloured by region" caption="Free placement: electrodes anywhere on the valid scalp." %}
{% include figure.html src="/assets/imgs/flex-search/flex-search_mapping.png" alt="The same placement mapped to an EEG net, each free position linked to the net site it moved to" caption="The same placement mapped to the nearest distinct EEG-net sites." %}
</div>

## References

{% include ref-list.html keys="weise2025,simnibsflex,haber2026" %}
