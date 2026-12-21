---
layout: wiki
title: Network check
permalink: /wiki/tractography-check/
---

This page reports a check of the network tools on one adult participant with a T1-weighted head model and diffusion MRI. It asks two questions. Are the along-fibre quantities of [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/) computed correctly? And does a montage optimised for a [network target]({{ site.baseurl }}/wiki/tractography-targets/) do better than a random montage? Tracking was not re-run: the check used an existing whole-brain tractogram of about 110,000 streamlines, already assigned to atlas regions, as it is.

Every quantity here is a field descriptor. None is preferred over another, and none is a prediction of neural activation. Fields are for two channels at 1 mA each.

## The short answers

- **Are the along-fibre quantities computed correctly?** Yes. Separate code that shares nothing with the toolbox recomputed `ti_along`, `ti_max` and `ti_avg` at all 16.7 million streamline points, and the two agree to rounding error. With random directions in place of the fibres, `align_index` centres on 1, as its definition requires.
- **Does an optimised montage beat a random one?** Yes, on the score it was optimised for, for all three tracts. Each optimum is compared with the mean of 200 random montages:
  - optimised for mean `TI_max` in the tract's mask: +107 % to +129 % above the mean (2.6 to 3.1 SD);
  - optimised for `ti_along` on the streamlines: +150 % to +219 % above the mean (3.0 to 5.2 SD);
  - flex-search, in full simulation: +125 % to +162 % above the mean on mask `TI_max`.
- **Is the optimum specific to its tract?** That depends on the score.
  - The montage with the highest mean `TI_max` in a tract's mask raised the field almost as much in the other tracts.
  - Ranking by `ti_along` ([Rank on a network]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run)) was specific to the tract.
  - The two scores picked different montages.
- **Does the leadfield's score agree with a full simulation?** Within −6 % to +19 % for the same montage, median +5 %. For T1, the gap between the optimum and the mean random montage is 12.6 times the spread from moving the optimum's electrodes 2–3 mm on mask `TI_max`, and 9.8 times on `ti_along`.

{: .next-screen}
## How it was checked

1. **Head model and leadfield.** The participant's SimNIBS charm head model, and a leadfield on a 75-position 10-10 net plus reference. The electrodes were 8 × 8 mm ellipses with 1 mm gel and 2 mm rubber, and the leadfield covered white and grey matter. The Simulator's default electrode is the same.
2. **Three tract targets**, made with the [Network targets]({{ site.baseurl }}/wiki/tractography-targets/) stage. Each target is the set of voxels that at least one selected streamline crosses:
   - **T1**, a bilateral posterior thalamocortical bundle: 18 region pairs, about 1,600 streamlines.
   - **T2**, the callosal bundle between left and right superior frontal cortex: about 1,400 streamlines.
   - **T3**, left hippocampal-cortical connections: 44 region pairs, about 600 streamlines.
3. **Exhaustive search.** Every two-channel montage of four distinct electrodes among the 19 positions of the 10-20 system, at least 15 mm apart: 11,628 montages. Three orders of the same montages appear on this page:
   - **mask `TI_max` order**: the highest volume-weighted mean `TI_max` over the leadfield elements inside the mask, ex-search's `TImean_ROI`;
   - **`Composite_Index` order**: the highest `TImean_ROI` × focality, which is ex-search's own default order;
   - **`ti_along` order**: the order Rank on a network uses. A montage's score is the median, over the tract's streamlines, of each streamline's mean `ti_along` along its length.

   "The optimum" for a score is the top of its order.
4. **Flex-search.** The toolbox's flex-search with its default settings: goal mean, 1 mA per channel, 8 mm round electrodes. The tract mask was the target, on white matter, and the electrodes were placed freely on the scalp. Each optimum was simulated through the toolbox's own route for simulating a flex-search result, and scored like the other simulations. Flex-search's ROI confirmation was switched off for these runs.
5. **Two random references**, both scored by the same code:
   - **all 76 net positions**: 200 two-channel montages drawn with a fixed seed, every electrode at least 15 mm from the others;
   - **the same pool as the search**: 200 montages drawn with a fixed seed from the search's own 11,628 candidates.

   For each optimum the page reports the random mean and SD (n = 200), the gain over the mean, the distance from the mean in SD, and how many of the 200 are at or above it.
