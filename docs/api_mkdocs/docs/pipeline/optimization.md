# Optimization

TI-Toolbox provides **flex-search** (differential evolution) for continuous electrode-position optimization, **exhaustive search** for two-channel TI, and **multipolar exhaustive search** for four-channel mTI.

```mermaid
graph LR
    ROI([Target ROI]) --> OPT{Strategy}
    MESH([Head Mesh]) --> FLEX
    MESH --> EX
    NET([EEG Net]) --> FLEX
    NET --> EX
    OPT -->|continuous| FLEX[Flex-Search]
    OPT -->|discrete| EX[Ex-Search]
    FLEX --> RESULT([Optimal Montage])
    EX --> RESULT
    style ROI fill:#1a3a5c,stroke:#48a,color:#fff
    style MESH fill:#1a3a5c,stroke:#48a,color:#fff
    style NET fill:#1a3a5c,stroke:#48a,color:#fff
    style OPT fill:#5c4a1a,stroke:#a84,color:#fff
    style FLEX fill:#2d5a27,stroke:#4a8,color:#fff
    style EX fill:#2d5a27,stroke:#4a8,color:#fff
    style RESULT fill:#1a5c4a,stroke:#4a8,color:#fff
```

## Flex-Search (Differential Evolution)

Flex-search uses differential evolution to find optimal electrode positions on the EEG cap. It optimizes continuous scalp positions; the EEG net can be used to map the resulting positions to physical electrodes.

```python
from tit.opt import FlexConfig, run_flex_search

config = FlexConfig(
    subject_id="001",
    goal="mean",              # "mean", "max", or "focality"
    postproc="max_TI",        # "max_TI", "dir_TI_normal", "dir_TI_tangential", "ti_along"
    current_mA=1.0,
    electrode=FlexConfig.ElectrodeConfig(shape="ellipse", dimensions=[8.0, 8.0]),
    roi=FlexConfig.SphericalROI(x=-42, y=-20, z=55, radius=10, use_mni=True),
    eeg_net="GSN-HydroCel-185.csv",
    n_multistart=3,
)

result = run_flex_search(config)
print(f"Best value: {result.best_value}")
print(f"Output: {result.output_folder}")
```

### Optimization Goals

| Goal | Description |
|------|-------------|
| `"mean"` | Maximize mean field intensity within the ROI |
| `"max"` | Maximize peak field intensity within the ROI |
| `"focality"` | Optimize the threshold-based ROI-to-non-ROI ROC measure |
| `"focality_tf"` | Optimize threshold-free contrast: `mean(E_ROI) ** (1 + intensity_weight) / mean(E_nonROI)` |

### ROI Types

=== "Spherical ROI"

    ```python
    roi = FlexConfig.SphericalROI(
        x=-42, y=-20, z=55,  # MNI or subject coordinates
        radius=10,            # radius in mm
        use_mni=True,         # True for MNI, False for subject space
    )
    ```

=== "Atlas ROI"

    ```python
    roi = FlexConfig.AtlasROI(
        atlas_path="/path/to/annotation",
        label=1024,            # integer label from the atlas
        hemisphere="lh",       # "lh" or "rh"
    )
    ```

=== "Subcortical ROI"

    ```python
    roi = FlexConfig.SubcorticalROI(
        atlas_path="/path/to/volumetric_atlas",
        label=10,              # integer label from the atlas
        tissues="GM",          # "GM", "WM", or "both"
    )
    ```

!!! tip "Multi-start"
    Use `n_multistart` to run multiple optimization restarts with different initial conditions. This helps avoid local optima. Choose the restart count for your computational budget and assess convergence across runs.

## Exhaustive Search

Exhaustive search tests all possible electrode combinations from a predefined pool. This is useful when you want to find the best combination from a specific set of electrodes.

```python
from tit.opt import ExConfig, run_ex_search

config = ExConfig(
    subject_id="001",
    leadfield_hdf="leadfield.hdf5",  # filename within the leadfields directory
    roi_name="motor_roi",
    electrodes=ExConfig.PoolElectrodes(electrodes=["C3", "C4", "F3", "F4", "P3", "P4"]),
)

result = run_ex_search(config)
print(f"Combinations tested: {result.n_combinations}")
print(f"Results CSV: {result.results_csv}")
```

You can also use bucket electrodes to specify separate pools for each channel position:

```python
config = ExConfig(
    subject_id="001",
    leadfield_hdf="leadfield.hdf5",
    roi_name="motor_roi",
    electrodes=ExConfig.BucketElectrodes(
        e1_plus=["C3", "C1"],
        e1_minus=["C4", "C2"],
        e2_plus=["F3", "F1"],
        e2_minus=["F4", "F2"],
    ),
)
```

!!! note "Leadfield Prerequisite"
    Exhaustive search requires a pre-computed leadfield matrix. Generate one using `tit.opt.leadfield` before running the search.

## Multipolar Exhaustive Search

Use `MExConfig` and `run_m_ex_search` from `tit.opt` for a four-channel search.
Like two-channel exhaustive search, it requires a precomputed leadfield and target ROI.
`MExConfig.PoolElectrodes` draws all eight electrode positions from a shared pool;
`MExConfig.BucketElectrodes` provides a separate bucket per electrode (`e1_plus` … `e4_minus`).
`current_mA` sets the fixed current delivered by each channel. See the generated API below for configuration.

## Leadfield Generation

The leadfield matrix maps electrode currents to brain fields and is required for exhaustive search. Use the `LeadfieldGenerator` class:

```python
from tit.opt.leadfield import LeadfieldGenerator

generator = LeadfieldGenerator(
    subject_id="001",
    electrode_cap="GSN-HydroCel-185",
)

# Generate a new leadfield (requires SimNIBS)
leadfield_path = generator.generate()

# List available leadfields for the subject
available = generator.list_leadfields()
for net_name, hdf5_path, size_gb in available:
    print(f"{net_name}: {hdf5_path} ({size_gb:.2f} GB)")

# Get electrode names from a cap
electrodes = generator.get_electrode_names()
```

## API Reference

### Flex-Search

::: tit.opt.config.FlexConfig
    options:
      show_root_heading: true
      members_order: source

::: tit.opt.flex.flex.run_flex_search
    options:
      show_root_heading: true

::: tit.opt.config.FlexConfig.SphericalROI
    options:
      show_root_heading: true

::: tit.opt.config.FlexConfig.AtlasROI
    options:
      show_root_heading: true

::: tit.opt.config.FlexConfig.SubcorticalROI
    options:
      show_root_heading: true

::: tit.opt.config.FlexConfig.ElectrodeConfig
    options:
      show_root_heading: true

::: tit.opt.config.FlexResult
    options:
      show_root_heading: true

### Exhaustive Search

::: tit.opt.config.ExConfig
    options:
      show_root_heading: true
      members_order: source

::: tit.opt.ex.ex.run_ex_search
    options:
      show_root_heading: true

::: tit.opt.config.ExConfig.PoolElectrodes
    options:
      show_root_heading: true

::: tit.opt.config.ExConfig.BucketElectrodes
    options:
      show_root_heading: true

::: tit.opt.config.ExResult
    options:
      show_root_heading: true

### Multipolar Exhaustive Search

::: tit.opt.config.MExConfig
    options:
      show_root_heading: true
      members_order: source

::: tit.opt.config.MExResult
    options:
      show_root_heading: true

::: tit.opt.mex.mex.run_m_ex_search
    options:
      show_root_heading: true

### Leadfield

::: tit.opt.leadfield.LeadfieldGenerator
    options:
      show_root_heading: true
      members_order: source
