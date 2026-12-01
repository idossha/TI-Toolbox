#!/usr/bin/env python3
"""Unit tests for the field registry in tit/constants.py.

Covers the FieldSpec dataclass, FIELD_REGISTRY, and the get_field_* helpers,
plus the consumers that must stay in sync with it (VALID_FSAVG_FIELDS).
"""

import pytest

from tit import constants as const
from tit.source.config import VALID_FSAVG_FIELDS


@pytest.mark.unit
class TestFieldRegistryCompleteness:
    """Every FIELD_* module constant must be represented in FIELD_REGISTRY."""

    FIELD_CONSTANTS = (
        "FIELD_TI_MAX",
        "FIELD_MTI_MAX",
        "FIELD_TI_NORMAL",
        "FIELD_TI_AVG",
        "FIELD_TI_MIX",
        "FIELD_TI_MIX_NORMAL",
        "FIELD_HF_PEAK",
        "FIELD_HF_RMS",
        "FIELD_HF_POWER_DENSITY",
    )

    def test_field_constants_are_in_registry(self):
        registry_names = {spec.name for spec in const.FIELD_REGISTRY}
        for attr in self.FIELD_CONSTANTS:
            value = getattr(const, attr)
            assert (
                value in registry_names
            ), f"{attr} ({value!r}) missing from FIELD_REGISTRY"

    def test_registry_has_exactly_nine_fields(self):
        assert len(const.FIELD_REGISTRY) == 9

    def test_registry_names_match_constants_exactly(self):
        """No drift: the registry's name set equals the FIELD_* constant set."""
        registry_names = {spec.name for spec in const.FIELD_REGISTRY}
        constant_values = {getattr(const, attr) for attr in self.FIELD_CONSTANTS}
        assert registry_names == constant_values

    def test_each_field_spec_is_well_formed(self):
        for spec in const.FIELD_REGISTRY:
            assert isinstance(spec, const.FieldSpec)
            assert isinstance(spec.name, str) and spec.name
            assert isinstance(spec.label, str) and spec.label
            assert isinstance(spec.units, str) and spec.units
            assert isinstance(spec.description, str) and spec.description
            assert spec.kind in (
                const.FIELD_KIND_FUNCTIONAL,
                const.FIELD_KIND_SAFETY,
            )


@pytest.mark.unit
class TestFieldSpecNamingPreserved:
    """TI_max (2-pair, unipolar) vs mTI_max (4-pair, multipolar) naming is
    load-bearing on disk; must survive."""

    def test_ti_max_and_mti_max_are_distinct_strings(self):
        assert const.FIELD_TI_MAX == "TI_max"
        assert const.FIELD_MTI_MAX == "mTI_max"
        assert const.FIELD_TI_MAX != const.FIELD_MTI_MAX

    def test_unipolar_is_never_uppercase_max(self):
        assert const.FIELD_TI_MAX != "TI_MAX"
        assert const.FIELD_MTI_MAX != "TI_Max"

    def test_registry_contains_both_names(self):
        names = {spec.name for spec in const.FIELD_REGISTRY}
        assert "TI_max" in names
        assert "mTI_max" in names

    def test_field_selector_resolves_mti_default_to_mti_max(self, tmp_path):
        """A default (None) field request on an mTI simulation must resolve to
        FIELD_MTI_MAX == "mTI_max"; a "TI_max" request on the same sim aliases
        to it too."""
        from unittest.mock import patch

        from tit.analyzer.field_selector import select_field_file

        sim_dir = tmp_path / "Simulations" / "montage2"
        (sim_dir / "mTI" / "mesh").mkdir(parents=True)
        (sim_dir / "mTI" / "mesh" / "montage2_mTI.msh").touch()

        with patch("tit.analyzer.field_selector.get_path_manager") as mock_gpm:
            mock_gpm.return_value.simulation.return_value = str(sim_dir)
            _, default_name = select_field_file("001", "montage2", "mesh")
            _, alias_name = select_field_file("001", "montage2", "mesh", field="TI_max")

        assert default_name == const.FIELD_MTI_MAX == "mTI_max"
        assert alias_name == "mTI_max"

    def test_field_name_values_unchanged(self):
        """Pin the exact literal values so no future edit silently renames a field."""
        assert const.FIELD_TI_MAX == "TI_max"
        assert const.FIELD_MTI_MAX == "mTI_max"
        assert const.FIELD_TI_NORMAL == "TI_normal"
        assert const.FIELD_TI_AVG == "TI_avg"
        assert const.FIELD_TI_MIX == "TI_mix"
        assert const.FIELD_TI_MIX_NORMAL == "TI_mix_normal"
        assert const.FIELD_HF_PEAK == "hf_peak"
        assert const.FIELD_HF_RMS == "hf_rms"
        assert const.FIELD_HF_POWER_DENSITY == "hf_power_density"


