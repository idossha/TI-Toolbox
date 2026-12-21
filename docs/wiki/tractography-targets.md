---
layout: wiki
title: Network targets
permalink: /wiki/tractography-targets/
---

A flex-search, ex-search or mEx-search row can target the fibres between chosen brain regions. The chosen edges are written to a mask, which the search then uses as its target.

## What you need

- The subject's [tractography]({{ site.baseurl }}/wiki/tractography/). Without it, the target offers the step.

## Run it

In an Optimizer row, set **Target** to **Network**.

1. **Choose the network.**
   - **Preset**: a set of atlas regions. See [the presets]({{ site.baseurl }}/wiki/tractography-renders/#choosing-a-network).
   - **By region**: **From** regions and, optionally, **To** regions.
   - **By connection**: seed regions, which you can click in the 3D pane, then edges from a table with `n`, the edge's streamlines, and `share`, their fraction of all labelled streamlines. Clicking a line in the 3D pane selects its edge. An edge below **Minimum streamlines per edge** cannot be chosen.
2. **Create the mask.** Set the **Voxel density threshold**, the number of chosen streamlines that must cross a voxel for it to be in the mask, and press **Create mask**.

A network target is in subject space, and flex-search evaluates it on white matter. Ex-search's scores, `TImean_ROI` and the `Composite_Index` built on it, use the field inside the mask, not the fibres' direction. Changing the selection disables **Run** until you create the mask again, and a mask made before its tractogram or network was rebuilt is refused when you run.

## What you get

`m2m_<id>/masks/tract-<name>.nii.gz`, with a `.json` beside it recording the selection. The search then writes its usual outputs: see [Flex-search]({{ site.baseurl }}/wiki/flex-search/) and [Ex-search]({{ site.baseurl }}/wiki/ex-search/).

## Good to know

- In a [check on one participant]({{ site.baseurl }}/wiki/tractography-check/), every optimum was above the mean of 200 random montages on the score it optimised, for three tracts. The ex-search montage with the highest mean `TI_max` in a tract's mask was +107 % to +129 % above that mean, and flex-search's optimum, in full simulation, +125 % to +162 %. The ex-search montage also raised the field almost as much in the other tracts. Ranking the same montages by `ti_along` on the streamlines, with [Rank on a network]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run), was specific to the tract and picked different montages.
