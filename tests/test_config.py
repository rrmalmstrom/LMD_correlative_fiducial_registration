"""Tests for config.py (plan Section 4.3, item 2.1 -- YAML config module).

Covers: loading a custom YAML file, falling back to built-in defaults when
no path is given, per-instrument override merging (instrument-specific
keys override defaults, unspecified keys fall back to defaults), and
CLI-override precedence (CLI > instrument config > defaults).
"""

from __future__ import annotations

import pytest

from lmd_fiducial_matching.config import load_config, resolve_instrument_config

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


def test_load_config_returns_builtin_defaults_when_no_path_given():
    """load_config() with no path returns a built-in default config
    containing the full set of documented placeholder thresholds (plan
    Section 2.1), without reading any file from disk.
    """
    config = load_config()

    assert "defaults" in config
    assert "instruments" in config

    expected_default_keys = {
        "residual_rms_threshold",
        "tolerance_fraction",
        "scale_range",
        "rotation_range",
        "shear_range",
        "margin_fraction",
        "bounds_expansion_factor",
        "expected_flip",
        "max_condition_number",
        "rigid_residual_threshold",
    }
    assert expected_default_keys.issubset(config["defaults"].keys())

    assert "palmrobo" in config["instruments"]
    assert "generic_csv" in config["instruments"]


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


def test_resolve_instrument_config_unknown_instrument_falls_back_to_defaults_only():
    """An instrument_type with no block in config['instruments'] resolves
    to the defaults unchanged, rather than raising -- supports onboarding
    a brand-new instrument before its config block has been written.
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

    resolved = resolve_instrument_config(config, "brand_new_instrument")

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
        "instruments": {},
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
