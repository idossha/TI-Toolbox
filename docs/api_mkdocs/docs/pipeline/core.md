# Core Utilities

TI-Toolbox provides opinionated, BIDS-compliant infrastructure for path resolution, logging, constants, and config serialization. These modules enforce a strict project structure so that all pipeline stages produce consistent, discoverable outputs.

```mermaid
graph LR
    IMPORT(["import tit"]) --> LOG[Logger]
    IMPORT --> PM[PathManager]
    IMPORT --> CONFIG[Config IO]
    PM --> PATHS([BIDS Paths])
    LOG --> FILE([File Logs])
    CONFIG --> JSON([JSON Files])
    JSON --> CLI[CLI Subprocesses]
    style IMPORT fill:#1a3a5c,stroke:#48a,color:#fff
    style LOG fill:#2d5a27,stroke:#4a8,color:#fff
    style PM fill:#2d5a27,stroke:#4a8,color:#fff
    style CONFIG fill:#2d5a27,stroke:#4a8,color:#fff
    style CLI fill:#2d5a27,stroke:#4a8,color:#fff
    style PATHS fill:#1a5c4a,stroke:#4a8,color:#fff
    style FILE fill:#1a5c4a,stroke:#4a8,color:#fff
    style JSON fill:#1a5c4a,stroke:#4a8,color:#fff
```

## Initialization

Just import — logging and path resolution are automatic:

```python
from tit.sim import SimulationConfig, run_simulation
```

Importing any `tit` module configures the `tit` logger hierarchy and attaches a stdout handler at INFO level. `PathManager` auto-detects the project directory from the `PROJECT_DIR` or `PROJECT_DIR_NAME` environment variables inside Docker containers. No explicit initialization calls are needed.

## PathManager

`PathManager` is a singleton that enforces the BIDS directory layout. All modules use it instead of constructing paths manually.

### Project-Level Paths

These methods take no arguments and return top-level directories or files:

| Method | Returns |
|--------|---------|
| `pm.derivatives()` | `<project>/derivatives` |
| `pm.sourcedata()` | `<project>/sourcedata` |
| `pm.simnibs()` | `<project>/derivatives/SimNIBS` |
| `pm.fastsurfer()` | `<project>/derivatives/fastsurfer` |
| `pm.freesurfer()` | `<project>/derivatives/freesurfer` |
| `pm.ti_toolbox()` | `<project>/derivatives/ti-toolbox` |
| `pm.config_dir()` | `<project>/code/ti-toolbox/config` |
| `pm.montage_config()` | `<project>/code/ti-toolbox/config/montage_list.json` |
| `pm.project_status()` | `<project>/code/ti-toolbox/config/project_status.json` |
| `pm.reports()` | `<project>/derivatives/ti-toolbox/reports` |
| `pm.qsiprep()` | `<project>/derivatives/qsiprep` |
| `pm.qsirecon()` | `<project>/derivatives/qsirecon` |

### Subject-Level Paths

Methods that accept a subject ID (`sid`) string without the `sub-` prefix:

| Method | Returns |
|--------|---------|
| `pm.sub("001")` | `<simnibs>/sub-001` |
| `pm.m2m("001")` | `<simnibs>/sub-001/m2m_001` |
| `pm.t1("001")` | `.../m2m_001/T1.nii.gz` |
| `pm.segmentation("001")` | `.../m2m_001/segmentation` |
| `pm.tissue_labeling("001")` | `.../segmentation/labeling.nii.gz` |
| `pm.eeg_positions("001")` | `.../m2m_001/eeg_positions` |
| `pm.rois("001")` | `.../m2m_001/ROIs` |
| `pm.simulations("001")` | `<simnibs>/sub-001/Simulations` |
| `pm.leadfields("001")` | `<simnibs>/sub-001/leadfields` |
| `pm.ex_search("001")` | `<simnibs>/sub-001/ex-search` |
| `pm.flex_search("001")` | `<simnibs>/sub-001/flex-search` |
| `pm.logs("001")` | `<ti-toolbox>/logs/sub-001` |
| `pm.tissue_analysis_output("001")` | `<ti-toolbox>/tissue_analysis/sub-001` |
| `pm.bids_subject("001")` | `<project>/sub-001` |
| `pm.bids_anat("001")` | `<project>/sub-001/anat` |
| `pm.bids_dwi("001")` | `<project>/sub-001/dwi` |
| `pm.fastsurfer_subject("001")` | `<fastsurfer>/sub-001` |
| `pm.fastsurfer_mri("001")` | `<fastsurfer>/sub-001/mri` |
| `pm.freesurfer_subject("001")` | `<freesurfer>/sub-001` |
| `pm.freesurfer_mri("001")` | `<freesurfer>/sub-001/mri` |
| `pm.sourcedata_subject("001")` | `<sourcedata>/sub-001` |
| `pm.qsiprep_subject("001")` | `<qsiprep>/sub-001` |
| `pm.qsirecon_subject("001")` | `<qsirecon>/sub-001` |

