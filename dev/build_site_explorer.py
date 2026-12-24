"""Build the data behind the website's Montage explorer, ``docs/assets/explorer/<head>/``, one of HEADS at a time.

Input is the toolbox's leadfield of the head on the EEG10-10_UI_Jurak_2007 net
(``tit/opt/leadfield.py``: ellipse 8 x 8 mm, 1 mm gel, 2 mm rubber, tissues 1 and 2) and its
m2m folder, whose name says which head it is::

    PYTHONPATH=. simnibs_python dev/build_site_explorer.py LEADFIELD.hdf5 M2M_DIR docs/assets/explorer/mni152

``electrodes/<name>.bin``
    one electrode's field in V/m per mA, on the brain's voxels: the volume-weighted mean of the grey
    and white matter elements with their centre in a 2 mm voxel, or, where an element is larger than
    that and no centre falls in the voxel, the element at the voxel's own centre. It is relative to the mean of all
    electrodes, which cancels in every pair and keeps each field near its own electrode. Stored as the
    signed square root in 8 bits: value = peak * q * |q|, q = (u - 128) / 127.
``brain.bin``, ``regions.bin``
    for every voxel of the grid, x fastest: 1 in the brain, 2 in the optic nerves; and its place in
    ``manifest.regions``, 0 where the atlases have none. Two files, because their licences differ (``NOTICE``).
    SimNIBS counts the optic nerves as white matter. They have a field, but no part in the scale (``max``,
    ``p999``) or in any region's numbers.
``weights.bin``
    for every voxel of the grid, the volume of the brain's elements in it, and of the grey ones among them,
    in ``unit`` mm3: what a region's mean and the grey matter's are weighted by.
``atlases/*.nii.gz``
    the atlases whose regions can be measured, by ``build_atlas_assets.build_atlas``.
``cloud.bin``
    for the cloud of every montage: the electrodes' fields at a few points for each region and for the grey matter, such
    that the plain mean of their TI_max is that of the region (``cloud``).
``mni.bin``
    for a head that is not MNI152: how far each point of a coarse grid is from its place in MNI space.
``manifest.json``
    the grid, the electrodes and the names of the regions.
``t1.nii.gz``, ``skin.gii``, ``skull.gii``, ``brain.gii``
    the head's T1, black outside the head, and three surfaces of the head model, in the same millimetres.
``NOTICE``
    whose data these are, and their licences.
``tests/site_explorer/<head>.json``, not published with the head
    what ``tit.calc`` gives for a few montages from the leadfield itself, without these files, for
    ``tests/test_site_explorer.py``, and how far the files are from the full mesh on MONTAGES random ones.
    MNI152's leaves out what comes from both its field and FSL's labels (``committed``); all of it is in
    ``<head>.full.json``, which is not committed and which the tests prefer where it is.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import build_atlas_assets
import h5py
import nibabel as nib
import numpy as np
import scipy.sparse as sp
from build_search_space_figure import HEAD, topomap
from build_site_demo import NET, PLACES, write_bin
from scipy import ndimage
from scipy.optimize import nnls
from simnibs import mesh_io, subject2mni_coords
from simnibs.utils.transformations import warp_volume

from tit.calc import envelope_max
from tit.opt.ex.engine import ExSearchEngine
from tit.paths import resolve_resource_path
from tit.scene import build, gifti
from tit.scene.simplify import simplify_to_budget

STEP = 2  # voxels of the T1 along each side of a voxel here
LEVELS = 255  # grey levels of the T1
EARS, SCALP, FADE = 9, 0.176, (2, 4)  # mm, share of white (the noise beside the head stays below), mm
MONTAGES, SEED = 200, 20261221
# The outer surface of the compact bone, and of the grey matter with the cerebellum.
SURFACES = {"skull": 1007, "brain": 1002}
SHARE = {"skin": 0.5, "skull": 0.5, "brain": 1}  # of the triangles; with half of them the brain's folds get rough
GRAIN = 32  # surface points are rounded to 1/32 mm
CHECKS = {
    "thalami": (("FT7", "P7", 1.0), ("FT8", "P8", 1.0)),
    "one side": (("F3", "P3", 0.7), ("F7", "P7", 1.4)),
    "reference electrode": (("Cz", "Oz", 1.0), ("C3", "C4", 1.0)),
    "shared electrode": (("Fz", "Pz", 1.0), ("Fz", "T8", 2.0)),
}
ATLASES = ("HarvardOxford-sub", "Cerebellum-MNIfnirt", "HarvardOxford-cortl")
# Harvard-Oxford's subcortical map also fills the hemispheres; those labels only where no other has one.
WHOLE = ("White-Matter", "Cerebral-Cortex")
# The atlases whose regions can be measured. `template`: a file of resources/atlas, brought to the head by its own
# transform; `own`: the head's own labels, by FreeSurfer's numbers.
CEREBELLUM = {
    "id": "cerebellum",
    "title": "Cerebellum (Diedrichsen)",
    "licence": "CC BY-SA 4.0",
    "template": "Cerebellum-MNIfnirt-maxprob-thr25-1mm",
}
DEEP = (10, 49, 11, 50, 12, 51, 13, 52, 17, 53, 18, 54, 26, 58, 16)  # thalamus to accumbens, and the brainstem
HEADS = {
    "MNI152": {
        "title": "MNI152, average of 152 people",
        "space": "MNI152NLin6Asym",
        "atlases": (
            {
                "id": "cortex",
                "title": "Cortex (Harvard-Oxford)",
                "licence": "CC BY-SA 4.0",
                "template": "HarvardOxford-cortl-maxprob-thr25-1mm",
            },
            {
                "id": "subcortex",
                "title": "Subcortex (Harvard-Oxford)",
                "licence": "CC BY-SA 4.0",
                "template": "HarvardOxford-sub-maxprob-thr25-1mm",
            },
            CEREBELLUM,
            {
                "id": "nuclei",
                "title": "Deep nuclei (CIT168)",
                "licence": "CC BY 4.0",
                "template": "CIT168_labeling_lateralized_MNI152NLin2009cAsym",
            },
        ),
    },
    # No deep nuclei: brought here, CIT168's pallidum lies 4 to 5 mm from this person's own. And none of FSL's atlases:
    # their CC BY-SA labels, moved by this head's CC BY-NC transform, could be shared under neither licence.
    "ernie": {
        "title": "Ernie, one person",
        "space": "ernie",
        "atlases": (
            {
                "id": "cortex",
                "title": "Cortex (Desikan-Killiany-Tourville)",
                "licence": "CC BY-NC 4.0",
                "own": "ernie_dkt.nii.gz",
                "labels": tuple(range(1000, 3000)),
            },
            {
                "id": "subcortex",
                "title": "Subcortex (FreeSurfer)",
                "licence": "CC BY-NC 4.0",
                "own": "ernie_dkt.nii.gz",
                "labels": DEEP,
            },
            {
                "id": "cerebellum",
                "title": "Cerebellum (FreeSurfer)",
                "licence": "CC BY-NC 4.0",
                "own": "ernie_dkt.nii.gz",
                "labels": (8, 47),
            },
        ),
    },
    # One person, although registered to MNI space: his folds are not the template's. No nuclei, as for ernie.
    "Colin27": {
        "title": "Colin27, one person scanned 27 times",
        "space": "Colin27",
        "atlases": (
            {
                "id": "cortex",
                "title": "Cortex (Harvard-Oxford, fitted from MNI)",
                "licence": "CC BY-SA 4.0",
                "template": "HarvardOxford-cortl-maxprob-thr25-1mm",
            },
            {
                "id": "subcortex",
                "title": "Subcortex (SimNIBS charm)",
                "licence": "CC BY 4.0, with McGill's notice",
                "charm": "segmentation/labeling",
                "labels": DEEP,
            },
            {**CEREBELLUM, "title": "Cerebellum (Diedrichsen, fitted from MNI)"},
        ),
    },
}
# CIT168 was drawn on another template (2009c) than this head's. That moves the mean of its striatum by up to 10 %,
# and Harvard-Oxford has the striatum on this one; the extended amygdala's by 15 %; of what is offered, by 5 %.
OTHER_TEMPLATE = ("_Putamen", "_Caudate", "_accumbens", "_amygdala")
UNMEASURED = (*WHOLE, "Lateral-Ventrical", "Lateral-Ventricle", *OTHER_TEMPLATE)
SMALLEST = 300  # mm3 of brain; below, the 2 mm grid's mean is up to 17 % off the mesh's
FAR = 5.0  # mm between the points of mni.bin: reading between them is off by 0.1 mm, at 8 mm by 0.2 and up to 1.9
SMALLEST_WARPED = 1000  # mm3, for an atlas brought to a person: its borders are off by millimetres
# The cloud's points per region and for the grey matter, chosen on 2000 montages. Half of the time that scoring all 3.8
# million takes is the grey matter's, once per visit.
CLOUD = {"region": 48, "grey": 192}
SIZES = (300, 800, 1600, 5000, np.inf)  # mm3, the classes of the accuracy table

NOTICE = """\
The data behind the Montage explorer of the TI-Toolbox website. Regenerate with
dev/build_site_explorer.py, never edit.

