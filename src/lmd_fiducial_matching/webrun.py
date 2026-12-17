"""One run at a time, in the background, for the browser page (items 16d, 19).

`RunManager` owns the single run of a started tool:

- `start(plan, files)` saves the uploads in a private temporary folder, then
  runs the engine in a background thread through `session.run_captured`, so
  the page can keep asking "what is on the screen now?" while the run goes on.
- `state()` is what the page shows: the text so far (exactly what the terminal
  would show, in order), the question being asked (if any), the status, and
  whether the form is locked.
- `answer(text)` is the operator's click on a question. A question blocks the
  run until it is answered. ONLY a clear "yes" is yes; anything else, blank or
  odd, is no, and an unanswered question is never turned into yes.
- `abandon()` ends a run that is waiting at a question (page closed) as a
  STOP, never as an assumed answer.

ONE RUN PER START (the operator's rule): after a SUCCESSFUL run the form is
LOCKED and `start` refuses until the tool is restarted. A run that failed or
was stopped leaves the form open so the operator can fix the input and retry.

How uploaded names are handled (safety): each upload goes into its OWN private
sub-folder. The file keeps the name the operator's file had ONLY if that is a
plain file name (no folder parts, no "..", no control characters, short
enough); otherwise the tool's own made-up name is used instead. The engine's
barcode check reads the file NAME, so keeping a plain original name is what
lets that check work unchanged, while a hostile name such as "../../x" can
never place a file anywhere but inside its private folder.

The engine is injected (`engine(plan, paths, ask)`) so tests run in
milliseconds with a fake; `real_engine` below is the one the page uses and
simply calls the existing `run_registration` / `run_preview_qc`.
"""

from __future__ import annotations

import io
import shutil
import tempfile
import threading
import traceback
from pathlib import Path
from typing import Callable

from lmd_fiducial_matching.core import OperatorStop
from lmd_fiducial_matching.session import run_captured
from lmd_fiducial_matching.webform import RunPlan, UploadedFile, safe_local_name

_RULE = "=" * 72

_MAX_NAME_CHARS = 120


def plain_file_name(uploaded_name: str) -> str | None:
    """The uploaded name if it is safe to use as a file name, else None.

    Safe means: not empty, short, no "/" or "\\", not "." or "..", no ".."
    anywhere, and no control characters. Anything else gets the tool's own
    name instead (and the barcode check will then fail clearly).
    """
    name = uploaded_name
    if not name or len(name) > _MAX_NAME_CHARS:
        return None
    if "/" in name or "\\" in name or ".." in name or name in (".", ".."):
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in name):
        return None
    if name != name.strip():
        return None
    return name


class _Abandoned(OperatorStop):
    """The page went away while a question was open: end the run as a stop."""

    def __init__(self) -> None:
        super().__init__("Stopped: the question was never answered.")


class AskFunction:
    """The `prompt_fn` handed to the engine. Calling it shows the question in
    the panel and blocks until the operator clicks."""

    def __init__(self, manager: "RunManager"):
        self._manager = manager

    def __call__(self, message: str) -> bool:
        return self._manager._ask(message)


