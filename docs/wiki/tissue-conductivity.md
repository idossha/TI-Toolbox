---
layout: wiki
title: Tissue conductivity
permalink: /wiki/tissue-conductivity/
---

A simulated field depends on how well each tissue conducts. This page sets the values TI-Toolbox uses, the SimNIBS defaults, beside the range published for human tissue, and shows how conductivity and permittivity change with frequency.

## TI-Toolbox and published values {#comparison}

{% include tissue/comparison.html %}

The published values are from [McCann 2019](https://doi.org/10.1007/s10548-019-00710-2), a meta-analysis of the conductivity of human head tissue measured at up to about 1 kHz, with the numbers of its [2020 correction](https://doi.org/10.1007/s10548-020-00807-z), which covers 41 papers. The mean is the paper's weighted mean, which it recommends where a person's own conductivity cannot be measured.

- Every default lies inside the published range, except compact bone, which sits at its upper end (0.008 against 0.0079 S/m).
- Cerebrospinal fluid, blood and scalp are within about 12 % of the published mean.
- White matter is 0.9 times the mean, grey matter 0.7 times, and muscle and spongy bone about half; compact bone is 1.7 times.
- The paper lists no value for the eye, for which SimNIBS uses 0.5 S/m.

A wide range does not say which value is right: measurements depend on the method, the state and temperature of the tissue, and the person. For how such differences carry over into a simulated field, see [Saturnino 2019](https://doi.org/10.1016/j.neuroimage.2018.12.053), an uncertainty analysis of electric field calculations.

## Change with frequency {#frequency}

The published values above were measured at up to about 1 kHz, but TI carriers run at several kHz. Does that matter? The curves below answer it with a second source, [Gabriel 1996c](https://doi.org/10.1088/0031-9155/41/11/003): a model of each tissue from 10 Hz to 100 GHz, fitted to laboratory measurements. The shaded band, 2 to 20 kHz, covers common TI carriers.

Read the curves for how a tissue *changes*, not for its level. The two sources measured different samples in different ways, so their levels differ: grey matter is about 0.1 S/m here and 0.38 S/m above. The skin here is dry skin, which conducts far less than the whole scalp.

{% include tissue/frequency.html %}

- **Conductivity changes little across the band.** From 2 to 20 kHz it rises by 17 % in grey matter, 14 % in white matter and 7 % or less in the other tissues, far less than the spread between published values.
- **Permittivity falls steeply, but matters little.** Except in dry skin, the current it carries is at most about 11 % of the current carried by conductivity.

SimNIBS leaves both effects out: it solves with conductivity alone, and uses one value per tissue at every carrier frequency.

## Use other values {#use-other-values}

In the [Simulator]({{ site.baseurl }}/wiki/simulator/#conductivity-and-anisotropy), open a job's settings and choose **Conductivity ▸ Edit values…**. To see how much a result depends on these values, simulate the same montage with a low and a high published value and compare the fields in the target.

<details markdown="1">
<summary>In a script</summary>

Set `tissue_conductivities`, in S/m, keyed by SimNIBS tissue number:

```python
from tit import get_path_manager
from tit.sim import SimulationConfig, load_montages, run_simulation

get_path_manager("/mnt/my_project")  # your project path inside the container
cfg = SimulationConfig(
    subject_id="101",
    montages=load_montages(["L_Insula"], eeg_net="EEG10-10_UI_Jurak_2007.csv"),
    intensities=[1.0, 1.0],
    tissue_conductivities={2: 0.47, 7: 0.0046},  # grey matter, compact bone
)
run_simulation(cfg)
```

The numbers are 1 white matter, 2 grey matter, 3 cerebrospinal fluid, 5 scalp, 6 eye, 7 compact bone, 8 spongy bone, 9 blood and 10 muscle. A tissue you leave out keeps its default.

</details>

## Other simulation tools {#other-tools}

The IT'IS Foundation's tools, Sim4Life and the TI Planning tool (TIP), draw on the foundation's own tissue database, whose values differ somewhat from the SimNIBS defaults. You can find them in its [low-frequency conductivity table](https://itis.swiss/virtual-population/tissue-properties/database/low-frequency-conductivity) and in the [TIP manual](https://itisfoundation.github.io/ti-planning-tool-manual/docs/material_methods/dielectric_properties.html). When you compare fields between tools, check the conductivities first.

## Data and sources {#sources}

<details markdown="1">
<summary>The numbers behind both figures</summary>

Conductivity is in S/m; permittivity is relative. Reported values are from Table 3 of the 2020 correction to McCann 2019. The last two columns are the Gabriel model.

{% include tissue/table.html %}

</details>

The SimNIBS defaults are those of version 4.6, the one in the TI-Toolbox image. To redraw the figures, use the [data](https://github.com/idossha/TI-Toolbox/blob/main/docs/_data/tissue_conductivity.json) and the [script](https://github.com/idossha/TI-Toolbox/blob/main/dev/build_tissue_figures.py) in the repository.

{% include ref-list.html keys="gabriel1996c,mccann2019,saturnino2019,itis2025" %}

TI-Toolbox is free academic software with no conflict of interest to declare. If a number is wrong or a source is missing, [open an issue](https://github.com/idossha/TI-Toolbox/issues).
