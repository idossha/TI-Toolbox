---
layout: wiki
title: Tissue conductivity
permalink: /wiki/tissue-conductivity/
---

A simulated field depends on how well each tissue conducts. This page sets the values TI-Toolbox uses, the SimNIBS defaults, beside the range published for human tissue, and shows how conductivity and permittivity change with frequency.

## TI-Toolbox and published values {#comparison}

{% include tissue/comparison.html %}

The published values are from [McCann 2019](https://doi.org/10.1007/s10548-019-00710-2), a meta-analysis of 56 papers on the conductivity of human head tissue, measured at up to about 1 kHz. The mean is the paper's weighted mean, which it recommends where a person's own conductivity cannot be measured.

- Every default lies inside the published range, except compact bone, which sits at its upper end (0.008 against 0.0079 S/m).
- Cerebrospinal fluid, blood and scalp are within about 12 % of the published mean.
- Grey matter, white matter, muscle and spongy bone are 0.5 to 0.6 times the mean; compact bone is 1.7 times.
- The paper lists no value for the eye, for which SimNIBS uses 0.5 S/m.

A wide range does not say which value is right: measurements depend on the method, the state and temperature of the tissue, and the person. For how such differences carry over into a simulated field, see [Saturnino 2019](https://doi.org/10.1016/j.neuroimage.2018.12.053), an uncertainty analysis of electric field calculations.

## Change with frequency {#frequency}

{% include tissue/frequency.html %}

From 2 to 20 kHz, conductivity rises by 17 % in grey matter, 14 % in white matter and 7 % or less in the other tissues. Permittivity falls about eightfold in grey matter and more than tenfold in muscle. For most tissues, the spread between published values is far larger than this change.

Except in dry skin, the current carried by permittivity is at most about 11 % of the current carried by conductivity between 2 and 20 kHz. SimNIBS solves with conductivity alone, and uses the same value at every carrier frequency.

## The numbers {#numbers}

Conductivities are in S/m. The reported mean, range and numbers of values and studies are those of McCann 2019, Table 3; conductivity and permittivity over frequency are from the model of [Gabriel 1996c](https://doi.org/10.1088/0031-9155/41/11/003). Its scalp is dry skin, which conducts far less than the whole scalp. Permittivity is relative.

{% include tissue/table.html %}

## Use other values {#use-other-values}

In the [Simulator]({{ site.baseurl }}/wiki/simulator/#conductivity-and-anisotropy), open a job's settings and choose **Conductivity ▸ Edit values…**. In a script, set `tissue_conductivities` on `SimulationConfig`, keyed by SimNIBS tissue number. To see how much a result depends on these values, simulate the same montage with a low and a high value from the table and compare the fields in the target.

## Other simulation tools {#other-tools}

The IT'IS Foundation's tools, Sim4Life and the TI Planning tool (TIP), draw on the foundation's own tissue database, whose values differ somewhat from the SimNIBS defaults. You can find them in its [low-frequency conductivity table](https://itis.swiss/virtual-population/tissue-properties/database/low-frequency-conductivity) and in the [TIP manual](https://itisfoundation.github.io/ti-planning-tool-manual/docs/material_methods/dielectric_properties.html). When you compare fields between tools, check the conductivities first.

## Sources {#sources}

The SimNIBS values are the defaults of SimNIBS 4.6, the version in the TI-Toolbox image. The data behind the figures, and the script that draws them, are in the repository: [`tissue_conductivity.json`](https://github.com/idossha/TI-Toolbox/blob/main/docs/_data/tissue_conductivity.json) and [`build_tissue_figures.py`](https://github.com/idossha/TI-Toolbox/blob/main/dev/build_tissue_figures.py). McCann 2019 prints the highest value for blood as "07622"; it is read here as 0.7622.

{% include ref-list.html keys="gabriel1996c,gabriel1996d,gabriel2009,mccann2019,saturnino2019,itis2025" %}

## Why this page exists {#why-this-page-exists}

This comparison is made for the research community, to make a shared uncertainty easy to see. TI-Toolbox is free, open-source academic software, not a for-profit entity, and has no conflict of interest to declare. The page ranks no tool, and no tool's developers have reviewed it. If a number is wrong or a source is missing, [open an issue](https://github.com/idossha/TI-Toolbox/issues).