6. **Specificity.** Each tract's two optima, and the mean-`TI_max` optima of two grey-matter end regions (both thalami, and the left hippocampus), scored on every tract.
7. **Full simulations.** The optima, the highest random montages and three near-median random montages per tract were simulated with the Simulator, and the same two scores were computed from the simulated fields. Each channel's simulated field was compared with the leadfield's by a least-squares scale. Eight copies of one optimum, with its electrodes moved 2–3 mm along the scalp, give the spread that a small placement error alone produces.
8. **Separate recomputation.** Separate code for:
   - reading the tractogram, resampling and tangents;
   - finding the mesh element of each point;
   - the closed forms of `ti_along` and `ti_max`;
   - `ti_avg` as an average over 4,000 directions.

   Random unit tangents, and tangents shuffled across points, are the two null cases. The closed forms were also checked against sweeps of 200,000 directions.
9. **Two environments.** The search, the ranking and the along-fibre assessment gave the same results natively and in the toolbox's container. The largest difference was 1.2e-15, in the ranking.

Montages are written as their two pairs, channel 1 / channel 2: for example C4-P7 / T8-P3.

## Along-fibre quantities

| Quantity, per point (16.7 million points) | Median relative difference | 99th percentile |
|---|---|---|
| `ti_along` | 2.1e-8 | 5.3e-8 |
| `ti_max` | 2.1e-8 | 5.3e-8 |
| `ti_avg` (separate code: an average over 4,000 directions) | 4.6e-5 | 3.2e-4 |

Per streamline, the mean differs by about 1e-14. The only larger differences are at 26 points that the separate code failed to place inside large mesh elements; SimNIBS places each of them strictly inside one.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/recompute-light.webp" dark="/assets/imgs/tract-check/recompute-dark.webp" width="620" alt="Histogram of the relative difference per point between the separate code and the toolbox, on log axes. ti_along and ti_max peak near 3e-8 and end below 1e-7. ti_avg peaks near 1e-4 and ends below 1e-2. A few points, 26, sit at a relative difference near 1." caption="Relative difference per point, no unit, between the separate code and the toolbox, as the fraction of the 16.7 million points in each bin. The lowest bin holds every difference of 1e-12 or less. The bin near 1 holds the 26 points the separate code did not place." %}

| Directions used for `align_index` | Median | Mean | SD |
|---|---|---|---|
| random unit vectors | 0.9997 | 1.0000 | 0.063 |
| shuffled across points | 0.931 | 0.934 | 0.072 |
| the fibres' own | 0.707 | 0.730 | 0.219 |

Shuffled directions sit below 1 because they keep the tractogram's preferred axis: the streamlines do not point equally in every direction.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/align-null-light.webp" dark="/assets/imgs/tract-check/align-null-dark.webp" width="620" alt="Histograms of align_index per streamline for one field. With random directions the values centre on 1. With directions shuffled across points they centre a little below 1, near 0.93. With the fibres' own directions they spread widely around 0.7." caption="`align_index` per streamline, no unit, for one field and 110,049 streamlines, as the fraction of streamlines in each bin. The dotted line is 1." %}

The check also compared `ti_avg / ti_max` with the curve derived for equal amplitudes, at the points where the two channels' amplitudes are within 5 % of each other. The ratio follows the curve within 0.009 in every 10-degree bin of the angle between the channel fields. The toolbox's voxel value of mean `TI_max` in a tract mask agreed with a separate mesh-based computation to 0.4 %.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/angle-light.webp" dark="/assets/imgs/tract-check/angle-dark.webp" width="620" alt="ti_avg divided by ti_max against the angle between the two channel fields. The derived curve falls from 0.5 at 0 degrees to about 0.37 near 60 degrees and rises to about 0.41 at 90 degrees. The median of the points in each 10-degree bin lies on the curve." caption="`ti_avg / ti_max`, no unit, against the angle between the two channel fields in degrees, folded to 0–90. The line is derived for equal amplitudes; the dots are the medians of the points in each 10-degree bin." %}

## Optima against random montages

Each optimum is scored only on what it was optimised for. The reference is 200 random montages from all 76 net positions, from the leadfield, with values in V/m. "At or above" counts the random montages, of 200, that score at least as high as the optimum.