### Simulation-Level Paths

Methods that accept a subject ID and simulation name:

| Method | Returns |
|--------|---------|
| `pm.simulation("001", "motor")` | `.../Simulations/motor` |
| `pm.ti_mesh("001", "motor")` | `.../TI/mesh/motor_TI.msh` |
| `pm.ti_mesh_dir("001", "motor")` | `.../TI/mesh` |
| `pm.ti_central_surface("001", "motor")` | `.../TI/mesh/surfaces/motor_TI_central.msh` |
| `pm.mti_mesh_dir("001", "motor")` | `.../mTI/mesh` |
| `pm.analysis_dir("001", "motor", "mesh")` | `.../Analyses/Mesh` |
| `pm.analysis_dir("001", "motor", "voxel")` | `.../Analyses/Voxel` |

Additional paths for optimization runs and statistics:

| Method | Returns |
|--------|---------|
| `pm.flex_search_run("001", "run_01")` | `.../flex-search/run_01` |
| `pm.flex_manifest("001", "run_01")` | `.../flex-search/run_01/flex_meta.json` |
| `pm.flex_electrode_positions("001", "run_01")` | `.../flex-search/run_01/electrode_positions.json` |
| `pm.ex_search_run("001", "run_01")` | `.../ex-search/run_01` |
| `pm.sourcedata_dicom("001", "anat")` | `<sourcedata>/sub-001/anat/dicom` |
| `pm.stats_output("group_comparison", "motor_study")` | `<ti-toolbox>/stats/group_comparison/motor_study` |
| `pm.group_analysis("L_Insula_voxel_lh.insula_20261021_142301")` | `<ti-toolbox>/group_analysis/L_Insula_voxel_lh.insula_20261021_142301` |

### Listing Methods

```python
pm.list_simnibs_subjects()       # ["001", "002"] — subjects with m2m folders
pm.list_simulations("001")       # ["motor_cortex", "frontal"]
pm.list_eeg_caps("001")          # ["GSN-HydroCel-185.csv"]
pm.list_flex_search_runs("001")  # ["run_01"] — runs with metadata files
```

### Utility

```python
pm.ensure("/some/path")  # creates directory (with parents) and returns the path
```

## Logging

The `tit` logger hierarchy has `propagate=False`, isolating it from the root logger. Importing `tit` attaches its own stdout handler; pipeline modules additionally attach file handlers. Calling `setup_logging()` alone does not add handlers.

| Function | Purpose |
|----------|---------|
| `setup_logging(level)` | Configure the `tit` logger level; adds NO handlers |
| `add_file_handler(log_file, level, logger_name)` | Attach a `FileHandler` (append mode); creates parent dirs |
| `add_stream_handler(logger_name, level)` | Attach a `StreamHandler` (stdout) |
| `get_file_only_logger(name, log_file, level)` | Return a logger that writes ONLY to the given file |

### Typical Patterns

**Terminal output** (automatic on import — nothing to do):

```python
import tit  # auto-initializes: setup_logging("INFO") + add_stream_handler("tit", "INFO")
```

**File logging** (opt-in, used by pipeline modules):

```python
from tit import add_file_handler

fh = add_file_handler("/data/logs/run.log", level="DEBUG")
```

**Isolated file logger** (used per-analysis):

```python
from tit.logger import get_file_only_logger

log = get_file_only_logger("roi_analysis", "/data/logs/roi.log")
log.info("Analyzing ROI...")
```

### Log Format

File handlers:
```
2025-01-15 14:30:00 | INFO | tit.sim.simulator | Simulation started
```

Stream handlers use minimal format: `%(message)s`.

## Constants

Shared names and values live in `tit.constants`. Key categories:

