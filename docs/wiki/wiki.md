---
layout: wiki
title: Guide
permalink: /wiki/
---

How to use the TI-Toolbox desktop app, in the order a study runs. Point at a part of the diagram, or tap it, to see what goes in, what comes out and where to read more.

{% include pipeline.html %}

New to temporal interference itself? [How temporal interference works]({{ site.baseurl }}/learn/) explains it in short lessons. New to the app? The [Overview]({{ site.baseurl }}/wiki/overview/) shows how to open a project, and the [example data]({{ site.baseurl }}/wiki/example-data/) gives you a public head to try every page on. When something fails, [Troubleshooting]({{ site.baseurl }}/wiki/troubleshooting/) lists the known problems and their fixes. The [video tutorials]({{ site.baseurl }}/wiki/video-tutorials/) were recorded with v2, so the window they show differs from v3.

## Prepare a head
{: .next-screen}

[Pre-processing]({{ site.baseurl }}/wiki/pre-processing/) turns a subject's MRI into a SimNIBS head model, with optional [FastSurfer or FreeSurfer]({{ site.baseurl }}/wiki/fastsurfer/) segmentation and [QSIPrep and QSIRecon]({{ site.baseurl }}/wiki/diffusion-processing/) conductivity tensors from diffusion scans. [Tractography]({{ site.baseurl }}/wiki/tractography/) builds the subject's white-matter network from QSIPrep's output and the head model, without QSIRecon; so far it has been run end to end on one subject. The [Tissue analyzer]({{ site.baseurl }}/wiki/tissue-analyzer/) measures CSF, bone and skin, [EEG caps]({{ site.baseurl }}/wiki/eeg-caps/) fits an electrode net to the head, and [Brain atlases]({{ site.baseurl }}/wiki/atlases/) lists the regions you can target.

## Find the electrodes

[Flex-search]({{ site.baseurl }}/wiki/flex-search/) moves the electrodes freely over the scalp to reach a target. [Ex-search]({{ site.baseurl }}/wiki/ex-search/) tries every combination of positions on an EEG net. [Electrode mapping]({{ site.baseurl }}/wiki/electrode-mapping/) moves free positions to the nearest sites of a real net. Both searches can aim at the fibres between chosen regions: see [Network targets]({{ site.baseurl }}/wiki/tractography-targets/). [Network check]({{ site.baseurl }}/wiki/tractography-check/) reports how network targets and the along-fibre quantities fared on one participant.

## Simulate

The [Simulator]({{ site.baseurl }}/wiki/simulator/) computes the field of a montage on the subject's head. You can also [place electrodes by hand]({{ site.baseurl }}/wiki/electrode-placement/) on the scalp, and the [Montage visualizer]({{ site.baseurl }}/wiki/montage_visualizer/) draws each simulated montage on a cap diagram.

## Measure

The [Analyzer]({{ site.baseurl }}/wiki/analyzer/) reports the field in a region or a sphere. [Reading the results]({{ site.baseurl }}/wiki/analyzer-results/) explains its numbers and [Field definitions]({{ site.baseurl }}/wiki/field-definitions/) the quantities behind them. Across subjects, [Permutation testing]({{ site.baseurl }}/wiki/cluster-permutation-testing/) compares two groups or correlates the field with an outcome, and [Group averaging]({{ site.baseurl }}/wiki/nifti-group-averaging/) averages fields and subtracts groups. [Network analysis]({{ site.baseurl }}/wiki/tractography-analysis/) reads a field along a network's streamlines and ranks an ex-search run's montages on a network.

## Look and share

The [Viewer]({{ site.baseurl }}/wiki/visualizers/) opens a subject's head, fields and electrodes in 3D. [Results]({{ site.baseurl }}/wiki/results/) lists every output a subject has, and [Reports]({{ site.baseurl }}/wiki/reports/) are the HTML summaries each run writes. For figures, the [3D visual exporter]({{ site.baseurl }}/wiki/blender/) writes models for Blender and the web and [renders white-matter networks]({{ site.baseurl }}/wiki/tractography-renders/), and [Nilearn visuals]({{ site.baseurl }}/wiki/nilearn-visuals/) draws slices and glass brains.

## Around the app

[Jobs]({{ site.baseurl }}/wiki/jobs/) follows every run, and [Logging]({{ site.baseurl }}/wiki/logging/) says where each run writes its log. [Notebooks and scripts]({{ site.baseurl }}/wiki/notebooks/) drive the toolbox from Python. [Optional tools]({{ site.baseurl }}/wiki/extension/) are the panels you switch on in **Settings ▸ Extensions**, and [Quick notes]({{ site.baseurl }}/wiki/quick-notes/) open from the command palette. The [AI assistant]({{ site.baseurl }}/wiki/ai-assistant/) teaches coding assistants to use the toolbox, and [Telemetry and privacy]({{ site.baseurl }}/wiki/telemetry/) says what the app sends if you allow it, and how to change your choice. Still on v2? See [Coming from v2]({{ site.baseurl }}/wiki/legacy-v2/).

To build on the toolbox, see the [developer pages]({{ site.baseurl }}/wiki/development/).