Ex-search optimum, mask `TI_max` order, scored on mean `TI_max` in the tract's mask:

| Tract | Montage | Value (V/m) | Random mean ± SD | Over the mean | SD from the mean | At or above |
|---|---|---|---|---|---|---|
| T1 | C4-P7 / T8-P3 | 0.381 | 0.167 ± 0.070 | +129 % | 3.1 | 0 |
| T2 | Fz-O1 / F4-P7 | 0.338 | 0.152 ± 0.068 | +122 % | 2.7 | 1 |
| T3 | T7-O2 / C3-P8 | 0.328 | 0.159 ± 0.066 | +107 % | 2.6 | 0 |

`ti_along` order (Rank on a network), scored on the median over the tract's streamlines of each streamline's mean `ti_along`:

| Tract | Montage | Value (V/m) | Random mean ± SD | Over the mean | SD from the mean | At or above |
|---|---|---|---|---|---|---|
| T1 | F8-P3 / T8-Pz | 0.149 | 0.052 ± 0.024 | +186 % | 4.1 | 0 |
| T2 | Fz-T8 / Cz-P8 | 0.131 | 0.052 ± 0.026 | +150 % | 3.0 | 3 |
| T3 | Fp1-Pz / F7-P3 | 0.154 | 0.048 ± 0.020 | +219 % | 5.2 | 0 |

Flex-search optimum, scored on mean `TI_max` in the tract's mask, from a full simulation. A full simulation gives a median 1.05 times the leadfield's value for the same montage, so the leadfield random mean is scaled by 1.05 here. The last column compares with three near-median random montages that were also simulated.

| Tract | Electrodes, nearest labels | Value (V/m) | Over mean × 1.05 | Over near-median, simulated |
|---|---|---|---|---|
| T1 | near CP4-PO7 / PO7-CP4 | 0.455 | +160 % | +175 % |
| T2 | near FCz-Iz / I2-FCz | 0.420 | +162 % | +176 % |
| T3 | near P9-C2 / P9-C2 | 0.376 | +125 % | +140 % |

Flex-search places electrodes off the net, so the labels are the nearest positions, 6–28 mm away. Two of T2's electrodes sit 25–28 mm from Iz and I2. The three runs took 13, 37 and 6 minutes. On mask `TI_max`, each flex-search optimum is above the ex-search mask `TI_max` optimum simulated the same way: 0.415, 0.351 and 0.318 V/m.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/random-light.webp" dark="/assets/imgs/tract-check/random-dark.webp" width="760" alt="Six histograms of 200 random montages, one row per tract. Left column: mean TI_max in the tract mask, with a line for the ex-search optimum and a dashed line for the flex-search optimum, both to the right of the random montages. Right column: ti_along, with a line for the ti_along optimum, to the right of the random montages for T1 and T3, and near the right tail for T2." caption="Each row is a tract, and each panel shows only the score its optimum maximised, in V/m: left, mean `TI_max` in the tract's mask; right, the median over streamlines of each streamline's mean `ti_along`. Grey: the number of the 200 random montages (all 76 positions) in each bin; the bins are shared by the three tracts on a score. The histograms and the solid lines are leadfield values. The dashed line is flex-search's optimum, a full-simulation value; a full simulation gives a median 1.05 times the leadfield's value for the same montage." %}

The random montages from all 76 positions draw from a larger pool than the search's 19 positions. That pool includes positions below the inion, such as I1 and I2. This is why, on T2, 1 random montage reaches the mask `TI_max` optimum and 3 reach the `ti_along` optimum. Drawn from the search's own candidates instead, none of the 200 reaches either optimum on any tract (values in V/m):

| Tract | Optimised for | Same-pool mean ± SD | Over the mean | SD from the mean | At or above |
|---|---|---|---|---|---|
| T1 | mask `TI_max` | 0.176 ± 0.067 | +117 % | 3.1 | 0 |
| T1 | `ti_along` | 0.056 ± 0.025 | +165 % | 3.7 | 0 |
| T2 | mask `TI_max` | 0.166 ± 0.059 | +104 % | 2.9 | 0 |
| T2 | `ti_along` | 0.054 ± 0.021 | +141 % | 3.7 | 0 |
| T3 | mask `TI_max` | 0.161 ± 0.062 | +104 % | 2.7 | 0 |
| T3 | `ti_along` | 0.051 ± 0.023 | +205 % | 4.4 | 0 |

