"""Running the tool without a terminal (engine/interface split, item 7).

The command line gets three things for free from Python's terminal handling,
and a browser interface gets none of them:

1. Everything the tool shows -- `print` to stdout, messages to stderr, and
   warnings sent through the `logging` system -- appears in one stream, in the
   order it happened.
2. When a run ends early on purpose (the operator answered "no", a QC check
   failed, Ctrl-C, a missing file) the command line prints ONE short message and
   calls `sys.exit`.
3. Nothing outlives the process.

This module provides the same behaviour as plain values so that any interface
can reuse it:

- `stop_message(exception)` is the single place that decides what each expected
  way of ending early SAYS and which exit code it carries. The command line
  prints the text and exits; a browser shows the same text and keeps running.
  Keeping the wording in one function is what guarantees the two interfaces
  show identical text (QUICKSTART.txt and README.md describe it).
- `run_captured(body)` runs a body function, captures stdout, stderr and
  logging into one ordered text, and returns it with an exit code. It NEVER
  calls `sys.exit`.

An unexpected exception (a genuine bug) is deliberately NOT converted into a
friendly message: `stop_message` returns None for it and `run_captured` lets it
propagate with its full traceback, exactly as on the command line.

Functional style, as everywhere in this project: `RunOutput` is a NamedTuple
with no methods and the behaviour lives in free functions.
"""

from __future__ import annotations

import contextlib
import io
import logging
from typing import Callable, NamedTuple

from lmd_fiducial_matching.core import (
    BarcodeProblem,
    OperatorStop,
    OutputFolderProblem,
)
from lmd_fiducial_matching.parsers import InstrumentFileProblem


class QCFailed(RuntimeError):
    """Raised by run_registration when a blocking QC check fails. A
    RuntimeError subclass (existing callers/tests keep working); the entry
    points turn it into a short message, since the full reason is already in
    the printed QC report.

    It lives here (not in cli.py) so this module never has to import cli.py,
    which itself imports this module. cli.py re-exports it, so
    `from lmd_fiducial_matching.cli import QCFailed` still works.
    """


class RunOutput(NamedTuple):
    """What a captured run produced: all the text the terminal would have shown
    (stdout, stderr and logging, in order) and the exit code the command line
    would have ended with (0 = finished normally)."""

    text: str
    exit_code: int


def stop_message(exception: BaseException) -> tuple[str, int] | None:
    """Return `(message, exit_code)` for an EXPECTED way a run ends early, or
    None if the exception is not one of them.

    The expected endings are the operator answering "no" (a deliberate stop),
    a blocking QC check failing (the QC report already explains why), Ctrl-C,
    input that is closed when a question is asked, and a missing input file.
    Anything else is a genuine problem, so None is returned and the caller must
    let it propagate with its full traceback.

    The order of the checks matters: OperatorStop and QCFailed are RuntimeError
    subclasses, but an ordinary RuntimeError is NOT an expected ending.
    """
    if isinstance(exception, OperatorStop):
        return (
            f"{exception.message}\nNo LMD file was written. Nothing else to do.",
            1,
        )
    if isinstance(exception, QCFailed):
        return (
            "Stopped: QC failed, so no LMD file was written.\n"
            "The QC report above (and the *_qc_report.md file next to your "
            "output) says which check failed and why.",
            1,
        )
    if isinstance(
        exception, (BarcodeProblem, OutputFolderProblem, InstrumentFileProblem)
    ):
        return (f"Stopped: {exception}", 1)
    if isinstance(exception, KeyboardInterrupt):
        return ("Stopped: cancelled with Ctrl-C. No LMD file was written.", 130)
    if isinstance(exception, EOFError):
        return (
            "Stopped: the tool asked a question but there was no way to "
            "answer it (input is closed). Run it from an interactive "
            "terminal.\nNo LMD file was written.",
            1,
        )
    if isinstance(exception, FileNotFoundError):
        name = exception.filename if exception.filename else exception
        return (
            f"Stopped: could not find the file '{name}'.\n"
            "Check the spelling of the path. Relative paths are looked up in "
            "the folder your terminal is currently in (type pwd to see it).",
            1,
        )
    return None


class _OrderedTextHandler(logging.Handler):
    """Write each log record into the SAME buffer stdout and stderr go to, so
    a warning appears exactly where it happened relative to the other output.
    Format is the bare message, like the command line's own last-resort
    logging output.
    """

    def __init__(self, buffer: io.StringIO) -> None:
        super().__init__(level=logging.WARNING)
        self._buffer = buffer

    def emit(self, record: logging.LogRecord) -> None:
        self._buffer.write(self.format(record) + "\n")


def run_captured(
    body: Callable[[], None], buffer: io.StringIO | None = None
) -> RunOutput:
    """Run `body()` and return everything it showed, plus an exit code.

    stdout and stderr are redirected into ONE buffer (so their relative order
    is preserved) and a temporary logging handler writes warnings into that
    same buffer. Everything is restored afterwards, even if `body` raises.

    An expected early ending (see `stop_message`) is appended to the text as
    its short message and reflected in `exit_code`; the process is never
    terminated. An unexpected exception propagates unchanged.

    `buffer` (optional): a StringIO the caller already holds. The text then
    appears in it AS IT HAPPENS, so a browser page can show a run's output
    while the run is still going (and while it waits at a question), instead
    of only at the end.
    """
    if buffer is None:
        buffer = io.StringIO()
    root = logging.getLogger()
    handler = _OrderedTextHandler(buffer)
    previous_level = root.level
    # The root logger's default level (WARNING) already lets warnings through,
    # but never raise it: a caller may have lowered it on purpose.
    root.addHandler(handler)
    exit_code = 0
    try:
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            try:
                body()
            except (
                OperatorStop,
                QCFailed,
                BarcodeProblem,
                OutputFolderProblem,
                InstrumentFileProblem,
                KeyboardInterrupt,
                EOFError,
                FileNotFoundError,
            ) as ended_early:
                stopped = stop_message(ended_early)
                # stop_message recognises every type caught above.
                assert stopped is not None
                message, exit_code = stopped
                buffer.write(f"\n{message}\n")
    finally:
        root.removeHandler(handler)
        root.setLevel(previous_level)
    return RunOutput(text=buffer.getvalue(), exit_code=exit_code)
