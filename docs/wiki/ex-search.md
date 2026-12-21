---
layout: wiki
title: Ex-search
permalink: /wiki/ex-search/
---

Ex-search tries every combination of EEG-net electrodes you allow, and every current split, and ranks them for a target region. Use it when the montage has to sit on the sites of a real cap; [Flex-search]({{ site.baseurl }}/wiki/flex-search/) places electrodes freely instead.

Unlike flex-search, which is stochastic, ex-search is guaranteed to find the best montage within the space you give it, and each candidate costs milliseconds, because it adds up fields that were solved beforehand: the **leadfield**, the field of every electrode of the net on this head.

## Run a search

1. Open the **Optimizer** page (⌘2), set a job row's method to **Ex**, and choose the subject and its EEG net.
2. If the net has no leadfield yet, press **Generate leadfield** and choose the electrode. This runs one field solve per electrode of the net, once per subject and net (see [Leadfield and EEG net](#prerequisites-leadfield-and-eeg-net)).
3. Open the row's settings and choose the **Target**, the electrodes to try under **Electrodes**, and the **Current**.
4. Press **Run search** (**Run N searches** for several rows), and follow the job on [Jobs]({{ site.baseurl }}/wiki/jobs/).
5. Open the finished run in **Results ▸ Evaluated candidates**, and send the montage you want to the Simulator (see [Results](#results)).

## Leadfield and EEG net {#prerequisites-leadfield-and-eeg-net}

Every ex-search runs against a leadfield matrix for one subject and one EEG net. An Ex job's settings dialog opens with a **Leadfield** strip: choose an **EEG net**, and the strip shows the leadfield's size and the electrode it was computed with if it exists, or "No leadfield for this net yet" and **Generate (≈ N min)** (the estimate is for that net on this machine, one FEM solve per electrode). **Generate**, here or as **Generate leadfield** in the job's row, first asks for the electrode — **Shape**, **Dimensions** (width × height, mm) and **Gel thickness**, starting at the Simulator's defaults (ellipse, 8 × 8 mm, 1 mm gel, 2 mm rubber); the **?** beside **Electrodes** explains each — and queues the leadfield job when you click **Generate**. A row with no net yet takes the subject's first computed leadfield, or the first net when none is computed. Leadfields are 2–20 GB depending on the number of electrodes. The nets are the ones pre-processing placed on the head model (see [Available EEG Nets]({{ site.baseurl }}/wiki/simulator/#available-eeg-nets)).

<div class="figures">
{% include figure.html src="/assets/imgs/ex-search/ex-search_EEG10-20_Okamoto_2004_net.png" alt="A head seen from the front left and above, with the 19 electrode positions of the EEG 10-20 Okamoto 2004 net" caption="EEG10-20 Okamoto 2004: 19 electrodes, a sparse standard layout." %}
{% include figure.html src="/assets/imgs/ex-search/ex-search_GSN256_net.png" alt="The same head covered with the 256 positions of the GSN-HydroCel 256 net" caption="GSN-HydroCel 256: a high-density net, with many more sites to search." %}
</div>

Leadfields are generated with `tissues=[1, 2]` (white + grey matter).

A leadfield is the field of one electrode placed at every position of the net, so its electrode is part of what it is: the search scores montages with that electrode's size and gel. The electrode is recorded beside the leadfield in `<subject>_leadfield_<net>.json` and shown with it in the **Net / leadfield** cell (for example "GSN-HydroCel-185 · 2.0 GB · ellipse 8×8 mm, gel 1 mm"). A leadfield with no such record shows "electrode not recorded"; it loads and runs, but its electrode is unknown. There is one leadfield per subject and net, so a leadfield with another electrode for the same net replaces it: from Python, `LeadfieldConfig(subject_id, eeg_net, electrode_shape=…, electrode_dimensions=[w, h], gel_thickness=…, rubber_thickness=…, overwrite=True)`.

## In the application

{% include figure.html src="/assets/imgs/v3/ex-search-row.png" alt="An Optimizer job row with Method Ex and the EEG10-10_UI_Jurak_2007 leadfield; its second line reads both thalami, 2 channels (TI), 2 mA, 16 montages" caption="An Ex job row: the subject, the net and its leadfield. The second line sums up the target, the channels, the current and the number of montages." class="figure--wide" %}

Open an Ex job's settings from its row (the settings button, or double-click the row). The dialog has:

- **Leadfield**: the EEG net and its leadfield (see [above](#prerequisites-leadfield-and-eeg-net)).
- **Target**: **Subcortical**, **Saved**, **NIfTI mask** or **Network** (see [Defining the Target](#defining-the-target-roi)).
- **Electrodes**: **Count** (**2 channels (TI)**, four electrodes, or **4 channels (mTI)**, eight), **Search space** (**Bucketed** or **All combinations**), the electrode buckets or pool (see [Defining the Search Space](#defining-the-search-space)) and, with 2 channels, **Min distance** (see [Minimum electrode distance](#minimum-electrode-distance)). The line under the section counts the electrodes, montages, current splits and iterations.
- **Current**: **Total current**, **Step** and **Channel limit** (see [Current ratios](#current-ratios)). With 8 electrodes this section is **Carriers** instead.

{% include figure.html src="/assets/imgs/v3/ex-search-settings.png" alt="The Ex search dialog: Leadfield, Target (Subcortical, aparc.DKTatlas+aseg.deep.nii.gz, both thalami), Electrodes (2 channels, Bucketed, two electrodes per bucket) and Current (2 mA total, 0.2 mA step, 1 mA channel limit)" caption="The row's settings with 2 channels (TI) and two electrodes in each bucket: the line under Electrodes counts 16 montages." width="640" %}

## Defining the target {#defining-the-target-roi}

The **Target** section offers four choices:

- **Saved** uses spherical ROIs saved for the subject: tick one or more, or create one with **Add ROI** (a new subject shows "No saved ROIs for this subject yet"). **Radius** sets the sphere (1–10 mm, default 3 mm) and **Space** says whether the centres are Subject or MNI coordinates. **Combine selected ROIs into one target** unions the selected spheres into a single Ex-search; without it each selected ROI runs its own search.
- **Subcortical** selects regions from a volumetric atlas.
- **NIfTI mask** imports a local `.nii` or `.nii.gz` file into the project. Positive voxels define the target. Subject-space masks are used directly; MNI masks use the subject’s SimNIBS registration in `m2m_<subject>/toMNI`, with nearest-neighbor resampling. The conformation affine alone is not an MNI registration.
- **Network** chooses edges of the subject's white-matter network and writes a mask from them, in subject space; the mask is scored like any other target, by the field inside it, not along the fibres. See [Network targets]({{ site.baseurl }}/wiki/tractography-targets/). A finished two-channel run can be [ranked on a network]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run).

**Electrodes** is a separate section: set **Count** to **2 channels (TI)** or **4 channels (mTI)**, then configure the search space. Channel k is electrodes Ek+ and Ek-, so the buckets are E1+, E1-, E2+, E2- (and E3±, E4± for mTI).

Under the hood, ROI resolution OR-folds a mixed list of CSV centers, whole NIfTI/MGZ masks (voxel value > 0), and `(path, label)` atlas-region selections (voxel value == label) into a single region.

## Defining the search space {#defining-the-search-space}

### Bucketed

**Electrodes ▸ Search space ▸ Bucketed** pre-assigns electrodes to channel positions:

- **E1+**: Electrodes for positive channel 1
- **E1-**: Electrodes for negative channel 1
- **E2+**: Electrodes for positive channel 2
- **E2-**: Electrodes for negative channel 2

**Combinations**: at most $$N_1 \times N_2 \times N_3 \times N_4$$, where $$N_i$$ is the number of electrodes in bucket $$i$$ (a choice that uses one electrode twice is skipped, and physically identical montages are evaluated once: TI ignores which electrode of a channel is + or − and, when the current splits are symmetric, which channel is which, so overlapping buckets give fewer combinations).

<div class="figures figures--wide">
{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/search-buckets-map-light.webp" dark="/assets/imgs/ex-search/search-buckets-map-dark.webp" alt="A flat head seen from above, nose up, with the 10-10 positions as dots. Four outlined buckets: E1+ holds F7 and F3, E1- holds P7 and P3, E2+ holds F8 and F4, E2- holds P8 and P4. Lines join each + site to each - site of its channel." caption="Bucketed: each electrode has its own bucket of candidate sites. Sites of the EEG10-10 Jurak net on the example head ernie." %}
{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/search-buckets-montages-light.webp" dark="/assets/imgs/ex-search/search-buckets-montages-dark.webp" alt="Sixteen small heads, one for each montage the four buckets make, channel 1 in blue and channel 2 in yellow." caption="Two sites in each of the four buckets make 2 × 2 × 2 × 2 = 16 montages, times the current splits." %}
</div>

### All combinations

**Electrodes ▸ Search space ▸ All combinations** pools the electrodes: any of them can be assigned to any channel position, with each electrode used only once per montage.

**Combinations**: $$\binom{N}{4} \times 3$$, where $$N$$ is the total number of electrodes — every 4-electrode subset split into two pairs in its three ways (a pair's polarity and the channel order do not change the envelope); ×2 when the current splits are not mirror-symmetric, because the channel order then matters.

**Trade-off**: a larger search space and a longer run, in exchange for the best montage over every combination of the electrodes you give it.

<div class="figures figures--wide">
{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/search-pool-map-light.webp" dark="/assets/imgs/ex-search/search-pool-map-dark.webp" alt="The same head with the same eight sites in one colour, every site joined to every other." caption="All combinations: the same eight sites in one pool. Any of them can take any position." %}
{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/search-pool-montages-light.webp" dark="/assets/imgs/ex-search/search-pool-montages-dark.webp" alt="210 tiny heads, one for each montage of the pool. The 16 that the buckets make are ringed." caption="The pool makes 210 montages, times the current splits. The 16 from the buckets are ringed." %}
</div>

### Symmetric (bilateral) constraint {#symmetric-bilateral-constraint}

Two-channel bucketed searches can be restricted to left/right-mirrored montages with `symmetric_bucket: true`, from Python or a JSON config only: the app has no control for it and always sends `false`. In the app, symmetry is offered for mEx only. The mirror map is read from the EEG-position CSV (`symmetry_eeg_csv`; inferred from the leadfield name `{subject}_leadfield_{net}.hdf5` when omitted). Two pairings:

- `symmetry_pairing: "within_pairs"` — each channel is bilateral: `E1-` must be the mirror of `E1+` and `E2-` of `E2+` (e.g. `F7_F8 <> TP7_TP8`). Write left candidates in the `+` buckets and their mirrors in the `-` buckets.
- `symmetry_pairing: "cross_pairs"` — channel 2 is the mirror of channel 1: `E2+ = mirror(E1+)`, `E2- = mirror(E1-)` (e.g. `F5_TP7 <> F6_TP8`).

### Minimum electrode distance

**Electrodes ▸ Min distance** (`min_electrode_distance` in `ExConfig`, in mm; 0, the default, is off) skips every montage in which any two of the four electrodes are closer than that distance: the two electrodes of a channel and the electrodes of different channels alike. A pair exactly that far apart is kept. It applies to **Bucketed** and **All combinations**, and to the symmetric constraint.

The distance is the straight line between electrode centres in the subject's head, at the positions the leadfield was computed with (recorded in the leadfield file), so it is not the distance along the scalp and not the gap between electrode edges. Flex-search's **Min distance** measures something else: SimNIBS takes the distance between the nearest skin-mesh nodes under two electrodes and refuses a pair exactly at the limit, so the same number keeps flex electrodes farther apart, by up to one electrode width. A leadfield that records no positions cannot be filtered: the run stops and asks you to generate the leadfield again. A distance that removes every montage stops the run before it starts and names the distance.

{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/min-distance-map-light.webp" dark="/assets/imgs/ex-search/min-distance-map-dark.webp" width="380" alt="Map of the electrodes around F3 with two rings. F5 and F1 are within 30 mm of F3. AF7, AF3, FC5, FC3 and FC1 are between 30 and 50 mm away. All others are farther." caption="The rings join the points 30 mm and 50 mm from F3 in a straight line. A montage that uses F3 is skipped when another of its electrodes lies inside the ring. The same rule holds for every pair." %}

<div class="figures figures--wide">
{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/min-distance-30-light.webp" dark="/assets/imgs/ex-search/min-distance-30-dark.webp" alt="Focality against strength for every montage, coloured by kept or skipped at a 30 mm limit. 7 % are skipped. The best montage, F7–F6 with FT7–O1, is kept." caption="A 30 mm limit skips 7 % of the montages and keeps the best one (ringed), the one with the highest `Composite_Index`." %}
{% include figure.html class="figure--plain" src="/assets/imgs/ex-search/min-distance-50-light.webp" dark="/assets/imgs/ex-search/min-distance-50-dark.webp" alt="The same plot at a 50 mm limit. 45 % are skipped, among them the best montage. The best one left is AF7–FC6 with FT7–P7, 11 % below it." caption="A 50 mm limit skips 45 %, the best montage among them. The best one left scores 11 % lower." %}
</div>

The plots show all 2,162,160 two-channel montages of 66 positions of the EEG10-10 Jurak net on the example head ernie, for a 3 mm sphere in the left insula at 1 mA per channel. Strength is `TImean_ROI`. Where kept and skipped montages overlap, the colour is their mix. Other heads, nets and targets give other numbers.

With a distance set, the line under **Electrodes** gives the unfiltered count as an upper bound ("… before the 30 mm distance filter · … at most 75 iterations") until the server has counted with the leadfield's positions, and then the montages that remain ("… ≥ 30 mm apart"). It stays an upper bound, and says why, while the job has no target or leadfield yet and when the leadfield cannot be read (for example while it is still being generated). A distance that leaves no montage shows the reason instead, and **Run** stays disabled with it. The log states how many montages remain, and `run_config.json` records the distance as `min_electrode_distance_mm` (0 when off). mEx (4 channels) has no minimum distance.

```python
ExConfig(..., electrodes=ExConfig.PoolElectrodes(electrodes=[...]), min_electrode_distance=30)
```

### Current ratios

By default each montage runs one balanced split: the **Total current** shared equally, 1.0 / 1.0 mA at the app's 2.0 mA. The app starts at total 2.0 mA, step 0.2 mA and channel limit 1.0 mA (half the total); in `ExConfig`, `channel_limit=None` (the default) means the same balanced split at any total.

To test splits, raise the **Channel limit** above half the total: the search then steps channel 1 down from the limit in steps of **Step**, with neither channel above the limit.

```
Total 2.0 mA, step 0.2 mA, limit 1.6 mA:
  (1.6, 0.4), (1.4, 0.6), (1.2, 0.8), (1.0, 1.0),
  (0.8, 1.2), (0.6, 1.4), (0.4, 1.6)
```

The balanced default is there because an exhaustive search over every 10-10 montage found the best montage almost always best at 1:1 (at most 0.8 % gain from another split for the mean goal): the weaker channel caps the envelope, and the best montages already balance the two channels at the target. See [Current-ratio search]({{ site.baseurl }}/wiki/flex-search/#current-ratio-search). The line under **Electrodes** shows the montage count, the current splits and the total iterations; with one split, iterations equal montages.

**Total evaluations** = electrode combinations × current ratios. Each montage's two unit-current channel fields are computed once and rescaled per split — the FEM is linear, so a split costs almost nothing extra.

## Outputs

### Metrics

Every evaluated candidate is scored on the closed-form two-channel TI envelope (`TI_max`; the math lives on the [Field definitions page]({{ site.baseurl }}/wiki/field-definitions/#envelope-math-and-critical-values)). The ROI metrics use every leadfield element in the region, grey and white matter alike (the leadfield covers both); only `TImean_GM` is restricted to grey matter:

| Key               | Meaning                                                                   |
| ----------------- | ------------------------------------------------------------------------- |
| `TImax_ROI`       | Max over ROI elements                                                     |
| `TImean_ROI`      | Volume-weighted mean over ROI elements                                    |
| `TImean_GM`       | Volume-weighted mean over GM elements (SimNIBS tag `2`)                   |
| `Focality`        | `TImean_ROI / TImean_GM`                                                  |
| `Composite_Index` | `TImean_ROI × Focality`                                                   |
| `HFpeak_Focality` | `Focality` computed on `hf_peak`, the peak carrier field of every channel |
| `TI_Selectivity`  | `Focality / HFpeak_Focality`                                              |
| `n_elements`      | ROI element count                                                         |

`Focality` is the same ratio as the analyzer's `roi_focality`, but averaged over the leadfield's volume elements (grey and white matter, volume-weighted) rather than the analyzer's surface nodes or voxels, so the two values differ.

`HFpeak_Focality` is the focality of the stimulation intensity, from the same leadfield, over the same ROI and GM elements and volumes as `Focality`. `TI_Selectivity` above 1 means the envelope is more focal than the carriers that produce it; at or below 1 a plain kHz field reaches the target as selectively. Both are reported only: `Composite_Index` and the ranking do not use them. A candidate with no ROI or grey-matter elements, or no carrier field in grey matter, has empty `HFpeak_Focality` and `TI_Selectivity` cells, where `Focality` reads 0. mEx computes `hf_peak` over all four channels. The analyzer's `hf_peak_focality` and `ti_selectivity` are the same ratios on a full simulation ([Modulation and stimulation focality]({{ site.baseurl }}/wiki/field-definitions/#carrier-focality)). `final_output.csv` writes them after `Composite_Index`; the **Evaluated candidates** table shows them as those two columns and the report as **HF focality** and **TI selectivity**, when the run has them.

### Files

Each run writes to `derivatives/SimNIBS/sub-{id}/ex-search/{run_name}/`:

- `run_config.json` — provenance snapshot of the search configuration (`min_electrode_distance_mm` is the minimum electrode distance, 0 when off).
- `final_output.csv` — one row per evaluation. The `Montage` column carries the current split as a suffix (e.g. `F7_CP5 <> AF7_P3_I1-1.0mA_I2-1.0mA`); currents are written with as many decimals as they need (up to 10), so a 0.25 mA step appears as 0.25/0.75/1.25/1.75.
- Five PNG figures: `montage_distributions.png` (histograms of TImax, TImean, focality), `intensity_vs_focality_scatter.png`, and three EEG-map figures — `electrode_score_heatmap.png` (electrode participation across the top-50 montages: colour = summed Composite Index, size = frequency), `montage_strength_map.png` and `montage_focality_map.png` (the top-150 montages drawn as arcs on the cap, coloured by `TImean_ROI` / `Focality`, best montage highlighted). The maps need the net's EEG-position CSV (resolved like `symmetry_eeg_csv`) and are skipped with a log line otherwise; regenerate them for an existing run with `simnibs_python -m tit.opt.ex.results <run_dir> [--eeg-csv CSV]`.

<div class="figures">
{% include figure.html src="/assets/imgs/ex-search/electrode_score_heatmap.png" alt="An EEG cap diagram with the electrodes that recur in the best montages drawn larger and brighter" caption="`electrode_score_heatmap.png`: which electrodes recur in the 50 best montages, here F3, F7 and TP9 (a 16,807-evaluation run)." class="figure--paper" %}
{% include figure.html src="/assets/imgs/ex-search/montage_strength_map.png" alt="An EEG cap diagram with the 150 best montages drawn as arcs between their electrodes, coloured by ROI strength" caption="`montage_strength_map.png`: the 150 strongest montages as arcs, the best one ringed." class="figure--paper" %}
</div>

## Example results {#example-results}

<details markdown="1">
<summary>The five best of 16,807 evaluations, on ernie</summary>

_(example output from v2.4.0)_ Top 5 of 16,807 evaluations by `Composite_Index` (sub-ernie, EEG10-10 Jurak leadfield, 5 mm spherical ROI at MNI (−38, 5, 0)). Bucket search with 7 candidate electrodes per position (7⁴ = 2,401 electrode combinations) × 7 current splits (2 mA total, 0.25 mA step) — 13.6 min on 12 cores (0.05 s each):

| Montage           | Current_Ch1_mA | Current_Ch2_mA | TImax_ROI | TImean_ROI | TImean_GM | Focality | Composite_Index |
| ----------------- | -------------- | -------------- | --------- | ---------- | --------- | -------- | --------------- |
| F7_TP9 <> F3_P1   | 1.0            | 1.0            | 0.3561    | 0.2066     | 0.0959    | 2.1553   | 0.4454          |
| F7_TP9 <> F3_PO3  | 1.0            | 1.0            | 0.3766    | 0.2103     | 0.1024    | 2.0545   | 0.4320          |
| FT7_TP9 <> FC3_P1 | 1.0            | 1.0            | 0.3637    | 0.1819     | 0.0771    | 2.3585   | 0.4291          |
| F7_TP7 <> F3_P3   | 1.0            | 1.0            | 0.3451    | 0.2109     | 0.1050    | 2.0091   | 0.4237          |
| F7_TP9 <> F3_O1   | 1.0            | 1.0            | 0.3766    | 0.2103     | 0.1047    | 2.0092   | 0.4225          |

</details>

{% include figure.html src="/assets/imgs/ex-search/ex-search_distribution.png" alt="Three histograms: TImax, TImean and focality across all evaluations" caption="`montage_distributions.png` from the same run: TImax, TImean and focality across all 16,807 evaluations." class="figure--wide figure--paper" %}

{% include figure.html src="/assets/imgs/ex-search/intensity_vs_focality_scatter.png" alt="A scatter plot of focality against mean ROI intensity for every evaluation, coloured by composite index" caption="`intensity_vs_focality_scatter.png`: every evaluation, coloured by `Composite_Index`. The best trade-offs lie along the upper-right edge: beyond it no montage gains intensity without losing focality. Equal 1.0/1.0 mA splits fill the high-intensity end; strongly unequal splits (0.2/1.8) fall to the low-intensity cluster on the left." class="figure--paper" width="520" %}

### Symmetric example

<details markdown="1">
<summary>The three best of 343 bilateral evaluations, on ernie</summary>

_(example output from v2.4.0)_ `within_pairs`, 7 bilateral candidates per channel × 7 current splits = 343 evaluations on sub-ernie (18 s):

| Montage            | Ch1 mA | Ch2 mA | TImax_ROI | TImean_ROI | TImean_GM | Focality | Composite_Index |
| ------------------ | ------ | ------ | --------- | ---------- | --------- | -------- | --------------- |
| FT7_FT8 <> TP7_TP8 | 0.8    | 1.2    | 0.4371    | 0.2290     | 0.1150    | 1.9909   | 0.4560          |
| FT7_FT8 <> CP5_CP6 | 0.8    | 1.2    | 0.4404    | 0.2285     | 0.1145    | 1.9949   | 0.4558          |
| F7_F8 <> TP7_TP8   | 0.8    | 1.2    | 0.3964    | 0.2021     | 0.0938    | 2.1540   | 0.4353          |

</details>

<div class="figures">
{% include figure.html src="/assets/imgs/ex-search/symmetric_montage_strength_map.png" alt="An EEG cap diagram with the best bilateral montages drawn as arcs across the head" caption="The best bilateral montages by ROI strength: every arc joins mirrored sites." class="figure--paper" %}
{% include figure.html src="/assets/imgs/ex-search/symmetric_scatter.png" alt="A scatter plot of focality against mean ROI intensity for 343 evaluations" caption="Intensity against focality, 343 evaluations." class="figure--paper" %}
</div>

## Scene pane

The pane follows the active job row:

- **Subcortical** targets are drawn, and clicking a region adds it to the target or removes it. A subject-space target is shown on the packaged reference head, because the subject's head model carries no copy of a volumetric atlas (the pane says which head it shows); an MNI-space target is shown on MNI152. A volume only the subject has, such as a mask under its head model's `masks/` folder, has no surface on any head, so the pane shows the subject's own scalp without a brain and says so.
- **Saved** ROI and **NIfTI mask** targets are not drawn in the pane. It offers **Open target in TetraVox** instead, which opens the target on this subject in the TetraVox app.
- With an EEG net chosen, a Subcortical row's pane also draws that net's cap, each electrode coloured by the bucket it is in. Switch the pane's toolbar control from **Target** to **Electrodes**, and a click on an electrode adds it to or removes it from the active bucket: the one you last focused in the form or picked in the pane's bucket legend.

## Results

Open a finished Ex or mEx run in **Results ▸ Evaluated candidates**. The table is the run's `final_output.csv`: its columns in the file's order and every cell as the file has it, one row per montage, named by its `Montage`, ranked by `Composite_Index`, highest first. It opens with the `Montage`, the currents, the column it is sorted by and the two plotted columns; **All columns (n)** shows every column the file has, and **Fewer columns** goes back. A long montage name is shortened with … in the table; hover it, or read the **Selected** line, for the full name. Click a column header to sort every montage by that column (an arrow marks it); click it again to reverse the order. Beside it, a plot shows each montage's **Vertical axis** column against its `TImean_ROI`; the vertical axis is one of the CSV's metric columns that the run has numbers for (`Focality` first; never the montage or its currents), and each axis is labelled with its column name and round-number ticks. Outlined points are montages no other montage beats on both axes (lower is better for `TImean_GM`, higher for the other columns); `HFpeak_Focality` has no better direction, so it outlines none. Selecting a montage in the table or the plot draws it on the subject's cap. **Use in Simulator** turns the selected candidate into an editable Montage row on the [Simulator]({{ site.baseurl }}/wiki/simulator/#ex-search-results-and-evaluated-candidates), with its electrodes, net and currents; nothing runs until you press **Run simulation**. The Simulator's values for the same montage differ from the leadfield's by a few percent per channel. The leadfield prescribes the current at the electrodes, while a simulation fixes their voltages and scales the result to the requested current. In a [check on one participant]({{ site.baseurl }}/wiki/tractography-check/#leadfield-against-a-full-simulation), the simulation's value was a median 5 % above the leadfield's (−6 % to +19 %).

**Report.** Every Ex run writes an ex-search report: the winning montage's electrodes and dose, every montage's ROI mean against focality in one chart, the top 25 as a sortable table, and the ROI and ranking in words. Rebuild one without re-searching with `simnibs_python -m tit.reporting.generators.ex_search <project> <subject> <run name>`. mEx runs write no report. See [Reports]({{ site.baseurl }}/wiki/reports/).
