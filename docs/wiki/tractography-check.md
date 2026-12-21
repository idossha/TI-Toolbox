---
layout: wiki
title: Network check
permalink: /wiki/tractography-check/
---

This page reports a check of the network tools on one adult participant with a T1-weighted head model and diffusion MRI. It asks whether the along-fibre quantities of [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/) are computed correctly, and whether a [network target]({{ site.baseurl }}/wiki/tractography-targets/) finds montages that do better than random ones. Tracking was not re-run: an existing whole-brain tractogram of about 110,000 streamlines, already assigned to atlas regions, was used as it is.

Every quantity here is a field descriptor. None is preferred over another, and none is a prediction of neural activation. Fields are for two channels at 1 mA each.

## The short answers

- **Are the along-fibre quantities computed correctly?** Yes. Separate code, sharing nothing with the toolbox, recomputed `ti_along`, `ti_max` and `ti_avg` at all 16.7 million streamline points and agreed to rounding error. With random directions in place of the fibres, `align_index` centres on 1, as its definition requires.
- **Does a network target beat a random montage?** On the score that was optimised, the optimum is far above a typical random montage, but only a little above the best of 200 random montages, and for one of three tracts it is below it.
- **Is the optimum specific to its tract?** It depends on the score. The montage with the highest mean `TI_max` in a tract's mask raised the field almost as much in the other tracts. Ranking montages by `ti_along` on the tract's streamlines ([Rank on a network]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run)) was specific to the tract. The two scores picked different montages.
- **Does the leadfield's score agree with a full simulation?** Within −6 % to +19 % for the same montage (median +5 %). The margins over the best random montage are often the same size as that difference, and as moving the electrodes 2–3 mm.

{: .next-screen}
## How it was checked

1. **Head model and leadfield.** The participant's SimNIBS charm head model, and a leadfield on a 75-position 10-10 net plus reference, with 8 × 8 mm elliptical electrodes, 1 mm gel and 2 mm rubber, on white and grey matter. The Simulator's default electrode is the same.
2. **Three tract targets**, made with the [Network targets]({{ site.baseurl }}/wiki/tractography-targets/) stage, each the voxels crossed by at least one selected streamline:
   - **T1**, a bilateral posterior thalamocortical bundle: 18 region pairs, about 1,600 streamlines.
   - **T2**, the callosal bundle between left and right superior frontal cortex: about 1,400 streamlines.
   - **T3**, left hippocampal-cortical connections: 44 region pairs, about 600 streamlines.
3. **Mean `TI_max` in the mask.** Every two-channel montage of four distinct electrodes among the 19 positions of the 10-20 system, at least 15 mm apart: 11,628 montages. Each is scored by the volume-weighted mean `TI_max` over the leadfield elements inside the mask, ex-search's `TImean_ROI`. The montage with the highest score is the optimum. Ex-search's own order, `Composite_Index`, multiplies this by focality and was not the order checked.
4. **`ti_along` on the streamlines.** The same 11,628 montages ranked the way Rank on a network ranks them: by the median, over the tract's streamlines, of each streamline's mean `ti_along` along its length.
5. **Random montages.** 200 two-channel montages drawn with a fixed seed from all 76 net positions, every electrode at least 15 mm from the others, scored by the same code. The random draws have a larger pool than the search, which favours them.
6. **Specificity.** Each tract's two optima, and the optima of two grey-matter end regions (both thalami, and the left hippocampus), scored on every tract.
7. **Full simulations.** The optima, the best random montages and near-median random montages simulated with the Simulator, the same two scores computed from the simulated fields, and each channel's simulated field compared with the leadfield's by a least-squares scale. Eight copies of one optimum, with its electrodes moved 2–3 mm along the scalp, give the spread that a small placement error alone produces.
8. **Separate recomputation.** Separate code for reading the tractogram, resampling, tangents, finding the mesh element of each point, the closed forms of `ti_along` and `ti_max`, and `ti_avg` as an average over 4,000 directions. Random unit tangents, and tangents shuffled across points, are the two null cases. The closed forms were also checked against sweeps of 200,000 directions.
9. **Two environments.** The search, the ranking and the along-fibre assessment gave the same results natively and in the toolbox's container: the largest difference was 1.2e-15, in the ranking.

## Along-fibre quantities

| Quantity, per point (16.7 million points) | Median relative difference | 99th percentile |
|---|---|---|
| `ti_along` | 2.1e-8 | 5.3e-8 |
| `ti_max` | 2.1e-8 | 5.3e-8 |
| `ti_avg` (separate code: an average over 4,000 directions) | 4.6e-5 | 3.2e-4 |

