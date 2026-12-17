"""Tests for the CLI entry points (src/lmd_fiducial_matching/cli.py).

See plans/LMD_fiducial_matching_development_plan.md Section 4.3, items
2.7-2.9, for the full design.

TDD-lite: one small, focused test per real behavior, not an exhaustive
sweep -- consistent with this session's established approach for item 2.6.
"""

from pathlib import Path

import pytest

from lmd_fiducial_matching.cli import (
    _format_prompt,
    _interactive_prompt,
    build_arg_parser,
    run_registration,
    run_preview_qc,
)
from lmd_fiducial_matching.parsers import parse_palmrobo

FIXTURES_DIR = Path(__file__).parent / "fixtures"


# ---------------------------------------------------------------------------
# 2.7 --target-radius validation (must be positive; default 15)
# ---------------------------------------------------------------------------


def _parse(argv):
    parser = build_arg_parser()
    return parser.parse_args(argv)


_REQUIRED_ARGS = [
    "--lmd-fiducials",
    "lmd.txt",
    "--instrument",
    "inst.csv",
    "--instrument-type",
    "generic_csv",
    "--intended-fiducials",
    "intended.txt",
    "--config",
    "config.yaml",
    "--output",
    "out.txt",
    "--ignore-barcode",
]


def test_target_radius_defaults_to_15_when_omitted():
    args = _parse(_REQUIRED_ARGS)
    assert args.target_radius == 15


def test_target_radius_accepts_explicit_positive_value():
    args = _parse(_REQUIRED_ARGS + ["--target-radius", "22.5"])
    assert args.target_radius == 22.5


def test_target_radius_zero_raises_at_parse_time():
    with pytest.raises(SystemExit):
        _parse(_REQUIRED_ARGS + ["--target-radius", "0"])


def test_target_radius_negative_raises_at_parse_time():
    with pytest.raises(SystemExit):
        _parse(_REQUIRED_ARGS + ["--target-radius", "-5"])


# ---------------------------------------------------------------------------
# 2.7 required arguments
# ---------------------------------------------------------------------------


def test_missing_required_argument_raises_at_parse_time():
    # Omit --output: still required. (--config used to be the example here, but
    # it became OPTIONAL in item 10: leaving it out selects the settings file
    # shipped with the tool. tests/test_shipped_config.py covers that.)
    incomplete = [
        "--lmd-fiducials",
        "lmd.txt",
        "--instrument",
        "inst.csv",
        "--instrument-type",
        "generic_csv",
        "--intended-fiducials",
        "intended.txt",
        "--config",
        "config.yaml",
    ]
    with pytest.raises(SystemExit):
        _parse(incomplete)


def test_help_mentions_instrument_type_and_target_radius_default(capsys):
    parser = build_arg_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--help"])
    captured = capsys.readouterr()
    assert "--instrument-type" in captured.out
    assert "15" in captured.out


# ---------------------------------------------------------------------------
# 2.7/2.8 run_registration end-to-end (direct function call, not subprocess)
# ---------------------------------------------------------------------------
#
# Synthetic scenario: the real m0-m4 LMD fiducial positions (from the
# existing palmrobo_fiducials_only.txt fixture) are used as BOTH the LMD
# reference and the intended/etched reference (identical -- a clean,
# trivially-passing measured-vs-intended check). The "instrument" is a
# generic_csv file whose 5 fiducial rows are a KNOWN affine transform of
# those same positions (simulating a different instrument's frame), plus
# 2 target rows at known instrument-frame positions -- so the expected
# LMD-frame target positions can be computed independently and compared.


def _write_config(tmp_path: Path) -> Path:
    """Writes a full, lenient QC config -- per item 3.6, run_registration
    now actually runs run_qc_checks (previously, before Phase 3 existed,
    these extra keys weren't needed at all). Values are deliberately
    lenient/permissive so pre-existing passing end-to-end scenarios
    continue to pass now that QC actually runs; tests that specifically
    want a QC check to FAIL override individual keys via `extra_yaml`.
    """
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "defaults:\n"
        "  margin_fraction: 0.5\n"
        "  rigid_residual_threshold: 1.0\n"
        "  residual_rms_threshold: 50.0\n"
        "  tolerance_fraction: 1.0\n"
        "  scale_range: [0.001, 1000.0]\n"
        "  expected_rotations: [0.0, 180.0]\n"
        "  rotation_tolerance: 5.0\n"
        "  max_shear: 45.0\n"
        "  expected_flip: false\n"
        "  max_condition_number: 1.0e+6\n"
        "  bounds_expansion_factor: 1.25\n"
        "instruments:\n"
        "  generic_csv: {}\n"
        "  palmrobo: {}\n"
    )
    return config_path


def _write_instrument_csv(tmp_path: Path, fiducial_xy, target_xy) -> Path:
    path = tmp_path / "instrument.csv"
    lines = ["name,x,y"]
    for i, (x, y) in enumerate(fiducial_xy):
        lines.append(f"FID{i},{x},{y}")
    for i, (x, y) in enumerate(target_xy):
        lines.append(f"ROI_{i},{x},{y}")
    path.write_text("\n".join(lines) + "\n")
    return path


