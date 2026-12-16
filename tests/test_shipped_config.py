"""Tests for the premade (shipped) QC settings file (item 10).

Operators should not have to find, pick or edit a settings file. One file ships
inside the package, is used automatically when `--config` is left out, and
`--config` stays as an optional override for the administrator.

Safety: the shipped values are still uncalibrated placeholders, so every report
must say WHICH settings file produced it. That way a result can never be
mistaken for one made with calibrated values.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from lmd_fiducial_matching.cli import (
    build_arg_parser,
    build_preview_arg_parser,
    run_preview_qc,
    run_registration,
)
from lmd_fiducial_matching.config import (
    REQUIRED_DEFAULT_KEYS,
    load_config,
    resolve_instrument_config,
    shipped_config_path,
)
from lmd_fiducial_matching.parsers import INSTRUMENT_REGISTRY

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"
_EXAMPLE_CONFIG = _REPO / "config" / "qc_thresholds.example.yaml"


# ---------------------------------------------------------------------------
# The shipped file itself
# ---------------------------------------------------------------------------


def test_shipped_config_file_exists_and_is_inside_the_package():
    path = shipped_config_path()
    assert path.is_file()
    # inside the installed package folder, so it travels with the install
    assert "lmd_fiducial_matching" in path.parts


def test_shipped_config_loads_and_has_a_block_for_every_registered_instrument():
    config = load_config(shipped_config_path())
    for instrument_type in INSTRUMENT_REGISTRY:
        # must not raise: a missing block is an error, never a silent default
        resolve_instrument_config(config, instrument_type)


def test_shipped_config_has_every_threshold_the_engine_reads():
    resolved = resolve_instrument_config(load_config(shipped_config_path()), "palmrobo")
    missing = [key for key in REQUIRED_DEFAULT_KEYS if key not in resolved]
    assert not missing, f"shipped config is missing: {missing}"


def test_shipped_config_numbers_are_numbers_not_strings():
    """YAML quirk seen before: 1.0e6 (no sign) loads as TEXT, not a number."""
    resolved = resolve_instrument_config(load_config(shipped_config_path()), "palmrobo")
    for key in REQUIRED_DEFAULT_KEYS:
        value = resolved[key]
        assert not isinstance(value, str), f"{key} loaded as text: {value!r}"


def test_shipped_config_is_clearly_marked_as_placeholders():
    text = shipped_config_path().read_text(encoding="utf-8")
    assert "PLACEHOLDER" in text.upper()
    assert "NOT CALIBRATED" in text.upper()


def test_shipped_config_has_the_same_values_as_the_example_template():
    """The shipped file and config/qc_thresholds.example.yaml must not drift
    apart: two copies of the limits that disagree would be a silent hazard."""
    shipped = yaml.safe_load(shipped_config_path().read_text(encoding="utf-8"))
    example = yaml.safe_load(_EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    assert shipped == example


# ---------------------------------------------------------------------------
# --config becomes optional
# ---------------------------------------------------------------------------

_REGISTER_ARGS = [
    "--lmd-fiducials", "lmd.txt",
    "--instrument", "inst.csv",
    "--instrument-type", "generic_csv",
    "--intended-fiducials", "intended.txt",
    "--output", "out.txt",
    "--ignore-barcode",
]  # fmt: skip

_PREVIEW_ARGS = [
    "--intended-fiducials", "intended.txt",
    "--instrument", "inst.csv",
    "--instrument-type", "generic_csv",
    "--output-dir", "out",
]  # fmt: skip


def test_register_command_accepts_no_config_argument():
    args = build_arg_parser().parse_args(_REGISTER_ARGS)
    assert args.config is None


def test_preview_command_accepts_no_config_argument():
    args = build_preview_arg_parser().parse_args(_PREVIEW_ARGS)
    assert args.config is None


def test_an_explicit_config_argument_is_still_accepted():
    args = build_arg_parser().parse_args(_REGISTER_ARGS + ["--config", "mine.yaml"])
    assert args.config == "mine.yaml"


# ---------------------------------------------------------------------------
# Running without a config uses the shipped file, and says so
# ---------------------------------------------------------------------------


def _register_without_config(tmp_path):
    return run_registration(
        lmd_fiducials_path=_D3 / "20261211_fiducial_measurement2.txt",
        instrument_path=_D3 / "20261211_ROI_marks.txt",
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_path=tmp_path / "out" / "lmd_targets.txt",
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )


def test_register_without_config_uses_the_shipped_file_and_the_report_names_it(
    tmp_path,
):
    _register_without_config(tmp_path)
    report = (tmp_path / "out" / "lmd_targets_qc_report.md").read_text(encoding="utf-8")
    assert "Overall Result: PASS" in report
    assert "settings file" in report.lower()
    assert "shipped" in report.lower()
    assert "placeholder" in report.lower()


def test_register_with_an_explicit_config_names_that_file_in_the_report(tmp_path):
    run_registration(
        lmd_fiducials_path=_D3 / "20261211_fiducial_measurement2.txt",
        instrument_path=_D3 / "20261211_ROI_marks.txt",
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=_EXAMPLE_CONFIG,
        output_path=tmp_path / "out" / "lmd_targets.txt",
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )
    report = (tmp_path / "out" / "lmd_targets_qc_report.md").read_text(encoding="utf-8")
    assert str(_EXAMPLE_CONFIG) in report
    assert "shipped" not in report.lower()


def test_preview_without_config_uses_the_shipped_file_and_the_report_names_it(
    tmp_path,
):
    run_preview_qc(
        instrument_path=_D3 / "20261211_ROI_marks.txt",
        instrument_type="palmrobo",
        intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
        config_path=None,
        output_dir=tmp_path / "preview",
        target_radius=15,
        prompt_fn=lambda message: True,
    )
    report = (tmp_path / "preview" / "preview_qc_report.md").read_text(encoding="utf-8")
    assert "Overall Result: PASS" in report
    assert "shipped" in report.lower()


def test_unknown_instrument_type_without_config_still_fails_loudly(tmp_path):
    """Adversarial: no silent fallback for an instrument nobody configured."""
    with pytest.raises(ValueError, match="No config block found"):
        run_registration(
            lmd_fiducials_path=_D3 / "20261211_fiducial_measurement2.txt",
            instrument_path=_D3 / "20261211_ROI_marks.txt",
            instrument_type="not_a_real_instrument",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=None,
            output_path=tmp_path / "out" / "lmd_targets.txt",
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )


def test_missing_explicit_config_is_still_a_missing_file_error_not_a_fallback(
    tmp_path,
):
    """Adversarial: a mistyped --config must NOT quietly fall back to the
    shipped file. Only leaving --config out selects the shipped file."""
    with pytest.raises(FileNotFoundError):
        run_registration(
            lmd_fiducials_path=_D3 / "20261211_fiducial_measurement2.txt",
            instrument_path=_D3 / "20261211_ROI_marks.txt",
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=tmp_path / "typo.yaml",
            output_path=tmp_path / "out" / "lmd_targets.txt",
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )
