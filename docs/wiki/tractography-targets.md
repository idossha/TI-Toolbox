---
layout: wiki
title: Network targets
permalink: /wiki/tractography-targets/
---

A flex-search, ex-search or mEx-search row can target the fibres between chosen brain regions. The chosen edges of the subject's [tractography]({{ site.baseurl }}/wiki/tractography/) network are written to a mask, which the search then uses as its target. A subject with no network is offered the tractography step instead.

<div class="figures figures--steps figures--wide">
{% include figure.html src="/assets/imgs/tract-renders/step-regions.webp" alt="A dark, see-through brain seen from above, front at the top. Both thalami in the middle and the cortex at the back of each hemisphere glow amber." caption="**1. The regions** you choose: here both thalami and the posterior cortex, seen from above." %}
{% include figure.html src="/assets/imgs/tract-renders/step-network.webp" alt="A dark, see-through brain seen from above, front at the top. Streamlines now fan out from both thalami, back and up into the glowing cortex, colored mostly green and blue." caption="**2. The network**: the 1,407 streamlines that join them (18 edges). Color is direction: red left–right, green front–back, blue up–down." %}
{% include figure.html src="/assets/imgs/tract-renders/step-field.webp" alt="A dark, see-through brain seen from above, front at the top. The same streamlines colored from purple to yellow, brightest beside the thalami, with two electrodes on each side of the head." caption="**3. The field on it**: <code>TI_max</code> of one simulation on the same streamlines, purple 0 to yellow 0.69 V/m, with its electrodes." %}
</div>

## Run it

In an Optimizer row, set **Target** to **Network**.

