"""Which file a simulation contributes to the Nilearn Visuals figures."""

import os

from tit.analyzer.field_selector import is_mti_simulation
from tit.paths import get_path_manager


def field_nifti(subject_id: str, simulation_name: str) -> str:
    """The MNI grey-matter field NIfTI one simulation contributes to these figures.

    ``TI/niftis/grey_<sim>_TI_MNI_MNI_TI_max.nii.gz`` for a two-pair run, and
    ``mTI/niftis/grey_<sim>_mTI_MNI_MNI_mTI_max.nii.gz`` for an mTI run
    (:mod:`tit.sim.mTI`): the same quantity, the modulation depth, named per mode.
    """
    mode = "mTI" if is_mti_simulation(subject_id, simulation_name) else "TI"
    return os.path.join(
        get_path_manager().simulation(subject_id, simulation_name),
        mode,
        "niftis",
        f"grey_{simulation_name}_{mode}_MNI_MNI_{mode}_max.nii.gz",
    )