def test_run_registration_end_to_end_produces_valid_output(tmp_path):
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"
    lmd_fiducials = parse_palmrobo(lmd_fiducials_path)

    # Intended == measured exactly -- a clean, trivially-passing
    # measured-vs-intended check (plan Section 2.6).
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())

    # Known affine transform (instrument frame -> LMD frame is its
    # inverse; we build the instrument file by going LMD -> instrument,
    # i.e. applying the INVERSE of the transform we expect run_registration
    # to recover).
    import math

    import numpy as np

    theta = math.radians(10.0)
    scale = 2.0
    true_matrix = np.array(
        [
            [scale * math.cos(theta), -scale * math.sin(theta), 500.0],
            [scale * math.sin(theta), scale * math.cos(theta), -300.0],
            [0.0, 0.0, 1.0],
        ]
    )
    inverse_matrix = np.linalg.inv(true_matrix)

    def _apply(matrix, xy):
        homo = np.column_stack([xy, np.ones(len(xy))])
        return (matrix @ homo.T).T[:, :2]

    lmd_xy = np.array([[p.x, p.y] for p in lmd_fiducials])
    instrument_fiducial_xy = _apply(inverse_matrix, lmd_xy)

    target_lmd_xy = np.array([[133000.0, 46000.0], [131000.0, 44000.0]])
    instrument_target_xy = _apply(inverse_matrix, target_lmd_xy)
    expected_target_lmd_xy = _apply(true_matrix, instrument_target_xy)
    # (Should match target_lmd_xy within floating point, by construction.)

    instrument_path = _write_instrument_csv(
        tmp_path, instrument_fiducial_xy, instrument_target_xy
    )
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )

    assert output_path.exists()
    output_points = parse_palmrobo(output_path)
    # 5 fiducials + 2 targets.
    assert len(output_points) == 7

    target_points = [p for p in output_points if p.name.startswith("ROI_")]
    assert len(target_points) == 2
    target_points.sort(key=lambda p: p.name)

    for point, expected_xy in zip(target_points, expected_target_lmd_xy):
        assert point.x == pytest.approx(expected_xy[0], abs=0.5)
        assert point.y == pytest.approx(expected_xy[1], abs=0.5)


# ---------------------------------------------------------------------------
# 3.9 / Section 3.5's second design correction -- check_bounds warn-and-ask
# flow, confirmed end-to-end through the real run_registration entry point.
# ---------------------------------------------------------------------------


def test_run_registration_out_of_bounds_exclude_flow_omits_only_bad_target(tmp_path):
    """A target FAR outside the fiducial constellation triggers the new
    interactive warn-and-ask flow (Section 3.5's second design
    correction): the operator is prompted to proceed, then to
    include/exclude the flagged target(s). Confirms the EXCLUDE path
    (operator answers proceed=yes, include=no) produces a normal,
    successful output file that OMITS only the out-of-bounds target --
    the other, well-behaved target is written normally.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())

    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text(
        "name,x,y\n"
        "FID0,10.0,20.0\nFID1,15.0,25.0\nFID2,12.0,30.0\nFID3,8.0,22.0\nFID4,11.5,24.0\n"
        "ROI_good,11,24\n"
        "ROI_far_away,1000000,1000000\n"
    )
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    prompt_log = []

    def _prompt_fn(message):
        prompt_log.append(message)
        if "Proceed?" in message:
            return True
        if "Include" in message:
            return False  # exclude
        return True  # any other prompt (e.g. correspondence) -- confirm

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=_prompt_fn,
        ignore_barcode=True,
    )

    assert len(prompt_log) == 2  # the two out-of-bounds prompts fired
    assert output_path.exists()
    output_points = parse_palmrobo(output_path)
    output_names = {p.name for p in output_points}
    assert "ROI_good" in output_names
    assert "ROI_far_away" not in output_names


def test_run_registration_out_of_bounds_decline_raises_no_output(tmp_path):
    """Declining the FIRST out-of-bounds prompt ("Proceed?") hard-fails
    the run immediately -- no output file, report, or plots are produced,
    since this happens before any of those are generated.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())

    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text(
        "name,x,y\n"
        "FID0,10.0,20.0\nFID1,15.0,25.0\nFID2,12.0,30.0\nFID3,8.0,22.0\nFID4,11.5,24.0\n"
        "ROI_far_away,1000000,1000000\n"
    )
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    def _prompt_fn(message):
        if "Proceed?" in message:
            return False  # decline
        return True

    with pytest.raises(RuntimeError, match="[Oo]ut.of.bounds|declined|proceed"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=_prompt_fn,
            ignore_barcode=True,
        )

    assert not output_path.exists()
    assert not (tmp_path / "output_qc_report.md").exists()


