"""Tests for config.py (plan Section 4.3, item 2.1 -- YAML config module,
REVISED to remove built-in defaults and silent fallbacks -- see PROGRESS.md
and the plan Section 2.1 design-correction note for the full discussion).

Covers: loading a custom YAML file (required path, no built-in-defaults
call path), per-instrument override merging (instrument-specific keys
override defaults, unspecified keys fall back to defaults WITHIN a
configured instrument's block), the hard requirement that every
instrument_type have its own explicit config block (no silent fallback),
and CLI-override precedence (CLI > instrument > defaults).
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from lmd_fiducial_matching.config import load_config, resolve_instrument_config

REPO_ROOT = Path(__file__).parent.parent
EXAMPLE_CONFIG_PATH = REPO_ROOT / "config" / "qc_thresholds.example.yaml"

# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------


def test_load_config_from_custom_yaml_path(tmp_path):
    """A custom YAML file with a defaults/instruments structure loads
    correctly, preserving the exact values provided.
    """
    yaml_text = """
defaults:
  residual_rms_threshold: 2.5
  margin_fraction: 0.5
instruments:
  palmrobo:
    expected_flip: false
  generic_csv:
    expected_flip: true
    residual_rms_threshold: 3.0
"""
    config_path = tmp_path / "custom_config.yaml"
    config_path.write_text(yaml_text)

    config = load_config(config_path)

    assert config["defaults"]["residual_rms_threshold"] == 2.5
    assert config["defaults"]["margin_fraction"] == 0.5
    assert config["instruments"]["palmrobo"]["expected_flip"] is False
    assert config["instruments"]["generic_csv"]["expected_flip"] is True
    assert config["instruments"]["generic_csv"]["residual_rms_threshold"] == 3.0


def test_load_config_reads_a_non_ascii_comment_as_utf8(tmp_path):
    """Operators edit the config in a text editor and may type a micro sign
    (or any non-ASCII character) in a comment. The file must be read as UTF-8
    on every machine, not in the operating system's default code page, or
    loading either fails or silently mangles the text.
    """
    config_path = tmp_path / "unicode_config.yaml"
    config_path.write_bytes(
        (
            "# residual limit in \u00b5m\n"
            "defaults:\n"
            "  residual_rms_threshold: 2.5\n"
            "instruments:\n"
            "  palmrobo: {}\n"
        ).encode("utf-8")
    )

    config = load_config(config_path)

    assert config["defaults"]["residual_rms_threshold"] == 2.5


def test_load_config_path_is_a_required_argument():
    """load_config has no built-in default config and no "omit path to
    use defaults" call path -- `path` is a required positional argument.
    Verified directly via the function's signature rather than by
    catching a TypeError from a call, to assert the API shape itself
    (not just one particular misuse of it).
    """
    sig = inspect.signature(load_config)
    path_param = sig.parameters["path"]
    assert path_param.default is inspect.Parameter.empty


def test_load_config_raises_clear_error_on_missing_defaults_key(tmp_path):
    """A YAML file missing the required top-level 'defaults' key raises a
    clear ValueError, not a confusing downstream KeyError.
    """
    config_path = tmp_path / "bad_config.yaml"
    config_path.write_text("instruments:\n  palmrobo:\n    expected_flip: false\n")

    with pytest.raises(ValueError, match="defaults"):
        load_config(config_path)


def test_load_config_raises_clear_error_on_nonexistent_path(tmp_path):
    """A nonexistent custom config path raises a clear error (not a
    confusing low-level traceback).
    """
    missing_path = tmp_path / "does_not_exist.yaml"

    with pytest.raises(FileNotFoundError):
        load_config(missing_path)


# ---------------------------------------------------------------------------
# resolve_instrument_config
# ---------------------------------------------------------------------------


def test_resolve_instrument_config_merges_instrument_override_with_defaults():
    """An instrument block overriding exactly one default key inherits all
    other keys unchanged from defaults (plan Section 2.1).
    """
    config = {
        "defaults": {
            "residual_rms_threshold": 1.0,
            "margin_fraction": 0.5,
            "expected_flip": False,
        },
        "instruments": {
            "generic_csv": {
                "expected_flip": True,
            },
        },
    }

    resolved = resolve_instrument_config(config, "generic_csv")

    assert resolved["expected_flip"] is True  # overridden
    assert resolved["residual_rms_threshold"] == 1.0  # inherited
    assert resolved["margin_fraction"] == 0.5  # inherited


def test_resolve_instrument_config_raises_for_unconfigured_instrument_type():
    """An instrument_type with no block in config['instruments'] raises a
    clear ValueError naming the missing type and listing which instruments
    ARE configured -- NOT a silent fallback to defaults-only (plan Section
    2.1 design-correction: every instrument_type must have an explicit,
    visible config block; unconfigured instruments are a configuration
    error, not a supported "just use defaults" path).
    """
    config = {
        "defaults": {
            "residual_rms_threshold": 1.0,
            "expected_flip": False,
        },
        "instruments": {
            "palmrobo": {"expected_flip": False},
        },
    }

    with pytest.raises(ValueError) as exc_info:
        resolve_instrument_config(config, "brand_new_instrument")

    message = str(exc_info.value)
    assert "brand_new_instrument" in message
    assert "palmrobo" in message


def test_resolve_instrument_config_empty_instrument_block_is_a_valid_explicit_opt_in():
    """An instrument_type WITH an explicit (even empty) block under
    'instruments:' is valid and resolves to defaults unchanged -- this is
    different from the instrument being absent entirely. An empty `{}`
    block is a deliberate, visible opt-in to "just use defaults for this
    one," not a silent fallback.
    """
    config = {
        "defaults": {
            "residual_rms_threshold": 1.0,
            "expected_flip": False,
        },
        "instruments": {
            "new_instrument": {},
        },
    }

    resolved = resolve_instrument_config(config, "new_instrument")

    assert resolved == {
        "residual_rms_threshold": 1.0,
        "expected_flip": False,
    }


def test_resolve_instrument_config_cli_override_takes_precedence():
    """A CLI override takes precedence over both the instrument-specific
    config value and the default value (plan Section 2.1: CLI > instrument
    > defaults).
    """
    config = {
        "defaults": {
            "residual_rms_threshold": 1.0,
            "margin_fraction": 0.5,
        },
        "instruments": {
            "generic_csv": {
                "residual_rms_threshold": 2.0,
            },
        },
    }

    resolved = resolve_instrument_config(
        config,
        "generic_csv",
        cli_overrides={"residual_rms_threshold": 9.9},
    )

    assert resolved["residual_rms_threshold"] == 9.9  # CLI wins
    assert resolved["margin_fraction"] == 0.5  # untouched, from defaults


def test_resolve_instrument_config_cli_override_only_affects_specified_keys():
    """Keys not present in cli_overrides are unaffected by it -- only keys
    actually present in the cli_overrides dict should be overridden.
    """
    config = {
        "defaults": {
            "residual_rms_threshold": 1.0,
            "margin_fraction": 0.5,
        },
        "instruments": {"palmrobo": {}},
    }

    resolved = resolve_instrument_config(
        config,
        "palmrobo",
        cli_overrides={"margin_fraction": 0.75},
    )

    assert resolved["residual_rms_threshold"] == 1.0
    assert resolved["margin_fraction"] == 0.75


def test_resolve_instrument_config_does_not_mutate_input_config():
    """resolve_instrument_config is a pure function: it must not mutate
    the input config dict (consistent with the project's no-mutation
    functional style, plan Section 2.4).
    """
    config = {
        "defaults": {"residual_rms_threshold": 1.0},
        "instruments": {"generic_csv": {"residual_rms_threshold": 2.0}},
    }
    import copy

    original = copy.deepcopy(config)

    resolve_instrument_config(
        config, "generic_csv", cli_overrides={"residual_rms_threshold": 9.9}
    )

    assert config == original


# ---------------------------------------------------------------------------
# Real example config file (config/qc_thresholds.example.yaml) regression
# ---------------------------------------------------------------------------


def test_example_config_file_loads_with_correct_numeric_types():
    """Regression test: load the REAL shipped example config file and
    confirm every documented default value parses as the correct Python
    type (int/float), not accidentally as a string.

    This catches a real bug found during manual verification: YAML's
    float grammar requires an EXPLICIT SIGN on the exponent for scientific
    notation to be recognized as a float (`1.0e+6` parses as 1000000.0,
    but the unsigned `1.0e6` silently parses as the STRING '1.0e6'
    instead) -- a config value expected to be a threshold number would
    then silently become an unusable string with no error raised
    anywhere, exactly the kind of silent failure this project's "fail
    loudly" philosophy exists to prevent. All numeric-looking keys are
    checked here so this class of mistake can't reappear unnoticed if the
    example file is edited later.
    """
    config = load_config(EXAMPLE_CONFIG_PATH)
    defaults = config["defaults"]

    numeric_keys = [
        "residual_rms_threshold",
        "tolerance_fraction",
        "margin_fraction",
        "bounds_expansion_factor",
        "max_condition_number",
        "rigid_residual_threshold",
        "rotation_tolerance",
        "max_shear",
    ]
    for key in numeric_keys:
        assert isinstance(
            defaults[key], (int, float)
        ), f"defaults['{key}'] = {defaults[key]!r} is not numeric (type {type(defaults[key])})"

    # max_shear is ONE non-negative limit on the SIZE of the slant (direction
    # ignored), not a signed [min, max] pair.
    assert defaults["max_shear"] >= 0

    # scale_range remains a [min, max] pair.
    assert isinstance(defaults["scale_range"], list)
    assert len(defaults["scale_range"]) == 2
    for v in defaults["scale_range"]:
        assert isinstance(
            v, (int, float)
        ), f"defaults['scale_range'] contains a non-numeric value: {v!r}"

    # expected_rotations is a LIST of angles (degrees), not a [min, max] pair:
    # any number of expected orientations, e.g. [0, 180] or [0, 90, 180, 270].
    assert isinstance(defaults["expected_rotations"], list)
    assert len(defaults["expected_rotations"]) >= 1
    for v in defaults["expected_rotations"]:
        assert isinstance(
            v, (int, float)
        ), f"defaults['expected_rotations'] contains a non-numeric value: {v!r}"

    # The old single-interval keys were REPLACED (rotation_range could never
    # express "near 0 or near 180 but not in between"; the signed shear_range
    # pair was thousands of times looser than real data and ambiguous on
    # mirrored imagers); they must not linger.
    assert "rotation_range" not in defaults
    assert "shear_range" not in defaults

    assert isinstance(defaults["expected_flip"], bool)


def test_example_config_file_has_explicit_blocks_for_shipped_instruments():
    """The example config must itself be compatible with the new
    required-explicit-instrument-block design: resolve_instrument_config
    must succeed (not raise) for both instrument types this tool ships
    parsers for ('palmrobo', 'generic_csv').
    """
    config = load_config(EXAMPLE_CONFIG_PATH)

    for instrument_type in ["palmrobo", "generic_csv"]:
        resolved = resolve_instrument_config(config, instrument_type)
        assert isinstance(resolved["expected_flip"], bool)
