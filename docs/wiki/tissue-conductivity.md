---
layout: wiki
title: Tissue conductivity
permalink: /wiki/tissue-conductivity/
---

A simulated field depends on how well each tissue conducts. This page sets the SimNIBS defaults, which TI-Toolbox uses, beside the published values collected in the IT'IS Foundation's tissue database, and shows how conductivity and permittivity change with frequency.

## SimNIBS defaults and published values {#comparison}

{% include tissue/comparison.html %}

The database holds two sources of conductivity, and they do not agree with each other:

- **Low-frequency table**: the mean and the range of a literature review, for frequencies up to 1 MHz.
- **Gabriel model**: one curve per tissue from 10 Hz to 100 GHz, fitted to measurements (Gabriel 1996).

What the figure shows:

- The SimNIBS default lies inside the low-frequency range for every tissue except the eye, where 0.5 S/m is about a third of the lowest value listed.
- Cerebrospinal fluid, blood, scalp and compact bone are within about 25 % of the low-frequency mean.
- Grey and white matter lie between the two IT'IS sources: about twice the Gabriel model at 10 kHz, and 0.66 and 0.36 times the low-frequency mean.
- Muscle and spongy bone are 2 to 4 times lower than both sources.
- For scalp, the Gabriel model has the values of dry skin, about 2,000 times less conductive than the low-frequency mean. It does not describe the whole scalp.

A wide range does not say which value is right: measurements depend on the state of the tissue, its temperature and the method.

## Change with frequency {#frequency}

{% include tissue/frequency.html %}

From 2 to 20 kHz, conductivity rises by 17 % in grey matter, 14 % in white matter and 7 % or less in the other tissues. Permittivity falls about eightfold in grey matter and more than tenfold in muscle. For conductivity in this band, the choice of source matters more than the frequency.

Except in dry skin, the current carried by permittivity is at most about 11 % of the current carried by conductivity between 2 and 20 kHz. SimNIBS solves with conductivity alone, and uses the same value at every carrier frequency.

## The numbers {#numbers}

Conductivities are in S/m; the IT'IS mean and range are the low-frequency table's. Permittivity is relative.

{% include tissue/table.html %}

## Use other values {#use-other-values}

In the [Simulator]({{ site.baseurl }}/wiki/simulator/#conductivity-and-anisotropy), open a job's settings and choose **Conductivity ▸ Edit values…**. In a script, set `tissue_conductivities` on `SimulationConfig`, keyed by SimNIBS tissue number. To see how much a result depends on these values, simulate the same montage with a low and a high value from the table and compare the fields in the target.

## Sources {#sources}

- SimNIBS: the default values of SimNIBS 4.6, the version in the TI-Toolbox image.
- IT'IS: the two tables served by the [database website](https://itis.swiss/virtual-population/tissue-properties/database/dielectric-properties), dated 4 June 2024 ([V4.2](https://doi.org/10.13099/VIP21000-04-2)). The entries are Scalp, Skull (Cancellous), Skull (Cortical) and Eye (Vitreous Humor) for scalp, spongy bone, compact bone and eye. To cite the database, use its current reference: Baumgartner C, Hasgall PA, Di Gennaro F, Neufeld E, Lloyd B, Gosselin MC, Payne D, Klingenböck A, Kuster N. IT'IS Database for thermal and electromagnetic parameters of biological tissues, Version 5.0, 2025. [doi:10.13099/VIP21000-05-0](https://doi.org/10.13099/VIP21000-05-0)
- Gabriel C. Compilation of the dielectric properties of body tissues at RF and microwave frequencies. Report N.AL/OE-TR-1996-0037, Brooks Air Force Base, Texas, 1996.