@pytest.mark.unit
class TestFieldRegistryLookupHelpers:
    def test_get_field_names_returns_all_in_registry_order(self):
        names = const.get_field_names()
        assert names == tuple(spec.name for spec in const.FIELD_REGISTRY)
        assert names == (
            "TI_max",
            "mTI_max",
            "TI_normal",
            "TI_avg",
            "TI_mix",
            "TI_mix_normal",
            "hf_peak",
            "hf_rms",
            "hf_power_density",
        )

    def test_get_field_names_filters_by_kind(self):
        functional = const.get_field_names(kind=const.FIELD_KIND_FUNCTIONAL)
        safety = const.get_field_names(kind=const.FIELD_KIND_SAFETY)
        assert set(functional) == {
            "TI_max",
            "mTI_max",
            "TI_normal",
            "TI_avg",
            "TI_mix",
            "TI_mix_normal",
        }
        assert set(safety) == {"hf_peak", "hf_rms", "hf_power_density"}
        # Partition: every field is exactly one kind.
        assert set(functional) | set(safety) == set(const.get_field_names())
        assert set(functional) & set(safety) == set()

    def test_get_field_spec_returns_matching_spec(self):
        spec = const.get_field_spec("TI_max")
        assert spec.name == "TI_max"
        assert spec.kind == const.FIELD_KIND_FUNCTIONAL

        spec = const.get_field_spec("hf_rms")
        assert spec.name == "hf_rms"
        assert spec.kind == const.FIELD_KIND_SAFETY

    def test_get_field_spec_unknown_name_raises(self):
        with pytest.raises(KeyError):
            const.get_field_spec("not_a_real_field")


@pytest.mark.unit
class TestSafetyFieldsGuard:
    """Load-bearing guard: safety fields must never silently gain/lose members.

    A later phase must be able to rely on "safety fields == {hf_peak, hf_rms,
    hf_power_density}"
    to make sure carrier-exposure safety metrics are never made optional by
    accident when new fields are added to the registry.
    """

    def test_safety_fields_are_exactly_the_carrier_fields(self):
        safety_names = set(const.get_field_names(kind=const.FIELD_KIND_SAFETY))
        assert safety_names == {"hf_peak", "hf_rms", "hf_power_density"}
        assert set(const.CARRIER_OUTPUT_FIELDS) == safety_names

    def test_functional_fields_are_exactly_the_ti_fields(self):
        functional_names = set(const.get_field_names(kind=const.FIELD_KIND_FUNCTIONAL))
        assert functional_names == {
            "TI_max",
            "mTI_max",
            "TI_normal",
            "TI_avg",
            "TI_mix",
            "TI_mix_normal",
        }


@pytest.mark.unit
class TestFieldRegistryTIAvg:
    """TI_avg (tit.calc.envelope_mean) registry entry."""

    def test_ti_avg_present_and_functional(self):
        assert const.FIELD_TI_AVG == "TI_avg"
        registry_names = {spec.name for spec in const.FIELD_REGISTRY}
        assert const.FIELD_TI_AVG in registry_names
        spec = const.get_field_spec(const.FIELD_TI_AVG)
        assert spec.kind == const.FIELD_KIND_FUNCTIONAL


@pytest.mark.unit
class TestFieldRegistryTIMix:
    """TI_mix is an opt-in volume field; TI_mix_normal a surface field that comes with it."""

    def test_ti_mix_is_selectable_but_not_a_default(self):
        assert const.FIELD_TI_MIX in const.SELECTABLE_OUTPUT_FIELDS
        assert const.FIELD_TI_MIX not in const.DEFAULT_OUTPUT_FIELDS
        assert const.FIELD_TI_MIX not in const.CARRIER_OUTPUT_FIELDS

    def test_ti_mix_normal_is_a_surface_field_only(self):
        assert const.FIELD_TI_MIX_NORMAL in const.SURFACE_FIELDS
        assert const.FIELD_TI_MIX_NORMAL not in const.SELECTABLE_OUTPUT_FIELDS


@pytest.mark.unit
class TestValidFsavgFieldsConsumer:
    """tit.source.config.VALID_FSAVG_FIELDS must derive from the registry
    without changing its historical value, order, or type."""

    def test_valid_fsavg_fields_unchanged(self):
        assert VALID_FSAVG_FIELDS == ("TI_max", "TI_normal", "hf_peak", "hf_rms")

    def test_valid_fsavg_fields_is_a_tuple_of_str(self):
        assert isinstance(VALID_FSAVG_FIELDS, tuple)
        assert all(isinstance(name, str) for name in VALID_FSAVG_FIELDS)

    def test_valid_fsavg_fields_excludes_mti_spelling(self):
        """fsaverage projection only ever emits TI_max (see tit.source.fsaverage);
        the 4-pair mesh spelling mTI_max must not appear."""
        assert const.FIELD_MTI_MAX not in VALID_FSAVG_FIELDS

    def test_valid_fsavg_fields_excludes_ti_avg(self):
        """TI_avg has no central-surface overlay to project (tit.source.fsaverage
        does not handle it); it must stay out of the fsaverage field list."""
        assert const.FIELD_TI_AVG not in VALID_FSAVG_FIELDS

    def test_valid_fsavg_fields_excludes_the_mixing_fields(self):
        """tit.source.fsaverage does not compute TI_mix / TI_mix_normal."""
        assert const.FIELD_TI_MIX not in VALID_FSAVG_FIELDS
        assert const.FIELD_TI_MIX_NORMAL not in VALID_FSAVG_FIELDS

    def test_valid_fsavg_fields_excludes_hf_power_density(self):
        """tit.source.fsaverage interpolates E only, not the conductivity the
        power density needs."""
        assert const.FIELD_HF_POWER_DENSITY not in VALID_FSAVG_FIELDS

    def test_valid_fsavg_fields_all_come_from_registry(self):
        registry_names = set(const.get_field_names())
        assert set(VALID_FSAVG_FIELDS).issubset(registry_names)


