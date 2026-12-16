"""tit.bids: which raw file is this subject's T1w, T2w, DWI, fieldmap or CT.

What it pins: the selection rule (one candidate, or the plain ``sub-X/anat/sub-X_<scan>``,
or a filter; several and no filter is an error naming them, never a silent pick), BIDS
names pybids reads (``ses-``, ``acq-``, ``run-``), our subject ids pybids' own config
rejects, metadata inheritance, and the QSIPrep filter that pins the chosen T1w.

Where the expectations come from: every tree is authored in ``tmp_path`` here, so the
expected file is the one the test wrote; inheritance order is the BIDS specification's
("nearest wins", Common principles / The Inheritance Principle); the QSIPrep query in
``_qsiprep_t1w`` is copied from QSIPrep 26.1.1 ``qsiprep/utils/bids.py::collect_data``
and ``cli/parser.py::_filter_pybids_none_any``, an independent reader of the filter.

Real pybids is used (the host conftest does not mock it). Reproduce:
``.venv/bin/python -m pytest tests/test_bids.py -q``; the same file runs in the image
(Linux, case-sensitive) with ``simnibs_python -m pytest tests/test_bids.py``.
Pipeline wiring (charm, preflight, plan, QSIPrep) is in tests/test_pre_bids_inputs.py.
2026-12-15.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

bids = pytest.importorskip("bids", reason="pybids is not installed")

from tit import bids as tb  # noqa: E402


def make(root: Path, *rels: str, text: str = "") -> list[Path]:
    paths = []
    for rel in rels:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        paths.append(path)
    return paths


def rel(root: Path, paths) -> list[str]:
    return [Path(p).relative_to(root.absolute()).as_posix() for p in paths]


# -- filters ------------------------------------------------------------------------------


def test_filter_entities_are_pybids_entities_minus_the_fixed_ones():
    path = Path(bids.__file__).parent / "layout" / "config" / "bids.json"
    names = {e["name"] for e in json.loads(path.read_text())["entities"]}
    fixed = {"subject", "datatype", "suffix", "extension", "fmap", "scans"}
    assert set(tb.FILTER_ENTITIES) == names - fixed


@pytest.mark.parametrize(
    "filters",
    [
        None,
        {},
        {"t1w": {}},
        {"t1w": {"session": "01", "acquisition": "mprage", "run": 2}},
        {
            "t2w": {"session": None},
            "dwi": {"run": [1, 2]},
            "fmap": {"acquisition": "dwi"},
        },
    ],
)
def test_valid_filters_are_returned_as_given(filters):
    assert tb.validate_filters(filters) == filters


@pytest.mark.parametrize(
    "filters, words",
    [
        ([], "object"),
        ({"flair": {}}, "flair"),
        ({"t1w": "01"}, "object"),
        ({"t1w": {"subject": "01"}}, "subject"),
        ({"t1w": {"extension": ".nii"}}, "extension"),
        ({"t1w": {"sess": "01"}}, "sess"),
        ({"t1w": {"session": "0 1"}}, "label"),
        ({"t1w": {"session": "../x"}}, "label"),
        ({"t1w": {"run": True}}, "label"),
        ({"t1w": {"run": 1.5}}, "label"),
        ({"t1w": {"run": []}}, "empty"),
        ({"t1w": {"run": [None]}}, "label"),
    ],
)
def test_invalid_filters_are_refused_naming_the_problem(filters, words):
    with pytest.raises(ValueError, match=words):
        tb.validate_filters(filters)


# -- finding and selecting ----------------------------------------------------------------


def test_flat_plain_names_behave_as_before(tmp_path):
    t1, t2 = make(
        tmp_path, "sub-01/anat/sub-01_T1w.nii.gz", "sub-01/anat/sub-01_T2w.nii"
    )
    assert tb.select_anat(tmp_path, "01", "T1w") == t1.absolute()
    assert tb.select_anat(tmp_path, "01", "T2w") == t2.absolute()


def test_no_subject_folder_and_no_image_are_none(tmp_path):
    assert tb.select_anat(tmp_path, "01", "T1w") is None
    make(tmp_path, "sub-01/anat/sub-01_FLAIR.nii.gz")  # FLAIR is never a T2w
    assert tb.select_anat(tmp_path, "01", "T2w") is None
    assert tb.find_images(tmp_path, "01", "T2w") == []


def test_gz_wins_over_nii_of_the_same_image(tmp_path):
    gz, _nii = make(
        tmp_path, "sub-01/anat/sub-01_T1w.nii.gz", "sub-01/anat/sub-01_T1w.nii"
    )
    assert tb.find_images(tmp_path, "01", "T1w") == [gz.absolute()]
    ses_gz, _ = make(
        tmp_path,
        "sub-02/ses-1/anat/sub-02_ses-1_T1w.nii.gz",
        "sub-02/ses-1/anat/sub-02_ses-1_T1w.nii",
    )
    assert tb.select_anat(tmp_path, "02", "T1w") == ses_gz.absolute()


def test_a_lone_nii_is_found(tmp_path):
    (nii,) = make(tmp_path, "sub-01/ses-a/anat/sub-01_ses-a_acq-x_T1w.nii")
    assert tb.select_anat(tmp_path, "01", "T1w") == nii.absolute()


@pytest.mark.parametrize(
    "names",
    [
        ["sub-01/anat/sub-01_run-1_T1w.nii.gz", "sub-01/anat/sub-01_run-2_T1w.nii.gz"],
        [
            "sub-01/anat/sub-01_acq-fast_T1w.nii.gz",
            "sub-01/anat/sub-01_acq-slow_T1w.nii.gz",
        ],
        [
            "sub-01/ses-01/anat/sub-01_ses-01_T1w.nii.gz",
            "sub-01/ses-02/anat/sub-01_ses-02_T1w.nii.gz",
        ],
        [
            "sub-01/ses-01/anat/sub-01_ses-01_acq-a_T1w.nii.gz",
            "sub-01/ses-01/anat/sub-01_ses-01_acq-b_T1w.nii.gz",
        ],
    ],
    ids=["run", "acq", "ses", "ses+acq"],
)
def test_several_and_no_filter_is_an_error_listing_them(tmp_path, names):
    make(tmp_path, *names)
    with pytest.raises(tb.BidsInputError) as err:
        tb.select_anat(tmp_path, "01", "T1w")
    for name in names:
        assert name in str(err.value)
    assert "bids_filters.t1w" in str(err.value)


def test_plain_wins_over_variants_only_without_a_filter(tmp_path):
    plain, fast, ses = make(
        tmp_path,
        "sub-01/anat/sub-01_T1w.nii.gz",
        "sub-01/anat/sub-01_acq-fast_T1w.nii.gz",
        "sub-01/ses-01/anat/sub-01_ses-01_T1w.nii.gz",
    )
    assert tb.select_anat(tmp_path, "01", "T1w") == plain.absolute()
    pick = {"t1w": {"acquisition": "fast"}}
    assert tb.select_anat(tmp_path, "01", "T1w", pick) == fast.absolute()
    pick = {"t1w": {"session": "01"}}
    assert tb.select_anat(tmp_path, "01", "T1w", pick) == ses.absolute()
    pick = {"t1w": {"session": None, "acquisition": None}}
    assert tb.select_anat(tmp_path, "01", "T1w", pick) == plain.absolute()
    # A filter that still leaves several is not resolved by the plain rule.
    with pytest.raises(tb.BidsInputError, match="2 T1w images"):
        tb.select_anat(tmp_path, "01", "T1w", {"t1w": {"session": None}})


def test_two_sessions_with_and_without_filter(tmp_path):
    one, two = make(
        tmp_path,
        "sub-01/ses-01/anat/sub-01_ses-01_T1w.nii.gz",
        "sub-01/ses-02/anat/sub-01_ses-02_T1w.nii.gz",
    )
    with pytest.raises(tb.BidsInputError):
        tb.select_anat(tmp_path, "01", "T1w")
    assert tb.select_anat(tmp_path, "01", "T1w", {"t1w": {"session": "02"}}) == (
        two.absolute()
    )
    assert tb.find_images(
        tmp_path, "01", "T1w", {"t1w": {"session": ["01", "02"]}}
    ) == [
        one.absolute(),
        two.absolute(),
    ]
    # The T1w filter does not constrain the T2w.
    make(tmp_path, "sub-01/ses-01/anat/sub-01_ses-01_T2w.nii.gz")
    assert tb.select_anat(tmp_path, "01", "T2w", {"t1w": {"session": "02"}}) is not None


def test_run_filter_takes_an_integer_or_its_label(tmp_path):
    _r1, r2 = make(
        tmp_path,
        "sub-01/anat/sub-01_run-1_T1w.nii.gz",
        "sub-01/anat/sub-01_run-2_T1w.nii.gz",
    )
    assert tb.select_anat(tmp_path, "01", "T1w", {"t1w": {"run": 2}}) == r2.absolute()
    assert tb.select_anat(tmp_path, "01", "T1w", {"t1w": {"run": "2"}}) == r2.absolute()


def test_a_filter_matching_nothing_is_a_clear_error(tmp_path):
    make(tmp_path, "sub-01/ses-01/anat/sub-01_ses-01_T1w.nii.gz")
    with pytest.raises(tb.BidsInputError) as err:
        tb.select_anat(tmp_path, "01", "T1w", {"t1w": {"session": "09"}})
    message = str(err.value)
    assert '{"session": "09"}' in message
    assert "sub-01/ses-01/anat/sub-01_ses-01_T1w.nii.gz" in message
    with pytest.raises(tb.BidsInputError, match="has none"):
        tb.select_anat(tmp_path, "01", "T2w", {"t2w": {"session": "01"}})


@pytest.mark.parametrize(
    "sid", ["01", "1", "010", "ernie_extended", "a-b", "a_ses-1", "x_acq-y_run-3"]
)
def test_subject_ids_are_exact_and_their_text_is_not_an_entity(tmp_path, sid):
    for other in ("01", "1", "010", "ernie", "a"):
        if other != sid:
            make(tmp_path, f"sub-{other}/anat/sub-{other}_T1w.nii.gz")
    (mine,) = make(tmp_path, f"sub-{sid}/anat/sub-{sid}_T1w.nii.gz")
    assert tb.find_images(tmp_path, sid, "T1w") == [mine.absolute()]
    assert tb.candidates(tmp_path, sid, "T1w")[0]["entities"] == {}
    # An entity filter that the id's text would satisfy must not match.
    assert tb.find_images(tmp_path, sid, "T1w", {"t1w": {"session": None}}) == [
        mine.absolute()
    ]


def test_the_id_text_does_not_hide_a_real_entity(tmp_path):
    (ses2,) = make(tmp_path, "sub-a_ses-1/ses-2/anat/sub-a_ses-1_ses-2_T1w.nii.gz")
    found = tb.candidates(tmp_path, "a_ses-1", "T1w")
    assert found == [{"path": ses2.absolute(), "entities": {"session": "2"}}]


def test_the_project_path_is_not_read_for_entities(tmp_path):
    root = tmp_path / "study_acq-x" / "anat" / "proj_ses-9"
    (t1,) = make(root, "sub-01/dwi/../anat/sub-01_T1w.nii.gz")
    (dwi,) = make(root, "sub-01/dwi/sub-01_dwi.nii.gz")
    assert tb.candidates(root, "01", "T1w") == [{"path": t1.resolve(), "entities": {}}]
    assert tb.find_images(root, "01", "dwi") == [dwi.absolute()]
    assert tb.find_images(root, "01", "T1w", {"t1w": {"acquisition": None}})


def test_noise_is_never_a_candidate(tmp_path):
    (t1,) = make(tmp_path, "sub-01/anat/sub-01_T1w.nii.gz")
    make(
        tmp_path,
        "sub-01/anat/._sub-01_acq-x_T1w.nii.gz",
        "derivatives/fastsurfer/sub-01/anat/sub-01_acq-y_T1w.nii.gz",
        "sourcedata/sub-01/anat/sub-01_acq-z_T1w.nii.gz",
        "sub-01/anat/sub-01_T1w.NII.GZ",
        "sub-01/anat/sub-01_T1w.json",
        "code/sub-01/anat/sub-01_acq-w_T1w.nii.gz",
    )
    assert tb.find_images(tmp_path, "01", "T1w") == [t1.absolute()]


@pytest.mark.parametrize("description", [None, "{not json", "[]"])
def test_dataset_description_absent_or_broken_does_not_matter(tmp_path, description):
    (t1,) = make(tmp_path, "sub-01/anat/sub-01_T1w.nii.gz")
    if description is not None:
        (tmp_path / "dataset_description.json").write_text(description)
    assert tb.select_anat(tmp_path, "01", "T1w") == t1.absolute()


def test_ct_dwi_and_fieldmaps_are_found_in_sessions(tmp_path):
    ct, dwi, epi, _phase = make(
        tmp_path,
        "sub-01/ses-1/anat/sub-01_ses-1_ct.nii.gz",
        "sub-01/ses-1/dwi/sub-01_ses-1_dwi.nii.gz",
        "sub-01/ses-1/fmap/sub-01_ses-1_dir-PA_epi.nii.gz",
        "sub-01/ses-1/fmap/sub-01_ses-1_phasediff.nii.gz",
    )
    assert tb.find_images(tmp_path, "01", "ct") == [ct.absolute()]
    assert tb.find_images(tmp_path, "01", "dwi") == [dwi.absolute()]
    assert tb.find_images(tmp_path, "01", "epi") == [epi.absolute()]
    assert tb.find_images(tmp_path, "01", "epi", {"fmap": {"direction": "AP"}}) == []


def test_datatype_dirs_lists_plain_and_session_folders(tmp_path):
    make(
        tmp_path,
        "sub-01/anat/x",
        "sub-01/ses-1/anat/x",
        "sub-01/ses-2/dwi/x",
        "sub-010/anat/x",
        "sub-01/ses-3/anat",  # a file, not a folder
    )
    assert rel(tmp_path, tb.datatype_dirs(tmp_path.absolute(), "01", "anat")) == [
        "sub-01/anat",
        "sub-01/ses-1/anat",
    ]
    assert tb.datatype_dirs(tmp_path, "02", "anat") == []


# -- metadata -----------------------------------------------------------------------------


def test_inherited_sidecars_nearest_wins(tmp_path):
    (dwi,) = make(tmp_path, "sub-01/ses-1/dwi/sub-01_ses-1_dwi.nii.gz")
    (tmp_path / "dwi.json").write_text(json.dumps({"A": "root", "B": "root", "R": 1}))
    (tmp_path / "sub-01/sub-01_dwi.json").write_text(
        json.dumps({"A": "sub", "B": "sub"})
    )
    (tmp_path / "sub-01/ses-1/sub-01_ses-1_dwi.json").write_text(
        json.dumps({"A": "ses"})
    )
    assert tb.sidecar_metadata(dwi) == {"A": "ses", "B": "sub", "R": 1}
    # The image's own sidecar overrides all of them.
    dwi.with_name("sub-01_ses-1_dwi.json").write_text(json.dumps({"A": "own"}))
    assert tb.sidecar_metadata(dwi)["A"] == "own"


def test_a_sidecar_for_another_variant_is_not_inherited(tmp_path):
    (dwi,) = make(tmp_path, "sub-01/dwi/sub-01_acq-b_dwi.nii.gz")
    (tmp_path / "sub-01/sub-01_acq-a_dwi.json").write_text(json.dumps({"A": "a"}))
    assert tb.sidecar_metadata(dwi) == {}


def test_gradient_files_sibling_then_inherited(tmp_path):
    (dwi,) = make(tmp_path, "sub-01/ses-1/dwi/sub-01_ses-1_dwi.nii.gz")
    assert tb.gradient_file(dwi, "bval") is None
    (root_bval,) = make(tmp_path, "dwi.bval")
    assert tb.gradient_file(dwi, "bval") == root_bval.absolute()
    (own,) = make(tmp_path, "sub-01/ses-1/dwi/sub-01_ses-1_dwi.bval")
    assert tb.gradient_file(dwi, "bval") == own.absolute()
    with pytest.raises(ValueError):
        tb.gradient_file(dwi, "json")


def test_corrupt_json_of_this_subject_is_named_another_subjects_is_ignored(tmp_path):
    (dwi,) = make(tmp_path, "sub-01/dwi/sub-01_dwi.nii.gz")
    make(tmp_path, "sub-02/dwi/sub-02_dwi.nii.gz")
    (tmp_path / "sub-02/dwi/sub-02_dwi.json").write_text("{broken")
    assert tb.sidecar_metadata(dwi) == {}
    (tmp_path / "sub-01/dwi/sub-01_dwi.json").write_text("{broken")
    with pytest.raises(tb.BidsInputError, match="sub-01_dwi.json"):
        tb.sidecar_metadata(dwi)
    # Finding images reads no JSON at all.
    assert tb.find_images(tmp_path, "01", "dwi") == [dwi.absolute()]


# -- the QSIPrep filter -------------------------------------------------------------------


def _qsiprep_t1w(root: Path, sid: str, filter_file: dict | None) -> list[str]:
    """QSIPrep 26.1.1's own T1w query (collect_data) on its own default-config layout."""
    from bids.layout import BIDSLayout, Query

    def hook(dct):  # cli/parser.py::_filter_pybids_none_any, None branch
        return {k: Query.NONE if v is None else v for k, v in dct.items()}

    filters = (
        json.loads(json.dumps(filter_file), object_hook=hook) if filter_file else {}
    )
    query = {"datatype": "anat", "suffix": "T1w", "session": Query.OPTIONAL}
    query.update(filters.get("t1w", {}))
    layout = BIDSLayout(str(root), validate=False)
    return sorted(
        layout.get(
            return_type="file", subject=sid, extension=["nii", "nii.gz"], **query
        )
    )


