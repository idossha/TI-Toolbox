---
layout: wiki
title: Group averaging
permalink: /wiki/nifti-group-averaging/
---

Group averaging averages the simulated field of every subject in a group, and subtracts one group from another, as NIfTI volumes. Use it to see what a stimulation does on average across subjects, or how two groups or two montages differ.

Turn on **NIfTI group averaging** as an [optional tool]({{ site.baseurl }}/wiki/extension/) first.

## Run an analysis {#workflow-example}

### Basic group analysis {#basic-group-analysis}

1. **Open tool**: **Extensions ▸ NIfTI group averaging** in the navigation rail
2. **Configure Subjects**:
   - Subject 001: Simulation "stim_A", Group "Treatment"
   - Subject 002: Simulation "stim_A", Group "Treatment"
   - Subject 003: Simulation "stim_B", Group "Control"
   - Subject 004: Simulation "stim_B", Group "Control"
3. **Set Parameters** under **Analysis configuration**:
   - **Analysis name**: `treatment_vs_control`
   - **Space**: MNI volume
   - **NIfTI pattern**: empty (the chosen space's file)
   - **Group differences**: empty (all pairs)
4. **Run analysis**: writes each group's average and the differences between groups.

<details markdown="1">
<summary>In a script</summary>

The averaging runs as a module on a saved config:

```python
import subprocess

from tit.config_io import write_config_json
from tit.stats.nifti_average_config import NiftiAverageConfig, NiftiAverageSubject

config = NiftiAverageConfig(
    output_name="treatment_vs_control",
    subjects=[
        NiftiAverageSubject("001", "stim_A", group="Treatment"),
        NiftiAverageSubject("002", "stim_A", group="Treatment"),
        NiftiAverageSubject("003", "stim_B", group="Control"),
        NiftiAverageSubject("004", "stim_B", group="Control"),
    ],
    diff_pairs=["Treatment-Control"],  # leave out for every pair
)
subprocess.run(
    ["simnibs_python", "-m", "tit.stats.nifti_average", write_config_json(config)],
    check=True,
)
```

`space="subject"` reads the subject volumes instead of the MNI ones.

</details>

### Space and the file it reads

**Analysis configuration ▸ Space** decides which file of each simulation is averaged. Leave
**NIfTI pattern** empty to read the space's own file (it is shown as the field's placeholder):

| Space                    | File read from `TI/niftis/`                       |
| ------------------------ | ------------------------------------------------- |
| **MNI volume** (default) | `grey_{simulation_name}_TI_MNI_MNI_TI_max.nii.gz` |
| **Subject volume**       | `grey_{simulation_name}_TI_subject_TI_max.nii.gz` |

### Output structure {#output-structure}

Results are saved to `derivatives/ti-toolbox/nifti_average/{analysis_name}/`: the average of each group and the difference of each pair of groups, as NIfTI volumes, with a record of the settings.

<details markdown="1">
<summary>Files it writes</summary>

| File | What it is |
|---|---|
| `average_<group>.nii.gz` | The group's mean field |
| `difference_<A>_minus_<B>.nii.gz` | Group A's average minus group B's |
| `config.json` | The groups and their subjects, the space, the file pattern and the differences |

A voxel that is empty in any subject of a group is 0 in that group's average, and in its differences.

</details>

## Look at the results {#results-visualization}

Each average and difference is a NIfTI on the grid of the files it averaged. Open one in TetraVox
from the job's **Artifacts** tab (**Open in Tetravox**); see [Viewer]({{ site.baseurl }}/wiki/visualizers/).

## Import and export participant rows

Use **Import CSV/TSV**, **Export CSV**, or **Export TSV** below the Subjects header.
Export the current table for an editable template. The required header and an example CSV row are:

```csv
subject_id,simulation_name,group
101,L_Insula,Group1
```
