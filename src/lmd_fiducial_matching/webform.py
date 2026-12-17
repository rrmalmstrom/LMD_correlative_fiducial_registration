"""Reading what the browser sent, and deciding what to run (item 16b/16c).

Pure functions with no server and no engine run, so every rule here is tested
instantly (tests/test_webform.py). The browser is trusted no more than a typed
command line: sizes are limited, names are never used as paths, and every
problem with the form is reported at once, in plain words.

Design notes:

- `parse_multipart` uses only Python's standard `email` package (no extra
  dependency to keep up to date).
- An uploaded file's name is kept EXACTLY as sent, but only for the barcode
  check and for display. It is never turned into a path. The tool saves each
  upload under a name it makes up itself (`safe_local_name`), so a name like
  "../../x" cannot write anywhere.
- `plan_run` makes the choice the operator described: an LMD fiducials file
  given -> Register; not given -> Preview. It adds no engine logic: it only
  collects and checks the typed values, then hands them to the existing
  `run_registration` / `run_preview_qc`.
"""

from __future__ import annotations

import math
from email.errors import MessageError
from email.parser import BytesParser
from email.policy import HTTP
from typing import NamedTuple

from lmd_fiducial_matching.parsers import INSTRUMENT_REGISTRY

# These are small text files (a handful of coordinates). Generous limits for
# that, far below anything that could exhaust memory.
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_FIELD_CHARS = 2000

# The three file slots on the form, and the file name the tool saves each one
# under (inside a private per-run folder). The names are the tool's own.
_LOCAL_NAMES = {
    "lmd_fiducials": "lmd_fiducials.txt",
    "instrument": "instrument.txt",
    "intended_fiducials": "intended_fiducials.txt",
}


class FormProblem(ValueError):
    """The form (or the request carrying it) cannot be used. The message is
    plain words for the operator, listing every problem found."""


class UploadedFile(NamedTuple):
    """One uploaded file: the name the browser reported (display and barcode
    check ONLY, never a path) and its bytes."""

    name: str
    content: bytes


class RunPlan(NamedTuple):
    """The checked, typed-in values of the form, ready to hand to the engine."""

    mode: str  # "register" or "preview"
    instrument_type: str
    target_radius: float
    barcode: str | None
    ignore_barcode: bool
    output_dir: str


def safe_local_name(slot: str) -> str:
    """The tool's own file name for the upload in `slot`. Only the three known
    slots are accepted, so nothing the browser sends can influence a path."""
    if slot not in _LOCAL_NAMES:
        raise FormProblem(f"Unknown file slot: {slot[:40]!r}.")
    return _LOCAL_NAMES[slot]


def parse_multipart(
    content_type: str, body: bytes
) -> tuple[dict[str, str], dict[str, UploadedFile]]:
    """Split a browser form submission into text fields and uploaded files.

    A file input left empty by the operator arrives with an empty file name;
    it is treated as "not given" (and left out of the result), which is how
    the optional LMD fiducials file works.
    """
    if len(body) > MAX_UPLOAD_BYTES:
        raise FormProblem(
            "The upload is larger than this tool accepts. These should be small "
            "text files; check that the right files were chosen."
        )
    if not content_type or not content_type.lower().startswith("multipart/form-data"):
        raise FormProblem("The request was not a form submission.")
    if "boundary=" not in content_type.lower() or content_type.rstrip().endswith(
        "boundary="
    ):
        raise FormProblem("The request was not a form submission (no boundary).")

    try:
        message = BytesParser(policy=HTTP).parsebytes(
            b"Content-Type: "
            + content_type.encode("latin-1", "replace")
            + b"\r\n\r\n"
            + body
        )
        parts = list(message.iter_parts()) if message.is_multipart() else []
    except (MessageError, ValueError, TypeError, UnicodeError) as error:
        raise FormProblem("The form could not be read.") from error
    if not parts and body.strip():
        raise FormProblem("The form could not be read.")

    fields: dict[str, str] = {}
    files: dict[str, UploadedFile] = {}
    for part in parts:
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename is None:
            if len(payload) > MAX_FIELD_CHARS * 4:
                raise FormProblem(f"The field '{name[:40]}' is far too long.")
            fields[name] = payload.decode("utf-8", errors="replace")
            continue
        if filename == "":
            continue  # no file chosen
        if len(payload) > MAX_FILE_BYTES:
            raise FormProblem(
                f"The file '{filename[:80]}' is too large for this tool "
                "(these should be small text files)."
            )
        files[name] = UploadedFile(name=filename, content=payload)
    return fields, files


def _clean(value: str | None) -> str:
    return (value or "").strip()


def plan_run(fields: dict[str, str], files: dict[str, UploadedFile]) -> RunPlan:
    """Check the form and decide what to run.

    Every problem found is reported together in ONE `FormProblem`, so the
    operator fixes the form once instead of one error per attempt. The
    engine's own checks (barcode in the file names, output folder usable,
    overwrite question, QC) still run afterwards; this only catches what is
    wrong with the form itself.
    """
    problems: list[str] = []

    for name, value in fields.items():
        if len(value) > MAX_FIELD_CHARS:
            raise FormProblem(f"The field '{name[:40]}' is far too long.")

    instrument_type = _clean(fields.get("instrument_type"))
    if instrument_type not in INSTRUMENT_REGISTRY:
        known = ", ".join(sorted(INSTRUMENT_REGISTRY))
        problems.append(f"Instrument type: choose one of: {known}.")

    radius_text = _clean(fields.get("target_radius"))
    target_radius = 0.0
    try:
        target_radius = float(radius_text)
        if not math.isfinite(target_radius) or target_radius <= 0:
            raise ValueError
    except ValueError:
        problems.append("Target radius: type a number greater than zero.")
    else:
        if target_radius == int(target_radius):
            target_radius = int(target_radius)

    has_lmd = "lmd_fiducials" in files
    mode = "register" if has_lmd else "preview"

    for slot, label in (
        ("instrument", "instrument file"),
        ("intended_fiducials", "intended fiducials file"),
    ):
        if slot not in files:
            problems.append(f"Choose the {label} (a file is needed here).")

    barcode_text = _clean(fields.get("barcode"))
    ignore = bool(_clean(fields.get("ignore_barcode")))
    barcode: str | None = barcode_text or None
    if ignore and barcode is not None:
        problems.append(
            "Barcode: either type the barcode or tick 'Ignore barcode check', not both."
        )
    elif mode == "register" and barcode is None and not ignore:
        problems.append(
            "Barcode: type the slide's barcode, or tick 'Ignore barcode check' "
            "to skip the check on purpose."
        )

    output_dir = _clean(fields.get("output_dir"))
    if not output_dir:
        problems.append("Output folder: type the folder the results should go in.")

    if problems:
        raise FormProblem("\n".join(problems))
    return RunPlan(
        mode=mode,
        instrument_type=instrument_type,
        target_radius=target_radius,
        barcode=barcode,
        ignore_barcode=ignore,
        output_dir=output_dir,
    )


def mode_banner(has_lmd_fiducials: bool) -> str:
    """The sentence stating what the run will do. The page shows exactly this
    text (it is also sent by the server, so the words live in Python)."""
    if has_lmd_fiducials:
        return (
            "Register mode: will check the registration and, if QC passes, "
            "write an LMD file."
        )
    return (
        "Preview mode: checks the fiducials against the intended pattern and "
        "writes a QC report only (no LMD file)."
    )