@pytest.mark.parametrize(
    "names, filters, chosen",
    [
        (["anat/sub-01_T1w.nii.gz", "anat/sub-01_acq-fast_T1w.nii.gz"], None, 0),
        (
            [
                "anat/sub-01_T1w.nii.gz",
                "ses-01/anat/sub-01_ses-01_T1w.nii.gz",
                "ses-01/anat/sub-01_ses-01_run-2_T1w.nii.gz",
            ],
            None,
            0,
        ),
        (
            [
                "ses-01/anat/sub-01_ses-01_run-1_T1w.nii.gz",
                "ses-01/anat/sub-01_ses-01_run-2_T1w.nii.gz",
                "ses-02/anat/sub-01_ses-02_T1w.nii.gz",
            ],
            {"t1w": {"session": "01", "run": 1}},
            0,
        ),
        (
            [
                "ses-01/anat/sub-01_ses-01_acq-a_T1w.nii.gz",
                "ses-01/anat/sub-01_ses-01_T1w.nii.gz",
            ],
            {"t1w": {"acquisition": None}},
            1,
        ),
    ],
    ids=["plain-vs-acq", "plain-vs-sessions", "ses+run", "absent-acq"],
)
def test_qsiprep_reads_exactly_the_chosen_t1w(tmp_path, names, filters, chosen):
    paths = make(tmp_path, *(f"sub-01/{n}" for n in names))
    pinned = tb.qsiprep_filter(tmp_path, "01", filters)
    assert pinned is not None and "t1w" in pinned
    assert _qsiprep_t1w(tmp_path, "01", pinned) == [str(paths[chosen].absolute())]
    # Without the filter QSIPrep would have read every one of them.
    assert len(_qsiprep_t1w(tmp_path, "01", None)) == len(names)


