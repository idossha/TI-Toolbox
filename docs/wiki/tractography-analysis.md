---
layout: wiki
title: Network analysis
permalink: /wiki/tractography-analysis/
---

Two ways to read a TI field along the streamlines of a subject's [tractography]({{ site.baseurl }}/wiki/tractography/) network: assess one simulation, or rank the montages of an ex-search run. A [check on one participant]({{ site.baseurl }}/wiki/tractography-targets/#check-on-one-participant) recomputed every along-fibre quantity with separate code and compared the ranking with random montages.

{% include figure.html src="/assets/imgs/tract-renders/ti_max-posterior.webp" width="480" alt="A dark, see-through head seen from behind, with electrodes on both sides. Streamlines run from both thalami up and back into the parietal and occipital cortex, colored from purple through pink to yellow; the yellow, strongest stretches lie low and to the sides, nearer the electrodes." caption="`TI_max` along the 1,407 streamlines of one subject's posterior thalamocortical preset for one simulation, seen from behind: purple 0, yellow 0.69 V/m, the 99.5th percentile along the drawn fibres. Over these streamlines the median `TI_max` is 0.364 V/m, `ti_along` 0.101 V/m and `align_index` 0.571." %}

## Assess a simulation

It needs a simulation of the subject. On **Extensions ▸ 3D visual exporter ▸ Networks**, press **Assess connections**. It samples the simulation's fields along every streamline. It also runs by itself when a [render]({{ site.baseurl }}/wiki/tractography-renders/) needs it.

The outputs are in `Simulations/<sim>/tract/`:

| File | Contents |
|---|---|
| `all.trx` | Streamlines with the fields along them, about 0.5 GB at 200,000 seeds |
| `edges.json` | Each edge's regions, streamline count and summary statistics |
| `connectome_<metric>.npz` | One region-by-region matrix per metric |
| `summary.json`, `streamline_metrics.npz`, `profiles.npz` | Whole-run summary, per-streamline values, per-edge profiles along the tract |

## Rank an ex-search run

It needs a two-channel ex-search run and a [network mask]({{ site.baseurl }}/wiki/tractography-targets/). On **Results**, open the run and use **Rank on a network**: choose one of the subject's current network masks and the montages to score, then press **Rank montages**. All montages of the run is the default, shown with the count and an estimated time. Top N by composite index is quicker, and can leave out what this ranking would put first.

The table shows each quantity's median over streamlines of each streamline's mean, its mean over all points, and the ranks by `ti_along` and by `ti_max`. Every row is in `tractography/ranking_<name>.csv`.

## The quantities

Every quantity is a field descriptor, not a prediction of activation, and none is marked as preferred. Here $$t$$ is the streamline's unit tangent at a point, and $$E_1$$, $$E_2$$ are the two channels' fields. `ti_max` and `ti_avg` are the `TI_max` and `TI_avg` of [Field definitions]({{ site.baseurl }}/wiki/field-definitions/#quantities-of-interest), sampled along the streamlines.

| Name | Definition | Units |
|---|---|---|
| `ti_along` | The TI envelope of the channel fields along $$t$$. For two channels, $$2\min(\lvert E_1 \cdot t \rvert, \lvert E_2 \cdot t \rvert)$$ | V/m |
| `ti_max` | The envelope's maximum over all directions | V/m |
| `ti_avg` | The envelope averaged over all directions | V/m |
| `align_index` | `ti_along / ti_avg`, per streamline as the ratio of their arc-length means. Above 1, more envelope along the streamline than along a random direction | none |
