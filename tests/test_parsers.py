"""Tests for parsers.py (plan Section 4.3, items 2.2-2.4).

Covers the PALMRobo parser/detector (2.3), the generic CSV template
parser/detector (2.4), and the instrument registry + select_parser()
dispatch/auto-detect-verification logic (2.2). 2.2 is tested last/
separately in this file since it depends on both real parser/detector
pairs above existing already (see PROGRESS.md for the sequencing
rationale -- the plan lists 2.2 before 2.3/2.4, but testing registry
dispatch meaningfully requires real parsers to dispatch to).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.parsers import (
    parse_palmrobo,
    detect_palmrobo,
    parse_generic_csv,
    detect_generic_csv,
    INSTRUMENT_REGISTRY,
    InstrumentSpec,
    select_parser,
    extract_z_values,
    average_z_values,
    PalmroboRowMetadata,
    extract_row_metadata,
    build_target_metadata_rows,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
REAL_SAMPLE_PATH = (
    Path(__file__).parent.parent / "simplified_PALM_import_export_format.txt"
)


# ---------------------------------------------------------------------------
# 2.3 PALMRobo parser
# ---------------------------------------------------------------------------


def test_parse_palmrobo_fiducials_only_extracts_names_and_coordinates():
    points = parse_palmrobo(FIXTURES_DIR / "palmrobo_fiducials_only.txt")

    assert len(points) == 5
    names = [p.name for p in points]
    assert names == [
        "m0_40X_cross_center",
        "m1_40x_cross_center",
        "m2_40X_cross_center",
        "m3_40X_cross_center",
        "m4_40X_cross_center",
    ]
    # Spot-check exact coordinates for the first and last element.
    assert points[0].x == pytest.approx(132289.3)
    assert points[0].y == pytest.approx(45294.7)
    assert points[4].x == pytest.approx(130190.1)
    assert points[4].y == pytest.approx(42700.1)


def test_parse_palmrobo_fiducials_and_targets_extracts_all_rows_in_order():
    points = parse_palmrobo(FIXTURES_DIR / "palmrobo_fiducials_and_targets.txt")

    assert len(points) == 9
    names = [p.name for p in points]
    assert names[:5] == [
        "m0_40X_cross_center",
        "m1_40x_cross_center",
        "m2_40X_cross_center",
        "m3_40X_cross_center",
        "m4_40X_cross_center",
    ]
    assert names[5:] == [
        "ROI_0_center circle_40x",
        "ROI_01_circle_center_40X",
        "ROI_02_circle_center_40x",
        "ROI_03_circle_center_40x",
    ]
    # Spot-check one target row's coordinates.
    roi0 = points[5]
    assert roi0.x == pytest.approx(132175.5)
    assert roi0.y == pytest.approx(49220.1)


def test_parse_palmrobo_raises_clear_error_on_truncated_file():
    """A main-data line with no matching coordinate line (file ends mid-
    element) must raise a clear error, not silently return partial data.
    """
    with pytest.raises(ValueError, match="(?i)coordinate|truncat|incomplete"):
        parse_palmrobo(FIXTURES_DIR / "palmrobo_truncated.txt")


def test_parse_palmrobo_raises_clear_error_on_nonexistent_file():
    with pytest.raises(FileNotFoundError):
        parse_palmrobo(FIXTURES_DIR / "does_not_exist.txt")


def test_parse_palmrobo_reads_utf8_encoded_file(tmp_path):
    text = (FIXTURES_DIR / "palmrobo_fiducials_only.txt").read_text(encoding="utf-8")
    utf8_path = tmp_path / "utf8_variant.txt"
    utf8_path.write_bytes(text.encode("utf-8"))

    points = parse_palmrobo(utf8_path)

    assert len(points) == 5
    assert points[0].name == "m0_40X_cross_center"


def test_parse_palmrobo_reads_cp1252_encoded_file_via_fallback(tmp_path):
    """Per Section 2.3/2.5: attempt UTF-8 first, fall back to cp1252 on
    UnicodeDecodeError. Build a cp1252-encoded variant (with a byte that is
    invalid UTF-8 but valid cp1252, e.g. the degree sign 0xB0) to confirm
    the fallback actually engages rather than just silently succeeding
    because the content happened to be plain ASCII both ways.
    """
    text = (FIXTURES_DIR / "palmrobo_fiducials_only.txt").read_text(encoding="utf-8")
    # Inject a cp1252-only byte (ring/degree-like char) into a comment-free
    # area (the Version line) so it's not part of any Point's name/coords.
    text = text.replace("V 4.9.0.0", "V 4.9.0.0 \u00b0C")
    cp1252_path = tmp_path / "cp1252_variant.txt"
    cp1252_path.write_bytes(text.encode("cp1252"))

    points = parse_palmrobo(cp1252_path)

    assert len(points) == 5
    assert points[0].name == "m0_40X_cross_center"


def test_detect_palmrobo_true_on_matching_fixture():
    assert detect_palmrobo(FIXTURES_DIR / "palmrobo_fiducials_only.txt") is True


def test_detect_palmrobo_false_on_non_matching_fixture():
    assert detect_palmrobo(FIXTURES_DIR / "generic_instrument.csv") is False


# ---------------------------------------------------------------------------
# 2.4 Generic CSV instrument parser (template)
# ---------------------------------------------------------------------------


def test_parse_generic_csv_extracts_names_and_coordinates():
    points = parse_generic_csv(FIXTURES_DIR / "generic_instrument.csv")

    assert len(points) == 7
    assert points[0].name == "FID0"
    assert points[0].x == pytest.approx(10.0)
    assert points[0].y == pytest.approx(20.0)
    assert points[-1].name == "ROI_2"
    assert points[-1].x == pytest.approx(14.0)
    assert points[-1].y == pytest.approx(27.5)


def test_parse_generic_csv_raises_clear_error_on_nonexistent_file():
    with pytest.raises(FileNotFoundError):
        parse_generic_csv(FIXTURES_DIR / "does_not_exist.csv")


def test_detect_generic_csv_true_on_matching_fixture():
    assert detect_generic_csv(FIXTURES_DIR / "generic_instrument.csv") is True


def test_detect_generic_csv_false_on_non_matching_fixture():
    assert detect_generic_csv(FIXTURES_DIR / "palmrobo_fiducials_only.txt") is False


def test_generic_csv_with_utf8_bom_is_parsed_and_detected(tmp_path):
    """Excel (and some other tools) save a CSV with a UTF-8 byte-order mark
    at the very start. Without BOM handling, the first header cell reads as
    '\\ufeffname', so detect_generic_csv rejects the file and DictReader
    cannot find the 'name' column. Reading as utf-8-sig removes the mark.
    """
    path = tmp_path / "with_bom.csv"
    path.write_bytes(b"\xef\xbb\xbfname,x,y\nFID0,10,20\nROI_0,1.5,2.5\n")

    assert detect_generic_csv(path) is True
    points = parse_generic_csv(path)
    assert [p.name for p in points] == ["FID0", "ROI_0"]
    assert points[1].x == pytest.approx(1.5)


def test_generic_csv_without_bom_still_works_after_bom_handling(tmp_path):
    """Regression guard: handling a BOM must not break an ordinary file."""
    path = tmp_path / "no_bom.csv"
    path.write_bytes(b"name,x,y\nFID0,10,20\n")

    assert detect_generic_csv(path) is True
    assert parse_generic_csv(path)[0].name == "FID0"


def test_generic_csv_reads_non_ascii_names_as_utf8(tmp_path):
    """A name with a non-ASCII character must be read as UTF-8 on every
    machine, not in whatever code page the operating system defaults to.
    (The writer later refuses to WRITE such a name -- that is deliberate --
    but the parser must still read it faithfully so the error is clear.)
    """
    path = tmp_path / "unicode_name.csv"
    path.write_bytes("name,x,y\nROI_caf\u00e9,1,2\n".encode("utf-8"))

    assert parse_generic_csv(path)[0].name == "ROI_caf\u00e9"


# ---------------------------------------------------------------------------
# 2.2 Instrument registry + select_parser()
# ---------------------------------------------------------------------------
#
# The mismatch/no-match warning tests below use an INJECTED fake registry
# (select_parser's optional `registry` parameter) rather than the real
# INSTRUMENT_REGISTRY, so they test select_parser's dispatch/warning LOGIC
# in isolation from any particular real parser's ability to actually
# handle mismatched file content (e.g. parse_palmrobo raising outright on
# a plain CSV file, which would otherwise make a "specify palmrobo for a
# CSV file" scenario untestable for the warning behavior specifically).


def test_instrument_registry_contains_palmrobo_and_generic_csv():
    assert "palmrobo" in INSTRUMENT_REGISTRY
    assert "generic_csv" in INSTRUMENT_REGISTRY
    assert isinstance(INSTRUMENT_REGISTRY["palmrobo"], InstrumentSpec)
    assert INSTRUMENT_REGISTRY["palmrobo"].parser_fn is parse_palmrobo
    assert INSTRUMENT_REGISTRY["palmrobo"].detect_fn is detect_palmrobo
    assert INSTRUMENT_REGISTRY["generic_csv"].parser_fn is parse_generic_csv
    assert INSTRUMENT_REGISTRY["generic_csv"].detect_fn is detect_generic_csv


def test_select_parser_dispatches_to_correct_parser_by_instrument_type():
    points = select_parser("palmrobo", FIXTURES_DIR / "palmrobo_fiducials_only.txt")
    assert len(points) == 5
    assert points[0].name == "m0_40X_cross_center"

    points = select_parser("generic_csv", FIXTURES_DIR / "generic_instrument.csv")
    assert len(points) == 7
    assert points[0].name == "FID0"


def test_select_parser_unrecognized_instrument_type_raises_value_error_listing_options():
    with pytest.raises(ValueError) as exc_info:
        select_parser("palmrbo", FIXTURES_DIR / "palmrobo_fiducials_only.txt")

    message = str(exc_info.value)
    assert "palmrbo" in message
    assert "palmrobo" in message
    assert "generic_csv" in message


def _fake_registry_for_mismatch_tests():
    """A minimal fake registry with trivial, always-succeeding parsers, to
    isolate select_parser's dispatch/warning logic from real-parser
    compatibility concerns.

    "type_a" always detects True; "type_b" always detects False; both
    parsers just return an empty point list (the warning logic never
    needs to inspect the parsed result).
    """
    return {
        "type_a": InstrumentSpec(
            parser_fn=lambda path: [], detect_fn=lambda path: True
        ),
        "type_b": InstrumentSpec(
            parser_fn=lambda path: [], detect_fn=lambda path: False
        ),
    }


def test_select_parser_warns_when_file_matches_a_different_registered_detector(caplog):
    """Specifying 'type_b' (whose own detector says False) for a file that
    'type_a's detector matches (True) should still dispatch to type_b's
    parser (trusting the explicit flag) but log a loud warning naming both
    the specified type and the type that actually matched.
    """
    registry = _fake_registry_for_mismatch_tests()

    with caplog.at_level("WARNING"):
        select_parser(
            "type_b", FIXTURES_DIR / "generic_instrument.csv", registry=registry
        )

    assert len(caplog.records) == 1
    message = caplog.records[0].message
    assert "type_b" in message
    assert "type_a" in message


def test_select_parser_warns_softly_when_no_detector_matches_at_all(caplog):
    """If no registered detector (including the specified type's own)
    matches the file, select_parser should still trust the explicit flag
    and dispatch, but log a softer warning that the file doesn't clearly
    match any known format.
    """
    registry = {
        "type_b": InstrumentSpec(
            parser_fn=lambda path: [], detect_fn=lambda path: False
        ),
        "type_c": InstrumentSpec(
            parser_fn=lambda path: [], detect_fn=lambda path: False
        ),
    }

    with caplog.at_level("WARNING"):
        select_parser(
            "type_b", FIXTURES_DIR / "generic_instrument.csv", registry=registry
        )

    assert len(caplog.records) == 1
    message = caplog.records[0].message
    assert "type_b" in message
    assert "any known format" in message or "no" in message.lower()


def test_select_parser_no_warning_when_specified_types_own_detector_matches(caplog):
    """If the specified type's own detector matches, select_parser
    proceeds silently -- no warning logged, regardless of what other
    detectors in the registry say.
    """
    registry = _fake_registry_for_mismatch_tests()

    with caplog.at_level("WARNING"):
        select_parser(
            "type_a", FIXTURES_DIR / "generic_instrument.csv", registry=registry
        )

    assert len(caplog.records) == 0


def test_select_parser_real_registry_no_match_warning_end_to_end(caplog):
    """End-to-end sanity check using the REAL registry (not a fake one): a
    CSV file with an extra column ("name,x,y,notes") fails
    detect_generic_csv's exact-header check (it expects exactly
    ["name", "x", "y"]) and obviously fails detect_palmrobo too -- so NO
    registered detector matches, exercising the real registry's "no
    detector matches at all" soft-warning branch. generic_csv's actual
    PARSER still succeeds on this file regardless (csv.DictReader simply
    ignores the extra "notes" column), making this an honest end-to-end
    exercise of the real registry without requiring any parser to handle
    truly incompatible content.
    """
    with caplog.at_level("WARNING"):
        points = select_parser(
            "generic_csv", FIXTURES_DIR / "generic_instrument_with_extra_column.csv"
        )

    assert len(points) == 4
    assert points[0].name == "FID0"
    assert len(caplog.records) == 1
    assert "generic_csv" in caplog.records[0].message


# ---------------------------------------------------------------------------
# Z-value extraction (for the writer's Z-column logic -- see tests/test_writer.py
# and PROGRESS.md for the full design discussion: fiducial rows in the
# output file carry their own REAL per-fiducial Z value from the LMD
# fiducial file; target/ROI rows get the AVERAGE of the LMD file's own
# fiducial Z values, since no non-LMD instrument provides real Z data)
# ---------------------------------------------------------------------------


def test_extract_z_values_reads_real_z_column_from_palmrobo_file():
    """extract_z_values(path) -> list[float] reads the Z column (8th
    column, 0-indexed 7) from each main-data row of a PALMRobo file, in
    row order -- these are the real sample's actual m0-m4 Z values.
    """
    z_values = extract_z_values(FIXTURES_DIR / "palmrobo_fiducials_only.txt")

    assert z_values == [
        pytest.approx(6612.0),
        pytest.approx(6612.0),
        pytest.approx(6612.0),
        pytest.approx(6620.0),
        pytest.approx(6603.0),
    ]


def test_extract_z_values_matches_real_sample_file_exactly():
    """Regression/fidelity check against the REAL authoritative sample
    file's own 9 Z values (not just the synthetic fixture copy).
    """
    z_values = extract_z_values(REAL_SAMPLE_PATH)

    assert z_values == [
        pytest.approx(v)
        for v in [
            6612.0,
            6612.0,
            6612.0,
            6620.0,
            6603.0,
            6229.0,
            6610.0,
            6607.0,
            6607.0,
        ]
    ]


def test_extract_z_values_raises_clear_error_on_nonexistent_file():
    with pytest.raises(FileNotFoundError):
        extract_z_values(FIXTURES_DIR / "does_not_exist.txt")


def test_extract_z_values_raises_clear_error_on_non_numeric_z():
    """A malformed Z column (non-numeric) must raise a clear error, not
    silently return garbage -- consistent with parse_palmrobo's existing
    fail-loudly behavior on malformed coordinate values.
    """
    with pytest.raises(ValueError, match="(?i)z"):
        extract_z_values(FIXTURES_DIR / "palmrobo_bad_z.txt")


def test_average_z_values_computes_simple_mean():
    assert average_z_values([6612.0, 6612.0, 6612.0, 6620.0, 6603.0]) == pytest.approx(
        (6612.0 + 6612.0 + 6612.0 + 6620.0 + 6603.0) / 5
    )


def test_average_z_values_raises_on_empty_list():
    """Averaging zero Z values is meaningless -- raise a clear error
    rather than a confusing ZeroDivisionError or silent NaN.
    """
    with pytest.raises(ValueError, match="(?i)empty"):
        average_z_values([])


# ---------------------------------------------------------------------------
# Full per-row metadata pass-through (plan Section 2.5, SECOND revision --
# see PROGRESS.md for the full design discussion): fiducial rows in the
# output file pass through ALL non-coordinate columns verbatim from the
# LMD fiducial file's own matching row (except X,Y, which come from the
# transform); target/ROI rows pass through ALL non-coordinate columns
# (except Comment/Z, already handled) from the LMD fiducial file's FIRST
# row specifically, with `no` continuing to increment from the last
# fiducial's `no`.
# ---------------------------------------------------------------------------


def test_palmrobo_row_metadata_is_a_namedtuple_with_expected_fields():
    m = PalmroboRowMetadata(
        type="Dot",
        color="blue",
        thickness="11",
        no=3,
        laser_function="LPC",
        cutshot="0,0",
        area="0.000",
        z=6612.0,
        well="manual",
        objective="63x - LD Plan-Neofluar 63x/0.75 Korr M27",
    )
    assert m.type == "Dot"
    assert m.color == "blue"
    assert m.thickness == "11"
    assert m.no == 3
    assert m.laser_function == "LPC"
    assert m.cutshot == "0,0"
    assert m.area == "0.000"
    assert m.z == 6612.0
    assert m.well == "manual"
    assert m.objective == "63x - LD Plan-Neofluar 63x/0.75 Korr M27"


def test_extract_row_metadata_reads_all_columns_from_real_sample_file():
    """extract_row_metadata(path) -> list[PalmroboRowMetadata] reads every
    non-coordinate, non-Comment column from each main-data row, in row
    order -- confirmed against the REAL sample file's own first and last
    (9th) rows.
    """
    rows = extract_row_metadata(REAL_SAMPLE_PATH)

    assert len(rows) == 9

    first = rows[0]  # m0_40X_cross_center's row
    assert first.type == "Dot"
    assert first.color == "blue"
    assert first.thickness == "11"
    assert first.no == 3
    assert first.laser_function == "LPC"
    assert first.cutshot == "0,0"
    assert first.area == "0.000"
    assert first.z == pytest.approx(6612.0)
    assert first.well == "manual"
    assert first.objective == "63x - LD Plan-Neofluar 63x/0.75 Korr M27"

    last = rows[8]  # ROI_03_circle_center_40x's row
    assert last.no == 82
    assert last.objective == "40x - LD Plan-Neofluar 40x/0.6 Korr M27"
    assert last.z == pytest.approx(6607.0)


def test_extract_row_metadata_raises_clear_error_on_nonexistent_file():
    with pytest.raises(FileNotFoundError):
        extract_row_metadata(FIXTURES_DIR / "does_not_exist.txt")


def test_build_target_metadata_rows_copies_first_fiducial_row_with_incrementing_no():
    """build_target_metadata_rows(first_fiducial_row, count, average_z) ->
    list[PalmroboRowMetadata]: builds `count` PalmroboRowMetadata entries,
    each an exact copy of `first_fiducial_row` EXCEPT `no` (incrementing
    from first_fiducial_row.no + 1, +2, ...) and `z` (replaced with
    `average_z` on every entry) -- per the user's explicit design:
    targets copy everything from the LMD file's FIRST row, except name
    (handled separately via Point.name), coordinates (handled separately
    via the transform), Z (averaged), and No (continues incrementing).
    """
    first_fiducial_row = PalmroboRowMetadata(
        type="Dot",
        color="blue",
        thickness="11",
        no=3,
        laser_function="LPC",
        cutshot="0,0",
        area="0.000",
        z=6612.0,
        well="manual",
        objective="63x - LD Plan-Neofluar 63x/0.75 Korr M27",
    )
    last_fiducial_no = 51  # as if this were the 5th fiducial's No

    target_rows = build_target_metadata_rows(
        first_fiducial_row,
        count=3,
        average_z=6611.8,
        starting_no=last_fiducial_no + 1,
    )

    assert len(target_rows) == 3
    for i, row in enumerate(target_rows):
        assert row.type == "Dot"
        assert row.color == "blue"
        assert row.thickness == "11"
        assert row.laser_function == "LPC"
        assert row.cutshot == "0,0"
        assert row.area == "0.000"
        assert row.well == "manual"
        assert row.objective == "63x - LD Plan-Neofluar 63x/0.75 Korr M27"
        assert row.z == pytest.approx(6611.8)
        assert row.no == 52 + i  # 52, 53, 54: continues from last_fiducial_no + 1