def test_no_qsiprep_filter_when_one_t1w_and_no_user_filter(tmp_path):
    make(tmp_path, "sub-01/ses-1/anat/sub-01_ses-1_T1w.nii.gz")
    assert tb.qsiprep_filter(tmp_path, "01") is None
    dwi = {"dwi": {"session": "1"}}
    assert tb.qsiprep_filter(tmp_path, "01", dwi) == dwi


def test_qsiprep_filter_refuses_an_ambiguous_t1w(tmp_path):
    make(
        tmp_path,
        "sub-01/ses-1/anat/sub-01_ses-1_T1w.nii.gz",
        "sub-01/ses-2/anat/sub-01_ses-2_T1w.nii.gz",
    )
    with pytest.raises(tb.BidsInputError):
        tb.qsiprep_filter(tmp_path, "01")


# -- the import wall ----------------------------------------------------------------------


def test_launcher_and_catalog_never_import_pybids():
    code = (
        "import sys, tit.bids, tit.launch, tit.cli\n"
        "tit.bids.datatype_dirs('.', '01', 'anat'); tit.bids.validate_filters({})\n"
        "assert 'bids' not in sys.modules, 'pybids imported'"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_a_subject_id_cannot_lead_out_of_the_project(tmp_path):
    """The outside folder holds a T1w, so a lookup that followed the id would return it."""
    from tit.bids import datatype_dirs, find_images

    project = tmp_path / "project"
    (project / "sub-").mkdir(parents=True)
    anat = tmp_path / "outside" / "anat"
    anat.mkdir(parents=True)
    (anat / "sub-x_T1w.nii.gz").write_bytes(b"x")
    for call in (
        lambda sid: find_images(project, sid, "T1w"),
        lambda sid: datatype_dirs(project, sid, "anat"),
    ):
        with pytest.raises(ValueError, match="escapes"):
            call("/../../outside")


def test_a_relative_project_folder_works(tmp_path, monkeypatch):
    from tit.bids import datatype_dirs, find_images

    anat = tmp_path / "sub-01" / "anat"
    anat.mkdir(parents=True)
    (anat / "sub-01_T1w.nii.gz").write_bytes(b"x")
    monkeypatch.chdir(tmp_path)
    assert find_images(".", "01", "T1w") == [anat / "sub-01_T1w.nii.gz"]
    assert datatype_dirs(".", "01", "anat") == [anat]