def test_run_registration_raises_immediately_on_duplicate_target_name(tmp_path):
    """A duplicated (or empty/whitespace-only) name in the instrument file
    must cause an immediate, clear hard failure BEFORE any fitting/
    transform work begins (plan Section 2.7 acceptance criteria) --
    confirmed here by using an instrument file whose fiducial positions
    are deliberately garbage (would fail correspondence resolution if
    ever reached), so the test only passes if the name-uniqueness check
    fires FIRST.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())

    # Two targets share the same name "DUPLICATE"; fiducial positions are
    # garbage (0,0 .. 4,4) -- if the pipeline ever got past name
    # validation, correspondence resolution would fail/hang on real
    # geometry, so reaching ANY other error would indicate the
    # name-uniqueness check did not fire first.
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text(
        "name,x,y\n"
        "FID0,0,0\nFID1,1,0\nFID2,2,0\nFID3,3,0\nFID4,4,0\n"
        "DUPLICATE,10,10\nDUPLICATE,20,20\n"
    )
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    with pytest.raises(ValueError, match="DUPLICATE"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )
    assert not output_path.exists()


# ---------------------------------------------------------------------------
# 3.9 Phase 3 integration tests (early-hard-gate scenarios) -- confirmed
# via explicit user discussion to be the ONLY two of the plan's originally-
# listed 5 corrupted-input scenarios needing DEDICATED integration-test
# coverage here: "wrong fiducial count" and "ambiguous correspondence" are
# caught by an EARLY HARD GATE (split_fiducials_and_targets /
# resolve_fiducial_correspondence) BEFORE a transform is ever fit -- they
# never reach run_qc_checks/QCResult at all, unlike the other 3 plan-listed
# scenarios (units error, collinear geometry, out-of-bounds target), which
# all flow through to a real QCResult. The units-error and collinearity
# scenarios were explicitly confirmed redundant with their own already-
# existing dedicated unit tests (check_transform_sanity,
# check_geometry_degeneracy in test_qc.py) and are NOT duplicated here;
# the out-of-bounds scenario is covered by the two dedicated tests added
# immediately above this section. See PROGRESS.md for the full discussion.
#
# The existing test_run_registration_raises_immediately_on_duplicate_target_name
# (immediately above) already confirms a THIRD early-gate scenario
# (make_point_set) end-to-end -- these two tests complete that set.
# ---------------------------------------------------------------------------


def test_run_registration_integration_wrong_fiducial_count_through_real_cli(
    tmp_path,
):
    """Corrupted-input scenario: the non-LMD instrument file has FEWER
    total rows than the LMD reference file's own fiducial count (N=5,
    from the real m0-m4 fixture) -- an impossible situation (cannot even
    extract 5 fiducial candidates from a 3-row file). `split_fiducials_and_targets`
    (Phase 1, item 1.2) already has its own dedicated unit test for this
    exact logic in isolation (test_core.py); THIS test instead confirms
    the behavior survives being wired into the REAL, full `run_registration`
    CLI pipeline (real file parsing, real config loading, real parser
    dispatch) -- a genuinely different, previously-uncovered claim. No
    output file, QC report, or plots are produced, since this is caught
    before a transform is ever fit.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"  # N=5
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())

    # Only 3 rows total -- fewer than the required N=5 fiducial candidates.
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text("name,x,y\nFID0,0,0\nFID1,1,0\nFID2,2,0\n")

    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    with pytest.raises(ValueError, match="fewer rows"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )

    assert not output_path.exists()
    assert not (tmp_path / "output_qc_report.md").exists()
    assert not (tmp_path / "output_overview.png").exists()


def test_run_registration_integration_ambiguous_correspondence_through_real_cli(
    tmp_path,
):
    """Corrupted-input scenario: a deliberately SYMMETRIC (square)
    fiducial constellation makes correspondence genuinely ambiguous (per
    plan Section 1.2.3 -- an exact square's R_worst_case is ~0, so no
    margin_fraction * R_worst_case threshold can ever be decisively
    cleared). `resolve_fiducial_correspondence` (Phase 1, item 1.5)
    already has its own dedicated unit test for this exact logic in
    isolation (test_core.py); THIS test instead confirms the behavior
    survives being wired into the REAL, full `run_registration` CLI
    pipeline. No output file, QC report, or plots are produced, since
    this is caught before a transform is ever fit. (The real m0-m4
    fixture used elsewhere in this file is deliberately chiral/asymmetric
    and can therefore never produce this scenario -- a synthetic, hand-
    written square constellation PALMRobo file is required here.)
    """
    square_fiducials = [
        ("SQ0", 0.0, 0.0),
        ("SQ1", 10000.0, 0.0),
        ("SQ2", 10000.0, 10000.0),
        ("SQ3", 0.0, 10000.0),
    ]

    def _write_palmrobo_fiducials_file(path, fiducials):
        lines = [
            "PALMRobo Elements",
            "Version:\tV 4.9.0.0",
            "Date, Time :\t19.10.2026\t11:04:23",
            "",
            "MICROMETER",
            "Elements :",
            "",
            "Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\tObjective\tComment\tCoordinates\t",
            "",
        ]
        for i, (name, x, y) in enumerate(fiducials):
            lines.append(
                f"Dot\tblue\t11\t{i + 1}\tLPC\t0,0\t0.000\t6612\tmanual\t"
                f"63x - LD Plan-Neofluar 63x/0.75 Korr M27\t{name}\t"
            )
            lines.append(f".\t{x},{y}")
            lines.append("")
        path.write_text("\n".join(lines) + "\n")

    lmd_fiducials_path = tmp_path / "lmd_square.txt"
    _write_palmrobo_fiducials_file(lmd_fiducials_path, square_fiducials)

    intended_fiducials_path = tmp_path / "intended_square.txt"
    _write_palmrobo_fiducials_file(intended_fiducials_path, square_fiducials)

    # Instrument file: the SAME square geometry (noise-free, correct
    # order) -- multiple permutations (the square's own symmetries) tie
    # for best, making the margin ~0 and undecidable.
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text(
        "name,x,y\n"
        + "\n".join(f"{name},{x},{y}" for name, x, y in square_fiducials)
        + "\n"
    )

    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    with pytest.raises(RuntimeError, match="ambiguous"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )

    assert not output_path.exists()
    assert not (tmp_path / "output_qc_report.md").exists()
    assert not (tmp_path / "output_overview.png").exists()