Each optimum is first of all 11,628 candidates on its own score; for mask `TI_max` that is true by construction.

## Across scores

This section scores each optimum on the score it was not optimised for, and adds ex-search's default order. It is a separate finding from the table above. The two scores pick different montages:

| Tract | mask `TI_max` order | `Composite_Index` order | `ti_along` order |
|---|---|---|---|
| T1 | C4-P7 / T8-P3 | C4-P7 / P3-P4 | F8-P3 / T8-Pz |
| T2 | Fz-O1 / F4-P7 | F7-Fz / F4-O1 | Fz-T8 / Cz-P8 |
| T3 | T7-O2 / C3-P8 | T7-O2 / C3-T8 | Fp1-Pz / F7-P3 |

Each optimum on the other score, against the random mean of all 76 positions, with its rank among the 11,628 candidates:

| Tract | mask `TI_max` optimum, on `ti_along` | `ti_along` optimum, on mask `TI_max` |
|---|---|---|
| T1 | 0.096 V/m, +84 %, 1.9 SD, 7 at or above; rank 660 | 0.312 V/m, +87 %, 2.1 SD, 3 at or above; rank 149 |
| T2 | 0.119 V/m, +127 %, 2.5 SD, 5 at or above; rank 55 | 0.280 V/m, +84 %, 1.9 SD, 5 at or above; rank 243 |
| T3 | 0.074 V/m, +53 %, 1.3 SD, 21 at or above; rank 1,634 | 0.272 V/m, +71 %, 1.7 SD, 11 at or above; rank 419 |

The `ti_along` optimum was also ranked by the median over streamlines of each streamline's mean `ti_max` on the bundle. It came 197th of 11,838 on T1, 49th of 11,840 on T2 and 571st of 11,842 on T3. Each ranked set is the 11,628 candidates, the 200 random montages from all 76 positions, and the study's named optima not already among them (10, 12 and 14).

Ex-search's default order, `Composite_Index`, puts a different montage first for all three tracts:

| Tract | Top of `Composite_Index` order | Mean `TI_max` in mask | `ti_along` |
|---|---|---|---|
| T1 | C4-P7 / P3-P4 | 0.364 V/m, +119 %, 2.8 SD | 0.086 V/m, +66 %, 1.5 SD |
| T2 | F7-Fz / F4-O1 | 0.310 V/m, +103 %, 2.3 SD | 0.114 V/m, +119 %, 2.4 SD |
| T3 | T7-O2 / C3-T8 | 0.311 V/m, +96 %, 2.3 SD | 0.065 V/m, +34 %, 0.8 SD |

In a full simulation the T1 `Composite_Index` top gives 0.401 V/m on mask `TI_max` and 0.095 V/m on `ti_along`.

Flex-search's optima, scored on `ti_along` in full simulation, gave 0.126 V/m (T1), 0.208 V/m (T2) and 0.096 V/m (T3). These are +131 %, +278 % and +90 % over the random mean × 1.05. On T3 that is below the `ti_along`-order optimum simulated the same way, 0.184 V/m.

### Specificity

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/specificity-light.webp" dark="/assets/imgs/tract-check/specificity-dark.webp" width="760" alt="Two tables of coloured cells. Rows are the montages optimised for each tract by each score, and for the two grey-matter end regions; columns are the three tracts they are scored on. Left, mean TI_max in the mask: a tract's own mean-TI_max optimum is highest on it, but other optima come close; for example the thalamus optimum gives +117 % on T2 against T2's own +122 %. Right, ti_along: each tract's ti_along optimum gives the highest value on its own tract, +186, +150 and +219 %." caption="Each montage scored on every tract, as the gain over the mean of the 200 random montages on that tract, in %. Rows: the optimum for a tract by mean `TI_max` in its mask (\"mask TI_max\") or by `ti_along` (\"ti_along rank\"), and the mean-`TI_max` optima of two grey-matter regions. Ringed: a tract's own two optima." %}

On `ti_along` along the tract, a montage optimised for the grey-matter end region scored higher than the tract-mask optimum. Values in V/m:

