"""Tests for writer.py (plan Section 4.3, item 2.5 -- PALMRobo writer,
REVISED to pass through full real per-row metadata -- see PROGRESS.md for
the full design discussion).

Covers: round-tripping a written file back through parse_palmrobo,
structural compliance with the corrected PALMRobo format spec (Section
1.5) -- header block, column header row, two-line elements, no footer --
a DIRECT line-by-line structural comparison against the real,
authoritative sample file `simplifed_PALM_import:export_format.txt`
(per explicit user direction), and the full metadata pass-through design:
fiducial rows in the output carry EVERY column verbatim from that same
fiducial's row in the LMD fiducial file (matched by identity/order,
except X,Y which come from the transform); target/ROI rows carry every
column verbatim from the LMD fiducial file's FIRST row, except Z
(averaged) and No (continues incrementing).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.core import Point
from lmd_fiducial_matching.parsers import (
    parse_palmrobo,
    extract_z_values,
    average_z_values,
    PalmroboRowMetadata,
    extract_row_metadata,
    build_target_metadata_rows,
)
from lmd_fiducial_matching.writer import write_palmrobo

REPO_ROOT = Path(__file__).parent.parent
REAL_SAMPLE_PATH = REPO_ROOT / "simplifed_PALM_import:export_format.txt"


def _sample_points() -> list[Point]:
    return [
        Point(name="m0_40X_cross_center", x=132289.3, y=45294.7, is_fiducial=True),
        Point(name="m1_40x_cross_center", x=137171.9, y=43767.2, is_fiducial=True),
        Point(name="ROI_0_center circle_40x", x=132175.5, y=49220.1, is_fiducial=False),
        Point(
            name="ROI_01_circle_center_40X", x=131259.0, y=49249.2, is_fiducial=False
        ),
    ]


def _sample_metadata() -> list[PalmroboRowMetadata]:
    # Parallel to _sample_points(): two "fiducial" metadata rows (as if
    # carried through verbatim from the LMD fiducial file) and two
    # "target" metadata rows (as if built via build_target_metadata_rows
    # from the LMD fiducial file's first row, with Z averaged and No
    # continuing to increment).
    fiducial_0 = PalmroboRowMetadata(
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
    fiducial_1 = fiducial_0._replace(no=15)
    target_0 = fiducial_0._replace(no=16, z=6608.0)
    target_1 = fiducial_0._replace(no=17, z=6608.0)
    return [fiducial_0, fiducial_1, target_0, target_1]


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------


def test_write_then_parse_round_trips_names_and_positions_exactly(tmp_path):
    points = _sample_points()
    metadata = _sample_metadata()
    out_path = tmp_path / "output.txt"

    write_palmrobo(points, metadata, out_path)
    reparsed = parse_palmrobo(out_path)

    assert len(reparsed) == len(points)
    for original, reparsed_point in zip(points, reparsed):
        assert reparsed_point.name == original.name
        assert reparsed_point.x == pytest.approx(original.x)
        assert reparsed_point.y == pytest.approx(original.y)


def test_write_then_parse_round_trips_full_metadata_exactly(tmp_path):
    points = _sample_points()
    metadata = _sample_metadata()
    out_path = tmp_path / "output_metadata.txt"

    write_palmrobo(points, metadata, out_path)
    reparsed_metadata = extract_row_metadata(out_path)

    assert len(reparsed_metadata) == len(metadata)
    for original, reparsed in zip(metadata, reparsed_metadata):
        assert reparsed.type == original.type
        assert reparsed.color == original.color
        assert reparsed.thickness == original.thickness
        assert reparsed.no == original.no
        assert reparsed.laser_function == original.laser_function
        assert reparsed.cutshot == original.cutshot
        assert reparsed.area == original.area
        assert reparsed.z == pytest.approx(original.z)
        assert reparsed.well == original.well
        assert reparsed.objective == original.objective


def test_write_palmrobo_handles_single_point(tmp_path):
    points = [Point(name="only_point", x=1.5, y=2.5, is_fiducial=True)]
    metadata = [_sample_metadata()[0]._replace(z=100.0)]
    out_path = tmp_path / "single.txt"

    write_palmrobo(points, metadata, out_path)
    reparsed = parse_palmrobo(out_path)
    reparsed_z = extract_z_values(out_path)

    assert len(reparsed) == 1
    assert reparsed[0].name == "only_point"
    assert reparsed[0].x == pytest.approx(1.5)
    assert reparsed[0].y == pytest.approx(2.5)
    assert reparsed_z == [pytest.approx(100.0)]


def test_write_palmrobo_handles_empty_point_list(tmp_path):
    out_path = tmp_path / "empty.txt"

    write_palmrobo([], [], out_path)
    reparsed = parse_palmrobo(out_path)

    assert reparsed == []


def test_write_palmrobo_preserves_names_with_special_characters(tmp_path):
    """Names containing spaces (e.g. 'ROI_0_center circle_40x', a real
    name from the authoritative sample) must round-trip exactly -- the
    Comment field is not further delimited beyond the tab-separation of
    the row itself.
    """
    points = [
        Point(name="ROI_0_center circle_40x", x=10.0, y=20.0, is_fiducial=False),
    ]
    metadata = [_sample_metadata()[0]._replace(z=50.0)]
    out_path = tmp_path / "special_chars.txt"

    write_palmrobo(points, metadata, out_path)
    reparsed = parse_palmrobo(out_path)

    assert reparsed[0].name == "ROI_0_center circle_40x"


# ---------------------------------------------------------------------------
# Required, parallel metadata argument (no silent defaults)
# ---------------------------------------------------------------------------


def test_write_palmrobo_raises_on_mismatched_points_and_metadata_length(tmp_path):
    """metadata must be the same length as points -- a mismatch is a
    caller bug and must raise loudly, not silently truncate/pad.
    """
    points = _sample_points()
    too_few_metadata = _sample_metadata()[:-1]
    out_path = tmp_path / "mismatched.txt"

    with pytest.raises(ValueError, match="(?i)length|mismatch"):
        write_palmrobo(points, too_few_metadata, out_path)


# ---------------------------------------------------------------------------
# Structural compliance with the corrected format spec (plan Section 1.5)
# ---------------------------------------------------------------------------


def test_write_palmrobo_produces_correct_header_block_and_column_row(tmp_path):
    points = _sample_points()
    metadata = _sample_metadata()
    out_path = tmp_path / "structure.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")

    assert lines[0] == "PALMRobo Elements"
    assert lines[1].startswith("Version:")
    assert lines[2].startswith("Date, Time :")
    assert lines[3] == ""
    assert lines[4] == "MICROMETER"
    assert lines[5] == "Elements :"
    assert lines[6] == ""
    assert lines[7] == (
        "Type\tColor\tThickness\tNo\tLaser function\tCutShot\tArea\tZ\tWell\t"
        "Objective\tComment\tCoordinates\t"
    )


def test_write_palmrobo_each_element_is_two_lines_separated_by_blank_line(tmp_path):
    points = _sample_points()
    metadata = _sample_metadata()
    out_path = tmp_path / "structure.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")

    body_lines = lines[8:]
    while body_lines and body_lines[-1].strip() == "":
        body_lines.pop()

    assert body_lines[0] == ""

    i = 1
    element_index = 0
    while i < len(body_lines):
        main_line = body_lines[i]
        fields = main_line.split("\t")
        m = metadata[element_index]
        assert fields[0] == m.type
        assert fields[1] == m.color
        assert fields[2] == m.thickness
        assert int(fields[3]) == m.no
        assert fields[4] == m.laser_function
        assert fields[5] == m.cutshot
        assert fields[6] == m.area
        assert float(fields[7]) == pytest.approx(m.z)
        assert fields[8] == m.well
        assert fields[9] == m.objective
        assert fields[10] == points[element_index].name
        coord_line = body_lines[i + 1]
        assert coord_line.startswith(".\t")
        x_str, y_str = coord_line.split("\t")[1].split(",")
        assert float(x_str) == pytest.approx(points[element_index].x)
        assert float(y_str) == pytest.approx(points[element_index].y)

        element_index += 1
        i += 2
        if i < len(body_lines):
            assert body_lines[i] == ""
            i += 1

    assert element_index == len(points)


def test_write_palmrobo_produces_no_footer_section(tmp_path):
    """Per Section 1.5, the real format has NO 'Summary for Colors :' /
    'Totals :' footer -- confirm neither string appears anywhere in the
    written output.
    """
    points = _sample_points()
    metadata = _sample_metadata()
    out_path = tmp_path / "no_footer.txt"

    write_palmrobo(points, metadata, out_path)
    text = out_path.read_text(encoding="utf-8")

    assert "Summary for Colors" not in text
    assert "Totals" not in text


def test_write_palmrobo_main_data_row_has_trailing_empty_coordinates_column(tmp_path):
    """The main-data row's Coordinates column is trailing and EMPTY -- the
    actual coordinate value lives on the following '.'-prefixed line, not
    on the main-data row itself (plan Section 1.5).
    """
    points = _sample_points()
    metadata = _sample_metadata()
    out_path = tmp_path / "trailing_empty.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")

    first_main_line = lines[9]
    fields = first_main_line.split("\t")
    assert fields[-1] == ""  # trailing empty Coordinates column
    assert len(fields) == 12  # 11 real columns + 1 trailing empty


# ---------------------------------------------------------------------------
# Numeric formatting: Z as a plain integer, X/Y with exactly one decimal
# place -- matching the real sample file's own number formatting exactly
# (per explicit user direction/correction).
# ---------------------------------------------------------------------------


def test_write_palmrobo_formats_z_as_a_plain_integer_no_decimal_point(tmp_path):
    """The real sample file's Z column is always a plain integer (e.g.
    '6612', never '6612.0') -- confirm the writer matches this exactly,
    even when given a non-integer-valued float Z (e.g. an averaged value
    like 6611.8, which must be ROUNDED to the nearest integer, not
    truncated or left as a decimal).
    """
    points = [Point(name="only_point", x=1.0, y=2.0, is_fiducial=True)]
    metadata = [_sample_metadata()[0]._replace(z=6611.8)]
    out_path = tmp_path / "z_integer.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")
    main_line = lines[9]
    z_field = main_line.split("\t")[7]

    assert z_field == "6612"  # rounded to nearest integer, no decimal point
    assert "." not in z_field


def test_write_palmrobo_formats_z_as_integer_for_exact_integer_input(tmp_path):
    points = [Point(name="only_point", x=1.0, y=2.0, is_fiducial=True)]
    metadata = [_sample_metadata()[0]._replace(z=6612.0)]
    out_path = tmp_path / "z_integer_exact.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")
    z_field = lines[9].split("\t")[7]

    assert z_field == "6612"


def test_write_palmrobo_formats_xy_with_exactly_one_decimal_place(tmp_path):
    """The real sample file's X,Y coordinates always have exactly one
    decimal place (e.g. '132289.3', never '132289.30000001' or
    '132289'). Confirm the writer formats transformed coordinates (which
    may come out of the affine-transform math with long floating-point
    tails) to exactly one decimal place.
    """
    points = [
        Point(name="only_point", x=132289.300000123, y=45294.699999, is_fiducial=True)
    ]
    metadata = [_sample_metadata()[0]._replace(z=100.0)]
    out_path = tmp_path / "xy_one_decimal.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")
    coord_line = lines[10]
    x_str, y_str = coord_line.split("\t")[1].split(",")

    assert x_str == "132289.3"
    assert y_str == "45294.7"


def test_write_palmrobo_formats_xy_one_decimal_even_for_whole_numbers(tmp_path):
    """A whole-number coordinate (e.g. exactly 100.0) must still be
    written with exactly one decimal place ('100.0'), not as a bare
    integer ('100'), to match the real format's consistent one-decimal
    convention.
    """
    points = [Point(name="only_point", x=100.0, y=200.0, is_fiducial=True)]
    metadata = [_sample_metadata()[0]._replace(z=100.0)]
    out_path = tmp_path / "xy_whole_number.txt"

    write_palmrobo(points, metadata, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")
    coord_line = lines[10]
    x_str, y_str = coord_line.split("\t")[1].split(",")

    assert x_str == "100.0"
    assert y_str == "200.0"


# ---------------------------------------------------------------------------
# Full metadata pass-through design: fiducial rows keep ALL their own real
# columns (verbatim from the LMD fiducial file); target/ROI rows copy ALL
# columns from the LMD fiducial file's FIRST row, except Z (averaged) and
# No (continues incrementing) -- see PROGRESS.md for the full design
# discussion.
# ---------------------------------------------------------------------------


def test_write_palmrobo_end_to_end_metadata_design_matches_real_world_scenario(
    tmp_path,
):
    """End-to-end scenario test exercising the REAL intended metadata
    pass-through design against the real sample file's own data:
      - the 5 fiducial rows in the output carry EVERY column verbatim
        from that same fiducial's row in the LMD fiducial file;
      - the target/ROI rows carry every column from the LMD fiducial
        file's FIRST row, except Z (averaged) and No (continues
        incrementing past the last fiducial's No).
    This test builds the metadata list the way the CLI orchestration
    (plan Section 2.7, not yet built) is expected to:
    extract_row_metadata for fiducial rows, build_target_metadata_rows
    for every target row.
    """
    lmd_fiducial_metadata = extract_row_metadata(REAL_SAMPLE_PATH)[:5]  # m0..m4
    lmd_fiducial_z_values = [m.z for m in lmd_fiducial_metadata]
    average_target_z = average_z_values(lmd_fiducial_z_values)
    last_fiducial_no = lmd_fiducial_metadata[-1].no

    target_metadata = build_target_metadata_rows(
        lmd_fiducial_metadata[0],
        count=2,
        average_z=average_target_z,
        starting_no=last_fiducial_no + 1,
    )

    # 5 "transformed" fiducials (X,Y values are irrelevant to this test --
    # using placeholder numbers, since this test is only about the
    # metadata pass-through design) + 2 targets.
    points = [
        Point(name="m0_40X_cross_center", x=1.0, y=1.0, is_fiducial=True),
        Point(name="m1_40x_cross_center", x=2.0, y=2.0, is_fiducial=True),
        Point(name="m2_40X_cross_center", x=3.0, y=3.0, is_fiducial=True),
        Point(name="m3_40X_cross_center", x=4.0, y=4.0, is_fiducial=True),
        Point(name="m4_40X_cross_center", x=5.0, y=5.0, is_fiducial=True),
        Point(name="ROI_0_center circle_40x", x=6.0, y=6.0, is_fiducial=False),
        Point(name="ROI_01_circle_center_40X", x=7.0, y=7.0, is_fiducial=False),
    ]
    metadata = lmd_fiducial_metadata + target_metadata

    out_path = tmp_path / "metadata_design_end_to_end.txt"
    write_palmrobo(points, metadata, out_path)

    written_metadata = extract_row_metadata(out_path)

    # Fiducial rows: each carries its OWN real individual metadata
    # verbatim (these fields are exact integers/strings in the real
    # sample, so round-trip exactly).
    for original, written in zip(lmd_fiducial_metadata, written_metadata[:5]):
        assert written.type == original.type
        assert written.objective == original.objective
        assert written.no == original.no
        assert written.z == pytest.approx(original.z)

    # Target rows: copy the FIRST fiducial's metadata verbatim, except Z
    # (the shared average, ROUNDED to the nearest integer by the writer)
    # and No (continuing to increment past the last fiducial's).
    first_fiducial = lmd_fiducial_metadata[0]
    for i, written in enumerate(written_metadata[5:]):
        assert written.type == first_fiducial.type
        assert written.color == first_fiducial.color
        assert written.thickness == first_fiducial.thickness
        assert written.laser_function == first_fiducial.laser_function
        assert written.cutshot == first_fiducial.cutshot
        assert written.area == first_fiducial.area
        assert written.well == first_fiducial.well
        assert written.objective == first_fiducial.objective
        assert written.z == pytest.approx(round(average_target_z))
        assert written.no == last_fiducial_no + 1 + i

    # Sanity: the average is NOT equal to any individual fiducial Z here
    # (the real sample's 5 fiducial Z values are not all identical: three
    # share 6612.0, but m3=6620.0 and m4=6603.0 differ), confirming this
    # test is actually exercising a real average, not a degenerate
    # all-equal case that would pass trivially either way.
    assert len(set(lmd_fiducial_z_values)) > 1


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------


def test_write_palmrobo_default_encoding_is_utf8(tmp_path):
    points = [Point(name="plain_ascii_name", x=1.0, y=2.0, is_fiducial=True)]
    metadata = [_sample_metadata()[0]._replace(z=10.0)]
    out_path = tmp_path / "utf8_default.txt"

    write_palmrobo(points, metadata, out_path)

    text = out_path.read_bytes().decode("utf-8")
    assert "plain_ascii_name" in text


def test_write_palmrobo_respects_explicit_encoding_argument(tmp_path):
    points = [Point(name="plain_name", x=1.0, y=2.0, is_fiducial=True)]
    metadata = [_sample_metadata()[0]._replace(z=10.0)]
    out_path = tmp_path / "cp1252_explicit.txt"

    write_palmrobo(points, metadata, out_path, encoding="cp1252")

    text = out_path.read_bytes().decode("cp1252")
    assert "plain_name" in text


# ---------------------------------------------------------------------------
# Direct structural comparison against the real, authoritative sample file
# ---------------------------------------------------------------------------


def test_write_palmrobo_matches_real_sample_file_structure_exactly(tmp_path):
    """Write the SAME 9 points (names + coordinates) AND the SAME real
    per-row metadata that appear in the real, authoritative sample file
    `simplifed_PALM_import:export_format.txt` (since this is now a FULL
    pass-through design, every column -- not just Z -- should match
    exactly), then compare the written output against that real file for
    every structurally-meaningful element: the literal first line, the
    column header row, every element's full row metadata, Comment (name)
    field, and coordinate line, and the overall
    two-line-element-plus-blank-line pattern.
    """
    real_text = REAL_SAMPLE_PATH.read_text(encoding="utf-8")
    real_lines = real_text.split("\n")

    real_points = parse_palmrobo(REAL_SAMPLE_PATH)
    real_metadata = extract_row_metadata(REAL_SAMPLE_PATH)

    out_path = tmp_path / "matches_real_sample.txt"
    write_palmrobo(real_points, real_metadata, out_path)
    written_lines = out_path.read_text(encoding="utf-8").split("\n")

    # 1. Literal first line matches exactly.
    assert written_lines[0] == real_lines[0] == "PALMRobo Elements"

    # 2. Column header row matches exactly.
    real_header_row_index = next(
        i for i, line in enumerate(real_lines) if line.startswith("Type\t")
    )
    written_header_row_index = next(
        i for i, line in enumerate(written_lines) if line.startswith("Type\t")
    )
    assert written_lines[written_header_row_index] == real_lines[real_header_row_index]

    # 3. Same number of elements, in the same order, with matching
    # Comment (name), full row metadata, and coordinate values -- a FULL
    # pass-through, not just Z, now that every real column is written
    # verbatim from real_metadata.
    reparsed_written = parse_palmrobo(out_path)
    reparsed_written_metadata = extract_row_metadata(out_path)
    assert len(reparsed_written) == len(real_points)
    for real_point, written_point in zip(real_points, reparsed_written):
        assert written_point.name == real_point.name
        assert written_point.x == pytest.approx(real_point.x)
        assert written_point.y == pytest.approx(real_point.y)
    assert len(reparsed_written_metadata) == len(real_metadata)
    for real_row, written_row in zip(real_metadata, reparsed_written_metadata):
        assert written_row.type == real_row.type
        assert written_row.color == real_row.color
        assert written_row.thickness == real_row.thickness
        assert written_row.no == real_row.no
        assert written_row.laser_function == real_row.laser_function
        assert written_row.cutshot == real_row.cutshot
        assert written_row.area == real_row.area
        assert written_row.z == pytest.approx(real_row.z)
        assert written_row.well == real_row.well
        assert written_row.objective == real_row.objective

    # 4. Same overall two-line-element-plus-blank-line body structure.
    real_body = real_lines[real_header_row_index + 1 :]
    written_body = written_lines[written_header_row_index + 1 :]

    def _count_elements_and_verify_pattern(body_lines):
        i = 0
        count = 0
        while i + 2 < len(body_lines):
            if body_lines[i].strip() != "":
                break
            main_line = body_lines[i + 1]
            coord_line = body_lines[i + 2]
            if main_line.strip() == "":
                break
            assert "\t" in main_line
            assert coord_line.startswith(".\t")
            count += 1
            i += 3
        return count

    assert _count_elements_and_verify_pattern(real_body) == len(real_points)
    assert _count_elements_and_verify_pattern(written_body) == len(real_points)

    # 5. No footer in either file.
    for text in (real_text, out_path.read_text(encoding="utf-8")):
        assert "Summary for Colors" not in text
        assert "Totals :" not in text