# ---------------------------------------------------------------------------
# Fiducial-count ceiling (MAX_FIDUCIALS = 5), ADVERSARIAL: a fiducial file with
# far too many rows must stop instantly, through the real entry points, and
# never reach the O(N!) correspondence search (12 rows would be ~479 million
# orderings, effectively a hang).
# ---------------------------------------------------------------------------


def _write_palmrobo_fiducial_rows(path: Path, count: int) -> None:
    """Write a syntactically valid PALMRobo file with `count` rows laid out on
    an irregular spiral, so nothing about the geometry itself is degenerate.
    """
    lines = [
        "PALMRobo Elements",
        "Version:\tV 4.9.0.0",
        "Date, Time :\t19.10.2026\t11:04:23",
        "",
        "MICROMETER",
        "Elements :",
        "",
        "Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\t"
        "Objective\tComment\tCoordinates\t",
        "",
    ]
    for i in range(count):
        x = 1000.0 * (i + 1) + 37.0 * i * i
        y = 800.0 * (i + 2) - 53.0 * i
        lines.append(
            f"Dot\tblue\t11\t{i + 1}\tLPC\t0,0\t0.000\t6612\tmanual\t"
            f"63x - LD Plan-Neofluar 63x/0.75 Korr M27\tF{i}\t"
        )
        lines.append(f".\t{x},{y}")
        lines.append("")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_run_registration_stops_instantly_on_twelve_fiducial_rows(tmp_path):
    import time

    lmd_fiducials_path = tmp_path / "lmd_twelve.txt"
    _write_palmrobo_fiducial_rows(lmd_fiducials_path, 12)
    intended_fiducials_path = tmp_path / "intended_twelve.txt"
    _write_palmrobo_fiducial_rows(intended_fiducials_path, 12)

    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text(
        "name,x,y\n" + "\n".join(f"F{i},{i},{i * 2}" for i in range(12)) + "\n"
    )
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    started = time.monotonic()
    with pytest.raises(ValueError, match="at most 5"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )
    elapsed = time.monotonic() - started

    assert elapsed < 2.0, f"took {elapsed:.1f}s: the factorial search was reached"
    assert not output_path.exists()
    assert not (tmp_path / "output_qc_report.md").exists()
    assert not (tmp_path / "output_plots.pdf").exists()


def test_run_registration_stops_instantly_when_only_the_intended_file_is_oversized(
    tmp_path,
):
    """The intended/etched file also drives a factorial search (the measured-
    vs-intended correspondence), so an oversized INTENDED file must stop the run
    just as quickly even when the LMD fiducial file itself is fine.
    """
    import time

    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended_twelve.txt"
    _write_palmrobo_fiducial_rows(intended_fiducials_path, 12)
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    started = time.monotonic()
    with pytest.raises(ValueError, match="at most 5"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )
    assert time.monotonic() - started < 2.0
    assert not output_path.exists()


def test_run_preview_qc_stops_instantly_on_twelve_fiducial_rows(tmp_path):
    import time

    intended_fiducials_path = tmp_path / "intended_twelve.txt"
    _write_palmrobo_fiducial_rows(intended_fiducials_path, 12)
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    started = time.monotonic()
    with pytest.raises(ValueError, match="at most 5"):
        run_preview_qc(
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_dir=output_dir,
            target_radius=15,
            prompt_fn=lambda message: True,
        )
    assert time.monotonic() - started < 2.0
    assert not (output_dir / "preview_plots.pdf").exists()


def test_run_registration_still_accepts_exactly_five_fiducials(tmp_path):
    """Regression guard for the ceiling: the real 5-fiducial design must keep
    working end to end (the existing happy-path tests cover this too; this one
    names the boundary explicitly).
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=FIXTURES_DIR / "generic_instrument.csv",
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )

    assert output_path.exists()


# ---------------------------------------------------------------------------
# 3.6 -- run_qc_checks wired into run_registration: any failing QC check
# must unconditionally block output, no override of any kind.
# ---------------------------------------------------------------------------


def test_run_registration_blocks_output_when_qc_fails(tmp_path):
    """Per plan Section 3.6, run_registration must now actually run
    run_qc_checks and unconditionally refuse to write output when
    overall_passed=False -- no --force-equivalent exists anywhere.
    Uses the SAME clean, matching fixture pair as the 2.8 integration test
    (correspondence/measured-vs-intended both resolve cleanly), but with a
    deliberately impossible residual_rms_threshold (0.0) so check_residuals
    is guaranteed to fail regardless of the (already-clean) geometry.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "defaults:\n"
        "  margin_fraction: 0.5\n"
        "  rigid_residual_threshold: 1.0\n"
        "  residual_rms_threshold: 0.0\n"  # impossible to satisfy -> guaranteed fail
        "  tolerance_fraction: 1.0\n"
        "  scale_range: [0.001, 1000.0]\n"
        "  expected_rotations: [0.0, 180.0]\n"
        "  rotation_tolerance: 5.0\n"
        "  max_shear: 45.0\n"
        "  expected_flip: false\n"
        "  max_condition_number: 1.0e+6\n"
        "  bounds_expansion_factor: 1.25\n"
        "instruments:\n"
        "  generic_csv: {}\n"
    )
    output_path = tmp_path / "output.txt"

    with pytest.raises(RuntimeError, match="QC"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )
    assert not output_path.exists()