| Category | Examples |
|----------|----------|
| **Directory names** | `DIR_DERIVATIVES`, `DIR_TI_TOOLBOX`, `DIR_NILEARN_VISUALS` |
| **File names** | `FILE_MONTAGE_LIST`, `FILE_T1`, `FILE_DTI_TENSOR`, `FILE_DTI_QC` |
| **BIDS prefix** | `PREFIX_SUBJECT` (`sub-`) |
| **Environment** | `ENV_PROJECT_DIR`, `ENV_PROJECT_DIR_NAME`, `DOCKER_MOUNT_PREFIX` |
| **Field names** | `FIELD_TI_MAX` (`TI_max`), `FIELD_MTI_MAX` (`mTI_max`), `FIELD_TI_NORMAL` (`TI_normal`), `FIELD_TI_AVG` (`TI_avg`), `FIELD_TI_MIX` (`TI_mix`), `FIELD_TI_MIX_NORMAL` (`TI_mix_normal`), `FIELD_HF_PEAK` (`hf_peak`), `FIELD_HF_RMS` (`hf_rms`), `FIELD_HF_POWER_DENSITY` (`hf_power_density`) |
| **Field registry** | `FIELD_REGISTRY`, `get_field_names()`, `get_field_spec()`, `SELECTABLE_OUTPUT_FIELDS` |
| **Channel counts** | `TI_ELECTRODE_PAIRS` (2), `is_valid_pair_count()`, `PAIR_COUNT_RULE` |
| **Mesh tissue tags** | `BRAIN_TISSUE_TAG_RANGES` (`((1, 100), (1001, 1100))`) |
| **fsaverage** | `FSAVG_NODES`, `FSAVG_FIELD_NAMES` |
| **QSI integration** | `QSI_QSIPREP_IMAGE`, `QSI_RECON_SPECS`, `QSI_ATLASES`, `QSI_DEFAULT_OMP_THREADS` |
| **Telemetry** | `TELEMETRY_OP_*` operation names, `GA4_ENDPOINT` |

```python
from tit import constants as const

const.FIELD_TI_MAX             # "TI_max"
const.TI_ELECTRODE_PAIRS       # 2
const.is_valid_pair_count(4)   # True: 4 channels is an mTI montage
const.get_field_names()[:2]    # ("TI_max", "mTI_max")
```

## Config IO

The `tit.config_io` module serializes typed config dataclasses to JSON for CLI subprocesses. The job server uses this mechanism to pass configurations to pipeline subprocesses.

```python
from tit.config_io import write_config_json, read_config_json

# Write: dataclass -> temp JSON file, returns path
path = write_config_json(my_flex_config, prefix="flex")

# Read: JSON file -> plain dict
data = read_config_json(path)
```

Union-typed fields (ROI specs, electrode specs) get a `_type` discriminator so the subprocess can reconstruct the correct type:

| Class | `_type` value |
|-------|---------------|
| `FlexConfig.SphericalROI` | `"SphericalROI"` |
| `FlexConfig.AtlasROI` | `"AtlasROI"` |
| `FlexConfig.SubcorticalROI` | `"SubcorticalROI"` |
| `ExConfig.PoolElectrodes` | `"PoolElectrodes"` |
| `ExConfig.BucketElectrodes` | `"BucketElectrodes"` |
| `Montage` | `"Montage"` |

## Error Handling

Custom exceptions are defined in domain-specific modules:

| Exception | Module | Base Class | When Raised |
|-----------|--------|------------|-------------|
| `PreprocessError` | `tit.pre.utils` | `RuntimeError` | A preprocessing step fails |
| `PreprocessCancelled` | `tit.pre.utils` | `RuntimeError` | User cancels a preprocessing run |
| `DockerBuildError` | `tit.pre.qsi.docker_builder` | `Exception` | Docker command construction fails |

```python
from tit.pre import run_pipeline
from tit.pre.utils import PreprocessError, PreprocessCancelled

try:
    run_pipeline(subject_ids=["001"], create_m2m=True)
except PreprocessCancelled:
    print("Pipeline was cancelled")
except PreprocessError as e:
    print(f"Pipeline failed: {e}")
```

## API Reference

### Path Management

::: tit.paths.PathManager
    options:
      show_root_heading: true
      members_order: source

::: tit.paths.get_path_manager
    options:
      show_root_heading: true

::: tit.paths.reset_path_manager
    options:
      show_root_heading: true

### Logging

::: tit.logger.setup_logging
    options:
      show_root_heading: true

::: tit.logger.add_file_handler
    options:
      show_root_heading: true

::: tit.logger.add_stream_handler
    options:
      show_root_heading: true

::: tit.logger.get_file_only_logger
    options:
      show_root_heading: true

### Config IO

::: tit.config_io.serialize_config
    options:
      show_root_heading: true

::: tit.config_io.write_config_json
    options:
      show_root_heading: true

::: tit.config_io.read_config_json
    options:
      show_root_heading: true

### Exceptions

::: tit.pre.utils.PreprocessError
    options:
      show_root_heading: true

::: tit.pre.utils.PreprocessCancelled
    options:
      show_root_heading: true

::: tit.pre.qsi.docker_builder.DockerBuildError
    options:
      show_root_heading: true