"""
NOTICE_CLOUD = """\
  cloud.bin holds the electrodes' own field values at chosen voxels, one list of voxels for each atlas, and at
  points of the grey matter, there times a weight that comes from the head model. The voxels were chosen
  with the help of the atlases' labels and of the fields, so that a region's mean can be had from few of
  them. The file holds no labels, no names of regions and no numbers computed from them.
"""
NOTICE_MODEL = """\
{files}
  Derived from the {head} head model of the SimNIBS example dataset (© SimNIBS developers 2024,
  https://github.com/simnibs/example-dataset, release v4.1), shared under CC BY-NC 4.0,
  https://creativecommons.org/licenses/by-nc/4.0/, as the readme.txt inside the release's zip file says of
  the data. These files are shared under the same licence. Changes: the electric field of each electrode
  was computed with SimNIBS 4.6 and TI-Toolbox and averaged on a 2 mm grid; the surfaces are those of the
  head model, simplified.
"""
NOTICE_MODEL += (
    NOTICE_CLOUD
    + """\
  Cite:
    Thielscher A., Antunes A., Saturnino G. B. Field modeling for transcranial magnetic stimulation:
    a useful tool to understand the physiological effects of TMS? IEEE EMBC 2015.
    https://doi.org/10.1109/EMBC.2015.7318340
    Puonti O. et al. Accurate and robust whole-head segmentation from magnetic resonance images for
    individualized head modeling. NeuroImage 219:117044 (2020).
    https://doi.org/10.1016/j.neuroimage.2020.117044
    Saturnino G. B., Madsen K. H., Thielscher A. Electric field simulations for transcranial brain
    stimulation using FEM: an efficient implementation and error analysis. J Neural Eng 16(6):066032
    (2019). https://doi.org/10.1088/1741-2552/ab41ba
  The positions of the electrodes are the 10-10 positions of
    Jurcak V., Tsuzuki D., Dan I. 10/20, 10/10, and 10/5 systems revisited: their validity as relative
    head-surface-based positioning systems. NeuroImage 34(4):1600-1611 (2007).
    https://doi.org/10.1016/j.neuroimage.2006.09.024

"""
)
NOTICE_FSL = """\
regions.bin, atlases/cortex.nii.gz, atlases/subcortex.nii.gz, atlases/cerebellum.nii.gz
  Derived from three atlases distributed with FSL under CC BY-SA 4.0
  (https://fsl.fmrib.ox.ac.uk/fsl/docs/license.html, read on 2026-12-22),
  https://creativecommons.org/licenses/by-sa/4.0/, and shared under the same licence: the
  Harvard-Oxford cortical and subcortical structural atlases (Harvard Center for Morphometric
  Analysis) and the probabilistic cerebellar atlas (J. Diedrichsen et al.). Changes: the maximum
  probability maps (threshold 25 %) were merged and resampled to 2 mm
  (regions.bin), or have their labels renumbered from 1 (atlases). Cite:
    Desikan R. S. et al. NeuroImage 31(3):968-980 (2006). https://doi.org/10.1016/j.neuroimage.2006.01.021
    Frazier J. A. et al. Am J Psychiatry 162(7):1256-1265 (2005). https://doi.org/10.1176/appi.ajp.162.7.1256
    Makris N. et al. Schizophr Res 83(2-3):155-171 (2006). https://doi.org/10.1016/j.schres.2005.11.020
    Goldstein J. M. et al. Biol Psychiatry 61(8):935-945 (2007). https://doi.org/10.1016/j.biopsych.2006.06.027
    Diedrichsen J. et al. NeuroImage 46(1):39-46 (2009). https://doi.org/10.1016/j.neuroimage.2009.01.045

"""
NOTICE_FITTED = """\
regions.bin, atlases/cortex.nii.gz, atlases/cerebellum.nii.gz
  Derived from the scan above and from two atlases distributed with FSL under CC BY-SA 4.0
  (https://fsl.fmrib.ox.ac.uk/fsl/docs/license.html, read on 2026-12-22),
  https://creativecommons.org/licenses/by-sa/4.0/, and shared under the same licence: the
  Harvard-Oxford cortical structural atlas (Harvard Center for Morphometric Analysis) and the
  probabilistic cerebellar atlas (J. Diedrichsen et al.). Changes: the maximum probability maps
  (threshold 25 %) were brought to this head by its own transform (SimNIBS charm); in regions.bin they
  are merged with the head model's own labels on a 2 mm grid. Cite:
    Desikan R. S. et al. NeuroImage 31(3):968-980 (2006). https://doi.org/10.1016/j.neuroimage.2006.01.021
    Frazier J. A. et al. Am J Psychiatry 162(7):1256-1265 (2005). https://doi.org/10.1176/appi.ajp.162.7.1256
    Makris N. et al. Schizophr Res 83(2-3):155-171 (2006). https://doi.org/10.1016/j.schres.2005.11.020
    Goldstein J. M. et al. Biol Psychiatry 61(8):935-945 (2007). https://doi.org/10.1016/j.biopsych.2006.06.027
    Diedrichsen J. et al. NeuroImage 46(1):39-46 (2009). https://doi.org/10.1016/j.neuroimage.2009.01.045

"""
NOTICE_FREESURFER = """\
  The regions of regions.bin and atlases/dkt.nii.gz were labelled by FreeSurfer
  (https://surfer.nmr.mgh.harvard.edu) on this head's scan. Cite:
    Fischl B. FreeSurfer. NeuroImage 62(2):774-781 (2012). https://doi.org/10.1016/j.neuroimage.2012.01.021
    Klein A., Tourville J. 101 labeled brain images and a consistent human cortical labeling protocol.
    Front Neurosci 6:171 (2012). https://doi.org/10.3389/fnins.2012.00171
"""
NOTICE_COLIN = """\
{files}
  Derived from the Colin 27 Average Brain, Stereotaxic Registration Model, original 1998 version, the
  average of 27 scans of one person, https://www.bic.mni.mcgill.ca/ServicesAtlases/Colin27
  (mni_colin27_1998_nifti.zip, SHA-256 9dd49943ec20fb72407d85591219f6f701fa60e3a8234e73d8f41a754bdbf87d).
  Copyright (C) 1993-2009 Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological
  Institute, McGill University.
  Permission to use, copy, modify, and distribute this software and its documentation for any purpose
  and without fee is hereby granted, provided that the above copyright notice appear in all copies. The
  authors and McGill University make no representations about the suitability of this software for any
  purpose. It is provided "as is" without express or implied warranty. The authors are not responsible
  for any data loss, equipment damage, property loss, or injury to subjects or patients resulting from
  the use or misuse of this software package.
  These files are shared under CC BY 4.0, https://creativecommons.org/licenses/by/4.0/, for the part of the
  TI-Toolbox authors, and with the notice above for the rest.
  Changes: the scan is in 8 bits and black outside the head, which also removed a marker that lies above
  the head in the original; an empty slice was added along each axis with an odd number of them; a head
  model and its labels were made with SimNIBS 4.6 (charm), the electric field of each electrode was
  computed with it and TI-Toolbox and averaged on a 2 mm grid; the surfaces are those of the head model,
  simplified.
"""
NOTICE_COLIN += (
    NOTICE_CLOUD
    + """\
  Cite:
    Holmes C. J. et al. Enhancement of MR images using registration for signal averaging. J Comput
    Assist Tomogr 22(2):324-333 (1998). https://doi.org/10.1097/00004728-199803000-00032
"""
)
NOTICE_NUCLEI = """\
atlases/nuclei.nii.gz
  The CIT168 subcortical atlas, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. Changes: the
  most probable label (at least 5 %), split into left and right; some regions are not offered. Cite:
    Pauli W. M., Nili A. N., Tyszka J. M. A high-resolution probabilistic in vivo atlas of human
    subcortical brain nuclei. Scientific Data 5:180063 (2018). https://doi.org/10.1038/sdata.2018.63

"""
NOTICE_TEMPLATE = """\
t1.nii.gz
  The MNI152 T1 1 mm template, in 8 bits and black outside the head. Which version of the template
  SimNIBS's MNI152_T1.nii.gz, the scan behind the head model, is could not be confirmed.
  What is outside comes from the head model above, so CC BY-NC 4.0 holds for this file too.
  Copyright (C) 1993-2009 Louis Collins, McConnell Brain Imaging Centre, Montreal Neurological
  Institute, McGill University.
  Permission to use, copy, modify, and distribute this software and its documentation for any purpose
  and without fee is hereby granted, provided that the above copyright notice appear in all copies. The
  authors and McGill University make no representations about the suitability of this software for any
  purpose. It is provided "as is" without express or implied warranty. The authors are not responsible
  for any data/information loss or other type of damage arising from the use of this software. Cite:
    Fonov V. et al. NeuroImage 54(1):313-327 (2011); Grabner G. et al. MICCAI 2006, LNCS 4191:58-66.
"""
FILES = "electrodes/*.bin, brain.bin, weights.bin, cloud.bin, *.gii, manifest.json"
NOTICES = {
    "MNI152": NOTICE + NOTICE_MODEL.format(head="MNI152", files=FILES) + NOTICE_FSL + NOTICE_NUCLEI + NOTICE_TEMPLATE,
    "ernie": NOTICE
    + NOTICE_MODEL.format(head="ernie", files=f"{FILES},\nmni.bin, regions.bin, t1.nii.gz, atlases/dkt.nii.gz").rstrip(
        "\n"
    )
    + "\n"
    + NOTICE_FREESURFER,
    "Colin27": NOTICE
    + NOTICE_COLIN.format(files=f"{FILES},\nmni.bin, t1.nii.gz, atlases/subcortex.nii.gz")
    + NOTICE_MODEL[NOTICE_MODEL.index("    Thielscher") :]
    + NOTICE_FITTED,
}


def head_only(path: Path, tissues: nib.Nifti1Image) -> None:
    """Black out the T1 at ``path`` outside the head, where the template holds noise.

    The head is the model's, with the air inside it. The template's ears stand up to 8 mm out of the
    model's, so what is bright and joined to the head within EARS mm belongs to it too. From FADE[0] to
    FADE[1] mm outside it the T1 fades to 0; nothing within the head changes.
    """
    image = nib.load(path)
    grey = np.asarray(image.dataobj)
    start = np.rint(np.linalg.inv(tissues.affine) @ image.affine[:, 3]).astype(int)[:3]
    assert np.array_equal(tissues.affine[:3, :3], image.affine[:3, :3]) and (start >= 0).all()
    head = np.squeeze(np.asarray(tissues.dataobj)) > 0
    below = 10  # the model ends at the neck: closed there, its airways are inside it
    head = np.pad(head, below, mode="edge")
    head[:, :, :below] = head[:, :, [below]]
    head = ndimage.binary_fill_holes(ndimage.binary_closing(head, iterations=below))
    head = np.stack([ndimage.binary_fill_holes(level) for level in np.moveaxis(head, 2, 0)], 2)
    head = head[tuple(slice(below + a, below + a + n) for a, n in zip(start, grey.shape))]
    near = ndimage.distance_transform_edt(~head) <= EARS
    eyes = np.argwhere(np.squeeze(np.asarray(tissues.dataobj)) == 6)[:, 2].max() - start[2]
    near[:, :, eyes + 20 :] = False  # above the ears: what lies on the head there is no part of it
    head = ndimage.binary_propagation(head, np.ones((3, 3, 3)), near & (head | (grey >= SCALP * LEVELS)))
    fade = np.clip((FADE[1] - ndimage.distance_transform_edt(~head)) / (FADE[1] - FADE[0]), 0, 1)
    header = image.header.copy()
    header.set_slope_inter(1 / LEVELS, 0)  # 0 to 1: a viewer may take a scan of whole numbers for an atlas
    header["cal_max"] = 1
    scan = nib.Nifti1Image(np.round(grey * fade) / LEVELS, image.affine, header)
    build_atlas_assets._write_gz_nifti(scan, path)


def region_name(name: str, atlas: str) -> str:
    """A label of the lookup tables as the page writes it."""
    name = name.replace("Ventrical", "Ventricle")
    if atlas == "Cerebellum-MNIfnirt":  # "Left-VIIb"; its lobules keep their hyphens ("I-IV")
        side, lobule = name.split("-", 1)
        return f"{side} Cerebellum {lobule.replace('Crus-', 'Crus ')}"
    side, _, nucleus = name.partition("-CIT168_")  # "Left-CIT168_Pu_Putamen"
    if nucleus:
        return f"{side} {nucleus.split('_', 1)[1].replace('_', ' ')}"
    return name.replace("-", " ")


def even(image: nib.Nifti1Image) -> nib.Nifti1Image:
    """The volume with an empty slice added where it has an odd number, so that voxels of STEP mm fill it."""
    data = np.asarray(image.dataobj)
    more = [(0, n % STEP) for n in data.shape[:3]] + [(0, 0)] * (data.ndim - 3)
    return nib.Nifti1Image(np.pad(data, more), image.affine) if any(b for _, b in more) else image


def optic_nerves(tissues: nib.Nifti1Image, dims: np.ndarray, affine: np.ndarray) -> np.ndarray:
    """The grid's voxels, x fastest, that hold a part of the optic nerves, from the eyes to the chiasm.

    The model has no label for them: they are white matter. No other white matter is 3 mm from the grey
    and reaches the eyes; from there they are followed through white matter for the last 8 mm to the chiasm.
    """
    label = np.squeeze(np.asarray(tissues.dataobj))
    white, eyes = label == 1, ndimage.distance_transform_edt(label != 6) <= 5
    parts, _ = ndimage.label(white & (ndimage.distance_transform_edt(label != 2) >= 3))
    nerve = np.isin(parts, np.setdiff1d(parts[eyes], [0]))
    nerve = ndimage.binary_propagation(nerve, mask=white & (ndimage.distance_transform_edt(~nerve) <= 8))
    assert 500 < nerve.sum() < 3000  # mm3: two cords of 4 cm, not the brain
    mm = nib.affines.apply_affine(tissues.affine, np.argwhere(nerve))
    ijk = np.rint(nib.affines.apply_affine(np.linalg.inv(affine), mm)).astype(int)
    out = np.zeros(np.prod(dims), bool)
    out[np.ravel_multi_index(ijk.T, dims, order="F")] = True
    return out


def regions(t1: nib.Nifti1Image) -> tuple[np.ndarray, list[str | None]]:
    """The Harvard-Oxford and cerebellar regions on the T1's voxels: each a place in names, 0 for none."""
    out, names, whole = np.zeros(t1.shape, np.uint8), [None], []
    for atlas in ATLASES:
        stem = resolve_resource_path("atlas", f"{atlas}-maxprob-thr25-1mm")
        image = nib.as_closest_canonical(nib.load(f"{stem}.nii.gz"))
        assert image.shape == t1.shape and np.allclose(image.affine, t1.affine)
        label = np.asarray(image.dataobj).astype(int)
        for row in build.parse_lut_text(Path(f"{stem}_LUT.txt").read_text()):
            if row["id"] == 0:
                continue
            here = label == row["id"]
            if row["name"].endswith(WHOLE):
                whole.append((here, len(names)))
            else:
                out[here & (out == 0)] = len(names)
            names.append(region_name(row["name"], atlas))
    for here, k in whole:
        out[here & (out == 0)] = k
    return out, names


def coarse(label: np.ndarray, n: int) -> np.ndarray:
    """The most frequent label, 0 (none) aside, of the STEP^3 voxels in each voxel of the grid."""
    dims = [s // STEP for s in label.shape]
    cells = label.reshape(dims[0], STEP, dims[1], STEP, dims[2], STEP).transpose(0, 2, 4, 1, 3, 5).reshape(*dims, -1)
    best, count = np.zeros(dims, np.uint8), np.zeros(dims, int)
    for k in range(1, n):
        votes = (cells == k).sum(-1)
        best[votes > count] = k
        count = np.maximum(count, votes)
    return best


def pack(field: np.ndarray) -> tuple[np.ndarray, float]:
    peak = float(np.abs(field).max())
    return np.round(np.sign(field) * np.sqrt(np.abs(field) / peak) * 127 + 128).astype(np.uint8), peak


def unpack(u: np.ndarray, peak: float) -> np.ndarray:
    q = (u.astype(float) - 128) / 127
    return q * np.abs(q) * peak


def quantile(x: np.ndarray, weight: np.ndarray, q: float) -> float:
    order = np.argsort(x)
    total = np.cumsum(weight[order])
    return float(x[order][np.searchsorted(total, q * total[-1])])


def sample(leadfield: Path, t1: nib.Nifti1Image) -> SimpleNamespace:
    """The leadfield on its elements within the T1, and what takes it to the grid's voxels."""
    with h5py.File(leadfield) as f:
        data = f["mesh_leadfield/leadfields/tdcs_leadfield"]
        assert data.attrs["units"] == "V/m" and data.attrs["current"] == "1A"
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in data.attrs["electrode_names"]]
        position = np.array(data.attrs["electrode_pos"], float)
        # A voxel of the grid is STEP^3 whole voxels of the T1. The model's spinal cord leaves the T1.
        dims = np.array(t1.shape) // STEP
        affine = t1.affine.copy()
        affine[:3, :3] *= STEP
        affine[:3, 3] += t1.affine[:3, :3].sum(1) * (STEP - 1) / 2
        mesh = mesh_io.Msh.read_hdf5(str(leadfield), "mesh_leadfield")
        ijk = np.rint(nib.affines.apply_affine(np.linalg.inv(affine), mesh.elements_baricenters().value)).astype(int)
        within = ((ijk >= 0) & (ijk < dims)).all(1)
        kept = np.flatnonzero(within)
        volume = mesh.elements_volumes_and_areas().value[kept]
        tag = mesh.elm.tag1[kept]
        inside = np.ravel_multi_index(ijk[kept].T, dims, order="F")
        # Without the elements at the voxels' centres, 2 % of the brain would be pinholes.
        empty = np.setdiff1d(np.arange(np.prod(dims)), inside)
        points = np.column_stack(np.unravel_index(empty, dims, order="F"))
        element = mesh.find_tetrahedron_with_points(nib.affines.apply_affine(affine, points), False) - 1
        found = (element >= 0) & within[element]
        # The brain in one piece: what is apart from it is the pituitary, below the chiasm.
        grid = np.zeros(np.prod(dims), bool)
        grid[inside] = grid[empty[found]] = True
        parts = ndimage.label(grid.reshape(dims, order="F"))[0].ravel(order="F")
        largest = np.bincount(parts[grid]).argmax()
        middle = nib.affines.apply_affine(
            affine, np.column_stack(np.unravel_index(np.flatnonzero(grid & (parts != largest)), dims, order="F"))
        )
        print(f"left out, apart from the brain: {len(middle)} voxels around {middle.mean(0).round()}")
        stay = parts[inside] == largest
        kept, volume, tag, inside = kept[stay], volume[stay], tag[stay], inside[stay]
        found &= parts[empty] == largest
        voxel = np.union1d(inside, empty[found])
        assert np.isin(element[found], kept).all()
        inside, filled = np.searchsorted(voxel, inside), np.searchsorted(voxel, empty[found])
        weight = np.r_[volume / np.bincount(inside, volume)[inside], np.ones(len(filled))]
        source = np.r_[np.arange(len(kept)), np.searchsorted(kept, element[found])]
        to_grid = sp.csr_matrix((weight, (np.r_[inside, filled], source)), (len(voxel), len(kept)))
        full = np.zeros((len(names), len(kept), 3), np.float32)  # the reference, first, has no row: zero
        for i in range(1, len(names)):
            full[i] = data[i - 1][kept] * 1e-3  # V/m for 1 mA
    print(f"{len(names)} electrodes, {len(voxel)} brain voxels, {len(filled)} of them by their centre")
    return SimpleNamespace(
        mesh=mesh, names=names, position=position, dims=dims, affine=affine, voxel=voxel, inside=inside,
        volume=volume, tag=tag, to_grid=to_grid, full=full, kept=kept,
    )  # fmt: skip


def atlas_volumes(head: dict, m2m: Path, t1: nib.Nifti1Image, out: Path) -> list[dict]:
    """The head's atlases as files in ``out``, their labels on the T1's voxels, and what the labels stand for."""
    folder, found = out / "atlases", []
    folder.mkdir(exist_ok=True)
    for atlas in head["atlases"]:
        key = atlas["id"]
        if "own" in atlas:
            source = out.parents[1] / "atlas" / atlas["own"]
            table = json.loads((out.parents[2] / "_data/atlases.json").read_text())["subject"]["atlases"]
            rows = next(a for a in table.values() if a["filename"] == atlas["own"])["rows"]
            rows = [{**row, "name": PLACES.get(row["id"], "")} for row in rows]
            file = f"atlases/{atlas['own'].split('_')[-1]}"
            image = nib.as_closest_canonical(nib.load(source))
            build_atlas_assets._write_gz_nifti(image, out / file)
        elif "charm" in atlas:
            source, file = m2m / f"{atlas['charm']}.nii.gz", f"atlases/{key}.nii.gz"
            spec = {"key": key, "src_path": source, "lut_path": m2m / f"{atlas['charm']}_LUT.txt"}
            rows = build_atlas_assets.build_atlas({**spec, "out_filename": f"{key}.nii.gz"}, t1, folder)["rows"]
            rows = [{**row, "name": PLACES.get(row["id"], "")} for row in rows]
        else:
            source = Path(resolve_resource_path("atlas", f"{atlas['template']}.nii.gz"))
            spec = {"key": key, "src_path": source, "lut_path": source.with_name(f"{source.name[:-7]}_LUT.txt")}
            template, file = atlas["template"].split("-maxprob")[0], f"atlases/{key}.nii.gz"
            if head["space"] == "MNI152NLin6Asym":
                grid = nib.load(resolve_resource_path("atlas", "MNI152_T1_1mm.nii.gz"))
            else:
                grid, spec["src_path"] = t1, out / "warped.nii.gz"
                warp_volume(
                    str(source), str(m2m), str(spec["src_path"]), "mni2subject", "nonl", str(m2m / "T1.nii.gz"), order=0
                )
            rows = build_atlas_assets.build_atlas({**spec, "out_filename": f"{key}.nii.gz"}, grid, folder)["rows"]
            rows = [{**row, "table": row["name"], "name": region_name(row["name"], template)} for row in rows]
            (out / "warped.nii.gz").unlink(missing_ok=True)
        image = nib.as_closest_canonical(nib.load(out / file))
        assert image.shape == t1.shape and np.allclose(image.affine, t1.affine)
        found.append({**atlas, "file": file, "path": out / file, "rows": rows, "label": np.asarray(image.dataobj)})
    return found


def measured(
    volumes: list[dict], smallest: int, of: SimpleNamespace, brain: np.ndarray
) -> tuple[list[dict], list[dict]]:
    """The atlases for the manifest, and for each of their regions what its mean is taken over.

    On the mesh, as ex-search does (``ExSearchEngine``): all elements, grey and white, with their centre in the
    region, by volume. On the grid: each voxel by its volume of brain times the share of it that is labelled.
    """
    engine = ExSearchEngine("", None, "", logging.getLogger("engine"))
    centres, held = of.mesh.elements_baricenters().value, np.zeros(of.mesh.elm.nr, bool)
    held[of.kept[brain[of.voxel[of.inside]] == 1]] = True
    weight = np.bincount(of.inside, of.volume, len(of.voxel)) * (brain[of.voxel] == 1)
    atlases, rows = [], []
    for atlas in volumes:
        d = of.dims
        cells = atlas["label"].reshape(d[0], STEP, d[1], STEP, d[2], STEP).transpose(4, 2, 0, 1, 3, 5)
        cells = cells.reshape(-1, STEP**3)[of.voxel]
        listed = []
        for row in atlas["rows"]:
            if row["id"] not in atlas.get("labels", (row["id"],)) or row.get("table", "").endswith(UNMEASURED):
                continue
            share = (cells == row["index"]).mean(1)
            at = np.flatnonzero(share * weight)
            size = float((share * weight).sum())
            if size < (smallest if "template" in atlas else SMALLEST):
                print(f"too small: {atlas['title']}: {row['name']}, {size:.0f} mm3 of brain")
                continue
            element = np.flatnonzero(engine._nifti_roi_mask((str(atlas["path"]), row["index"]), centres) & held)
            name = row["name"].removeprefix("the ")
            listed.append({"id": row["index"], "name": name[0].upper() + name[1:], "color": [row[c] for c in "rgb"]})
            rows.append(
                {
                    "atlas": atlas["id"],
                    "id": row["index"],
                    "element": np.searchsorted(of.kept, element),
                    "at": at,
                    "most": at[share[at] > 0.5],
                    "weight": (share * weight)[at],
                    "size": size,
                }
            )
        atlases.append({**{k: atlas[k] for k in ("id", "title", "licence", "file")}, "regions": listed})
        print(f"{atlas['title']}: {len(listed)} regions, {atlas['path'].stat().st_size / 1000:.0f} kB")
    return atlases, rows


def own_regions(volumes: list[dict]) -> tuple[np.ndarray, list[str | None]]:
    """As ``regions``, from a head's own labels; and where they name no part of the cortex, from the fitted atlases."""
    own = next(a for a in volumes if "template" not in a)
    index = {row["id"]: row["index"] for row in own["rows"]}
    names, label = [None], np.zeros(own["label"].shape, np.uint8)
    painted = [(own, True)]
    if "charm" in own:
        painted += [(a, np.isin(own["label"], [index[i] for i in (3, 42, 8, 47)])) for a in volumes if "template" in a]
    for atlas, where in painted:
        for row in atlas["rows"]:
            if row["name"]:
                label[(atlas["label"] == row["index"]) & where] = len(names)
                name = row["name"].removeprefix("the ")
                names.append(name[0].upper() + name[1:])
    return label, names


def pursue(value: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray]:
    """``n`` columns of ``value`` and weights >= 0 with which they add up to 1 in every row, as nearly as they can."""
    length, one = np.linalg.norm(value, axis=0), np.ones(len(value))
    chosen, rest = [], one
    while len(chosen) < n:
        gain = rest @ value / length
        gain[chosen] = -np.inf
        chosen.append(int(gain.argmax()))
        weight = nnls(value[:, chosen], one)[0]
        rest = one - value[:, chosen] @ weight
    return np.array(chosen), weight


def even_picks(value: np.ndarray, n: int) -> list[int]:
    """``n`` columns of ``value`` whose plain mean is as near to 1 in every row as they can get: one more at a time,
    then each exchanged for a better one until none is."""
    products, sums = value.T @ value, value.sum(0)
    own = products.diagonal()
    chosen: list[int] = []

    def nearest(others: list[int]) -> int:
        k = len(others) + 1
        off = (2 * products[others].sum(0) + own) / k**2 - 2 * sums / k
        off[others] = np.inf
        return int(off.argmin())

    while len(chosen) < n:
        chosen.append(nearest(chosen))
    for _ in range(20):
        before = list(chosen)
        for i in range(n):
            chosen[i] = nearest(chosen[:i] + chosen[i + 1 :])
        if chosen == before:
            break
    return chosen


def cloud(
    stored: np.ndarray,
    position: np.ndarray,
    grey: np.ndarray,
    whole: np.ndarray,
    voxel: np.ndarray,
    measure: list[dict],
) -> tuple[dict, dict]:
    """``cloud.bin``: the electrodes' fields, as in their own files, at points chosen for the regions; and at points of
    the grey matter, there times a weight.

    A region's points are chosen among the voxels that lie mostly in it, so that the plain mean of their TI_max is
    that of ``regionStats`` over random montages and as many whose electrodes stand close together, as those of the
    most focal ones do. The file has only voxels and fields, in the order of the grid, one list for each atlas: which
    region a point is in, the page reads from the atlas. The atlases' labels, and the fields, had a part in choosing
    the voxels; no label, name of a region or number computed from them is in the file, because the licence of FSL's
    atlases asks for sharing alike and that of the head's fields forbids commercial use. The grey matter's weights
    (non-negative least squares) come from the head model alone.
    """
    rng = np.random.default_rng(SEED + 1)
    sets = [(m["at"], m["weight"]) for m in measure] + [(np.flatnonzero(grey), grey[grey > 0])]
    picks, sizes = [], []
    for m in measure:
        solid = np.isin(m["at"], m["most"]) & (whole[m["at"]] > 0.5)  # mm3; the page knows volumes in 8 bits
        at, w = m["at"][solid], m["weight"][solid]
        some = min(len(at), 400)
        picks.append(np.sort(rng.choice(at, some, replace=False, p=w / w.sum())))
        sizes.append(min(CLOUD["region"], int(np.ceil(0.6 * len(at)))))
    at, w = sets[-1]
    picks.append(np.sort(rng.choice(at, 12 * CLOUD["grey"], replace=False, p=w / w.sum())))
    take, start = np.concatenate(picks), np.cumsum([0] + [len(p) for p in picks])
    mean = sp.csr_matrix(
        (
            np.concatenate([w / w.sum() for _, w in sets]),
            (np.repeat(np.arange(len(sets)), [len(a) for a, _ in sets]), np.concatenate([a for a, _ in sets])),
        ),
        (len(sets), len(grey)),
    )
    near = np.argsort(np.linalg.norm(position[:, None] - position[None], axis=2), axis=1)[:, 1:7]
    value, truth = np.empty((2000, len(take)), np.float32), np.empty((2000, len(sets)))
    for i in range(len(value)):
        a, b, c, d = rng.choice(len(position), 4, replace=False)
        while i % 2:
            b, d = rng.choice(near[a]), rng.choice(near[c])
            if len({a, b, c, d}) == 4:
                break
            a, c = rng.choice(len(position), 2, replace=False)
        ti = envelope_max([stored[a].astype(float) - stored[b], stored[c].astype(float) - stored[d]])
        value[i], truth[i] = ti[take], mean @ ti
    chosen = [picks[k][even_picks(value[:, start[k] : start[k + 1]] / truth[:, [k]], n)] for k, n in enumerate(sizes)]
    some, weight = pursue(value[:, start[-2] :] / truth[:, [-1]], CLOUD["grey"])
    at_grey, grey_peak = pack(stored[:, picks[-1][some]] * (len(some) * weight)[None, :, None])
    points, atlases = [], {}
    for atlas in dict.fromkeys(m["atlas"] for m in measure):
        mine = np.unique(np.concatenate([c for c, m in zip(chosen, measure) if m["atlas"] == atlas]))
        atlases[atlas] = [sum(map(len, points)), sum(map(len, points)) + len(mine)]
        points.append(mine)
    at = np.concatenate(points)
    peaks = np.abs(stored).max((1, 2))
    field = np.stack([pack(f)[0][at] for f in stored])
    for m, c in zip(measure, chosen):
        m["points"] = np.sort(c)
    print(f"cloud: {len(at)} points, {min(sizes)} to {max(sizes)} for a region")
    head = {"atlases": atlases, "peaks": peaks.tolist(), "greyPeak": grey_peak}
    return head, {
        "voxel": np.column_stack(np.divmod(voxel[at], 2**16)).astype(np.uint16),
        "field": field,
        "grey": at_grey,
    }


def cloud_error(points, stored, full, pairs, reference, names, grey, measure, size) -> dict:
    """How far the cloud's strength and focality are from the grid's (``regionStats``) and from the mesh's."""
    at_grey = unpack(points[1]["grey"], points[0]["greyPeak"])
    rng = np.random.default_rng(SEED + 2)
    grid, mesh = [], []
    for _ in range(MONTAGES):
        a, b, c, d = rng.choice(names, 4, replace=False)
        montage = ((a, b, 1.0), (c, d, 1.0))
        ti = envelope_max(pairs(stored, montage))
        mean = np.array([ti[m["points"]].mean() for m in measure])
        mine = np.array([mean, mean / envelope_max(pairs(at_grey, montage)).mean()])
        shown = np.array([np.average(ti[m["at"]], weights=m["weight"]) for m in measure])
        grid.append(np.abs(mine / [shown, shown / np.average(ti, weights=grey)] - 1))
        mesh.append(np.abs(mine / reference(envelope_max(pairs(full, montage)))[:, :2].T - 1))
    out = {"montages": MONTAGES}
    for name, x in (("againstRegionStats", np.array(grid)), ("againstMesh", np.array(mesh))):
        out[name] = [
            {"from": lo, "regions": int(k.sum()), "strength": summary(x[:, 0, k]), "focality": summary(x[:, 1, k])}
            for lo, hi in zip(SIZES, SIZES[1:])
            for k in [(size >= lo) & (size < hi)]
            if k.any()
        ]
    return out


def summary(x: np.ndarray) -> dict:
    return dict(zip(("median", "p95", "worst"), np.round([np.median(x), np.quantile(x, 0.95), x.max()], 4).tolist()))


def to_mni(m2m: Path, brain_mm: np.ndarray) -> tuple[dict, dict]:
    """``mni.bin``: MNI minus own position on every 5th mm of a box around the brain, in 0.01 mm."""
    low = brain_mm.min(0) - FAR
    shape = np.ceil((brain_mm.max(0) + FAR - low) / FAR).astype(int) + 1
    points = np.stack(np.meshgrid(*(low[a] + FAR * np.arange(shape[a]) for a in range(3)), indexing="ij"), -1).reshape(
        -1, 3
    )
    away = subject2mni_coords(points, str(m2m)) - points
    away = np.round(away * 100).astype(np.int16).reshape(*shape, 3).transpose(2, 1, 0, 3)
    affine = [[FAR if a == b else 0.0 for b in range(3)] + [float(low[a])] for a in range(3)]
    return {"dims": shape.tolist(), "affine": affine, "unit": 0.01}, {"away": away}


def mni_error(grid: tuple[dict, dict], m2m: Path, brain_mm: np.ndarray) -> dict:
    """How far, in mm, a place read between the points of ``mni.bin`` is from the head model's own transform."""
    some = brain_mm[np.random.default_rng(SEED).choice(len(brain_mm), 20000, replace=False)]
    (head, data), low = grid, np.array(grid[0]["affine"])[:, 3]
    away = [
        ndimage.map_coordinates(data["away"][..., a].T.astype(float), ((some - low) / FAR).T, order=1) for a in range(3)
    ]
    return summary(np.linalg.norm(some + head["unit"] * np.array(away).T - subject2mni_coords(some, str(m2m)), axis=1))


def in_order(vertices: np.ndarray, triangles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The same surface with neighbours beside each other in the file, which halves it once compressed."""
    middle = vertices[triangles].mean(1)
    cell = ((middle - middle.min(0)) / np.ptp(middle, 0).max() * 1023).astype(int)
    curve = sum(((cell[:, a] >> b) & 1) << (3 * b + a) for a in range(3) for b in range(10))  # Morton's
    triangles = triangles[np.argsort(curve, kind="stable")]
    used, first = np.unique(triangles, return_index=True)
    old = used[np.argsort(first)]
    new = np.zeros(len(vertices), int)
    new[old] = np.arange(len(old))
    return vertices[old], new[triangles]


def skin(head: mesh_io.Msh) -> tuple[np.ndarray, np.ndarray]:
    """The outside of the head's mesh, whatever tissue lies there, without the cavities inside. The mesh's own surface
    of the scalp is open where bone reaches the air, as in Colin27's ears, and the viewer cuts the scan off there."""
    faces = head.elm.get_outside_faces() - 1
    links = sp.coo_matrix((np.ones(faces.size), (faces.ravel(), np.roll(faces, 1, axis=1).ravel())))
    part = sp.csgraph.connected_components(links, directed=False)[1][faces[:, 0]]
    used, triangles = np.unique(faces[part == np.bincount(part).argmax()], return_inverse=True)
    vertices = head.nodes.node_coord[used].astype(float)
    return vertices, build.orient_outward(vertices, triangles.reshape(-1, 3))[0]


def surfaces(m2m: Path, out: Path) -> None:
    head = mesh_io.read_msh(str(m2m / f"{m2m.name.removeprefix('m2m_')}.msh"))
    found = {}
    whole = {"skin": skin(head)} | {name: build._read_surface(head, tag)[:2] for name, tag in SURFACES.items()}
    for name, (vertices, triangles) in whole.items():
        thin = simplify_to_budget(vertices, triangles, build.MAX_TRIANGLES, build.MAX_BYTES)
        found[name] = [thin.vertices, thin.triangles]
    for name, (vertices, triangles) in found.items():
        thin = simplify_to_budget(vertices, triangles, int(len(triangles) * SHARE[name]))
        rounded = np.round(np.asarray(thin.vertices, float) * GRAIN) / GRAIN
        data = gifti.encode_surface(*in_order(rounded, thin.triangles.astype(int)))
        (out / f"{name}.gii").write_bytes(data)
        print(f"{name}: {len(thin.triangles)} of {len(triangles)} triangles, {len(data) / 1000:.0f} kB")


# The licence of tests/site_explorer/<head>.json, as in NOTICE.
ANSWERS = {
    "MNI152": "CC BY-NC 4.0: derived from the MNI152 head model of the SimNIBS example dataset (SimNIBS developers) "
    "and, for the regions, from the CIT168 atlas (W. M. Pauli et al., CC BY 4.0).",
    "ernie": "CC BY-NC 4.0: derived from the ernie head model of the SimNIBS example dataset (SimNIBS developers).",
    "Colin27": "CC BY-SA 4.0: derived from Colin 27, Copyright (C) 1993-2009 Louis Collins, McConnell Brain Imaging "
    "Centre, Montreal Neurological Institute, McGill University, and from the Harvard-Oxford and cerebellar atlases "
    "distributed with FSL.",
}


def committed(expected: dict, who: str, atlases: list[dict]) -> dict:
    """The answers that can be published. MNI152's fields are CC BY-NC and FSL's labels CC BY-SA, so no number or name
    that comes from both is among them: of its regions only those of other atlases, and no accuracy over regions."""
    out = {"licence": f"{ANSWERS[who]} The full notice is in NOTICE, with the head's data.", **expected}
    if who != "MNI152":
        return out
    free = {a["id"] for a in atlases if "SA" not in a["licence"]}
    out["montages"] = {
        title: {
            **m,
            "regions": [r for r in m["regions"] if r[0] in free],
            "points": [{k: v for k, v in p.items() if k != "region"} for p in m["points"]],
        }
        for title, m in expected["montages"].items()
    }
    out["accuracy"] = {k: v for k, v in expected["accuracy"].items() if k not in ("cloud", "regions")}
    return out


def write_answers(expected: dict, who: str, atlases: list[dict], folder: Path) -> None:
    folder.mkdir(exist_ok=True)
    (folder / ".gitignore").write_text("*.full.json\n")
    for name, answers in ((who.lower(), committed(expected, who, atlases)), (f"{who.lower()}.full", expected)):
        (folder / f"{name}.json").write_text(json.dumps(answers, indent=1, ensure_ascii=False) + "\n")


def main(leadfield: Path, m2m: Path, out: Path) -> None:
    who = m2m.name.removeprefix("m2m_")
    head = HEADS[who]
    template = head["space"] == "MNI152NLin6Asym"
    (out / "electrodes").mkdir(parents=True, exist_ok=True)
    scan = nib.load(resolve_resource_path("atlas", "MNI152_T1_1mm.nii.gz") if template else m2m / "T1.nii.gz")
    tissues = nib.load(m2m / "final_tissues.nii.gz")
    t1 = nib.as_closest_canonical(scan)
    if not template:
        t1, tissues = even(t1), even(nib.as_closest_canonical(tissues))
        scan = t1
    build_atlas_assets.TEMPLATE_QUANT_BITS = 8  # the site's atlas page has 32 levels, too few for this one
    build_atlas_assets.build_template(scan, out / "t1.nii.gz")
    head_only(out / "t1.nii.gz", tissues)

    of = sample(leadfield, t1)
    names, dims, affine, voxel, inside, volume, full = (
        of.names,
        of.dims,
        of.affine,
        of.voxel,
        of.inside,
        of.volume,
        of.full,
    )

    volumes = atlas_volumes(head, m2m, t1, out)
    label, region_names = regions(t1) if template else own_regions(volumes)
    region = coarse(label, len(region_names)).ravel(order="F")
    nerves = optic_nerves(tissues, dims, affine)
    # Their rims reach into the voxels around, where the field is as strong and would be the brain's maximum.
    around = ndimage.binary_dilation(nerves.reshape(dims, order="F"), np.ones((3, 3, 3))).ravel(order="F")
    around[voxel] &= np.bincount(inside, volume * (of.tag == 2), len(voxel)) < 0.02  # mm3 of grey matter
    nerves |= around
    brain = np.zeros(np.prod(dims), np.uint8)
    brain[voxel] = 1 + nerves[voxel]
    proper = brain[voxel] == 1  # of the grid's voxels in the head's brain, those without the optic nerves
    print(f"optic nerves: {(~proper).sum()} voxels")

    field = np.stack([of.to_grid @ f for f in full])
    local = field - field.mean(0)
    stored = np.empty_like(field)
    for name, f, s in zip(names, local, stored):
        u, peak = pack(f)
        s[:] = unpack(u, peak)
        write_bin(out / "electrodes" / f"{name}.bin", {"name": name, "peak": peak}, {"field": u.T})

    grey = np.bincount(inside, volume * (of.tag == 2), len(voxel)) * proper
    whole = np.bincount(inside, volume, len(voxel)) * proper
    unit = float(whole.max()) / 255
    sizes = np.zeros((2, brain.size), np.uint8)
    sizes[:, voxel] = np.round(np.array([whole, grey]) / unit)
    write_bin(out / "weights.bin", {"unit": unit}, {"brain": sizes[0], "grey": sizes[1]})
    atlases, measure = measured(volumes, SMALLEST if template else SMALLEST_WARPED, of, brain)
    points = cloud(stored, of.position, grey, whole, voxel, measure)
    write_bin(out / "cloud.bin", *points)
    centre = nib.affines.apply_affine(affine, np.column_stack(np.unravel_index(voxel, dims, order="F")))
    if not template:
        to_template = to_mni(m2m, centre)
        write_bin(out / "mni.bin", *to_template)
    write_bin(out / "brain.bin", {}, {"brain": brain})
    write_bin(out / "regions.bin", {}, {"region": region})
    print(f"in a named region: {(region[voxel] > 0).mean():.1%} of the brain's voxels")
    flat = topomap(m2m / "eeg_positions" / f"{NET}.csv")
    reach = max(HEAD, *(np.hypot(*at) for at in flat.values()))  # PO9 and PO10 stand 2 % outside the outline
    manifest = {
        "head": who,
        "title": head["title"],
        "space": head["space"],
        "dims": dims.tolist(),
        "affine": affine.tolist(),
        "reference": names[0],
        "electrodes": [
            {"name": n, "position": np.round(p, 2).tolist(), "map": np.round(flat[n] / reach, 4).tolist()}
            for n, p in zip(names, of.position)
        ],
        "regions": region_names,
        "nerves": {
            "brain": 2,
            "name": "Optic nerve",
            "note": "White matter in the head model. They have values, but are left out of max, p999 and every region's numbers.",
        },
        "atlases": atlases,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":"), ensure_ascii=False) + "\n")

    (out / "NOTICE").write_text(NOTICES[who])
    surfaces(m2m, out)

    # The answers. `at` picks a set of fields; the stored ones are used only for their own error.
    number = {n: i for i, n in enumerate(names)}

    def pairs(at: np.ndarray, montage) -> list[np.ndarray]:
        return [mA * (at[number[a]].astype(float) - at[number[b]]) for a, b, mA in montage]

    solid = proper[inside]  # the elements in the brain without the optic nerves
    engine = ExSearchEngine("", None, "R", logging.getLogger("engine"))
    engine.mesh = of.mesh
    engine._find_gm_elements()
    at_grey = np.isin(engine.gm_indices, of.kept[solid])
    print(f"grey matter: {engine.gm_volumes.sum():.0f} mm3, {engine.gm_volumes[~at_grey].sum():.0f} of it left out")
    engine.gm_indices, engine.gm_volumes = engine.gm_indices[at_grey], engine.gm_volumes[at_grey]
    at_grey = np.searchsorted(of.kept, engine.gm_indices)

    def reference(fine: np.ndarray) -> np.ndarray:
        """Mean and focality of every region as ex-search has them, then the mean of the grey matter."""
        out = []
        for m in measure:
            engine.roi_volumes = volume[m["element"]]
            got = engine._roi_metrics(fine[m["element"]], fine[at_grey])
            out.append([got["R_TImean_ROI"], got["R_Focality"], got["R_TImean_GM"]])
        return np.array(out)

    expected: dict = {"montages": {}, "accuracy": {}}
    for title, montage in CHECKS.items():
        e = pairs(field, montage)
        ti = envelope_max(e)
        fine = envelope_max(pairs(full, montage))
        inner, mean = np.sort(ti[proper]), reference(fine)
        some = [
            int(np.where(proper, ti, 0).argmax()),
            int(np.where(proper, 0, ti).argmax()),
            *np.linspace(0, len(ti) - 1, 7).astype(int)[1:-1].tolist(),
        ]
        expected["montages"][title] = {
            "pairs": [{"plus": a, "minus": b, "mA": mA} for a, b, mA in montage],
            "max": float(inner[-1]),
            "p999": float(inner[int(0.999 * (len(inner) - 1))]),
            "meshP999": quantile(fine[solid], volume[solid], 0.999),
            "gmMean": float(mean[0, 2]),
            "regions": [[m["atlas"], m["id"], *np.round(v[:2], 5).tolist()] for m, v in zip(measure, mean)],
            "points": [
                {
                    "mm": centre[i].tolist(),
                    "mni": np.round(centre[i] if template else subject2mni_coords(centre[i], str(m2m)), 3).tolist(),
                    "tiMax": float(ti[i]),
                    "e1": float(np.linalg.norm(e[0][i])),
                    "e2": float(np.linalg.norm(e[1][i])),
                    "region": region_names[region[voxel[i]]] if proper[i] else "Optic nerve",
                }
                for i in some
            ],
        }

    rng = np.random.default_rng(SEED)
    rows, off = [], []
    for _ in range(MONTAGES):
        a, b, c, d = rng.choice(names, 4, replace=False)
        montage = ((a, b, 1.0), (c, d, float(rng.uniform(0.5, 2))))
        exact, packed, fine = (envelope_max(pairs(at, montage)) for at in (field, stored, full))
        top = quantile(fine[solid], volume[solid], 0.999)
        p999 = [np.sort(x[proper])[int(0.999 * (proper.sum() - 1))] for x in (exact, packed)]
        want, got_grey = reference(fine), np.average(packed, weights=grey)
        got = np.array([np.average(packed[m["at"]], weights=m["weight"]) for m in measure])
        off.append(
            np.abs(
                [got / want[:, 0] - 1, got / got_grey / want[:, 1] - 1, np.full(len(got), got_grey) / want[:, 2] - 1]
            )
        )
        rows.append(
            (
                np.sqrt(np.mean((packed - exact) ** 2)) / p999[0],
                abs(p999[1] / p999[0] - 1),
                p999[1] / top - 1,
                np.sqrt(np.average((packed[inside] - fine) ** 2, weights=volume)) / top,
            )
        )
    keys = ("packingRms", "packingPeak", "peakAgainstMesh", "elementRmsAgainstMesh")
    for key, x in zip(keys, np.array(rows).T):
        worst = float(x[np.abs(x).argmax()])
        expected["accuracy"][key] = {"median": round(float(np.median(x)), 5), "worst": round(worst, 5)}
    expected["accuracy"]["montages"] = MONTAGES
    off = np.array(off)  # montage, (mean, focality, grey matter), region
    size = np.array([m["size"] for m in measure])
    expected["accuracy"]["gmMean"] = summary(off[:, 2, 0])
    if not template:
        expected["accuracy"]["mni"] = mni_error(to_template, m2m, centre)
    expected["accuracy"]["cloud"] = cloud_error(points, stored, full, pairs, reference, names, grey, measure, size)
    expected["accuracy"]["regions"] = [
        {
            "from": lo,
            "to": hi if np.isfinite(hi) else None,
            "regions": int(k.sum()),
            "mean": summary(off[:, 0, k]),
            "focality": summary(off[:, 1, k]),
        }
        for lo, hi in zip(SIZES, SIZES[1:])
        for k in [(size >= lo) & (size < hi)]
        if k.any()
    ]
    write_answers(expected, who, atlases, out.resolve().parents[3] / "tests/site_explorer")
    print(json.dumps(expected["accuracy"], indent=1))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*map(Path, sys.argv[1:]))