| Tract | Mask optimum | End-region optimum | `ti_along` optimum |
|---|---|---|---|
| T1 | 0.096 | 0.101 (both thalami) | 0.149 |
| T3 | 0.074 | 0.097 (left hippocampus) | 0.154 |

## Leadfield against a full simulation

For the same montage, the full simulation minus the leadfield's value, over 20 simulations scored on three tracts (60 pairs):

- mean `TI_max` in the mask: median +5.1 %, from −5.7 to +19.4 %;
- `ti_along`: median +5.0 %, from −4.4 to +19.3 %.

The median ratio of full simulation to leadfield is 1.05 for both. Channel by channel the difference is a scale factor of 0.93 to 1.28, with under 0.6 % difference in the field's shape. The two methods fix different boundary conditions. A leadfield prescribes the current at the electrodes, so the injected current is exact by construction. A simulation fixes the electrodes' voltages and then scales its field to the requested current, using an estimate of the current through the electrode-scalp interface. An error in that estimate scales a channel's whole field by one factor and leaves its shape alone, which matches what was measured. How much of the difference it accounts for was not measured.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/fem-light.webp" dark="/assets/imgs/tract-check/fem-dark.webp" width="760" alt="Two scatter plots of the full simulation's value against the leadfield's for the same montage, for the three tracts. Left, mean TI_max in the mask; right, median ti_along. The points lie close to the line of equality, most a little above it." caption="The full simulation's value against the leadfield's for the same montage, in V/m: left, mean `TI_max` in the tract's mask; right, the median over streamlines of each streamline's mean `ti_along`. The dotted line marks equal values." %}

Each ex-search optimum in full simulation, on the score it was optimised for. The comparisons are with the random mean × 1.05 and with the three simulated near-median random montages:

| Tract | Optimised for | Value (V/m) | Over mean × 1.05 | Over near-median, simulated |
|---|---|---|---|---|
| T1 | mask `TI_max` | 0.415 | +137 % | +151 % |
| T1 | `ti_along` | 0.167 | +206 % | +254 % |
| T2 | mask `TI_max` | 0.351 | +119 % | +131 % |
| T2 | `ti_along` | 0.140 | +155 % | +143 % |
| T3 | mask `TI_max` | 0.318 | +90 % | +103 % |
| T3 | `ti_along` | 0.184 | +263 % | +213 % |

The T1 mask `TI_max` optimum was also simulated with its electrodes moved 2–3 mm, in 8 copies:

- mean `TI_max`: 0.396 ± 0.019 V/m (4.8 %, from 0.373 to 0.432);
- `ti_along`: 0.099 ± 0.005 V/m (5.1 %).

The same montage's gap to the mean random montage, measured as full simulation minus the random mean × 1.05, is 0.240 V/m in mask `TI_max`, 12.6 times that SD. In `ti_along` it is 0.050 V/m, 9.8 times that SD.

## Limits

- One participant. Nothing here says how often a tract optimum beats random montages in other heads.
- The comparison is with the mean random montage. On T2 a few random montages from the larger pool reach the optimum; the histograms show the whole distribution.
- The exhaustive search used 19 electrode positions, and the larger random reference draws from all 76. Flex-search places electrodes freely and has no pool.
- Mean `TI_max` in a tract's mask and `ti_along` on its streamlines are different scores that pick different montages. Only the second was specific to the tract here.
- Errors of the tractogram, such as false or missing connections, pass straight into the targets.
- Along-fibre values depend on how the field is sampled within a mesh element. Element values and values interpolated from the nodes differ by a median 13 % for `ti_along`.
- The leadfield's difference from a full simulation is a per-channel scale. The two fix different boundary conditions, current at the electrodes against voltage scaled to the requested current, and how much of the difference that accounts for was not measured.
- The full simulations covered 20 montages on the net plus the three flex-search optima, not all 200 random montages. The random mean itself is a leadfield value.
- Each flex-search optimum comes from one run with its default single differential-evolution start.

## Not tested

- **Tracking itself.** Tracking was not re-run, and the tracking stage has no check on this data.
- **Other heads.**
- **An exhaustive search over all 76 net positions.**
- **A second flex-search start.**
- **The `Composite_Index` tops of T2 and T3 in full simulation.**
- **The size of the boundary-condition effect** on the leadfield's difference from a full simulation.
