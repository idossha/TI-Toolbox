---
layout: wiki
title: Results
permalink: /wiki/results/
---

**Results** (⌘6) lists everything a job wrote for a subject, and is the one place in the app to browse outputs. Come here to see a finished simulation, search, analysis or report, and to open it in the viewer.

1. Pick a subject on the left, or **Group**, pinned at the bottom, for the project-level outputs: group statistics, Nilearn visuals and group analyses.
2. Select an output in the tree. Its details open on the right, even when that pane was collapsed.
3. Press **Open in viewer**, at the foot of the preview pane, to open the selection in [TetraVox]({{ site.baseurl }}/wiki/visualizers/).

{% include figure.html src="/assets/imgs/v3/results-page.png" alt="The Results page: a subject selected, its simulations, flex and ex runs, analyses and reports listed, and a simulation's details, montage figure and field files in the preview pane" caption="The subject list, the outputs tree with a badge for each type, and the preview pane for the selected simulation." class="figure--wide" %}

## On disk

Nothing here is a database: the tree is the BIDS derivatives tree, read at the moment you look:

```
derivatives/SimNIBS/sub-<ID>/
├── m2m_<ID>/                      # head model
├── tractography/                  # tractogram, network, network rankings
├── Simulations/<name>/
│   ├── TI/ (or mTI/)              # the envelope fields, and montage_imgs/
│   ├── high_Frequency/            # the per-channel carrier fields
│   ├── documentation/             # the config the run was launched with
│   ├── Analyses/{Mesh,Voxel}/     # per-analysis outputs
│   └── tract/                     # the fields along a network's streamlines
├── flex-search/<run>/             # flex_meta.json, optimised positions, mappings,
│                                  #   candidate_history/ (evaluated candidates)
├── ex-search/<run>/               # final_output.csv and per-montage outputs
└── m-ex-search/<run>/             # the same for the multipolar (mTI) search

derivatives/ti-toolbox/
├── reports/                       # generated reports
└── stats/<type>/<name>/           # group statistics (the Group entry)
```

An ex or mex `<run>` folder is named after the run name you gave, or a timestamp when you gave none.

A flex, ex or mex run's **Evaluated candidates** section lists the candidates the optimizer
scored; **Use in Simulator** turns one into an editable Simulator draft (see
[Flex-search: Results]({{ site.baseurl }}/wiki/flex-search/#results)). Flex metrics use the
declared ROI and non-ROI, whereas ex-search's recorded whole-gray-matter mean includes the target,
so the two are not the same region definition. Final simulated fields can differ from the
optimizer's estimates.

A two-channel ex-search run also has **Rank on a network**, which scores its montages along a
white-matter network: see [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/#rank-an-ex-search-run).

See [Reports]({{ site.baseurl }}/wiki/reports/) for what a report contains and
[Analyzer]({{ site.baseurl }}/wiki/analyzer/) for the analysis outputs themselves.