@pytest.mark.unit
class TestOutputFieldDefinitions:
    """The output-field definitions must define fields, not classify them."""

    def test_definitions_give_units_equation_and_reference_per_field(self):
        defs = const.OUTPUT_FIELD_DEFINITIONS

        selectable = set(const.SELECTABLE_OUTPUT_FIELDS)
        assert {d[0] for d in defs} == selectable
        for name, units, definition, equation, reference in defs:
            assert units and definition and equation and reference
            assert units == const.get_field_spec(name).units

    def test_no_functional_versus_safety_framing_in_user_facing_text(self):
        """Which fields bear on efficacy vs safety is debated; do not assert it.

        The registry still groups fields by ``kind`` for programmatic subset
        selection, but nothing the user reads may present that as a claim.
        """
        user_text = [" ".join(d[2:]) for d in const.OUTPUT_FIELD_DEFINITIONS] + [
            spec.description for spec in const.FIELD_REGISTRY
        ]
        for text in user_text:
            lowered = text.lower()
            assert "safety metric" not in lowered
            assert "functional" not in lowered

    def test_no_field_is_ranked_for_compliance(self):
        """Fields are described, never ranked against exposure limits (2026-11-02).

        Maintainer, docs/dev/DECISIONS.md "Field metrics are described, never ranked for
        compliance": no description says which field to compare with exposure limits or that
        one is "not a compliance metric". The forbidden words are that request, not the code.
        The desktop copies no description (its Output fields link to the wiki); what its form
        shows is held to the rule by desktop/tests/unit/field-descriptions.test.ts.
        """
        user_text = [" ".join(d[2:]) for d in const.OUTPUT_FIELD_DEFINITIONS] + [
            spec.description for spec in const.FIELD_REGISTRY
        ]
        assert len(user_text) >= 12, "the registry has descriptions to check"
        for text in user_text:
            lowered = text.lower()
            for word in ("complian", "exposure", "icnirp", "limit"):
                assert word not in lowered, (word, text)
        assert "zero-to-peak" in const.get_field_spec("hf_peak").description
        assert "RMS" in const.get_field_spec("hf_rms").description


@pytest.mark.unit
class TestDisplayLabels:
    """One source of truth for display labels and units: the registry; the desktop mirrors it.

    Pins (2026-10-30, docs/dev/DECISIONS.md "field renames and display labels"): every field's
    label is ``X_{sub}`` as the maintainer specified it (the table in the decision entry, typed
    here as the spec), and ``desktop/src/renderer/pages/analyzer/fields.ts`` -- the desktop's copy,
    read from its source -- carries the same name, label and units for each field it lists.
    """

    SPEC = {
        "TI_max": ("TI_{max}", "V/m"),
        "mTI_max": ("mTI_{max}", "V/m"),
        "TI_normal": ("TI_{normal}", "V/m"),
        "TI_avg": ("TI_{avg}", "V/m"),
        "TI_mix": ("TI_{mix}", "V/m"),
        "TI_mix_normal": ("TI_{mix,normal}", "V/m"),
        "hf_peak": ("HF_{peak}", "V/m"),
        "hf_rms": ("HF_{rms}", "V/m"),
        "hf_power_density": ("p_{HF}", "W/m^3"),
    }

    def test_registry_labels_and_units_are_the_specified_ones(self):
        got = {s.name: (s.label, s.units) for s in const.FIELD_REGISTRY}
        assert got == self.SPEC

    def test_the_desktop_mirror_has_the_registry_labels_and_units(self):
        import re
        from pathlib import Path

        text = (
            Path(__file__).resolve().parents[1]
            / "desktop/src/renderer/pages/analyzer/fields.ts"
        ).read_text()
        entries = re.findall(
            r'name: "([^"]+)",\s*label: "([^"]+)",\s*kind: "[a-z]+",\s*units: "([^"]+)"',
            text,
        )
        assert len(entries) >= 6, "the desktop field list has entries to check"
        for name, label, units in entries:
            spec = const.get_field_spec(name)
            assert label == spec.label, name
            assert units == spec.units.replace("^2", "²").replace("^3", "³"), name
        mti = re.search(r'const MTI_MAX_LABEL = "([^"]+)"', text)
        assert mti and mti.group(1) == const.get_field_spec("mTI_max").label
