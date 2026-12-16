"""Tests for session.py: running the tool WITHOUT a terminal.

The browser interface (a later item) needs three things the command line gets
for free from Python's terminal handling:
  1. every line the tool would show -- stdout, stderr AND logged warnings --
     captured in the order it happened;
  2. the short "Stopped: ..." message for each expected way a run ends early,
     returned as text instead of printed-then-sys.exit;
  3. no process termination: a stop must come back as a value, never as
     SystemExit, because the browser program must keep running.

The wording of every stop message is part of the command-line behaviour
already documented in QUICKSTART.txt, so these tests pin it exactly.
"""

from __future__ import annotations

import logging
import sys

import pytest

from lmd_fiducial_matching.cli import QCFailed
from lmd_fiducial_matching.core import BarcodeProblem, OperatorStop
from lmd_fiducial_matching.session import RunOutput, run_captured, stop_message

# ---------------------------------------------------------------------------
# stop_message: the pure mapping from "how the run ended" to (text, exit code)
# ---------------------------------------------------------------------------


def test_stop_message_operator_stop_uses_the_stop_text_and_exit_code_1():
    result = stop_message(OperatorStop("Stopped: you chose not to proceed."))
    assert result == (
        "Stopped: you chose not to proceed.\n"
        "No LMD file was written. Nothing else to do.",
        1,
    )


def test_stop_message_qc_failed():
    text, code = stop_message(QCFailed("long reason"))
    assert code == 1
    assert text.startswith("Stopped: QC failed, so no LMD file was written.")
    assert "_qc_report.md" in text
    # the long reason is already in the printed QC report, not repeated here
    assert "long reason" not in text


def test_stop_message_ctrl_c_uses_exit_code_130():
    text, code = stop_message(KeyboardInterrupt())
    assert code == 130
    assert text == "Stopped: cancelled with Ctrl-C. No LMD file was written."


def test_stop_message_closed_input():
    text, code = stop_message(EOFError())
    assert code == 1
    assert "no way to answer it" in text
    assert text.endswith("No LMD file was written.")


def test_stop_message_missing_file_names_the_file():
    text, code = stop_message(FileNotFoundError(2, "No such file", "/x/no_such.txt"))
    assert code == 1
    assert "could not find the file '/x/no_such.txt'" in text


def test_stop_message_missing_file_without_a_filename_still_works():
    text, code = stop_message(FileNotFoundError("plain message"))
    assert code == 1
    assert "could not find the file" in text


def test_stop_message_barcode_problem_is_short_and_has_no_traceback_wording():
    problem = BarcodeProblem(
        "Barcode check failed: the barcode 'X' is not in the file name of:\n"
        "  - instrument: file name 'a.txt'\n"
        "These files may belong to a different slide. Nothing was done."
    )
    text, code = stop_message(problem)
    assert code == 1
    assert text.startswith("Stopped: Barcode check failed")
    assert "'a.txt'" in text
    assert text.endswith("Nothing was done.")
    assert "Traceback" not in text


def test_barcode_problem_is_still_a_value_error():
    """Existing callers and tests that expect ValueError keep working."""
    assert issubclass(BarcodeProblem, ValueError)


def test_run_captured_turns_a_barcode_problem_into_text_and_exit_code_1():
    def body():
        raise BarcodeProblem("Barcode: a barcode is required.")

    out = run_captured(body)
    assert out.exit_code == 1
    assert "Stopped: Barcode: a barcode is required." in out.text


@pytest.mark.parametrize(
    "unexpected",
    [ValueError("bug"), RuntimeError("bug"), KeyError("k"), ZeroDivisionError()],
)
def test_stop_message_returns_none_for_unexpected_errors(unexpected):
    """Adversarial: a genuine bug must NOT be turned into a friendly message.
    None tells the caller to let it propagate with its full traceback."""
    assert stop_message(unexpected) is None


def test_stop_message_plain_runtime_error_is_not_mistaken_for_a_stop():
    """OperatorStop and QCFailed are RuntimeError subclasses; an ordinary
    RuntimeError must still count as unexpected."""
    assert stop_message(RuntimeError("something broke")) is None


# ---------------------------------------------------------------------------
# run_captured
# ---------------------------------------------------------------------------


def test_run_captured_returns_stdout_text_and_exit_code_0():
    def body():
        print("hello")

    out = run_captured(body)
    assert out == RunOutput(text="hello\n", exit_code=0)


def test_run_captured_keeps_stdout_stderr_and_logging_in_the_order_they_happened():
    def body():
        print("first (stdout)")
        print("second (stderr)", file=sys.stderr)
        logging.getLogger("lmd_fiducial_matching.parsers").warning("third (log)")
        print("fourth (stdout)")

    out = run_captured(body)
    lines = out.text.splitlines()
    assert lines[0] == "first (stdout)"
    assert lines[1] == "second (stderr)"
    assert "third (log)" in lines[2]
    assert lines[3] == "fourth (stdout)"
    assert out.exit_code == 0


def test_run_captured_turns_a_stop_into_text_and_a_code_without_exiting():
    def body():
        print("working...")
        raise OperatorStop("Stopped: you chose not to proceed.")

    out = run_captured(body)  # must NOT raise SystemExit
    assert out.exit_code == 1
    assert out.text.startswith("working...\n")
    assert "Stopped: you chose not to proceed." in out.text
    assert "No LMD file was written" in out.text


def test_run_captured_ctrl_c_gives_130():
    def body():
        raise KeyboardInterrupt

    out = run_captured(body)
    assert out.exit_code == 130
    assert "Ctrl-C" in out.text


def test_run_captured_lets_unexpected_errors_propagate_with_their_traceback():
    """Adversarial: a real bug must not be swallowed into a tidy message."""

    def body():
        raise ValueError("real bug")

    with pytest.raises(ValueError, match="real bug"):
        run_captured(body)


def test_run_captured_restores_stdout_stderr_and_logging_after_a_normal_run(capsys):
    root = logging.getLogger()
    handlers_before = list(root.handlers)
    out_before, err_before = sys.stdout, sys.stderr

    run_captured(lambda: print("inside"))

    assert sys.stdout is out_before and sys.stderr is err_before
    assert root.handlers == handlers_before
    print("after")
    assert capsys.readouterr().out == "after\n"


def test_run_captured_restores_everything_even_when_the_body_raises():
    root = logging.getLogger()
    handlers_before = list(root.handlers)
    out_before, err_before = sys.stdout, sys.stderr

    def body():
        raise ValueError("boom")

    with pytest.raises(ValueError):
        run_captured(body)

    assert sys.stdout is out_before and sys.stderr is err_before
    assert root.handlers == handlers_before


def test_run_captured_keeps_non_ascii_text_intact():
    """The QC report contains a micro sign; capture must not mangle it."""
    out = run_captured(lambda: print("Residual: 0.6 \u00b5m"))
    assert "0.6 \u00b5m" in out.text


def test_run_captured_two_runs_do_not_share_output():
    first = run_captured(lambda: print("one"))
    second = run_captured(lambda: print("two"))
    assert first.text == "one\n"
    assert second.text == "two\n"


def test_run_captured_a_warning_logged_outside_a_run_is_not_captured():
    run_captured(lambda: None)
    logging.getLogger("lmd_fiducial_matching.parsers").warning("late")
    second = run_captured(lambda: print("x"))
    assert "late" not in second.text
