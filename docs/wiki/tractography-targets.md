---
layout: wiki
title: Network targets
permalink: /wiki/tractography-targets/
---

A flex-search, ex-search or mEx-search row can target the fibres between chosen brain regions. The chosen edges of the subject's [tractography]({{ site.baseurl }}/wiki/tractography/) network are written to a mask, which the search then uses as its target. A subject with no network is offered the tractography step instead.

{% include figure.html src="/assets/imgs/tract-renders/direction-superior.webp" width="480" alt="A dark, see-through head seen from above, nose at the top. Streamlines fan out from both thalami, in the middle, back and up into the parietal and occipital cortex of each hemisphere, colored mostly green and blue." caption="A network target before it becomes a mask: one subject's posterior thalamocortical preset, 18 edges and 1,407 streamlines, seen from above with the front at the top. Color is the fibre's local direction: red left–right, green front–back, blue up–down." %}

## Run it

In an Optimizer row, set **Target** to **Network**.

1. **Choose the network**: a preset, by region or by connection (see [Choosing a network](#choosing-a-network)).
2. **Create the mask.** Set the **Voxel density threshold**, the number of chosen streamlines that must cross a voxel for it to be in the mask, and press **Create mask**.

A network target is in subject space, and flex-search evaluates it on white matter. Ex-search's scores, `TImean_ROI` and the `Composite_Index` built on it, use the field inside the mask, not the fibres' direction. Changing the selection disables **Run** until you create the mask again, and a mask made before its tractogram or network was rebuilt is refused when you run.

To score a finished two-channel ex-search run along the fibres instead, use [Rank on a network]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run).

## Choosing a network

You choose part of the network, and the 3D pane draws it with its streamline count.

- **Preset**: frontal, posterior and temporal thalamocortical, hippocampal-cortical, cingulate-cortical, precentral-brainstem, insular-cortical, amygdala-cortical, basal ganglia-cortical and interhemispheric cortical. A preset is a set of regions on the subject's own labels, not an anatomical claim.
- **By region**: **From** regions and, optionally, **To** regions.
- **By connection**: seed regions, which you can click in the 3D pane, then edges from a table with `n`, the edge's streamlines, and `share`, their fraction of all labelled streamlines. Clicking a line in the 3D pane selects its edge. An edge below **Minimum streamlines per edge** cannot be chosen.

**Same-side thalamocortical presets.** Thalamocortical presets keep same-hemisphere connections by default, decided by the subject's atlas labels. This is a specificity convention, not a claim that crossed fibres are false. The count line, the Plan and a render's `network.json` state what was left out, and **Include opposite-hemisphere connections** adds it back, with `_with_opposite` on the network's name. No other way of choosing is filtered.

A [network render]({{ site.baseurl }}/wiki/tractography-renders/#more-ways-to-choose) starts from the same choices and has two more.

## What you get

`m2m_<id>/masks/tract-<name>.nii.gz`, with a `.json` beside it recording the selection. The search then writes its usual outputs: see [Flex-search]({{ site.baseurl }}/wiki/flex-search/) and [Ex-search]({{ site.baseurl }}/wiki/ex-search/).

## Check on one participant

A check on one adult participant asked two questions: are the [along-fibre quantities]({{ site.baseurl }}/wiki/tractography-analysis/#the-quantities) computed correctly, and does a montage optimised for a network target do better than a random montage? Tracking was not re-run: the check used an existing whole-brain tractogram of about 110,000 streamlines, already assigned to atlas regions. Fields are for two channels at 1 mA each.

### How it was checked

- **Head model and leadfield**: the participant's charm head model, and a leadfield on a 75-position 10-10 net plus reference, with 8 × 8 mm electrodes, 1 mm gel and 2 mm rubber, over white and grey matter.
- **Three tract targets**, each the voxels that at least one selected streamline crosses: **T1**, bilateral posterior thalamocortical, 18 region pairs, about 1,600 streamlines; **T2**, callosal between left and right superior frontal cortex, about 1,400; **T3**, left hippocampal-cortical, 44 region pairs, about 600.
- **Exhaustive search**: every two-channel montage of four distinct electrodes among the 19 positions of the 10-20 system, at least 15 mm apart, 11,628 montages. They were ordered three ways: by mean `TI_max` in the mask (ex-search's `TImean_ROI`), by `Composite_Index` (ex-search's default order) and by `ti_along` (what Rank on a network uses: the median over the tract's streamlines of each streamline's mean). "The optimum" for a score is the top of its order.
- **Flex-search** with its default settings (goal mean, 8 mm round electrodes) on each tract mask, on white matter, and each optimum simulated through the toolbox's own route.
- **Random reference**: 200 two-channel montages over all 76 net positions, drawn with a fixed seed, every electrode at least 15 mm from the others. Each optimum is compared with their mean.
- **Full simulations** of the optima, the highest random montages and three near-median random montages per tract, plus eight copies of one optimum with its electrodes moved 2–3 mm.
- **Separate code** that shares nothing with the toolbox, for reading the tractogram, tangents, finding each point's mesh element, the closed forms of `ti_along` and `ti_max`, and `ti_avg` as an average over 4,000 directions.

The search, the ranking and the along-fibre assessment gave the same results natively and in the toolbox's container, to 1.2e-15. Montages are written channel 1 / channel 2, for example C4-P7 / T8-P3.

### Along-fibre quantities

The separate code recomputed `ti_along`, `ti_max` and `ti_avg` at all 16.7 million streamline points. For `ti_along` and `ti_max` the median relative difference is 2.1e-8 (99th percentile 5.3e-8); for `ti_avg`, an average over 4,000 directions in the separate code, 4.6e-5 (3.2e-4). Per streamline, the means differ by about 1e-14. The only larger differences are 26 points the separate code failed to place inside large mesh elements.

{% include figure.html class="figure--plain" src="/assets/imgs/tract-check/recompute-light.webp" dark="/assets/imgs/tract-check/recompute-dark.webp" width="620" alt="Histogram of the relative difference per point between the separate code and the toolbox, on log axes. ti_along and ti_max peak near 3e-8 and end below 1e-7. ti_avg peaks near 1e-4 and ends below 1e-2. A few points, 26, sit at a relative difference near 1." caption="Relative difference per point, no unit, between the separate code and the toolbox, as the fraction of the 16.7 million points in each bin. The lowest bin holds every difference of 1e-12 or less. The bin near 1 holds the 26 points the separate code did not place." %}

With random unit vectors in place of the fibres' directions, `align_index` per streamline has mean 1.0000 (median 0.9997, SD 0.063), as its definition requires. With directions shuffled across points it is 0.934, because the shuffle keeps the tractogram's preferred axis; with the fibres' own directions, 0.730. Where the two channels' amplitudes are within 5 % of each other, `ti_avg / ti_max` follows the curve derived for equal amplitudes within 0.009 in every 10-degree bin of the angle between the channel fields. Mean `TI_max` in a tract mask agreed with a separate mesh-based computation to 0.4 %.

### Optima against random montages

Each optimum, scored on what it was optimised for, against the mean of the 200 random montages. Values in V/m, from the leadfield; "at or above" counts the random montages, of 200, that score at least as high.

| Tract | Optimised for | Montage | Value | Random mean ± SD | Over the mean | At or above |
|---|---|---|---|---|---|---|
| T1 | mask `TI_max` | C4-P7 / T8-P3 | 0.381 | 0.167 ± 0.070 | +129 %, 3.1 SD | 0 |
| T2 | mask `TI_max` | Fz-O1 / F4-P7 | 0.338 | 0.152 ± 0.068 | +122 %, 2.7 SD | 1 |
| T3 | mask `TI_max` | T7-O2 / C3-P8 | 0.328 | 0.159 ± 0.066 | +107 %, 2.6 SD | 0 |
| T1 | `ti_along` | F8-P3 / T8-Pz | 0.149 | 0.052 ± 0.024 | +186 %, 4.1 SD | 0 |
| T2 | `ti_along` | Fz-T8 / Cz-P8 | 0.131 | 0.052 ± 0.026 | +150 %, 3.0 SD | 3 |
| T3 | `ti_along` | Fp1-Pz / F7-P3 | 0.154 | 0.048 ± 0.020 | +219 %, 5.2 SD | 0 |

The random montages draw from all 76 positions, including some below the inion, such as I1 and I2; that is how a few reach T2's optima. Drawn instead from the search's own 11,628 candidates, none of 200 reaches either optimum on any tract (+104 % to +205 % over that mean).

Flex-search's optima, in full simulation, gave 0.455, 0.420 and 0.376 V/m on mask `TI_max` for T1, T2 and T3: +160 %, +162 % and +125 % over the random mean scaled by 1.05, the median ratio of a full simulation to the leadfield (see below). Each is above the ex-search mask `TI_max` optimum simulated the same way (0.415, 0.351 and 0.318 V/m). Flex-search places electrodes off the net, 6–28 mm from the nearest positions; the runs took 13, 37 and 6 minutes.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/random-light.webp" dark="/assets/imgs/tract-check/random-dark.webp" width="760" alt="Six histograms of 200 random montages, one row per tract. Left column: mean TI_max in the tract mask, with a line for the ex-search optimum and a dashed line for the flex-search optimum, both to the right of the random montages. Right column: ti_along, with a line for the ti_along optimum, to the right of the random montages for T1 and T3, and near the right tail for T2." caption="Each row is a tract, and each panel shows only the score its optimum maximised, in V/m: left, mean `TI_max` in the tract's mask; right, the median over streamlines of each streamline's mean `ti_along`. Grey: the number of the 200 random montages (all 76 positions) in each bin; the bins are shared by the three tracts on a score. The histograms and the solid lines are leadfield values. The dashed line is flex-search's optimum, a full-simulation value; a full simulation gives a median 1.05 times the leadfield's value for the same montage." %}

### Across scores and tracts

The three orders put different montages first:

| Tract | mask `TI_max` order | `Composite_Index` order | `ti_along` order |
|---|---|---|---|
| T1 | C4-P7 / T8-P3 | C4-P7 / P3-P4 | F8-P3 / T8-Pz |
| T2 | Fz-O1 / F4-P7 | F7-Fz / F4-O1 | Fz-T8 / Cz-P8 |
| T3 | T7-O2 / C3-P8 | T7-O2 / C3-T8 | Fp1-Pz / F7-P3 |

On the score it was not optimised for, each optimum is still above the random mean, by less: the mask `TI_max` optimum by +53 % to +127 % on `ti_along` (rank 55 to 1,634 of 11,628), and the `ti_along` optimum by +71 % to +87 % on mask `TI_max` (rank 149 to 419). The top of the `Composite_Index` order is +96 % to +119 % over the mean on mask `TI_max` and +34 % to +119 % on `ti_along`.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/specificity-light.webp" dark="/assets/imgs/tract-check/specificity-dark.webp" width="760" alt="Two tables of coloured cells. Rows are the montages optimised for each tract by each score, and for the two grey-matter end regions; columns are the three tracts they are scored on. Left, mean TI_max in the mask: a tract's own mean-TI_max optimum is highest on it, but other optima come close; for example the thalamus optimum gives +117 % on T2 against T2's own +122 %. Right, ti_along: each tract's ti_along optimum gives the highest value on its own tract, +186, +150 and +219 %." caption="Each montage scored on every tract, as the gain over the mean of the 200 random montages on that tract, in %. Rows: the optimum for a tract by mean `TI_max` in its mask (\"mask TI_max\") or by `ti_along` (\"ti_along rank\"), and the mean-`TI_max` optima of two grey-matter regions. Ringed: a tract's own two optima." %}

On mean `TI_max` in the mask, other montages came close to a tract's own optimum: on T2, the optimum for both thalami gives +117 % against T2's own +122 %. On `ti_along`, each tract's own optimum was highest on it, by a wide margin. On `ti_along`, a montage optimised for a grey-matter end region (both thalami for T1, the left hippocampus for T3) scored higher than the tract-mask optimum: 0.101 against 0.096 V/m on T1, 0.097 against 0.074 on T3, with the `ti_along` optima at 0.149 and 0.154.

### Leadfield against a full simulation

For the same montage, over 20 simulations scored on three tracts (60 pairs), a full simulation minus the leadfield's value has a median of +5.1 % on mask `TI_max` (−5.7 to +19.4 %) and +5.0 % on `ti_along` (−4.4 to +19.3 %). Channel by channel the difference is a scale factor of 0.93 to 1.28, with under 0.6 % difference in the field's shape. The two methods fix different boundary conditions. A leadfield prescribes the current at the electrodes, so the injected current is exact by construction. A simulation fixes the electrodes' voltages and then scales its field to the requested current, using an estimate of the current through the electrode-scalp interface. An error in that estimate scales a channel's whole field by one factor and leaves its shape alone, which matches what was measured.

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/fem-light.webp" dark="/assets/imgs/tract-check/fem-dark.webp" width="760" alt="Two scatter plots of the full simulation's value against the leadfield's for the same montage, for the three tracts. Left, mean TI_max in the mask; right, median ti_along. The points lie close to the line of equality, most a little above it." caption="The full simulation's value against the leadfield's for the same montage, in V/m: left, mean `TI_max` in the tract's mask; right, the median over streamlines of each streamline's mean `ti_along`. The dotted line marks equal values." %}

In full simulation, the ex-search optima are +90 % to +137 % over the random mean × 1.05 on mask `TI_max`, and +155 % to +263 % on `ti_along`. Moving the T1 mask `TI_max` optimum's electrodes 2–3 mm, in 8 copies, gives 0.396 ± 0.019 V/m on mask `TI_max` (4.8 %) and 0.099 ± 0.005 V/m on `ti_along` (5.1 %). That optimum's gap to the random mean is 12.6 times this SD on mask `TI_max` and 9.8 times on `ti_along`.

### Limits

- One participant: nothing here says how often a tract optimum beats random montages in other heads.
- Tracking was not re-run; errors of the tractogram, such as false or missing connections, pass straight into the targets.
- The comparison is with the mean random montage; the histograms show the whole distribution. The random mean itself is a leadfield value.
- The exhaustive search used 19 electrode positions and the random reference all 76; an exhaustive search over all 76 was not run.
- Along-fibre values depend on how the field is sampled within a mesh element: element values and values interpolated from the nodes differ by a median 13 % for `ti_along`.
- How much of the leadfield-to-simulation difference the boundary conditions account for was not measured.
- Each flex-search optimum comes from one run with its default single differential-evolution start.
- The full simulations covered 20 montages on the net and the three flex-search optima, not the `Composite_Index` tops of T2 and T3.