Per streamline, the mean differs by about 1e-14. The only larger differences, at 26 points, are points the separate code failed to place inside large mesh elements; SimNIBS places each of them strictly inside one.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/recompute-light.webp" dark="/assets/imgs/tract-check/recompute-dark.webp" width="620" alt="Histogram of the relative difference per point between the separate code and the toolbox, on log axes. ti_along and ti_max peak near 3e-8 and end below 1e-7. ti_avg peaks near 1e-4 and ends below 1e-2. A few points, 26, sit at a relative difference near 1." caption="Relative difference per point, no unit, between the separate code and the toolbox, as the fraction of the 16.7 million points in each bin. The lowest bin holds every difference of 1e-12 or less. The bin near 1 holds the 26 points the separate code did not place." %}

| Directions used for `align_index` | Median | Mean | SD |
|---|---|---|---|
| random unit vectors | 0.9997 | 1.0000 | 0.063 |
| shuffled across points | 0.931 | 0.934 | 0.072 |
| the fibres' own | 0.707 | 0.730 | 0.219 |

Shuffled directions keep the tractogram's preferred axis, since the streamlines do not point equally in every direction, so that case sits below 1.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/align-null-light.webp" dark="/assets/imgs/tract-check/align-null-dark.webp" width="620" alt="Histograms of align_index per streamline for one field. With random directions the values centre on 1. With directions shuffled across points they centre a little below 1, near 0.93. With the fibres' own directions they spread widely around 0.7." caption="`align_index` per streamline, no unit, for one field and 110,049 streamlines, as the fraction of streamlines in each bin. The dotted line is 1." %}

Where the two channels' amplitudes are within 5 % of each other, `ti_avg / ti_max` follows the curve derived for equal amplitudes within 0.009 in every 10-degree bin of the angle between the channel fields. The toolbox's voxel value of mean `TI_max` in a tract mask agreed with a separate mesh-based computation to 0.4 %.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/angle-light.webp" dark="/assets/imgs/tract-check/angle-dark.webp" width="620" alt="ti_avg divided by ti_max against the angle between the two channel fields. The derived curve falls from 0.5 at 0 degrees to about 0.37 near 60 degrees and rises to about 0.41 at 90 degrees. The median of the points in each 10-degree bin lies on the curve." caption="`ti_avg / ti_max`, no unit, against the angle between the two channel fields in degrees, folded to 0–90. The line is derived for equal amplitudes; the dots are the medians of the points in each 10-degree bin." %}

## Optima against random montages

From the leadfield, in V/m. "At or above" counts the random montages that score at least as high as the optimum.

Mean `TI_max` in the tract's mask:

| Tract | Optimum | Random median (IQR) | Best random | At or above | Over median | Over best random |
|---|---|---|---|---|---|---|
| T1 | 0.381 | 0.162 (0.112–0.214) | 0.355 | 0 | +135 % | +7.5 % |
| T2 | 0.338 | 0.148 (0.100–0.208) | 0.367 | 1 | +128 % | −8.1 % |
| T3 | 0.328 | 0.148 (0.111–0.210) | 0.311 | 0 | +123 % | +5.5 % |

Median over the tract's streamlines of each streamline's mean `ti_along`:

| Tract | Optimum | Random median (IQR) | Best random | At or above | Over median | Over best random |
|---|---|---|---|---|---|---|
| T1 | 0.149 | 0.052 (0.032–0.069) | 0.133 | 0 | +189 % | +11.9 % |
| T2 | 0.131 | 0.047 (0.035–0.066) | 0.151 | 3 | +178 % | −13.5 % |
| T3 | 0.154 | 0.047 (0.033–0.061) | 0.105 | 0 | +230 % | +46.6 % |

For T2 the best random montages use electrode positions outside the search's 19.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/random-light.webp" dark="/assets/imgs/tract-check/random-dark.webp" width="760" alt="Six histograms, one row per tract and one column per score, of 200 random montages, with vertical lines for the optima and the best random montage. For T1 and T3 each score's own optimum is to the right of every random montage. For T2 the best random montage is to the right of both optima." caption="Each row is a tract; left, mean `TI_max` in the tract's mask; right, the median over streamlines of each streamline's mean `ti_along`; both in V/m, from the leadfield, at 1 mA per channel. Grey: the number of the 200 random montages in each bin. The end-region optimum is drawn for T1 (both thalami) and T3 (left hippocampus)." %}

