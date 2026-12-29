---
layout: wiki
title: Network analysis
permalink: /wiki/tractography-analysis/
---

Two ways to read a TI field along the streamlines of a subject's [tractography]({{ site.baseurl }}/wiki/tractography/) network: measure a network in a simulation, for one subject or [several](#compare-subjects), or rank the montages of an ex-search run. A [check on one participant]({{ site.baseurl }}/wiki/tractography-targets/#check-on-one-participant) recomputed every along-fibre quantity with separate code and compared the ranking with random montages.

{% include figure.html src="/assets/imgs/tract-renders/ti_max-posterior.webp" width="480" alt="A dark, see-through head seen from behind, with electrodes on both sides. Streamlines run from both thalami up and back into the parietal and occipital cortex, colored from purple through pink to yellow; the yellow, strongest stretches lie low and to the sides, nearer the electrodes." caption="`TI_max` along the 1,407 streamlines of one subject's posterior thalamocortical preset for one simulation, seen from behind: purple 0, yellow 0.69 V/m, the 99.5th percentile along the drawn fibres. Over these streamlines the median `TI_max` is 0.364 V/m, `ti_along` 0.101 V/m and `align_index` 0.571." %}

## Measure a network in a simulation {#assess-a-simulation}

It needs a simulation of the subject and the subject's [tractography]({{ site.baseurl }}/wiki/tractography/). A subject with no network is offered the tractography step.