def test_run_registration_writes_output_when_qc_passes(tmp_path):
    """Confirms the inverse of the above with the SAME scenario but a
    lenient config: QC passing must NOT block the normal write path --
    this is effectively a regression guard that wiring in QC didn't
    accidentally break the already-working 2.8 integration scenario.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )
    assert output_path.exists()


def test_run_registration_creates_missing_output_directory(tmp_path):
    """--output may point into a folder that does not exist yet (as in
    QUICKSTART.txt); the folder must be created rather than crashing with
    FileNotFoundError when the plots PDF is written.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "new_folder" / "nested" / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )
    assert output_path.exists()
    assert (output_path.parent / "output_qc_report.md").exists()
    assert (output_path.parent / "output_plots.pdf").exists()


# ---------------------------------------------------------------------------
# 3.7/3.8 -- run_registration must always generate the three Section 3.7
# plots plus a Markdown QC report (regardless of pass/fail), alongside the
# LMD output file.
# ---------------------------------------------------------------------------


@pytest.mark.real_plots
def test_run_registration_always_produces_plots_and_qc_report(tmp_path):
    """Per plan Section 3.7 ("always generate this plot for every run")
    and Section 3.8 ("write this to a .md file alongside the CLI's output
    CSV"), run_registration must produce the combined QC plots PDF (REVISED
    -- a single multi-page PDF replacing the earlier three separate PNG
    files, per Section 3.7's third design correction) plus a Markdown QC
    report file, in addition to the LMD output file, on a normal passing
    run.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )

    assert output_path.exists()
    report_path = tmp_path / "output_qc_report.md"
    plots_pdf_path = tmp_path / "output_plots.pdf"

    assert report_path.exists()
    assert plots_pdf_path.exists() and plots_pdf_path.stat().st_size > 0

    from pypdf import PdfReader

    assert len(PdfReader(str(plots_pdf_path)).pages) == 3

    report_text = report_path.read_text()
    assert "PASS" in report_text
    assert "output_plots.pdf" in report_text


def test_qc_report_file_is_written_as_utf8_bytes(tmp_path):
    """The QC report contains the micro sign (in 'µm'). The file must be
    written as UTF-8 explicitly, not in the operating system's default code
    page, so it reads the same on every machine. Checked at the BYTE level:
    UTF-8 encodes the micro sign as C2 B5, whereas cp1252 would write the
    single byte B5.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )

    raw = (tmp_path / "output_qc_report.md").read_bytes()
    assert "\u00b5".encode("utf-8") in raw
    raw.decode("utf-8")  # must not raise


def test_preview_qc_report_file_is_written_as_utf8_bytes(tmp_path):
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    run_preview_qc(
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_dir=output_dir,
        target_radius=15,
        prompt_fn=lambda message: True,
    )

    raw = (output_dir / "preview_qc_report.md").read_bytes()
    assert "\u00b5".encode("utf-8") in raw
    raw.decode("utf-8")  # must not raise


def test_ensure_utf8_console_output_survives_an_ascii_only_terminal(monkeypatch):
    """If the terminal's encoding cannot represent the micro sign (an old or
    misconfigured console), printing the QC report must not crash and must not
    garble silently. `ensure_utf8_console_output` reconfigures stdout/stderr
    to UTF-8 (with errors replaced as a last resort) before anything prints.
    """
    import io
    import sys

    from lmd_fiducial_matching.cli import ensure_utf8_console_output

    fake_stdout = io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict")
    fake_stderr = io.TextIOWrapper(io.BytesIO(), encoding="ascii", errors="strict")
    monkeypatch.setattr(sys, "stdout", fake_stdout)
    monkeypatch.setattr(sys, "stderr", fake_stderr)

    ensure_utf8_console_output()

    print("residual 0.5 \u00b5m")  # would raise UnicodeEncodeError if still ascii
    sys.stdout.flush()
    assert "\u00b5".encode("utf-8") in fake_stdout.buffer.getvalue()


def test_ensure_utf8_console_output_tolerates_streams_that_cannot_be_reconfigured(
    monkeypatch,
):
    """Some environments replace stdout with an object that has no
    `reconfigure` method (for example a test capture or an embedded console).
    That must never crash the tool; it is a best-effort convenience.
    """
    import sys

    from lmd_fiducial_matching.cli import ensure_utf8_console_output

    class _NoReconfigure:
        def write(self, text):
            return len(text)

        def flush(self):
            pass

    monkeypatch.setattr(sys, "stdout", _NoReconfigure())
    monkeypatch.setattr(sys, "stderr", _NoReconfigure())

    ensure_utf8_console_output()  # must not raise