The two scores pick different montages. Scored on `ti_along`, the mean-`TI_max` optimum was beaten by 7 (T1), 5 (T2) and 21 (T3) of the 200 random montages. Among about 11,850 ranked montages, the `ti_along` optimum ranked 197th (T1), 49th (T2) and 571st (T3) by `TI_max` on the bundle.

## Specificity

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/specificity-light.webp" dark="/assets/imgs/tract-check/specificity-dark.webp" width="760" alt="Two tables of coloured cells. Rows are the montages optimised for each tract by each score, and for the two grey-matter end regions; columns are the three tracts they are scored on. Left, mean TI_max in the mask: a tract's own mean-TI_max optimum is highest on it, but other optima come close, for example the thalamus optimum gives +123 % on T2 against T2's own +128 %. Right, ti_along: each tract's ti_along optimum gives the highest value on its own tract, +189, +178 and +230 %." caption="Each montage scored on every tract, as the gain over the median of the 200 random montages on that tract, in %. Rows: the optimum for a tract by mean `TI_max` in its mask (\"mask TI_max\") or by `ti_along` (\"ti_along rank\"), and the mean-`TI_max` optima of two grey-matter regions. Ringed: a tract's own two optima." %}

A montage optimised for the grey-matter end region gave a higher `ti_along` on the tract than the tract-mask optimum did. `ti_along` on the tract, in V/m:

| Tract | Mask optimum | End-region optimum | `ti_along` optimum |
|---|---|---|---|
| T1 | 0.096 | 0.101 (both thalami) | 0.149 |
| T3 | 0.074 | 0.097 (left hippocampus) | 0.154 |

## Leadfield against a full simulation

For the same montage, the full simulation minus the leadfield's value, over 20 simulations scored on three tracts (60 pairs): mean `TI_max` in the mask, median +5.1 % (from −5.7 to +19.4 %); `ti_along`, median +5.0 % (from −4.4 to +19.3 %). Channel by channel the difference is a scale factor of 0.93 to 1.28, with under 0.6 % difference in the field's shape. Its cause is not established.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/fem-light.webp" dark="/assets/imgs/tract-check/fem-dark.webp" width="760" alt="Two scatter plots of the full simulation's value against the leadfield's for the same montage, for the three tracts. Left, mean TI_max in the mask; right, median ti_along. The points lie close to the line of equality, most a little above it." caption="The full simulation's value against the leadfield's for the same montage, in V/m: left, mean `TI_max` in the tract's mask; right, the median over streamlines of each streamline's mean `ti_along`. The dotted line marks equal values." %}

The order of each optimum and the best random montage, in the full simulations, on the optimum's own tract (V/m):

| Tract and score | Optimum | Best random | Difference |
|---|---|---|---|
| T1, mean `TI_max` in mask | 0.415 | 0.393 | +5.8 % |
| T1, `ti_along` | 0.167 | 0.132 | +26 % |
| T2, mean `TI_max` in mask | 0.351 | 0.387 | −9.2 % |
| T2, `ti_along` | 0.140 | 0.164 | −14.5 % |
| T3, mean `TI_max` in mask | 0.318 | 0.315 | +1.0 % |
| T3, `ti_along` | 0.184 | 0.103 | +80 % |

With the T1 mean-`TI_max` optimum's electrodes moved 2–3 mm (8 copies), mean `TI_max` was 0.396 ± 0.019 V/m (4.8 %, from 0.373 to 0.432) and `ti_along` 0.099 ± 0.005 V/m (5.1 %). Some moved copies scored higher than the optimum itself, and the best random montage, 0.393, is inside that range.

## Limits

- One participant. Nothing here says how often a tract optimum beats random montages in other heads.
- The search used 19 electrode positions and the random draws 76; T2's best random montages use positions the search could not. A larger pool for the search was not tested.
- The margin over the best of 200 random montages, 5–12 % in four of the six cases, is the same size as the leadfield's difference from a full simulation and as the effect of moving the electrodes 2–3 mm.
- Mean `TI_max` in a tract's mask and `ti_along` on its streamlines are different scores that pick different montages; only the second was specific to the tract here.
- Errors of the tractogram, false or missing connections, pass straight into the targets.
- Along-fibre values depend on how the field is sampled within a mesh element: element values and values interpolated from the nodes differ by a median 13 % for `ti_along`.
- The full simulations covered 20 montages (both optima, the best random montage and three near-median random montages per tract, where distinct), not all 200 random montages.

## Not tested

- **Tractography itself.** Tracking was not re-run, and the tracking stage has no check on this data.
- **Flex-search with a network target.** Only exhaustive search over the 10-20 positions and Rank on a network were checked.
- **Other heads.**
