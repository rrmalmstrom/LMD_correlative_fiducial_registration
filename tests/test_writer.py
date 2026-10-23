"""Tests for writer.py (plan Section 4.3, item 2.5 -- PALMRobo writer).

Covers: round-tripping a written file back through parse_palmrobo,
structural compliance with the corrected PALMRobo format spec (Section
1.5) -- header block, column header row, two-line elements, no footer --
and a DIRECT line-by-line structural comparison against the real,
authoritative sample file `simplifed_PALM_import:export_format.txt`
(per explicit user direction: the writer's output format must match that
real sample file, not just the plan's prose description of it).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lmd_fiducial_matching.core import Point
from lmd_fiducial_matching.parsers import parse_palmrobo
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


# ---------------------------------------------------------------------------
# Round-trip
# ---------------------------------------------------------------------------


def test_write_then_parse_round_trips_names_and_positions_exactly(tmp_path):
    points = _sample_points()
    out_path = tmp_path / "output.txt"

    write_palmrobo(points, out_path)
    reparsed = parse_palmrobo(out_path)

    assert len(reparsed) == len(points)
    for original, reparsed_point in zip(points, reparsed):
        assert reparsed_point.name == original.name
        assert reparsed_point.x == pytest.approx(original.x)
        assert reparsed_point.y == pytest.approx(original.y)


def test_write_palmrobo_handles_single_point(tmp_path):
    points = [Point(name="only_point", x=1.5, y=2.5, is_fiducial=True)]
    out_path = tmp_path / "single.txt"

    write_palmrobo(points, out_path)
    reparsed = parse_palmrobo(out_path)

    assert len(reparsed) == 1
    assert reparsed[0].name == "only_point"
    assert reparsed[0].x == pytest.approx(1.5)
    assert reparsed[0].y == pytest.approx(2.5)


def test_write_palmrobo_handles_empty_point_list(tmp_path):
    out_path = tmp_path / "empty.txt"

    write_palmrobo([], out_path)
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
    out_path = tmp_path / "special_chars.txt"

    write_palmrobo(points, out_path)
    reparsed = parse_palmrobo(out_path)

    assert reparsed[0].name == "ROI_0_center circle_40x"


# ---------------------------------------------------------------------------
# Structural compliance with the corrected format spec (plan Section 1.5)
# ---------------------------------------------------------------------------


def test_write_palmrobo_produces_correct_header_block_and_column_row(tmp_path):
    points = _sample_points()
    out_path = tmp_path / "structure.txt"

    write_palmrobo(points, out_path)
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
    out_path = tmp_path / "structure.txt"

    write_palmrobo(points, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")

    body_lines = lines[8:]
    # Strip fully-blank trailing lines for a clean element-by-element walk.
    while body_lines and body_lines[-1].strip() == "":
        body_lines.pop()

    # Body starts with a blank separator line before the first element,
    # mirroring the authoritative sample's structure (column header row,
    # then a blank line, then the first element's main-data line).
    assert body_lines[0] == ""

    i = 1
    element_index = 0
    while i < len(body_lines):
        main_line = body_lines[i]
        assert main_line.split("\t")[10] == points[element_index].name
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
    out_path = tmp_path / "no_footer.txt"

    write_palmrobo(points, out_path)
    text = out_path.read_text(encoding="utf-8")

    assert "Summary for Colors" not in text
    assert "Totals" not in text


def test_write_palmrobo_main_data_row_has_trailing_empty_coordinates_column(tmp_path):
    """The main-data row's Coordinates column is trailing and EMPTY -- the
    actual coordinate value lives on the following '.'-prefixed line, not
    on the main-data row itself (plan Section 1.5).
    """
    points = _sample_points()
    out_path = tmp_path / "trailing_empty.txt"

    write_palmrobo(points, out_path)
    lines = out_path.read_text(encoding="utf-8").split("\n")

    # First element's main-data line is immediately after the blank
    # separator line following the column header row (index 8 is blank,
    # index 9 is the first main-data line).
    first_main_line = lines[9]
    fields = first_main_line.split("\t")
    assert fields[-1] == ""  # trailing empty Coordinates column
    assert len(fields) == 12  # 11 real columns + 1 trailing empty


# ---------------------------------------------------------------------------
# Encoding
# ---------------------------------------------------------------------------


def test_write_palmrobo_default_encoding_is_utf8(tmp_path):
    points = [Point(name="plain_ascii_name", x=1.0, y=2.0, is_fiducial=True)]
    out_path = tmp_path / "utf8_default.txt"

    write_palmrobo(points, out_path)

    # Should be readable as UTF-8 without error.
    text = out_path.read_bytes().decode("utf-8")
    assert "plain_ascii_name" in text


def test_write_palmrobo_respects_explicit_encoding_argument(tmp_path):
    points = [Point(name="plain_name", x=1.0, y=2.0, is_fiducial=True)]
    out_path = tmp_path / "cp1252_explicit.txt"

    write_palmrobo(points, out_path, encoding="cp1252")

    text = out_path.read_bytes().decode("cp1252")
    assert "plain_name" in text


# ---------------------------------------------------------------------------
# Direct structural comparison against the real, authoritative sample file
# ---------------------------------------------------------------------------


def test_write_palmrobo_matches_real_sample_file_structure_exactly(tmp_path):
    """Write the SAME 9 points (names + coordinates) that appear in the
    real, authoritative sample file `simplifed_PALM_import:export_format.txt`,
    then compare the written output against that real file for every
    structurally-meaningful element: the literal first line, the column
    header row, every element's Comment (name) field and coordinate line,
    and the overall two-line-element-plus-blank-line pattern. Dummy/
    placeholder columns this tool has no real source data for (Thickness,
    Laser function, Objective, etc.) are intentionally NOT compared
    value-for-value against the real sample -- only the columns this tool
    actually controls (Comment, and the coordinate line) and the overall
    structural skeleton are asserted, per the user's explicit requirement
    that the writer's format match the real sample file.
    """
    real_text = REAL_SAMPLE_PATH.read_text(encoding="utf-8")
    real_lines = real_text.split("\n")

    # Extract the real sample's own (name, x, y) triples directly via the
    # already-verified real parser, so this test doesn't hardcode a
    # second, maintenance-prone copy of the sample's 9 points.
    real_points = parse_palmrobo(REAL_SAMPLE_PATH)

    out_path = tmp_path / "matches_real_sample.txt"
    write_palmrobo(real_points, out_path)
    written_lines = out_path.read_text(encoding="utf-8").split("\n")

    # 1. Literal first line matches exactly.
    assert written_lines[0] == real_lines[0] == "PALMRobo Elements"

    # 2. Column header row matches exactly (this row's exact content is
    # fully specified by the format spec, Section 1.5 -- not a dummy
    # value this tool invents).
    real_header_row_index = next(
        i for i, line in enumerate(real_lines) if line.startswith("Type\t")
    )
    written_header_row_index = next(
        i for i, line in enumerate(written_lines) if line.startswith("Type\t")
    )
    assert written_lines[written_header_row_index] == real_lines[real_header_row_index]

    # 3. Same number of elements, in the same order, with matching
    # Comment (name) fields and matching coordinate values -- re-parse
    # the written file and compare directly against the real points.
    reparsed_written = parse_palmrobo(out_path)
    assert len(reparsed_written) == len(real_points)
    for real_point, written_point in zip(real_points, reparsed_written):
        assert written_point.name == real_point.name
        assert written_point.x == pytest.approx(real_point.x)
        assert written_point.y == pytest.approx(real_point.y)

    # 4. Same overall two-line-element-plus-blank-line body structure:
    # every element in the real file is a (blank, main-data, coordinate)
    # triple, and the written file follows the identical pattern.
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
