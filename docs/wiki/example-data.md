---
layout: wiki
title: Example data
permalink: /wiki/example-data/
---

Two public heads you can download into any open project, to learn the app and try every page before you use your own data. They come from the [SimNIBS example dataset](https://github.com/simnibs/example-dataset), which is free for non-commercial use ([CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)).

## Get it {#where-to-get-it}

- **When you open a new project**, the app asks _Add example data?_ and lists the parts under their dataset, with `ernie/headmodel` ticked. **Download selected** fetches the ticked parts one after another. Your answer, either way, is kept in the project's `project_status.json`, so each project asks once.
- **Help ▸ Example data** has the same list at any time, with a **Download** button for each part, a progress bar while one runs, and _Installed ✓_ (with a re-download button) for what the project already holds. The **Add example data** button on the Overview opens this tab.
- **From a shell or a notebook:**

  ```bash
  python -m tit.examples --project /path/to/project --list
  python -m tit.examples --project /path/to/project ernie/headmodel mni152/nifti
  python -m tit.examples --project /path/to/project ernie          # a bare dataset: all its parts
  ```

  ```python
  from tit.examples import fetch, fetch_ernie
  fetch("mni152", "headmodel", PROJECT)   # or fetch("mni152/headmodel", PROJECT)
  fetch_ernie(PROJECT)                    # both ernie parts, the shorthand the notebook uses
  ```

## Datasets and parts

Each dataset is one head: **Ernie**, the SimNIBS example subject, and the **MNI152** template. Each has two parts, downloaded and detected on their own: you can take the head model without the raw MRI, and deleting the raw MRI later does not make the head model count as missing.

| Part               | Size   | What lands in the project                            |
| ------------------ | ------ | ---------------------------------------------------- |
| `ernie/nifti`      | 35 MB  | `sub-ernie/anat/sub-ernie_T1w.nii.gz`, `_T2w.nii.gz` |
| `ernie/headmodel`  | 592 MB | `derivatives/SimNIBS/sub-ernie/m2m_ernie/`           |
| `mni152/nifti`     | 15 MB  | `sub-MNI152/anat/sub-MNI152_T1w.nii.gz`              |
| `mni152/headmodel` | 462 MB | `derivatives/SimNIBS/sub-MNI152/m2m_MNI152/`         |

A **raw MRI** part (`nifti`) is what a real study starts from: you build its head model yourself on the [Pre-processing]({{ site.baseurl }}/wiki/pre-processing/) page, and charm takes 1–2 h. A **head model** part (`headmodel`) is a finished charm run, so the [Optimizer]({{ site.baseurl }}/wiki/flex-search/), [Simulator]({{ site.baseurl }}/wiki/simulator/), [Analyzer]({{ site.baseurl }}/wiki/analyzer/) and the [example notebook]({{ site.baseurl }}/wiki/notebooks/#the-example-notebook) work as soon as it lands, without that subject's raw MRI.

## Good to know

- Every route runs the same `tit.examples.fetch`. A part already in place is skipped unless you pass `--force`.
- Every file is checked against its checksum before it is written into your project. The files are hosted in [`idossha/ti-toolbox-example-data`](https://github.com/idossha/ti-toolbox-example-data).
- Downloading example data is not a job, so it does not appear in **Jobs**. Any project, new or old, can take a part. In the app, parts download one at a time.