class RunManager:
    def __init__(
        self,
        engine: Callable[[RunPlan, dict[str, Path], AskFunction], None],
    ) -> None:
        self._engine = engine
        self._lock = threading.Lock()
        self._buffer = io.StringIO()
        self._status = "idle"  # idle, running, asking, done, stopped
        self._exit_code: int | None = None
        self._locked = False
        self._question: str | None = None
        self._answer_ready = threading.Event()
        self._answer: bool | None = None
        self._abandon = False
        self._thread: threading.Thread | None = None

    # -- what the page reads -------------------------------------------------

    def state(self) -> dict:
        with self._lock:
            return {
                "status": self._status,
                "text": self._buffer.getvalue(),
                "question": self._question,
                "exit_code": self._exit_code,
                "locked": self._locked,
            }

    # -- what the page does --------------------------------------------------

    def start(self, plan: RunPlan, files: dict[str, UploadedFile]) -> None:
        with self._lock:
            if self._locked:
                raise RuntimeError(
                    "This run is finished. Use 'Restart for next slide' to "
                    "process another slide."
                )
            if self._status in ("running", "asking"):
                raise RuntimeError("A run is already going.")
            self._buffer = io.StringIO()
            self._status = "running"
            self._exit_code = None
            self._question = None
            self._answer = None
            self._abandon = False
            self._answer_ready.clear()
            buffer = self._buffer
        self._thread = threading.Thread(
            target=self._run, args=(plan, files, buffer), daemon=True
        )
        self._thread.start()

    def answer(self, text: str) -> None:
        with self._lock:
            if self._question is None:
                raise RuntimeError("There is no question waiting for an answer.")
            self._answer = (text or "").strip().lower() in ("y", "yes")
            self._question = None
            self._status = "running"
            self._buffer.write(f"{(text or '').strip()}\n\n")
        self._answer_ready.set()

    def abandon(self) -> None:
        """The page is gone: a waiting question ends the run as a stop."""
        with self._lock:
            self._abandon = True
        self._answer_ready.set()

    # -- inside the run thread -------------------------------------------------

    def _ask(self, message: str) -> bool:
        with self._lock:
            self._answer_ready.clear()
            self._answer = None
            self._question = message
            self._status = "asking"
            self._buffer.write(
                f"\n\n{_RULE}\n  QUESTION -- your answer is needed\n{_RULE}\n\n"
                f"{message}\n\n{_RULE}\n>>> Your answer (y/n): "
            )
        self._answer_ready.wait()
        with self._lock:
            if self._abandon or self._answer is None:
                self._question = None
                raise _Abandoned()
            return self._answer

    def _run(
        self, plan: RunPlan, files: dict[str, UploadedFile], buffer: io.StringIO
    ) -> None:
        folder = Path(tempfile.mkdtemp(prefix="lmd_run_"))
        try:
            paths: dict[str, Path] = {}
            for slot, upload in files.items():
                private = folder / slot  # slot names are the tool's own
                private.mkdir()
                name = plain_file_name(upload.name) or safe_local_name(slot)
                path = private / name
                path.write_bytes(upload.content)
                paths[slot] = path
            ask = AskFunction(self)
            try:
                result = run_captured(
                    lambda: self._engine(plan, paths, ask), buffer=buffer
                )
            except BaseException:
                # A genuine bug: show the traceback in the panel like a
                # terminal would, and leave the form open.
                with self._lock:
                    buffer.write("\n" + traceback.format_exc())
                    self._exit_code = 1
                    self._status = "stopped"
                    self._question = None
                return
            with self._lock:
                self._exit_code = result.exit_code
                self._question = None
                if result.exit_code == 0:
                    self._status = "done"
                    self._locked = True  # one run per start
                else:
                    self._status = "stopped"
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def real_engine(plan: RunPlan, paths: dict[str, Path], ask: AskFunction) -> None:
    """Run the existing engine for the checked form. No logic is added here:
    the choice (Register or Preview) was already made by `plan_run`, and every
    check, question and report comes from the same functions the command line
    uses. The barcode check sees each file's real name because `RunManager`
    kept plain original names (see the module docstring).
    """
    from lmd_fiducial_matching.cli import run_preview_qc, run_registration

    if plan.mode == "register":
        run_registration(
            lmd_fiducials_path=paths["lmd_fiducials"],
            instrument_path=paths["instrument"],
            instrument_type=plan.instrument_type,
            intended_fiducials_path=paths["intended_fiducials"],
            config_path=None,
            output_path=None,
            output_dir=plan.output_dir,
            target_radius=plan.target_radius,
            prompt_fn=ask,
            barcode=plan.barcode,
            ignore_barcode=plan.ignore_barcode,
        )
    else:
        run_preview_qc(
            instrument_path=paths["instrument"],
            instrument_type=plan.instrument_type,
            intended_fiducials_path=paths["intended_fiducials"],
            config_path=None,
            output_dir=plan.output_dir,
            target_radius=plan.target_radius,
            prompt_fn=ask,
            barcode=plan.barcode,
            ignore_barcode=plan.ignore_barcode,
        )
