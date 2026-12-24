---
layout: wiki
title: Permutation testing
permalink: /wiki/cluster-permutation-testing/
---

Cluster-based permutation testing finds the brain regions where the simulated TI field differs between responders and non-responders, or follows a continuous outcome across subjects. Use it when you have simulated the same stimulation in a group of subjects and recorded how each responded.

It is non-parametric and controls the family-wise error rate at the cluster level, for both **group comparison** (binary outcomes) and **correlation** (continuous outcomes).

## Before you start

- **Turn the panel on.** Enable **Cluster permutation** as an [optional tool]({{ site.baseurl }}/wiki/extension/).
- **MNI-space NIfTIs are written when needed.** In the default **Space**, **MNI volume**, every
  subject's simulation is read as its MNI-space field NIfTI. The job writes a missing one from the
  simulation's field mesh ([Fields computed on demand]({{ site.baseurl }}/wiki/simulator/#fields-computed-on-demand)).
- **mTI simulations work too.** They are read from the simulation's `mTI/niftis/` folder
  (`grey_<sim>_mTI_MNI_MNI_mTI_max.nii.gz`); a **NIfTI file pattern** typed in the TI spelling
  (`_TI_`) is read as `_mTI_`.
- The **fsaverage surface** space needs each simulation's [fsaverage projection]({{ site.baseurl }}/wiki/simulator/#fsaverage-mapping) instead; its output is under
  [fsaverage surface output](#fsaverage-surface-output).

## Import and export participant rows

Use **Import CSV/TSV**, **Export CSV**, or **Export TSV** below the Subjects header.
Export the current table for an editable template. The required header and an example CSV row are:

```csv
subject_id,simulation_name,response,effect_size,weight
101,L_Insula,1,,1
```

For TSV, use tabs instead of commas. Columns may be reordered, but all headers must be present
with exactly these names. Subject IDs omit `sub-`; simulation names match the project catalog.
`response` is 0 or 1. `effect_size` may be blank or a finite number; `weight` may be blank or a positive finite number. Quoted fields, embedded separators, UTF-8 BOM and Windows line endings are supported.
An import replaces the table only after every row validates. A malformed file leaves existing
rows unchanged. Import checks table structure and values; dataset files are checked by the job workflow.

## Run an analysis {#workflow-examples}

Open **Extensions ▸ Cluster permutation**, choose the **Analysis type**, fill the subject table (or [import it](#import-and-export-participant-rows)), set the parameters and press **Run analysis**. The two examples below show typical settings; processing time depends on the dataset size, the number of permutations and the CPU cores.

### Classification: responders and non-responders {#classification-analysis-responder-vs-non-responder}

1. **Select Mode**: **Analysis type ▸ Classification**
2. **Configure Subjects**:
   - Subject 001: Simulation "HIPP_L", Responder
   - Subject 002: Simulation "HIPP_L", Non-Responder
   - ... (10+ subjects total)
3. **Set Parameters**:
   - Test type: Unpaired
   - Permutations: 1,000
   - Cluster statistic: Mass

### Correlation: dose and response {#correlation-analysis-dose-response-relationship}

1. **Select Mode**: **Analysis type ▸ Correlation**
2. **Configure Subjects**:
   - Subject 001: Simulation "HIPP_L", Effect Size: 0.85
   - Subject 002: Simulation "HIPP_L", Effect Size: 0.72
   - ... (10+ subjects with continuous outcome measures)
3. **Set Parameters**:
   - Correlation type: Pearson
   - Use weights: Enabled (if applicable)
   - Permutations: 1,000
   - Cluster statistic: Mass

<details markdown="1">
<summary>In a script</summary>

```python
from tit.stats import GroupComparisonConfig, run_group_comparison

config = GroupComparisonConfig(
    analysis_name="responders",
    subjects=GroupComparisonConfig.load_subjects("subjects.csv"),
    test_type="unpaired",
    cluster_stat="mass",
    n_permutations=1000,
)
result = run_group_comparison(config)
print(result.n_significant_clusters, result.output_dir)
```

`subjects.csv` is the table the app exports. A correlation reads the same file, using its `effect_size` and `weight` columns:

```python
from tit.stats import CorrelationConfig, run_correlation

config = CorrelationConfig(
    analysis_name="dose_response",
    subjects=CorrelationConfig.load_subjects("subjects.csv"),
    correlation_type="pearson",
    use_weights=True,
    n_permutations=1000,
)
result = run_correlation(config)
```

For the cortical surface, add `space="fsaverage"` to either one, and `fsaverage_field` for a field other than `TI_max`.

</details>

## Output structure {#output-structure}

Results are saved to `derivatives/ti-toolbox/stats/{analysis_type}/{analysis_name}/`.

Each run writes a mask of the significant voxels, the p-value map (uncorrected, on a −log10 scale), the average field of each group with their difference or, for a correlation, the maps of r and t, two figures of the permutations, and a written report, `analysis_summary.txt`.

{% include figure.html src="/assets/imgs/stats/stats_permutation_null_dist.png" alt="Histogram of the maximum cluster mass over 1,000 permutations, with the 5 % threshold as a dashed line, one observed cluster marked before it and two beyond it" caption="The largest cluster mass in each permutation (grey) and the 5 % threshold (92.84, dashed). Triangles are the observed clusters: the two blue ones lie beyond the threshold and are significant, the grey one does not reach it." class="figure--paper" width="620" %}

<details markdown="1">
<summary>Files it writes</summary>

`{analysis_type}` is `group_comparison` or `correlation`. A run under an existing name replaces the earlier one.

| File | What it is |
|---|---|
| `significant_voxels_mask.nii.gz` | The voxels in significant clusters |
| `pvalues_map.nii.gz` | The uncorrected p-values, as −log10(p) |
| `average_responders.nii.gz`, `average_non_responders.nii.gz`, `difference_map.nii.gz` | Group comparison: each group's average field, and responders minus non-responders |
| `correlation_map.nii.gz`, `t_statistics_map.nii.gz` | Correlation: r and t at each voxel |
| `correlation_map_thresholded.nii.gz` | Correlation: r in the significant clusters only |
| `average_efield.nii.gz` | Correlation: the average field of all subjects |
| `permutation_null_distribution.pdf` | The histogram above |
| `cluster_size_mass_correlation.pdf` | Cluster size against cluster mass over the permutations |
| `analysis_summary.txt` | The written report, with the settings and the random seed |
| `permutation_details.txt`, `*.log` | The record of the permutations, and the run's log |

</details>

### fsaverage surface output {#fsaverage-surface-output}

When **Space** is the fsaverage surface, the maps are node fields of one surface mesh, `surface_stats.msh`, and the clusters come as CSV tables: the significant ones, and each subject's mean field in each of them.

<details markdown="1">
<summary>In a script: draw the maps on the cortex</summary>

Paints the effect map and the significant clusters on the inflated cortex, as PDFs:

```python
from tit.plotting.nilearn import render_surface_stats_result

paths = render_surface_stats_result("surface_stats.msh", out_dir="figures")
print(paths)
```

Run it with `simnibs_python`. It returns the paths it wrote.

</details>

<details markdown="1">
<summary>Files it writes</summary>

| File | What it is |
|---|---|
| `surface_stats.msh` | Every map as a node field of the fsaverage surface, with `cluster_id` numbering the significant clusters |
| `surface_stats.json` | The settings, subjects and random seed |
| `significant_clusters.csv` | One row per significant cluster: size, statistic and p-value |
| `cluster_subject_values.csv` | Each subject's mean field in each significant cluster |
| `null_distribution.csv` | The largest cluster statistic of each permutation |

</details>

### Example MNI-space output

{% include figure.html src="/assets/imgs/stats/stats_efield_avg_with_cluster_MNI.png" alt="MNI T1 template in three slices and a 3D view, with a cohort-average TI_max field in red and yellow and a significant cluster in cyan" caption="The cohort's average `TI_max` on the MNI template, with a significant cluster in cyan in the medial temporal lobe." class="figure--wide" %}

## How it works {#theoretical-background}

Traditional voxelwise tests at every brain voxel create a massive multiple-comparisons problem: with about 1,000,000 voxels in a typical analysis, even a 5 % false-positive rate would yield 50,000 false discoveries. Cluster-based permutation testing tests clusters of voxels instead, and builds its null distribution by permuting the data.

<details markdown="1">
<summary>The method in detail</summary>


Both analyses follow the Maris & Oostenveld (2007) framework and differ only in the voxelwise test and in what a permutation shuffles; the correlation follows ACES (see [References](#references)).

| | Group comparison | Correlation |
| --- | --- | --- |
| **Question** | Does field strength differ between responders and non-responders? | Does field strength follow a continuous outcome (effect size, behavioral score)? |
| **Test at each voxel** | Welch's two-sample t, or paired t for a paired design; small or very unbalanced groups remain approximate | Pearson or Spearman correlation |
| **A permutation** | reassigns subjects to the groups, or flips signs within pairs for a paired design | shuffles the outcomes across subjects |

1. **Voxelwise test**, as above.
2. **Clusters**: adjacent voxels of the same sign with p below the cluster threshold.
3. **Cluster statistic**: mass (the signed sum of the t-values in the cluster) or size (its voxel count).
4. **Null distribution**: the largest cluster statistic of each permutation (1,000 by default).
5. **Significance**: each observed cluster is compared with that distribution.

</details>

## References

{% include ref-list.html keys="bullmore1999,nichols2002,maris2007,winkler2014,huang2017,baetens2024" %}
