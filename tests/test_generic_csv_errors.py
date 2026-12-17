"""A file that does not fit the chosen instrument type must stop with ONE plain
sentence, not a Python error name (KeyError: 'name'). Found when the page was
tried with a PALMRobo file and the type left on generic_csv.
"""

from pathlib import Path

import pytest

from lmd_fiducial_matching.core import OperatorStop
from lmd_fiducial_matching.parsers import parse_generic_csv, select_parser
from lmd_fiducial_matching.session import run_captured, stop_message

_D3 = (
    Path(__file__).resolve().parent.parent
    / "test_input_files"
    / "refiducialcoordinates_3"
)


def _csv(tmp_path, text, name="scope.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_palmrobo_file_read_as_generic_csv_gives_a_plain_sentence():
    with pytest.raises(ValueError) as caught:
        parse_generic_csv(_D3 / "20261211_ROI_marks.txt")
    message = str(caught.value)
    assert "generic_csv" in message and "name" in message
    assert "Instrument type" in message
    assert "KeyError" not in message


@pytest.mark.parametrize(
    "text, missing",
    [
        ("name,x\nA,1\n", "y"),
        ("x,y\n1,2\n", "name"),
        ("id,east,north\nA,1,2\n", "name"),
    ],
)
def test_a_missing_column_is_named(tmp_path, text, missing):
    with pytest.raises(ValueError) as caught:
        parse_generic_csv(_csv(tmp_path, text))
    assert f"'{missing}'" in str(caught.value)


def test_a_non_number_names_the_line_and_the_column(tmp_path):
    with pytest.raises(ValueError) as caught:
        parse_generic_csv(_csv(tmp_path, "name,x,y\nA,1,2\nB,abc,4\n"))
    message = str(caught.value)
    assert "line 3" in message and "'x'" in message and "abc" in message


def test_a_row_with_a_missing_value_names_the_line(tmp_path):
    with pytest.raises(ValueError) as caught:
        parse_generic_csv(_csv(tmp_path, "name,x,y\nA,1,2\nB,3\n"))
    assert "line 3" in str(caught.value)


def test_an_empty_file_is_a_plain_error(tmp_path):
    with pytest.raises(ValueError, match="empty|no header|no rows"):
        parse_generic_csv(_csv(tmp_path, ""))


def test_a_good_file_still_reads(tmp_path):
    points = parse_generic_csv(_csv(tmp_path, "name,x,y\nA,1,2\nB,3.5,4\n"))
    assert [(p.name, p.x, p.y) for p in points] == [("A", 1.0, 2.0), ("B", 3.5, 4.0)]


def test_the_page_and_command_line_show_it_as_a_short_stopped_message():
    """Same text on both: run_captured turns the file problem into 'Stopped: ...'
    and exit code 1, with no traceback."""

    def body():
        select_parser("generic_csv", _D3 / "20261211_ROI_marks.txt")

    out = run_captured(body)
    assert out.exit_code == 1
    assert "Stopped:" in out.text
    assert "Traceback" not in out.text and "KeyError" not in out.text


def test_stop_message_recognises_the_file_problem():
    from lmd_fiducial_matching.parsers import InstrumentFileProblem

    message, code = stop_message(InstrumentFileProblem("the file is wrong"))
    assert message == "Stopped: the file is wrong" and code == 1


def test_an_instrument_file_problem_is_still_a_value_error():
    from lmd_fiducial_matching.parsers import InstrumentFileProblem

    assert issubclass(InstrumentFileProblem, ValueError)
