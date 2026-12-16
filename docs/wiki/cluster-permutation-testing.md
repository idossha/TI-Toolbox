---
layout: wiki
title: Permutation testing
permalink: /wiki/cluster-permutation-testing/
---

Cluster-based permutation testing finds the brain regions where the simulated TI field differs between responders and non-responders, or follows a continuous outcome across subjects. Use it when you have simulated the same stimulation in a group of subjects and recorded how each responded.

It is non-parametric and controls the family-wise error rate at the cluster level, for both **group comparison** (binary outcomes) and **correlation** (continuous outcomes).

## Before you start

- **Turn the panel on.** Enable **Cluster permutation** in **Settings ▸ Extensions** and reload
  the app; a panel toggle takes effect only after a reload. It then appears under **Extensions**
  in the navigation rail.
- **MNI-space NIfTIs are written when needed.** In the default **Space**, **MNI volume**, every
  subject's simulation is read as its MNI-space field NIfTI. A simulation writes one only when
  **Simulator ▸ Job settings ▸ Output files ▸ Also in MNI space** is ticked; otherwise the job
  writes it from the simulation's field mesh the first time it is needed, says so in its output,
  and keeps it ([Fields computed on demand]({{ site.baseurl }}/wiki/simulator/#fields-computed-on-demand)). A simulation that cannot provide it
  (its channel meshes are gone) is refused before the job starts, naming what is missing.
- **mTI simulations work too.** They are read from the simulation's `mTI/niftis/` folder
  (`grey_<sim>_mTI_MNI_MNI_mTI_max.nii.gz`); a **NIfTI file pattern** typed in the TI spelling
  (`_TI_`) is read as `_mTI_`.
- The **fsaverage surface** space needs each simulation's fsaverage projection instead; see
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

Open **Extensions ▸ Cluster permutation**, choose the **Analysis type**, fill the subject table (or import it, below), set the parameters and press **Run analysis**. The two examples below show typical settings; processing time depends on the dataset size, the number of permutations and the CPU cores.

### Classification: responders and non-responders {#classification-analysis-responder-vs-non-responder}

1. **Open tool**: **Extensions ▸ Cluster permutation** in the navigation rail (see [Before you start](#before-you-start))
2. **Select Mode**: **Analysis type ▸ Classification**
3. **Configure Subjects**:
   - Subject 001: Simulation "HIPP_L", Responder
   - Subject 002: Simulation "HIPP_L", Non-Responder
   - ... (10+ subjects total)
4. **Set Parameters**:
   - Test type: Unpaired
   - Permutations: 1,000
   - Cluster statistic: Mass
5. **Run Analysis**: Processing time depends on dataset size, permutations, and CPU cores

### Correlation: dose and response {#correlation-analysis-dose-response-relationship}

1. **Open tool**: **Extensions ▸ Cluster permutation** in the navigation rail (see [Before you start](#before-you-start))
2. **Select Mode**: **Analysis type ▸ Correlation**
3. **Configure Subjects**:
   - Subject 001: Simulation "HIPP_L", Effect Size: 0.85
   - Subject 002: Simulation "HIPP_L", Effect Size: 0.72
   - ... (10+ subjects with continuous outcome measures)
4. **Set Parameters**:
   - Correlation type: Pearson
   - Use weights: Enabled (if applicable)
   - Permutations: 1,000
   - Cluster statistic: Mass
5. **Run Analysis**: Processing time depends on dataset size, permutations, and CPU cores

## Output structure {#output-structure}

Results are saved to `derivatives/ti-toolbox/stats/{analysis_type}/{analysis_name}/`:

### Classification output {#classification-output}

```
group_comparison/hippocampus_responders_vs_nonresponders/
├── significant_voxels_mask.nii.gz          # Binary mask of significant voxels
├── pvalues_map.nii.gz                      # Uncorrected p-value map (-log10 scale)
├── average_responders.nii.gz               # Group average for responders
├── average_non_responders.nii.gz           # Group average for non-responders
├── difference_map.nii.gz                   # Responders - Non-responders
├── permutation_null_distribution.pdf       # Null distribution visualization
├── cluster_size_mass_correlation.pdf       # Cluster statistics
├── analysis_summary.txt                    # Complete statistical report
├── permutation_details.txt                 # Each permutation's group assignment and max cluster statistic
└── group_comparison_analysis_TIMESTAMP.log # Processing log
```

### Correlation output {#correlation-output}

```
correlation/hippocampus_effect_size_correlation/
├── significant_voxels_mask.nii.gz          # Binary mask of significant voxels
├── pvalues_map.nii.gz                      # Uncorrected p-value map (-log10 scale)
├── correlation_map.nii.gz                  # Correlation coefficient (r) map
├── t_statistics_map.nii.gz                 # T-statistic map
├── correlation_map_thresholded.nii.gz      # r inside significant clusters, 0 elsewhere
├── average_efield.nii.gz                   # Mean field over all subjects
├── permutation_null_distribution.pdf       # Null distribution visualization
├── cluster_size_mass_correlation.pdf       # Cluster statistics (only when clusters formed)
├── analysis_summary.txt                    # Complete statistical report
├── permutation_details.txt                 # Each permutation's effect-size shuffle and max cluster statistic
└── correlation_analysis_TIMESTAMP.log      # Processing log
```

### fsaverage surface output {#fsaverage-surface-output}

With `analysis_space = "fsaverage"` the run writes a surface map and tables instead of NIfTIs:

```
correlation/insula_dose_response/
├── surface_stats.msh             # fsaverage surface (lh, then rh) with node fields:
│                                 #   t, p, sig_mask, cluster_id, r (correlation only),
│                                 #   mean_field (correlation) or mean_responders /
│                                 #   mean_non_responders (classification)
├── surface_stats.msh.opt         # Gmsh view settings
├── surface_stats.json            # analysis type and name, field, spacing, subjects
│                                 #   (per group), permutations, alpha, threshold, statistic
├── significant_clusters.csv      # one row per significant cluster (id, size, stat, p, r)
├── null_distribution.csv         # max cluster statistic of each permutation
├── cluster_subject_values.csv    # subject_id, simulation, group|response, cluster_id,
│                                 #   mean_field — each subject's mean field in each cluster
└── *_analysis_TIMESTAMP.log
```

To paint the effect map and the significant clusters on the inflated cortex as PDFs, run
`tit.plotting.nilearn.render_surface_stats_result("…/surface_stats.msh", out_dir)` under
`simnibs_python`; it returns the paths it wrote.

<details markdown="1">
<summary>What findings look like (illustrative numbers)</summary>

**Classification:**

- Significant cluster in left hippocampus (p = 0.008, 1,245 voxels)
- Significant cluster in right hippocampus (p = 0.012, 987 voxels)
- Trend-level cluster in left entorhinal cortex (p = 0.067, 615 voxels)

**Correlation:**

- Significant cluster in left hippocampus (r = 0.72, p = 0.003, 1,156 voxels)
- Significant cluster in right hippocampus (r = 0.68, p = 0.007, 892 voxels)
- Dose-response relationship between E-field strength and clinical improvement

</details>

{% include figure.html src="/assets/imgs/stats/stats_permutation_null_dist.png" alt="Histogram of the maximum cluster mass over all permutations, with the 5 % threshold as a red dashed line, two observed clusters as green lines beyond it and one as an orange line before it" caption="The largest cluster mass in each permutation (grey). The red dashed line is the 5 % threshold (92.84). The solid lines are the observed clusters: the two green ones lie beyond it and are significant, the orange one does not reach it." class="figure--paper" width="620" %}

### Example MNI-space output

{% include figure.html src="/assets/imgs/stats/stats_efield_avg_with_cluster_MNI.png" alt="MNI T1 template in three slices and a 3D view, with a cohort-average TI_max field in red and yellow and a significant cluster in cyan" caption="The cohort's average `TI_max` on the MNI template, with a significant cluster in cyan in the medial temporal lobe." class="figure--wide" %}

## How it works {#theoretical-background}

Traditional voxelwise tests at every brain voxel create a massive multiple-comparisons problem: with about 1,000,000 voxels in a typical analysis, even a 5 % false-positive rate would yield 50,000 false discoveries. Cluster-based permutation testing tests clusters of voxels instead, and builds its null distribution by permuting the data.

<details markdown="1">
<summary>The method in detail</summary>


Cluster-based permutation testing:

1. Performing voxelwise statistics (t-values or correlations)
2. Forming clusters of adjacent significant voxels **of the same sign**
3. Using cluster statistics (mass or size) instead of individual voxels
4. Building null distributions through data permutations
5. Controlling family-wise error at the cluster level

**Group comparison (binary outcomes)**

**Traditional Approach**: Compare electric field distributions between responders and non-responders.

- **Statistical Test**: Welch's two-sample t at each voxel (paired t for a paired design); small or very unbalanced groups remain approximate
- **Permutation Strategy**: Randomly reassign subjects to responder/non-responder groups (a paired run flips signs within pairs instead)
- **Null Hypothesis**: No difference in electric field strength between groups
- **Use Case**: Clinical trials with binary outcomes (response vs non-response)

**Correlation analysis (continuous outcomes)**

**ACES Approach**: Identify brain regions where electric field strength correlates with continuous outcome measures.

- **Statistical Test**: Pearson/Spearman correlation at each voxel
- **Permutation Strategy**: Randomly shuffle outcome measures across subjects
- **Null Hypothesis**: No association between electric field strength and outcome
- **Use Case**: Dose-response studies with continuous measures (effect sizes, behavioral scores)

**Implementation**

Both methods follow the Maris & Oostenveld (2007) framework and differ only in the voxelwise test
and in what a permutation shuffles:

1. **Voxelwise Testing**: t-statistics comparing the group means (group comparison), or the correlation between E-field and outcome (correlation)
2. **Cluster Formation**: Threshold at p < cluster_threshold to form clusters
3. **Cluster Statistics**: Calculate mass (signed sum of t-values within a sign-homogeneous cluster) or size (voxel count)
4. **Permutation Testing**: Randomly reassign subjects to groups (group comparison), or shuffle the outcome measures across subjects (correlation), 1,000+ times
5. **Null Distribution**: Build distribution of maximum cluster statistics under null
6. **Significance Testing**: Compare observed clusters to null distribution

</details>

## Good to know {#key-features}

- Two modes: group comparison (responders against non-responders) and correlation with a continuous outcome (dose-response).
- No assumption about the distribution of the data; family-wise error is controlled at the cluster level.
- Subjects' files are found in the project's BIDS tree, and the permutations run on several CPU cores.
- Outputs are statistical maps, cluster tables and a written report.

## References

### General methodology {#general-methodology}

- **Maris, E., & Oostenveld, R.** (2007). Nonparametric statistical testing of EEG-and MEG-data. _Journal of Neuroscience Methods_, 164(1), 177-190.
- **Nichols, T. E., & Holmes, A. P.** (2002). Nonparametric permutation tests for functional neuroimaging: a primer with examples. _Human Brain Mapping_, 15(1), 1-25.
- **Winkler, A. M., et al.** (2014). Permutation inference for the general linear model. _NeuroImage_, 92, 381-397.

### Group comparison (classification) {#group-comparison-classification}

- **Bullmore, E. T., et al.** (1999). Global, voxel, and cluster tests, by theory and permutation, for a difference between two groups of structural MR images of the brain. _IEEE Transactions on Medical Imaging_, 18(1), 32-42.

### Correlation analysis (ACES) {#correlation-analysis-aces}

- **Baetens, K., Van Hoornweder, S., Berger, T. A., & Wischnewski, M.** (2024). ACES: Automated Correlation of Electric field strength and Stimulation effects for non-invasive brain stimulation. _Brain Stimulation_, 17(2), 473-475. doi:10.1016/j.brs.2024.04.003
- **Huang, Y., Liu, A. A., Lafon, B., Friedman, D., Dayan, M., Wang, X., Bikson, M., Doyle, W. K., Devinsky, O., & Parra, L. C.** (2017). Measurements and models of electric fields in the in vivo human brain during transcranial electric stimulation. _eLife_, 6, e18834. doi:10.7554/eLife.18834