def test_run_registration_produces_qc_report_even_when_qc_fails(tmp_path):
    """The QC report (and plots) must still be written even when the run
    overall fails QC -- the report's whole purpose is explaining WHY it
    failed. Only the final LMD output file is withheld on failure.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        "defaults:\n"
        "  margin_fraction: 0.5\n"
        "  rigid_residual_threshold: 1.0\n"
        "  residual_rms_threshold: 0.0\n"  # guaranteed fail
        "  tolerance_fraction: 1.0\n"
        "  scale_range: [0.001, 1000.0]\n"
        "  expected_rotations: [0.0, 180.0]\n"
        "  rotation_tolerance: 5.0\n"
        "  max_shear: 45.0\n"
        "  expected_flip: false\n"
        "  max_condition_number: 1.0e+6\n"
        "  bounds_expansion_factor: 1.25\n"
        "instruments:\n"
        "  generic_csv: {}\n"
    )
    output_path = tmp_path / "output.txt"

    with pytest.raises(RuntimeError, match="QC"):
        run_registration(
            lmd_fiducials_path=lmd_fiducials_path,
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_path=output_path,
            target_radius=15,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )

    assert not output_path.exists()
    report_path = tmp_path / "output_qc_report.md"
    assert report_path.exists()
    assert "FAIL" in report_path.read_text()


# ---------------------------------------------------------------------------
# 2.8 Phase 2 integration test -- literal plan scenario: synthetic PALMRobo
# fiducials-only fixture + synthetic generic-CSV instrument fixture
# (matching fiducials in correct position plus a few target points).
# ---------------------------------------------------------------------------


def test_phase_2_integration_palmrobo_lmd_fiducials_plus_generic_csv_instrument(
    tmp_path,
):
    """Uses the EXISTING generic_instrument.csv fixture as-is (5 fiducials
    + 2 ROI targets) alongside a matching PALMRobo-format LMD fiducial
    file whose 5 fiducial positions are IDENTICAL to generic_instrument.csv's
    FID0-FID4 -- so the expected transform is (near-)identity and target
    positions should pass through essentially unchanged. This directly
    matches plan Section 4.3 item 2.8's literal acceptance criteria.
    """
    lmd_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    intended_fiducials_path = tmp_path / "intended.txt"
    intended_fiducials_path.write_text(lmd_fiducials_path.read_text())
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_path = tmp_path / "output.txt"

    run_registration(
        lmd_fiducials_path=lmd_fiducials_path,
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_path=output_path,
        target_radius=15,
        prompt_fn=lambda message: True,
        ignore_barcode=True,
    )

    assert output_path.exists()
    output_points = parse_palmrobo(output_path)
    assert len(output_points) == 7  # 5 fiducials + 2 targets

    target_points = {p.name: p for p in output_points if p.name.startswith("ROI_")}
    assert set(target_points.keys()) == {"ROI_1", "ROI_2"}
    # Identity-like transform (fiducials match exactly) -- target positions
    # should match the instrument file's own coordinates closely.
    assert target_points["ROI_1"].x == pytest.approx(13.0, abs=0.5)
    assert target_points["ROI_1"].y == pytest.approx(26.0, abs=0.5)
    assert target_points["ROI_2"].x == pytest.approx(14.0, abs=0.5)
    assert target_points["ROI_2"].y == pytest.approx(27.5, abs=0.5)


# ---------------------------------------------------------------------------
# 2.9 run_preview_qc -- early checkpoint, run while still on the non-LMD
# instrument, using intended/etched fiducials as the stand-in reference.
# No LMD output file is produced; only a text report string is returned.
# ---------------------------------------------------------------------------


def test_run_preview_qc_raises_immediately_on_duplicate_target_name(tmp_path):
    """Name validation must fire BEFORE any fitting/diagnostic work --
    the earliest point in the whole workflow such a problem can be
    caught, while the sample is still mounted (plan Section 2.9).
    """
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text(
        "name,x,y\n"
        "FID0,0,0\nFID1,1,0\nFID2,2,0\nFID3,3,0\nFID4,4,0\n"
        "DUPLICATE,10,10\nDUPLICATE,20,20\n"
    )
    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    with pytest.raises(ValueError, match="DUPLICATE"):
        run_preview_qc(
            instrument_path=instrument_path,
            instrument_type="generic_csv",
            intended_fiducials_path=intended_fiducials_path,
            config_path=config_path,
            output_dir=output_dir,
            target_radius=15,
            prompt_fn=lambda message: True,
        )


def test_run_preview_qc_identifies_injected_bad_fiducial_by_name(tmp_path):
    """A deliberately injected bad fiducial measurement (one position
    perturbed away from where the intended/etched reference says it
    should be) must be identified BY NAME as a residual outlier.

    Perturbs "m2_40X_cross_center" (index 2, a CORNER fiducial, NOT the
    centroid-closest point) by a modest (+20, -20) micrometers -- this
    specific combination was chosen DELIBERATELY to demonstrate the
    current find_residual_outlier design (qc.py, "refit excluding each
    point" approach) works at a realistic small magnitude for a corner
    fiducial. An EARLIER, superseded implementation (simple median/MAD
    comparison of each point's own residual under the full fit) was found
    via direct numeric exploration to have a structural blind spot: it
    only ever worked when the bad point happened to be the
    centroid-closest one (m0) -- for any of the 4 corner fiducials,
    injecting a bad measurement distorted the fitted transform itself and
    smeared elevated residual across multiple points instead of isolating
    it. See qc.py's module docstring and PROGRESS.md for the full
    numeric exploration log that led to the current design.
    """
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"
    intended = parse_palmrobo(intended_fiducials_path)

    rows = []
    for i, p in enumerate(intended):
        x, y = (p.x + 20.0, p.y - 20.0) if i == 2 else (p.x, p.y)
        rows.append(f"{p.name},{x},{y}")
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text("name,x,y\n" + "\n".join(rows) + "\n")

    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    report = run_preview_qc(
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_dir=output_dir,
        target_radius=15,
        prompt_fn=lambda message: True,
    )

    assert "m2_40X_cross_center" in report
    assert "OUTLIER" in report.upper()


def test_run_preview_qc_warns_on_high_loo_cv_with_no_outlier(tmp_path):
    """A SMALL, UNIFORM nonlinear distortion (no single fiducial residual
    standout) that still produces a high LOO-CV error must be reported as
    a FAILING check_loo_cv (3.2) result, with NO outlier blamed by
    check_residuals (3.1) -- per 3.8.1, the report now reuses these
    SHARED check functions' own real messages directly (not the earlier,
    now-superseded hand-rolled report text from Section 2.9's original
    implementation).
    """
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"
    intended = parse_palmrobo(intended_fiducials_path)

    # Apply a small per-point nonlinear jitter (different for every point,
    # small enough that none individually reads as an outlier, but large
    # enough relative to a tiny target_radius to blow LOO-CV past it).
    jitters = [(3, 2), (-2, 4), (4, -3), (-3, -2), (2, 3)]
    rows = []
    for i, p in enumerate(intended):
        dx, dy = jitters[i]
        rows.append(f"{p.name},{p.x + dx},{p.y + dy}")
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text("name,x,y\n" + "\n".join(rows) + "\n")

    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    report = run_preview_qc(
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_dir=output_dir,
        target_radius=0.5,  # deliberately tiny, to force an over-tolerance warning
        prompt_fn=lambda message: True,
    )

    # check_residuals' own clean-pass wording -- no outlier was blamed.
    assert "no residual outlier detected" in report
    # check_loo_cv's own over-threshold wording.
    assert "EXCEEDS the tolerance threshold" in report


def test_run_preview_qc_produces_no_lmd_output_file(tmp_path):
    """This entry point produces NO LMD output file -- there is nothing
    to cut yet (plan Section 2.9) -- but, per item 3.8.1, it DOES now
    produce a Markdown QC report and a combined QC plots PDF (REVISED --
    a single multi-page PDF replacing the earlier three separate PNG
    files, per Section 3.7's third design correction) in `output_dir`
    (previously it wrote no files of any kind). Uses the matching fixture
    pair (2.8's identity-transform scenario) so correspondence resolves
    cleanly.
    """
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    run_preview_qc(
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_dir=output_dir,
        target_radius=15,
        prompt_fn=lambda message: True,
    )

    # No LMD-importable output file anywhere -- this entry point never
    # produces one (there is nothing to cut yet).
    all_written_files = list(output_dir.iterdir())
    assert not any(f.suffix == ".txt" for f in all_written_files)

    # But the QC artifacts (report + the combined plots PDF) ARE produced,
    # in output_dir.
    report_path = output_dir / "preview_qc_report.md"
    assert report_path.exists()
    plots_pdf_path = output_dir / "preview_plots.pdf"
    assert plots_pdf_path.exists() and plots_pdf_path.stat().st_size > 0


def test_run_preview_qc_report_includes_caveat_text(tmp_path):
    """Per plan Section 3.8.1's acceptance criteria, the preview-specific
    caveat text (this is an estimate based on intended/etched positions,
    not final LMD-measured positions) must be prominently included in the
    rendered Markdown report.
    """
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    run_preview_qc(
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_dir=output_dir,
        target_radius=15,
        prompt_fn=lambda message: True,
    )

    report_text = (output_dir / "preview_qc_report.md").read_text()
    assert "CAVEAT" in report_text
    assert "intended/etched" in report_text


@pytest.mark.real_plots
def test_run_preview_qc_skips_targets_plot_when_no_targets(tmp_path):
    """The targets-overview page is skipped (per Section 3.8.1 / 3.7's PDF
    design) when the preview instrument file has zero targets (a
    calibration-only run, per Section 3.1.1) -- there is nothing
    meaningful to plot. REVISED: this is now a PAGE COUNT check on the
    single combined PDF (2 pages instead of 3), not a per-file existence
    check, since the three plots are now pages of one file rather than
    three separate files.
    """
    intended_fiducials_path = FIXTURES_DIR / "palmrobo_fiducials_only.txt"
    # Instrument file with ONLY 5 fiducial rows, no targets.
    intended = parse_palmrobo(intended_fiducials_path)
    rows = [f"{p.name},{p.x},{p.y}" for p in intended]
    instrument_path = tmp_path / "instrument.csv"
    instrument_path.write_text("name,x,y\n" + "\n".join(rows) + "\n")

    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    run_preview_qc(
        instrument_path=instrument_path,
        instrument_type="generic_csv",
        intended_fiducials_path=intended_fiducials_path,
        config_path=config_path,
        output_dir=output_dir,
        target_radius=15,
        prompt_fn=lambda message: True,
    )

    plots_pdf_path = output_dir / "preview_plots.pdf"
    assert plots_pdf_path.exists()

    from pypdf import PdfReader

    assert len(PdfReader(str(plots_pdf_path)).pages) == 2


def test_run_preview_qc_terminal_summary_matches_returned_report(tmp_path, capsys):
    """`preview_main` prints a plain-text equivalent to the terminal,
    matching the plan's "Markdown file + terminal summary" pattern
    (Section 3.8) now also followed by the preview entry point.
    """
    from lmd_fiducial_matching.cli import build_preview_arg_parser, preview_main

    intended_fiducials_path = FIXTURES_DIR / "palmrobo_matching_generic_instrument.txt"
    instrument_path = FIXTURES_DIR / "generic_instrument.csv"
    config_path = _write_config(tmp_path)
    output_dir = tmp_path / "preview_out"

    preview_main(
        [
            "--instrument",
            str(instrument_path),
            "--instrument-type",
            "generic_csv",
            "--intended-fiducials",
            str(intended_fiducials_path),
            "--config",
            str(config_path),
            "--output-dir",
            str(output_dir),
            "--target-radius",
            "15",
        ]
    )
    captured = capsys.readouterr()
    report_text = (output_dir / "preview_qc_report.md").read_text()
    assert report_text.strip() in captured.out


# ---------------------------------------------------------------------------
# Terminal readability: every question is framed so it stands out.
# ---------------------------------------------------------------------------


def test_format_prompt_frames_question_with_blank_lines_and_rules():
    text = _format_prompt("Is this OK?")
    assert text.startswith("\n\n")
    assert "=" * 40 in text
    assert "QUESTION" in text
    assert "Is this OK?" in text
    assert text.rstrip(" ").endswith(">>> Your answer (y/n):")


def test_interactive_prompt_parses_answers_and_separates_output(monkeypatch, capsys):
    shown = []
    monkeypatch.setattr("builtins.input", lambda p: shown.append(p) or "Yes")
    assert _interactive_prompt("Continue?") is True
    assert "Continue?" in shown[0]
    # a blank line is printed after the answer so later output is separated
    assert capsys.readouterr().out == "\n"

    monkeypatch.setattr("builtins.input", lambda p: "")
    assert _interactive_prompt("Continue?") is False


# ---------------------------------------------------------------------------
# Clean exits: expected ways a run ends early print ONE short message and exit
# non-zero -- no Python traceback.
# ---------------------------------------------------------------------------

_D3 = (
    Path(__file__).resolve().parent.parent
    / "test_input_files"
    / "refiducialcoordinates_3"
)
_EXAMPLE_CONFIG = (
    Path(__file__).resolve().parent.parent / "config" / "qc_thresholds.example.yaml"
)


def _data3_register_argv(tmp_path):
    return [
        "--lmd-fiducials", str(_D3 / "20261211_fiducial_measurement2.txt"),
        "--intended-fiducials", str(_D3 / "20261211_fiducial_measurement1.txt"),
        "--instrument", str(_D3 / "20261211_ROI_marks.txt"),
        "--instrument-type", "palmrobo",
        "--config", str(_EXAMPLE_CONFIG),
        "--output", str(tmp_path / "out" / "lmd_targets.txt"),
        "--ignore-barcode",
    ]  # fmt: skip


def test_main_declining_out_of_bounds_exits_cleanly_without_traceback(
    tmp_path, monkeypatch, capsys
):
    from lmd_fiducial_matching.cli import main

    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    with pytest.raises(SystemExit) as exit_info:
        main(_data3_register_argv(tmp_path))

    assert exit_info.value.code == 1
    err = capsys.readouterr().err
    assert "Stopped: you chose not to proceed past 2 out-of-bounds target(s)" in err
    assert "No LMD file was written" in err
    assert "Traceback" not in err and "RuntimeError" not in err
    assert not (tmp_path / "out" / "lmd_targets.txt").exists()


def test_main_ctrl_c_and_closed_input_exit_cleanly(tmp_path, monkeypatch, capsys):
    from lmd_fiducial_matching.cli import main

    def _ctrl_c(prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", _ctrl_c)
    with pytest.raises(SystemExit) as exit_info:
        main(_data3_register_argv(tmp_path))
    assert exit_info.value.code == 130
    assert "Ctrl-C" in capsys.readouterr().err

    def _eof(prompt):
        raise EOFError

    monkeypatch.setattr("builtins.input", _eof)
    with pytest.raises(SystemExit) as exit_info:
        main(_data3_register_argv(tmp_path))
    assert exit_info.value.code == 1
    err = capsys.readouterr().err
    assert "no way to answer" in err and "Traceback" not in err


def test_main_missing_input_file_exits_cleanly(tmp_path, capsys):
    from lmd_fiducial_matching.cli import main

    argv = _data3_register_argv(tmp_path)
    argv[argv.index("--instrument") + 1] = str(tmp_path / "no_such_file.txt")
    with pytest.raises(SystemExit) as exit_info:
        main(argv)
    assert exit_info.value.code == 1
    err = capsys.readouterr().err
    assert "could not find the file" in err and "no_such_file.txt" in err
    assert "Traceback" not in err


def test_preview_main_missing_config_exits_cleanly(tmp_path, capsys):
    from lmd_fiducial_matching.cli import preview_main

    with pytest.raises(SystemExit) as exit_info:
        preview_main(
            [
                "--intended-fiducials", str(_D3 / "20261211_fiducial_measurement1.txt"),
                "--instrument", str(_D3 / "20261211_ROI_marks.txt"),
                "--instrument-type", "palmrobo",
                "--config", str(tmp_path / "config.yaml"),
                "--output-dir", str(tmp_path / "preview"),
            ]
        )  # fmt: skip
    assert exit_info.value.code == 1
    err = capsys.readouterr().err
    assert "could not find the file" in err and "config.yaml" in err


def test_operator_stop_is_still_a_runtime_error():
    from lmd_fiducial_matching.core import OperatorStop

    assert issubclass(OperatorStop, RuntimeError)