1. **Choose the network**: a preset, by region or by connection (see [Choosing a network](#choosing-a-network)).
2. **Press Use this network.** This saves the white matter its fibres pass through as a mask for the search. **Advanced** holds the mask's name and the **Voxel density threshold**, the number of chosen streamlines that must cross a voxel for it to be in the mask.

A network target is in subject space, and flex-search evaluates it on the white matter in the mask, or [along the fibres](#along-the-fibers). Ex-search's scores, `TImean_ROI` and the `Composite_Index` built on it, use the field inside the mask, not the fibres' direction. Changing the selection disables **Run** until you press **Use this network** again, and a mask made before its tractogram or network was rebuilt is refused when you run. The mask is checked by the dates of those files, so a copied project can ask you to create it again.

To score a finished two-channel ex-search run along the fibres instead, use [Rank on a network]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run).

<details markdown="1">
<summary>In a script</summary>

Make the mask from region pairs, then use it as a target:

```python
from tit import get_path_manager
from tit.opt import FlexConfig, run_flex_search
from tit.tract.config import Selection, TargetConfig
from tit.tract.target import roi_specs, run_target

get_path_manager("/path/to/your/project")

target = run_target("101", TargetConfig(
    selection=Selection(
        name="thalamus_precuneus",
        kind="edges",
        pairs=[
            ["Left-Thalamus-Proper", "lh.precuneus"],
            ["Right-Thalamus-Proper", "rh.precuneus"],
        ],
    ),
    min_count=3,  # the voxel density threshold; 1 by default
))
flex_roi, ex_roi = roi_specs(target["mask"]["path"])

run_flex_search(FlexConfig(
    subject_id="101",
    goal="mean",
    postproc="max_TI",
    current_mA=1.0,
    electrode=FlexConfig.ElectrodeConfig(),
    roi=flex_roi,
))
```

For [ex-search]({{ site.baseurl }}/wiki/ex-search/), give `ExConfig` the other one: `roi_atlas=[ex_roi]`, with `roi_names=[]`. Region names are the ones in the subject's `network.json` and `network.npz`. Other kinds of selection, such as `"from"` or `"to_cortex"`, also make a mask, but the app lists only masks made from region pairs. The check that a mask still matches its network is the app's: a script uses the mask it is given, except with `postproc="ti_along"`, which checks it too.

</details>

## Score along the fibres {#along-the-fibers}

In a flex-search row with a network target, set **Objective ▸ Post-processing** to **TI along the fibers**. The search then maximizes `ti_along`, the TI envelope along each fibre in V/m, instead of `TI_max` in the mask.

$$
\texttt{ti\_along} = 2 \min\bigl( \lvert \mathbf{E}_1 \cdot \hat{\mathbf{t}} \rvert, \lvert \mathbf{E}_2 \cdot \hat{\mathbf{t}} \rvert \bigr)
$$

$$\hat{\mathbf{t}}$$ is the fibre's direction at that point. The points lie 0.5 mm apart along every streamline of the network, so the **mean** goal is the mean over the fibres' whole length: a long streamline counts for more than a short one. The **max** goal takes the 99.9th percentile over the same points. A large network is thinned to 100,000 evenly spaced points, and points outside the brain tissue of the head model are left out; the job's log states both counts. The mask's voxel density threshold has no effect on this score.

- **Not the Analyzer's number.** The Analyzer reports the median over streamlines of each streamline's own mean, so it differs from the search's score on the same montage.
- **Focality goals are not available**, because the region outside the network has no fibres. If you change the target to something else, Post-processing goes back to `max_TI`.
- **In a script**, use `postproc="ti_along"` with the mask `run_target` or the app made. The mask's `.json` must be beside it and match the current network, and `network.npz` must label as many streamlines as `tractogram.trx` holds; otherwise the run stops with an error.

## Choosing a network

You choose part of the network, and the 3D pane draws it inside a see-through brain. Color is the direction of the fibre: red runs left–right, green front–back and blue up–down. The cortical regions the network joins are tinted in their atlas colors; subcortical ones, such as the thalamus, are not drawn. A large network is drawn thinned out, with at most 64 of its connections; the search, the Analyzer and the renders use all of it.

- **Preset**: frontal, posterior and temporal thalamocortical, hippocampal-cortical, cingulate-cortical, precentral-brainstem, insular-cortical, amygdala-cortical, basal ganglia-cortical and interhemispheric cortical. A preset is a set of regions on the subject's own labels, not an anatomical claim.
- **By region**: **From** regions and, optionally, **To** regions.
- **By connection**: regions, then connections from a list, largest first. The 3D pane draws the 12 largest you have not chosen in grey, and clicking a line adds or removes it.

Every way but a preset leaves out connections with fewer streamlines than **Advanced ▸ Fewest streamlines**, 5 unless you change it. Another value is added to the network's automatic name, as in `_min_50`. A name takes letters, digits, `_` and `-`; `all` is kept for the whole tractogram.

**Same-side thalamocortical presets.** Thalamocortical presets keep same-hemisphere connections by default, decided by the subject's atlas labels. This is a specificity convention, not a claim that crossed fibres are false. **Advanced** and a render's `network.json` state what was left out, and **Advanced ▸ Include opposite-hemisphere connections** adds it back, with `_with_opposite` on the network's name. No other way of choosing is filtered.

The [Analyzer]({{ site.baseurl }}/wiki/tractography-analysis/#assess-a-simulation) and a [network render]({{ site.baseurl }}/wiki/tractography-renders/#more-ways-to-choose) start from the same choices. Both add the strongest connections of a simulation, and a render can also draw your own file.

## What you get

A mask of the chosen fibres, which every search of this subject can use as its target. The search then writes its usual outputs: see [Flex-search]({{ site.baseurl }}/wiki/flex-search/#results) and [Ex-search]({{ site.baseurl }}/wiki/ex-search/#files).

<details markdown="1">
<summary>Files it writes</summary>

In the subject's head model folder, `m2m_<id>/masks/`:

- `tract-<name>.nii.gz`: the mask, on the grid of the head model's T1.
- `tract-<name>.json`: the selection, its streamline count, the density threshold, the mask's voxels and volume, and a fingerprint of the tractogram and network it came from.

A script also writes `tractography/target_<name>.json`, a record of the target.

</details>

## Check on one participant

Does optimizing for a network beat a random montage? On one adult, for three tracts, we compared each optimum with the mean of 200 random two-channel montages at 1 mA per channel. Ex-search tried all 11,628 montages of 19 electrode positions. Values are in V/m; "at or above" counts the random montages that score at least as high.

| Tract | Optimized for | Optimum | Random mean ± SD | Over the mean | At or above |
|---|---|---|---|---|---|
| Posterior thalamocortical | mask `TI_max` | 0.381 | 0.167 ± 0.070 | +129 % | 0 |
| Superior frontal, callosal | mask `TI_max` | 0.338 | 0.152 ± 0.068 | +122 % | 1 |
| Left hippocampal-cortical | mask `TI_max` | 0.328 | 0.159 ± 0.066 | +107 % | 0 |
| Posterior thalamocortical | `ti_along` | 0.149 | 0.052 ± 0.024 | +186 % | 0 |
| Superior frontal, callosal | `ti_along` | 0.131 | 0.052 ± 0.026 | +150 % | 3 |
| Left hippocampal-cortical | `ti_along` | 0.154 | 0.048 ± 0.020 | +219 % | 0 |

{% include figure.html class="figure--plain figure--wide" src="/assets/imgs/tract-check/random-light.webp" dark="/assets/imgs/tract-check/random-dark.webp" width="760" alt="Six histograms of 200 random montages, one row per tract. Left column: mean TI_max in the tract mask, with a line for the ex-search optimum and a dashed line for the flex-search optimum, both to the right of the random montages. Right column: ti_along, with a line for the ti_along optimum, to the right of the random montages for T1 and T3, and near the right tail for T2." caption="200 random montages (grey) and the optimum (line) on each tract, in V/m. Left: mean `TI_max` in the tract's mask, with flex-search's optimum, simulated, as a dashed line. Right: median `ti_along`." %}

- **The score decides the montage.** Mean `TI_max` in the mask and `ti_along` put different montages first on every tract. The first ignores fibre direction; the second is the field along the fibres (see [The quantities]({{ site.baseurl }}/wiki/tractography-analysis/#the-quantities)).
- **A high mask `TI_max` is not specific to the tract.** Montages optimized for other targets came close on it. On `ti_along`, each tract's own optimum was clearly highest.
- **Flex-search**, which places electrodes freely, reached a higher mask `TI_max` than ex-search on all three tracts.
- **The along-fibre numbers are computed correctly**: separate code gave the same values at 16.7 million streamline points.

This is one person and an existing tractogram. It does not say how large the gain is in other heads, and an error in the tractogram goes straight into the target.