1. On the [Analyzer]({{ site.baseurl }}/wiki/analyzer/), choose the subject and the simulation, then open the row's **Job settings** and pick **Network** as the target.
2. Choose the network as for an optimizer ([Choosing a network]({{ site.baseurl }}/wiki/tractography-targets/#choosing-a-network)). No mask is needed, because the fields are read along the streamlines themselves. The 3D pane shows the network you chose.
3. Press **Run analysis**. If the simulation already holds a network of that name, you are asked before it is replaced.

**Results ▸ Analyses** then lists the network. It shows [four quantities](#the-quantities) over all its streamlines, and a table of its connections that sorts by any column. Under them are a histogram of the streamlines' mean `TI_max` and `ti_along`, whose lines are the medians in the table, and, when TetraVox is installed, a picture of the network. The picture shows the fibres in 3D, from the direction that spreads them out most, and on three slices through the densest part of the network; a slice shows the fibres within 5 mm of it. Color is `ti_along` in V/m, from 0 to the 99.9th percentile along the network. **Open in viewer** opens the network in TetraVox: its fibres colored by `ti_along`, inside a see-through cortex and over the T1. `ti_max` is a second layer, hidden until you turn it on. Each layer has its own color bar.

A run reads the fields along the network's own streamlines only, which usually takes less than a minute.

**Strongest here** instead takes the top connections of this simulation, 10 unless you change it, among all of the brain's, in a metric you name. For that, the fields have to be read along the whole tractogram: press **Measure every connection**. The job takes several minutes, and the metrics are offered when it is done. It is needed again only when that measurement is [out of date](#up-to-date). Give the row another simulation and it takes that simulation's top connections, or its target is cleared with the reason.

### When a measurement is up to date {#up-to-date}

A measurement is up to date while the files it was made from hold the same content: the simulation's channel meshes, `tractogram.trx` and `network.npz`. File dates do not count, so a copied project keeps its measurements up to date.

- **Out of date**: you ran the simulation again with another result or another number of channels, rebuilt the tractography, or deleted only some of the channel meshes. The network stays listed and in **Results**, but is not drawn or compared until it is measured again. Deleting the tractogram, the network file or all the channel meshes does not put it out of date.
- **Not confirmed**: a cancelled run left the network's file, or the file cannot be read, such as an online-only one in a synced folder. The network is listed, but not used and not shown in **Results**. A file that can be read again is used again.
- **Measured by an earlier version**: judged by file dates until something new is measured in that simulation. If you copy the project before that without its dates, a network can read as out of date or, more rarely, a real change can be missed. After it, a copy changes nothing, except that a network can still have to be measured again. If you cancel a measurement of the whole tractogram, the networks an earlier version measured there have to be measured again.

Measuring a network again keeps its name, and nothing is replaced before you confirm. If `summary.json` cannot be read, a new measurement stops and names the file.

<details markdown="1">
<summary>In a script</summary>

```python
from tit.tract import AssessConfig, Selection, run_assess

network = Selection(
    name="thalamus_insula_lh",
    kind="edges",
    regions=["Left-Thalamus-Proper"],
    pairs=[["Left-Thalamus-Proper", "lh.insula"]],
)
summaries = run_assess("101", AssessConfig(simulations=["L_Insula"], selections=[network]))
print(summaries[0]["bundles"]["thalamus_insula_lh"]["ti_max_mean"])
```

Without `selections`, it measures the whole tractogram and summarises it as `all`; with `selections=[]` it writes the whole-tractogram files below and no `all.trx`. It needs the subject's [tractography]({{ site.baseurl }}/wiki/tractography/), and the simulation's channel meshes in `high_Frequency/mesh/`.

</details>

<details markdown="1">
<summary>Files it writes</summary>

In `Simulations/<sim>/tract/`. For the whole tractogram, `all`, only the `.trx` and `summary.json` of these are written:

| File | Contents |
|---|---|
| `<name>.csv` | The network, then each of its connections: streamlines, and the median and quartiles of the four quantities. `ti_along`, `ti_max` and `ti_avg` are in V/m; `align_index` is a ratio. |
| `<name>.trx` | The network's streamlines with the fields along them; the whole tractogram, `all.trx`, is about 0.5 GB at 200,000 seeds |
| `<name>.tetravox.json` | The TetraVox scene of the network, with `ti_along` and `ti_max` as two layers. `<name>.png` is its picture, made by the desktop app. |
| `<name>_histogram.png` | The spread of the streamlines' mean `TI_max` and `ti_along` |
| `summary.json` | One record per network measured in this simulation, with the settings used. `trx_fingerprint` identifies the network's own `.trx`, and `input_fingerprints` each file it was measured from, by file name: the file's size and a SHA-256 of sampled blocks. An empty `input_fingerprints` marks a measurement by an earlier version that was found out of date. After a measurement of the whole tractogram, `input_fingerprints` is also at the top level, and `top_edges` lists the ten connections with the highest median `ti_along`, among those with at least 5 streamlines. |

Only when the whole tractogram is measured:

| File | Contents |
|---|---|
| `edges.json` | Every connection's regions, streamline count and summary statistics |
| `connectome_count.npz`, `connectome_ti_along_mean.npz`, `connectome_ti_along_max.npz` | Region-by-region matrices: streamlines per connection, the mean over them of each one's mean `ti_along`, and the median over them of each one's highest `ti_along` (V/m) |
| `streamline_metrics.npz`, `profiles.npz` | Per-streamline values, and each connection's profile along the tract |

</details>

## Compare a network across subjects {#compare-subjects}

Every subject needs its own [tractography]({{ site.baseurl }}/wiki/tractography/), made with the same atlas, and a simulation of the same name.

1. On the [Analyzer]({{ site.baseurl }}/wiki/analyzer/), choose the network in one row, as above.
2. Duplicate the row and change its subject. The network's definition carries over, and the row takes the connections that subject has. A subject without the network is named, and its row's target is cleared.
3. Switch on **Combine into one group analysis** and press **Run analysis**. It needs at least two subjects, and a subject and a simulation in every row.

What the subjects share is the definition, not the connections it gives:

| Chosen with | The same in every subject |
|---|---|
| **Preset** | The set of regions, and whether opposite-hemisphere connections are included |
| **By region** | The From and To regions, and the fewest streamlines a connection needs |
| **By connection** | The region pairs, and the fewest streamlines a connection needs |
| **Strongest here** | The pairs it took in the first subject, since the ranking belongs to that simulation |

Each subject counts once. A subject's value is the median over all the network's streamlines in that subject, for each of the [four quantities](#the-quantities), and the average is the plain mean of those medians. Streamlines are never pooled across subjects, because their number depends on the tractography.

If a subject has no network, no simulation of that name, another atlas or no streamline of the network, nothing runs and the message names the subject. A subject whose simulation already holds this network, [up to date](#up-to-date), is not measured again. A measurement that is out of date or not confirmed, or another network of the same name, is measured again and replaced, after you confirm.

**Results ▸ Group** then lists the run. In `derivatives/ti-toolbox/group_analysis/<simulation>_network_<name>_<date>_<time>/`:

| File | Contents |
|---|---|
| `group_summary.csv` | One row per subject: its connections, its streamlines and the four medians. The last row is the subjects' average. |
| `group_connections.csv` | One row per connection and subject, with the number of subjects that have the connection. Empty cells mean the subject does not have it; they are not zeros. |
| `group_comparison.pdf` | One dot per subject for each of the four quantities, with the group mean and one standard deviation |
| `group_analysis_<date>_<time>.log` | The run's log |

<details markdown="1">
<summary>In a script</summary>

```python
from tit.tract import NetworkDefinition, run_group_network

network = NetworkDefinition(name="posterior", preset="posterior_thalamocortical")
group = run_group_network(["101", "102", "103"], "L_Insula", network)
print(group.summary_csv_path)
```

Instead of `preset`, give `regions_from` (and `regions_to`), or `pairs`; `min_streamlines` is the fewest a connection needs.

</details>

## Rank an ex-search run

It needs a two-channel ex-search run and a [network mask]({{ site.baseurl }}/wiki/tractography-targets/). On **Results**, open the run and use **Rank on a network**: choose one of the subject's current network masks and the montages to score, then press **Rank montages**. All montages of the run is the default, shown with the count and an estimated time. Top N by composite index is quicker, and can leave out what this ranking would put first.

The table shows each quantity's median over streamlines of each streamline's mean, its mean over all points, and the ranks by `ti_along` and by `ti_max`.

<details markdown="1">
<summary>In a script</summary>

```python
from tit.tract import Selection, TargetConfig, run_target

network = Selection(
    name="thalamus_insula_lh",
    kind="edges",
    regions=["Left-Thalamus-Proper"],
    pairs=[["Left-Thalamus-Proper", "lh.insula"]],
)
result = run_target("101", TargetConfig(
    selection=network,
    ex_run="20261101_120000",       # the run's folder in ex-search/
    leadfield_hdf="101_leadfield_EEG10-10_UI_Jurak_2007.hdf5",  # the one the run used
    top_n=None,                     # every montage; the default is 20
))
for row in result["ranking"]["montages"][:5]:
    print(row["montage"], row["median_sl_mean_ti_along"], row["rank_by_ti_max"])
```

`current_mA` is 1 mA per channel unless you pass it. The same call writes the network's [mask]({{ site.baseurl }}/wiki/tractography-targets/#what-you-get) when there is no current one.

</details>

<details markdown="1">
<summary>Files it writes</summary>

In the subject's `tractography/` folder, one pair of files per network. Ranking another run on the same network replaces them.

| File | Contents |
|---|---|
| `ranking_<name>.csv` | One row per montage, with every quantity and rank |
| `target_<name>.json` | The same rows, with the network, its mask, the leadfield and the currents used |

</details>

## The quantities

Every quantity is a field descriptor, not a prediction of activation, and none is marked as preferred. Here $$t$$ is the streamline's unit tangent at a point, and $$E_1$$, $$E_2$$ are the two channels' fields. `ti_max` and `ti_avg` are the `TI_max` and `TI_avg` of [Field definitions]({{ site.baseurl }}/wiki/field-definitions/#quantities-of-interest), sampled along the streamlines.

| Name | Definition | Units |
|---|---|---|
| `ti_along` | The TI envelope of the channel fields along $$t$$. For two channels, $$2\min(\lvert E_1 \cdot t \rvert, \lvert E_2 \cdot t \rvert)$$ | V/m |
| `ti_max` | The envelope's maximum over all directions | V/m |
| `ti_avg` | The envelope averaged over all directions | V/m |
| `align_index` | `ti_along / ti_avg`, per streamline as the ratio of their arc-length means. Above 1, more envelope along the streamline than along a random direction | none |
