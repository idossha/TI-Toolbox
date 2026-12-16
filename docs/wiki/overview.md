---
layout: wiki
title: Overview
permalink: /wiki/overview/
---

The first page of the app. You open a project here, and then see at a glance what each subject has and what can run next.

## Open a project

1. Start Docker. Project tools stay disabled until a project is open, and the project needs its container.
2. Type the project directory, or press **Browse…** to pick it.
3. Press **Open project**.

{% include figure.html src="/assets/imgs/v3/overview-welcome.png" alt="The welcome Overview: a project directory field with Browse and Open project, and the five workflow steps below" caption="The welcome page, before a project is open: the folder field, and the steps of the workflow below it." class="figure--wide" %}

**Switch project** loads another project in a fresh session, and stops the current container once you confirm. If another TI-Toolbox container is already running, you choose whether to attach to it or recreate it. See [launch options]({{ site.baseurl }}/installation/bash-cli/).

{% include figure.html src="/assets/imgs/v3/overview-project.png" alt="Overview with a project open: ernie and MNI152 with a dot for each output they have, three recent jobs below, and on the right the project's storage by kind and a calendar of job activity" caption="With a project open: one row per subject and a dot for each output, recent jobs below, and on the right where the disk space goes and when jobs ran." class="figure--wide" %}

## Add example data

**Add example data** opens **Help ▸ Example data**, where each part of the public example heads has its own **Download** button. A new project also offers them once. See [Example data]({{ site.baseurl }}/wiki/example-data/).

## Project information

The header shows the project name, its path on your machine, and the storage grouped by workflow: head models, searches, simulations, leadfields, FreeSurfer and FastSurfer, diffusion, input data and other. Sizes refresh at most every five minutes. The activity calendar counts retained jobs by the day they were submitted over the past year (UTC); job details are on the **Jobs** page.

## The presence matrix

Each row is a subject. Six columns of dots show the outputs the rest of the toolbox depends on; a **Leadfield** column and three counts follow.

| Column               | What it means                                                                             |
| -------------------- | ----------------------------------------------------------------------------------------- |
| **RAW**              | Raw MRI converted into the BIDS tree; data only in `sourcedata/` shows as _partial_       |
| **FAST**             | FastSurfer segmentation (`derivatives/fastsurfer/sub-<id>`)                               |
| **FREE**             | FreeSurfer `recon-all` output, from the optional pre-processing stage or an earlier run   |
| **M2M**              | A SimNIBS head model, `derivatives/SimNIBS/sub-<id>/m2m_<id>`                             |
| **DWI** / **CT**     | Diffusion or CT data present                                                              |
| **LEADFIELD**        | The EEG nets the subject has a leadfield for, as chips: the first net, then `+N` for more |
| **SIM / OPT / ANLY** | How many simulations, optimizations and analyses the subject has                          |

A dot has one of five states. What is on disk always wins:

- **present**: the output is there.
- **partial**: some of it is there, for example raw scans staged in `sourcedata/` but not yet converted.
- **running now**: a job is producing it at this moment.
- **last run failed**: the most recent job for it failed, and it is still absent.
- **missing**: nothing on disk and no job.

**running now** and **last run failed** come from the job records and only describe an output that is still absent; they never override a file that exists.

## Subject details

Click a row to open its detail pane, and click it again to close it. The pane lists what the subject has, including its EEG nets, and its simulation, optimization and analysis counts; each count opens **Results**, as does **Open in Results**. Below are the **Pre-process**, **Simulate**, **Optimize** and **Analyze** buttons, and **Open in viewer**, which needs a head model.

## Filtering and the readiness verdict

**All / Ready / Incomplete** filters the subject list. **Ready** is one fixed rule: the subject has a head model and its raw MRI is present. A head model without raw MRI, such as the example head-model part, therefore counts as Incomplete.

Whether a subject can run a given stage is shown by the stage buttons in its detail pane. A disabled button says why in its tooltip, for example _"no head model"_ or _"no simulations"_, rather than offering a run that would fail.
