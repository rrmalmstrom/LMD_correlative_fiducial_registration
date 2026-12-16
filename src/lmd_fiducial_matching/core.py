"""Format-independent core: point representation, fiducial matching,
affine fitting, residuals, leave-one-out cross-validation, correspondence
resolution, and transform persistence.

This module never depends on any specific instrument file format. See
plans/LMD_fiducial_matching_development_plan.md Section 4.2 (Phase 1) for
the full design.

Coding style: data containers are `typing.NamedTuple`s with no methods;
all behavior lives in free (module-level) functions. No mutation of
inputs. See the plan's Section 2.4 for the rationale.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import yaml
from skimage.transform import AffineTransform

# ---------------------------------------------------------------------------
# Deliberate stops
# ---------------------------------------------------------------------------


class OperatorStop(RuntimeError):
    """The operator answered "no" to a question, so the run ends on purpose.

    This is NOT a failure or a crash: nothing went wrong. It is a
    RuntimeError subclass so existing `except RuntimeError` callers and
    tests keep working, but the command-line entry points catch it
    specifically and end with one short, friendly line instead of a Python
    traceback. `str(exc)` is that short line; `detail` carries the longer
    explanation for logs and tests.
    """

    def __init__(self, message: str, detail: str = ""):
        super().__init__(f"{message} {detail}".strip())
        self.message = message
        self.detail = detail


class OutputFolderProblem(ValueError):
    """The output folder the operator typed cannot be used (empty, a file,
    cannot be created, cannot be written to, odd characters).

    Still a ValueError, so existing callers keep working; the entry points turn
    it into one short "Stopped: ..." message instead of a traceback."""


MAX_OUTPUT_FOLDER_LENGTH = 1024


def prepare_output_folder(typed) -> Path:
    """Check the output folder the operator typed, create it if missing, and
    return its full absolute path. Raises OutputFolderProblem, with a message
    that names the path, for anything that cannot work.

    This is outside input, so it is checked at the very START of a run before
    any other work: it must be text; not empty; free of control characters
    (NUL, line breaks); not absurdly long; a leading "~" means the home folder;
    a relative path is made absolute from the current folder (the caller prints
    the result so the operator sees where files will go); an existing FILE is
    refused; a missing folder is created with its parents. Finally a small
    probe file with a unique name is written and removed, which proves the
    folder is really writable (a read-only folder fails here, before the long
    calculation, not after). Existing files in the folder are never touched.
    """
    import os
    import tempfile

    if isinstance(typed, Path):
        # Program code (and the tests) may pass a ready-made Path; treat it
        # exactly like the same text typed by an operator.
        typed = str(typed)
    if not isinstance(typed, str):
        raise OutputFolderProblem(
            f"Output folder must be text, but got {type(typed).__name__} ({typed!r})."
        )
    text = typed.strip()
    if not text:
        raise OutputFolderProblem(
            "Output folder is empty. Type the folder where the results should go."
        )
    if len(text) > MAX_OUTPUT_FOLDER_LENGTH:
        raise OutputFolderProblem(
            f"Output folder path is too long ({len(text)} characters; the limit "
            f"is {MAX_OUTPUT_FOLDER_LENGTH})."
        )
    bad = sorted({ch for ch in text if ord(ch) < 32 or ord(ch) == 127})
    if bad:
        shown = " ".join(f"U+{ord(ch):04X}" for ch in bad)
        raise OutputFolderProblem(
            f"Output folder contains a character that is not allowed ({shown}). "
            "Check what was typed or pasted."
        )

    path = Path(os.path.expanduser(text)).resolve()

    if path.exists() and not path.is_dir():
        raise OutputFolderProblem(
            f"Output folder '{path}' is a file, not a folder. Choose a folder."
        )
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise OutputFolderProblem(
            f"Could not create the output folder '{path}': {error.strerror or error}."
        ) from error

    try:
        handle, probe_name = tempfile.mkstemp(prefix=".lmd_write_test_", dir=str(path))
        os.close(handle)
        os.remove(probe_name)
    except OSError as error:
        raise OutputFolderProblem(
            f"Cannot write to the output folder '{path}': "
            f"{error.strerror or error}. Choose a folder you can write to."
        ) from error
    return path


class OutputNames(NamedTuple):
    """The three output file paths for one run. `lmd_file` is None in preview
    mode, which never writes an LMD import file."""

    lmd_file: Path | None
    report: Path
    plots: Path


def output_names(folder, barcode: str | None, mode: str) -> OutputNames:
    """Choose the output file names for a run, from the slide barcode.

    The page gives the tool an output FOLDER, so the tool picks the names. With
    a barcode every name starts with `BARCODE_`; without one (the barcode check
    was deliberately ignored) the fixed names are used, so a rerun in the same
    folder replaces the earlier result (the overwrite question, item 14,
    guards that). `mode` is "register" (LMD file, report, plots) or "preview"
    (report and plots only).

    The barcode is checked with `check_barcode_is_safe` FIRST, because it
    becomes part of a path: a barcode like "../x" must never be able to change
    where a file is written. Every returned path is directly inside `folder`.
    """
    if mode not in ("register", "preview"):
        raise ValueError(
            f"output_names: mode must be 'register' or 'preview', got {mode!r}."
        )
    folder = Path(folder)
    prefix = "" if barcode is None else f"{check_barcode_is_safe(barcode)}_"
    if mode == "register":
        stem = f"{prefix}lmd_targets"
        return OutputNames(
            lmd_file=folder / f"{stem}.txt",
            report=folder / f"{stem}_qc_report.md",
            plots=folder / f"{stem}_plots.pdf",
        )
    return OutputNames(
        lmd_file=None,
        report=folder / f"{prefix}preview_qc_report.md",
        plots=folder / f"{prefix}preview_plots.pdf",
    )


def existing_outputs(names: OutputNames) -> list[Path]:
    """The output paths from `names` that already exist (a file, or anything
    else sitting at that name). An empty list means nothing from an earlier run
    is in the way. Only the names this run would write are looked at; files of
    other barcodes and unrelated files are never part of the answer.
    """
    candidates = [names.lmd_file, names.report, names.plots]
    return [p for p in candidates if p is not None and (p.exists() or p.is_symlink())]


def confirm_overwrite(names: OutputNames, prompt_fn) -> None:
    """Ask before replacing the results of an earlier run; delete them on yes.

    If nothing exists at the output names, nothing is asked. Otherwise ONE
    question lists the files. Only an explicit yes continues, and at that point
    the old files are DELETED, so a new FAIL report can never sit next to an old
    PASS LMD file. A no (or a blank answer, which the prompt turns into no)
    raises OperatorStop and nothing is touched. There is no default and no
    skipping: without a `prompt_fn` this is an error. Something that is not a
    plain file (a folder) is never deleted: the run stops instead.
    """
    present = existing_outputs(names)
    if not present:
        return
    if prompt_fn is None:
        raise ValueError(
            "confirm_overwrite needs to ask the operator before replacing "
            "earlier results, but no prompt_fn was provided."
        )
    not_files = [p for p in present if not (p.is_file() or p.is_symlink())]
    if not_files:
        raise OperatorStop(
            "Stopped: "
            + ", ".join(f"'{p}'" for p in not_files)
            + " is a folder, not a file from an earlier run, so it will not be "
            "replaced or deleted. Choose another output folder.",
        )
    listing = "\n".join(f"  - {p.name}" for p in present)
    folder = present[0].parent
    confirmed = prompt_fn(
        f"Results from an earlier run already exist in {folder}:\n{listing}\n"
        "Overwrite them? The old files will be deleted. [y/N]"
    )
    if not confirmed:
        raise OperatorStop(
            "Stopped: you chose not to overwrite the earlier results. "
            "Nothing was changed.",
        )
    for path in present:
        path.unlink()


class BarcodeProblem(ValueError):
    """The barcode is missing, unsafe, contradictory, or not in a file name.

    Still a ValueError, so existing callers and tests keep working, but the
    command-line entry points catch it specifically and end with one short,
    plain "Stopped: ..." message instead of a Python traceback. `str(exc)` is
    that message.
    """


# ---------------------------------------------------------------------------
# Barcode check (plan Section 1.2.4, barcode part)
# ---------------------------------------------------------------------------

# Letters, digits, underscore, hyphen and dot only. The barcode will become part
# of output file names, so anything that could change where a file is written
# (slashes, "..") or that file systems treat specially is refused up front.
_SAFE_BARCODE_CHARACTERS = frozenset(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-."
)
MAX_BARCODE_LENGTH = 64


def check_barcode_is_safe(barcode) -> str:
    """Return the barcode trimmed of surrounding spaces, or raise ValueError.

    The barcode is typed or scanned by the operator and is later used inside
    output file names, so it is checked like any outside input: it must be
    text, non-empty, at most 64 characters, made only of letters, digits, `_`,
    `-` and `.`, must not start with `.` or `-` (hidden files, options), and
    must not contain `..` (folder traversal). Slashes, spaces, tabs, line
    breaks, control characters, accents and wildcards are therefore all
    refused, with one message that names the barcode problem.
    """
    if not isinstance(barcode, str):
        raise BarcodeProblem(
            f"Barcode must be text, but got {type(barcode).__name__} ({barcode!r})."
        )
    trimmed = barcode.strip()
    if not trimmed:
        raise BarcodeProblem("Barcode is empty. Type or scan the slide's barcode.")
    if len(trimmed) > MAX_BARCODE_LENGTH:
        raise BarcodeProblem(
            f"Barcode is too long ({len(trimmed)} characters; the limit is "
            f"{MAX_BARCODE_LENGTH})."
        )
    bad = sorted({ch for ch in trimmed if ch not in _SAFE_BARCODE_CHARACTERS})
    if bad:
        shown = " ".join(repr(ch) for ch in bad)
        raise BarcodeProblem(
            f"Barcode {trimmed!r} contains character(s) that are not allowed: "
            f"{shown}. Use only letters, digits, '_', '-' and '.'."
        )
    if trimmed.startswith((".", "-")):
        raise BarcodeProblem(f"Barcode {trimmed!r} must not start with '.' or '-'.")
    if ".." in trimmed:
        raise BarcodeProblem(f"Barcode {trimmed!r} must not contain '..'.")
    return trimmed


def check_barcode_in_filenames(barcode: str, files: dict[str, str]) -> None:
    """Stop (ValueError) unless `barcode` is in the FILE NAME of every file.

    `files` maps a plain-language role ("LMD fiducials", "instrument") to the
    path the operator gave. Only the file name counts, never the folder, and
    the match is exact and case-sensitive. EVERY file missing the barcode is
    listed, so the operator can fix all of them at once. An empty `files` is an
    error, not a pass: "nothing to check" must never look like success. The
    barcode itself is checked for safety first.
    """
    barcode = check_barcode_is_safe(barcode)
    if not files:
        raise BarcodeProblem("Barcode check was asked to check no files at all.")
    missing = []
    for role, path in files.items():
        name = Path(str(path)).name
        if barcode not in name:
            missing.append(f"  - {role}: file name '{name}'")
    if missing:
        raise BarcodeProblem(
            f"Barcode check failed: the barcode '{barcode}' is not in the file "
            "name of:\n"
            + "\n".join(missing)
            + "\nThese files may belong to a different slide. Nothing was done."
        )


# ---------------------------------------------------------------------------
# 1.1 Core data types
# ---------------------------------------------------------------------------


class Point(NamedTuple):
    """A single named 2D point: a fiducial or a target/object of interest."""

    name: str
    x: float
    y: float
    is_fiducial: bool


def make_point_set(points: list[Point]) -> list[Point]:
    """Validate a list of Points and return it unchanged if valid.

    Enforces two invariants, both hard failures (fail-loudly philosophy):
      - every point's name is unique across the list
      - no point's name is empty or whitespace-only

    Both checks run over the *entire* list (not split by fiducial/target),
    since this is the shared validation entry point used by the CLI
    orchestration immediately after parsing an instrument file (Section
    2.7/2.9 of the plan) -- catching duplicate or missing labels across
    fiducials and targets alike, as early as possible.
    """
    empty_name_points = [p for p in points if p.name.strip() == ""]
    if empty_name_points:
        raise ValueError(
            "Point set contains empty or whitespace-only name(s) at "
            f"{len(empty_name_points)} position(s): "
            f"{[points.index(p) for p in empty_name_points]}"
        )

    seen: dict[str, int] = {}
    duplicates: set[str] = set()
    for p in points:
        if p.name in seen:
            duplicates.add(p.name)
        else:
            seen[p.name] = 1

    if duplicates:
        raise ValueError(
            "Point set contains duplicate name(s): "
            f"{sorted(duplicates)}. Every point (fiducial or target) must "
            "have a unique name."
        )

    return points


# ---------------------------------------------------------------------------
# 1.2 Fiducial count & extraction
# ---------------------------------------------------------------------------

MIN_FIDUCIALS = 4

# The current physical design is 5 fiducials (four corners plus one
# off-centre point). N is read from the fiducial file's own row count, so
# without a ceiling a wrong file (for example a long ROI/target list placed in
# the fiducial slot) would make N large, and the correspondence search tries
# every ordering: N! of them (12 rows = about 479 million), and several
# functions repeat it. The run would effectively hang. This ceiling stops the
# run immediately, before any search starts. It is deliberately a fixed value
# in the code, not something the operator types: raise it here, on purpose, if
# the physical design ever changes.
MAX_FIDUCIALS = 5


def determine_fiducial_count(lmd_points: list[Point]) -> int:
    """Return the number of fiducials N, read from the fiducial file's own row
    count.

    Raises ValueError if N < 4, since a meaningful affine fit (6 degrees
    of freedom) plus leave-one-out cross-validation both require at least
    4 points -- this is an early, descriptive guard, not a deep
    numpy/LOO-CV crash downstream.

    Raises ValueError if N > MAX_FIDUCIALS (5): see the note on MAX_FIDUCIALS.
    The message names the count found, the limit, and the most likely cause (a
    wrong file in the fiducial slot).
    """
    n = len(lmd_points)
    if n < MIN_FIDUCIALS:
        raise ValueError(
            f"LMD fiducial reference file has only {n} fiducial(s); at "
            f"least {MIN_FIDUCIALS} are required for a meaningful affine "
            "fit and leave-one-out cross-validation."
        )
    if n > MAX_FIDUCIALS:
        raise ValueError(
            f"A fiducial file has {n} rows, but at most {MAX_FIDUCIALS} "
            "fiducials are supported (the current physical design is "
            f"{MAX_FIDUCIALS}). This is most likely the wrong file in a "
            "fiducial slot (for example a target/ROI list). Nothing was "
            "processed. Check that you chose the fiducial files, not the "
            "target files."
        )
    return n


def split_fiducials_and_targets(
    points: list[Point], n: int
) -> tuple[list[Point], list[Point]]:
    """Split an instrument file's points into (fiducial_candidates, targets)
    by position: the first n rows are fiducial candidates, the rest are
    targets/objects of interest.

    Raises ValueError if the instrument file has fewer than n total rows
    (impossible to even have n fiducial candidates).
    """
    if len(points) < n:
        raise ValueError(
            f"Instrument file has fewer rows ({len(points)}) than the "
            f"expected fiducial count ({n}); cannot extract {n} fiducial "
            "candidates."
        )
    return points[:n], points[n:]


# ---------------------------------------------------------------------------
# 1.4 Correspondence search (hard gate) + compute_r_worst_case()
# ---------------------------------------------------------------------------
#
# NOTE: an earlier "1.3 geometric shape check" (pairwise-distance-ratio
# comparison, soft warning) was implemented and then REMOVED after design
# review. It was found to be strictly redundant with the correspondence
# search below: find_best_correspondence already evaluates every possible
# assignment (including the naive positional one) via a full affine fit
# and makes a rigorous, geometry-grounded decisiveness judgment (the
# margin vs. R_worst_case), which is strictly more powerful than a crude
# pairwise-ratio comparison on the positional order alone. The shape check
# added no protection against any failure mode the correspondence search
# doesn't already catch, while adding a configuration-tuning burden (an
# un-calibrated tolerance threshold) for no real safety benefit. See
# PROGRESS.md for the full design-review discussion.


class CorrespondenceResult(NamedTuple):
    """Result of the brute-force correspondence search (plan Section 1.2
    step 2 / item 1.4).

    `best_assignment` is a tuple of indices into `candidate_points` such
    that `candidate_points[best_assignment[i]]` is the candidate point
    believed to correspond to `reference_points[i]`, for every i. In other
    words, `[candidate_points[j] for j in best_assignment]` is the
    reordering of candidate_points that best aligns (by affine fit
    residual) with reference_points in their given order.

    `best_residual` / `second_best_residual` are the RMS residuals (from
    compute_residuals) of the best and second-best scoring assignments
    among all N! permutations. `margin` is their difference
    (second_best_residual - best_residual) -- the decisiveness margin
    described in Section 1.2.3, consumed by resolve_fiducial_correspondence
    (1.5) to decide pass/hard-fail.
    """

    best_assignment: tuple[int, ...]
    best_residual: float
    second_best_residual: float
    margin: float


def find_best_correspondence(
    candidate_points: list[Point], reference_points: list[Point]
) -> CorrespondenceResult:
    """Brute-force search over all N! orderings of candidate_points against
    reference_points, fitting an affine transform for each candidate
    assignment and recording its residual (plan Section 1.2 step 2 / item
    1.4).

    This is the hard gate in the fiducial-matching pipeline: rather than
    trusting that an instrument file's fiducials are in the expected
    positional order, every possible one-to-one assignment of candidates to
    references is tried, and the one minimizing affine-fit residual is
    returned as `best_assignment`, alongside the margin by which it beats
    the next-best (second_best_residual) -- see compute_r_worst_case below
    and resolve_fiducial_correspondence (1.5) for how that margin is
    judged "decisive enough to trust."

    Because fit_affine_transform fits a FULL affine transform (which can
    represent a reflection via a negative-determinant linear part), this
    search is correct even when candidate_points come from an instrument
    that images the slide mirrored relative to reference_points -- no
    special-casing needed (plan Section 1.2.1).

    Uses itertools.permutations, trivial at realistic fiducial counts
    (e.g. 120 permutations at N=5; O(N!) in general).

    Raises ValueError if len(candidate_points) != len(reference_points).
    """
    if len(candidate_points) != len(reference_points):
        raise ValueError(
            "find_best_correspondence requires candidate_points and "
            f"reference_points to have the same length; got "
            f"{len(candidate_points)} and {len(reference_points)}."
        )

    n = len(candidate_points)
    scored: list[tuple[float, tuple[int, ...]]] = []
    for perm in itertools.permutations(range(n)):
        reordered = [candidate_points[i] for i in perm]
        transform = fit_affine_transform(reordered, reference_points)
        _, rms = compute_residuals(transform, reordered, reference_points)
        scored.append((rms, perm))

    scored.sort(key=lambda item: item[0])
    best_residual, best_assignment = scored[0]
    second_best_residual, _ = scored[1]

    return CorrespondenceResult(
        best_assignment=best_assignment,
        best_residual=best_residual,
        second_best_residual=second_best_residual,
        margin=second_best_residual - best_residual,
    )


def compute_r_worst_case(reference_points: list[Point]) -> float:
    """Compute R_worst_case: the smallest affine-fit residual among all
    NON-IDENTITY permutations of reference_points fit against themselves
    (plan Section 1.2.3).

    This is a PURE function of reference_points' own geometry alone -- no
    instrument/candidate data is involved anywhere in this computation.
    It quantifies "the hardest wrong-permutation case to distinguish from
    correct," for this specific physical fiducial layout: a small
    R_worst_case means the constellation is dangerously close to having a
    geometric symmetry (some wrong permutation is nearly as good a fit as
    the identity), which correspondence search (find_best_correspondence)
    would then struggle to rule out decisively regardless of instrument
    precision. This is why the chirality/asymmetry requirement on the
    physical fiducial design (plan Section 1.1) matters.

    The identity permutation trivially gives residual 0 and is excluded by
    definition -- it is not itself a "wrong" case.

    Raises ValueError if len(reference_points) < 2 (no non-trivial
    permutation exists to compare against).
    """
    n = len(reference_points)
    if n < 2:
        raise ValueError(
            "compute_r_worst_case requires at least 2 reference points to "
            f"form a non-identity permutation; got {n}."
        )

    identity = tuple(range(n))
    best_non_identity_residual: float | None = None
    for perm in itertools.permutations(range(n)):
        if perm == identity:
            continue
        reordered = [reference_points[i] for i in perm]
        transform = fit_affine_transform(reordered, reference_points)
        _, rms = compute_residuals(transform, reordered, reference_points)
        if best_non_identity_residual is None or rms < best_non_identity_residual:
            best_non_identity_residual = rms

    assert best_non_identity_residual is not None  # n >= 2 guarantees >=1 perm
    return best_non_identity_residual


# ---------------------------------------------------------------------------
# 1.5 Correspondence enforcement flow
# ---------------------------------------------------------------------------


class ResolvedCorrespondence(NamedTuple):
    """Final result of resolve_fiducial_correspondence (plan Section 1.5).

    `resolved_candidates` is candidate_points REORDERED so that
    resolved_candidates[i] corresponds to reference_points[i] for every i
    -- ready to feed directly as the `src_points` argument to
    fit_affine_transform alongside reference_points as `dst_points`.

    `correspondence` is the full CorrespondenceResult from
    find_best_correspondence (1.4), kept for diagnostics/QC reporting.

    `warnings` collects every non-blocking warning message raised along
    the way. Currently always empty: a correspondence that differs from the
    file's row order is NOT a warning (fiducial order in the input files is
    irrelevant, so it is resolved silently), and everything serious enough
    to stop the run is a hard failure (raise). This field is kept (rather
    than removed) since it is plain strings, not Python's `warnings`
    module, per plan Section 2.4 -- structured data a QC reporter can
    render, not console noise -- and may be populated by a future
    non-blocking warning scenario in this function without changing its
    shape.
    """

    resolved_candidates: list[Point]
    correspondence: CorrespondenceResult
    warnings: list[str]


def resolve_fiducial_correspondence(
    candidate_points: list[Point],
    reference_points: list[Point],
    margin_fraction: float,
    prompt_fn=None,
) -> ResolvedCorrespondence:
    """Orchestrate the full correspondence resolution flow (plan Section
    1.2 steps 2-4 / item 1.5).

    REVISED: the order of the fiducials in the input files is NOT
    important -- the tool is designed to work regardless of it. The
    geometry search decides which candidate matches which reference
    fiducial, and a different-from-file-order result is therefore resolved
    silently, with no operator question.

    1. Run find_best_correspondence (1.4) to get the best/second-best
       assignment and residuals.
    2. Compute threshold = margin_fraction * compute_r_worst_case(reference_points)
       (plan Section 1.2.3 -- a pure geometry fraction, no instrument
       noise data needed).
    3. If margin <= threshold: HARD FAIL (raise RuntimeError) -- the
       correspondence is genuinely ambiguous; refuse to proceed.
    4. Otherwise proceed, reordering the candidates to line up with the
       reference, whatever order the file listed them in.

    `prompt_fn` is accepted but no longer used here (kept so existing
    callers that still pass it keep working); other gates in the tool
    (missing fiducial, out-of-bounds targets) still use their own prompts.

    Returns a ResolvedCorrespondence with candidate_points reordered to
    align with reference_points.
    """
    correspondence = find_best_correspondence(candidate_points, reference_points)

    r_worst_case = compute_r_worst_case(reference_points)
    threshold = margin_fraction * r_worst_case

    if correspondence.margin <= threshold:
        raise RuntimeError(
            "Fiducial correspondence is ambiguous: the best assignment's "
            f"margin over the second-best ({correspondence.margin:.6g}) "
            f"does not decisively exceed the threshold "
            f"({threshold:.6g} = margin_fraction {margin_fraction} x "
            f"R_worst_case {r_worst_case:.6g}). Refusing to proceed with "
            "a correspondence this uncertain -- this may indicate a "
            "damaged/wrong slide, a non-chiral fiducial design, or "
            "measurement error."
        )

    warnings: list[str] = []

    resolved_candidates = [candidate_points[j] for j in correspondence.best_assignment]

    return ResolvedCorrespondence(
        resolved_candidates=resolved_candidates,
        correspondence=correspondence,
        warnings=warnings,
    )


def resolve_out_of_bounds_targets(
    transformed_targets: list[Point],
    bounds_check_details: dict,
    prompt_fn=None,
) -> list[Point]:
    """Interactively resolve what to do about out-of-bounds targets flagged
    by `check_bounds` (plan Section 3.5's second design correction -- see
    PROGRESS.md for the full discussion that produced this design).

    This is a NEW function (item 3.9), mirroring `resolve_fiducial_correspondence`'s
    (1.5) existing interactive-prompt pattern. It deliberately takes
    `bounds_check_details` as a plain `dict` (i.e. `check_bounds`'s own
    `CheckResult.details`, NOT the full `CheckResult` object) to avoid a
    circular import: this module (`core.py`) is this project's lower
    dependency layer and must never import from `qc.py`, which already
    imports from `core.py`.

    `bounds_check_details` must contain `out_of_bounds_names` (list[str]),
    `out_of_bounds_distances` (dict[str, float]), and
    `out_of_bounds_percentage` (float) -- exactly the shape `check_bounds`
    produces.

    Flow (per explicit user direction -- three genuinely distinct
    outcomes, not two overlapping questions):
      1. If `out_of_bounds_names` is empty, returns `transformed_targets`
         UNCHANGED -- no prompt is ever invoked in this case.
      2. Otherwise, prompts the operator with a summary (count, percentage
         of all targets, and each flagged target's name + distance
         outside the boundary): "Proceed?" -- declining HARD-FAILS
         (raises RuntimeError) immediately; this confirmation is never
         skippable (no `--force`-equivalent exists anywhere in this tool,
         consistent with the project's "fail hard, fail fast" principle).
      3. If the operator proceeds, a SECOND, separate prompt asks whether
         to INCLUDE the out-of-bounds targets in the output or EXCLUDE
         them. **Default is EXCLUDE** (per explicit user direction) --
         only an explicit "yes"/true answer includes them. Excluded
         targets are OMITTED from the returned list entirely, as if they
         had never been in the input (not flagged/marked in any way).

    `prompt_fn` is REQUIRED whenever a prompt is actually needed (raises
    ValueError immediately if None in that case) -- never silently guess,
    since this decision has real, irreversible consequences for which
    targets end up in the final LMD output file.
    """
    out_of_bounds_names = bounds_check_details.get("out_of_bounds_names", [])
    if not out_of_bounds_names:
        return transformed_targets

    if prompt_fn is None:
        raise ValueError(
            "resolve_out_of_bounds_targets needs to ask the operator about "
            f"{len(out_of_bounds_names)} out-of-bounds target(s), but no "
            "prompt_fn was provided. This tool is only ever run "
            "interactively -- pass a prompt_fn callable (message: str) -> "
            "bool that asks a real human for a y/n answer."
        )

    distances = bounds_check_details.get("out_of_bounds_distances", {})
    percentage = bounds_check_details.get("out_of_bounds_percentage", 0.0)
    detail_lines = ", ".join(
        f"{name} ({distances.get(name, float('nan')):.4g} units outside)"
        for name in out_of_bounds_names
    )
    summary = (
        f"{len(out_of_bounds_names)} out-of-bounds target(s) "
        f"({percentage:.4g}% of all targets) found: {detail_lines}."
    )

    proceed = prompt_fn(f"{summary} Proceed? [y/N]")
    if not proceed:
        raise OperatorStop(
            f"Stopped: you chose not to proceed past "
            f"{len(out_of_bounds_names)} out-of-bounds target(s).",
            detail=f"({summary})",
        )

    include = prompt_fn(
        "Include these out-of-bounds target(s) in the output? "
        "[y/N, default: exclude]"
    )
    if include:
        return transformed_targets

    out_of_bounds_set = set(out_of_bounds_names)
    return [t for t in transformed_targets if t.name not in out_of_bounds_set]


# ---------------------------------------------------------------------------
# 1.6 Affine fit & residuals
# ---------------------------------------------------------------------------


class TransformResult(NamedTuple):
    """A fitted 2D affine transform plus its recovered parameters.

    `matrix` is the 3x3 homogeneous transform matrix (as produced by
    skimage's AffineTransform.params) mapping source points to destination
    points: dst_homogeneous = matrix @ src_homogeneous.

    `scale` is a (sx, sy) tuple. `rotation` is in radians. `shear` is in
    radians. `flip_detected` is True iff the linear part's determinant is
    negative (a reflection is present).
    """

    matrix: np.ndarray
    scale: tuple[float, float]
    rotation: float
    shear: float
    flip_detected: bool


def _points_to_xy(points: list[Point]) -> np.ndarray:
    return np.array([[p.x, p.y] for p in points], dtype=float)


def fit_affine_transform(
    src_points: list[Point], dst_points: list[Point]
) -> TransformResult:
    """Fit a 2D affine transform mapping src_points -> dst_points by least
    squares, using skimage.transform.AffineTransform.from_estimate.

    Requires scikit-image >= 0.26 (pinned in environment.yml), where
    `from_estimate` is the new, non-deprecated classmethod API confirmed
    via Context7 -- see plans/.../development_plan.md Section 4.2, item 1.6.

    Raises RuntimeError with a clear, descriptive message if the
    estimation fails (e.g. src_points are degenerate/collinear, making the
    affine system singular). skimage's `from_estimate` signals this by
    returning a falsy `FailedEstimation` object rather than raising
    directly -- checked explicitly here via `bool(tform)` so callers get a
    clear, fail-loudly error (plan Section 2.4) instead of a confusing
    low-level `FailedEstimationAccessError` from accessing `.params` on a
    failed result. A dedicated collinearity/condition-number QC check is a
    later Phase 3 feature (item 3.4); this is just a basic numerical
    sanity guard belonging in Phase 1 (item 1.10).
    """
    src_xy = _points_to_xy(src_points)
    dst_xy = _points_to_xy(dst_points)

    tform = AffineTransform.from_estimate(src_xy, dst_xy)

    if not tform:
        raise RuntimeError(
            "Affine transform estimation failed -- the input points are "
            "likely degenerate (e.g. collinear, or too few distinct "
            f"positions) and cannot determine a unique affine fit. "
            f"skimage reported: {tform}"
        )

    matrix = tform.params
    scale = (float(tform.scale[0]), float(tform.scale[1]))
    rotation = float(tform.rotation)
    shear = float(tform.shear)
    determinant = np.linalg.det(matrix[:2, :2])
    flip_detected = bool(determinant < 0)

    return TransformResult(
        matrix=matrix,
        scale=scale,
        rotation=rotation,
        shear=shear,
        flip_detected=flip_detected,
    )


def compute_residuals(
    transform: TransformResult, src_points: list[Point], dst_points: list[Point]
) -> tuple[list[float], float]:
    """Apply `transform` to src_points and compare against dst_points.

    Returns (per_point_residuals, rms) where per_point_residuals[i] is the
    Euclidean distance between the transformed src_points[i] and the
    actual dst_points[i], and rms is the root-mean-square of those
    residuals.
    """
    src_xy = _points_to_xy(src_points)
    dst_xy = _points_to_xy(dst_points)

    homo = np.column_stack([src_xy, np.ones(len(src_xy))])
    predicted = (transform.matrix @ homo.T).T[:, :2]

    diffs = predicted - dst_xy
    per_point_residuals = np.linalg.norm(diffs, axis=1)
    rms = float(np.sqrt(np.mean(per_point_residuals**2)))

    return [float(r) for r in per_point_residuals], rms


# ---------------------------------------------------------------------------
# 2.6 Rigid (rotation+translation-only) fit, reflection explicitly excluded
# ---------------------------------------------------------------------------
#
# Used by the measured-vs-intended check (plan Section 2.6): unlike
# fit_affine_transform (1.6), which legitimately absorbs scale/shear/
# reflection for cross-instrument registration, this function deliberately
# fits ONLY rotation+translation and explicitly FORBIDS a reflection fit.
# Both point sets passed to this function are always LMD-frame measurements
# of the SAME physical slide (freshly re-measured vs. originally
# intended/etched) -- a rigid mount-slot change can legitimately produce a
# large rotation+translation, but a reflection would indicate something
# seriously wrong (e.g. the slide physically flipped upside down, or a
# software bug), not a benign geometric fact to accommodate.
#
# Implemented via the classic Kabsch algorithm (optimal rotation via SVD of
# the cross-covariance matrix, with the standard reflection-correction
# step REMOVED/INVERTED so a reflection is never produced -- see inline
# comments below for exactly where this differs from textbook Kabsch,
# which normally corrects for reflection by construction).


def fit_rigid_transform(
    src_points: list[Point], dst_points: list[Point]
) -> TransformResult:
    """Fit a 2D rotation+translation-ONLY transform mapping src_points ->
    dst_points by least squares (Kabsch algorithm), with reflection
    explicitly and permanently disallowed (plan Section 2.6).

    Unlike fit_affine_transform (1.6), this never recovers scale, shear,
    or a reflection -- `TransformResult.scale` is always (1.0, 1.0),
    `shear` is always 0.0, and `flip_detected` is always False (since no
    reflection is ever fitted, by construction, regardless of the input
    data).

    Raises ValueError if src_points and dst_points have different lengths,
    or if either has fewer than 2 points (a rotation+translation fit needs
    at least 2 point correspondences to be determined).
    """
    if len(src_points) != len(dst_points):
        raise ValueError(
            "fit_rigid_transform requires src_points and dst_points to "
            f"have the same length; got {len(src_points)} and "
            f"{len(dst_points)}."
        )
    if len(src_points) < 2:
        raise ValueError(
            "fit_rigid_transform requires at least 2 point pairs to "
            f"determine a rotation+translation fit; got {len(src_points)}."
        )

    src_xy = _points_to_xy(src_points)
    dst_xy = _points_to_xy(dst_points)

    src_centroid = src_xy.mean(axis=0)
    dst_centroid = dst_xy.mean(axis=0)

    src_centered = src_xy - src_centroid
    dst_centered = dst_xy - dst_centroid

    # Cross-covariance matrix and its SVD (the core of the Kabsch
    # algorithm): H = src_centered^T @ dst_centered, H = U @ S @ Vt.
    h = src_centered.T @ dst_centered
    u, _, vt = np.linalg.svd(h)

    # Optimal rotation (allowing reflection) would be R = Vt^T @ U^T, with
    # a standard correction (negating the last singular vector) applied
    # when det(R) < 0 to FORCE a proper rotation instead of a reflection.
    # That standard correction is exactly what we want here -- it is what
    # makes this a genuine rotation-only fit rather than a
    # reflection-permitting one.
    r = vt.T @ u.T
    if np.linalg.det(r) < 0:
        vt_corrected = vt.copy()
        vt_corrected[-1, :] *= -1
        r = vt_corrected.T @ u.T

    translation = dst_centroid - r @ src_centroid

    matrix = np.eye(3)
    matrix[:2, :2] = r
    matrix[:2, 2] = translation

    rotation = float(np.arctan2(r[1, 0], r[0, 0]))

    return TransformResult(
        matrix=matrix,
        scale=(1.0, 1.0),
        rotation=rotation,
        shear=0.0,
        flip_detected=False,
    )


# ---------------------------------------------------------------------------
# 2.6 find_best_rigid_correspondence -- the rigid-fit analogue of
# find_best_correspondence (1.4), used throughout Section 2.6
# ---------------------------------------------------------------------------
#
# REVISED design (see PROGRESS.md for the full discussion): `measured` and
# `intended` (the two files this entire Section 2.6 compares) are always
# real LMD-frame coordinates -- the freshly re-measured LMD session file
# and the LMD's own originally-etched file -- never two different
# instruments. So unlike the main cross-instrument correspondence search
# (1.4, which legitimately needs a full affine fit to absorb scale/shear
# differences between instruments), every correspondence search within
# Section 2.6 (both this function and identify_missing_fiducial's rescue
# flow) uses fit_rigid_transform (rotation+translation only) instead --
# an affine-permissive search could otherwise mask a genuinely wrong
# correspondence (e.g. fiducials mislabeled by the LMD's own
# re-measurement step) by quietly absorbing it via scale/shear, exactly
# the failure mode discovered and corrected in identify_missing_fiducial's
# original (affine-based) design attempt.


class RigidCorrespondenceResult(NamedTuple):
    """Result of find_best_rigid_correspondence (plan Section 2.6).

    Structurally identical to CorrespondenceResult (1.4), but every
    candidate permutation is scored by fit_rigid_transform instead of
    fit_affine_transform -- see the module-level design note above for
    why these two files specifically need the stricter, reflection-free,
    scale/shear-free rigid fit rather than the full affine fit.

    `best_assignment` is a tuple of indices into `candidate_points` such
    that `candidate_points[best_assignment[i]]` corresponds to
    `reference_points[i]`, for every i.
    """

    best_assignment: tuple[int, ...]
    best_residual: float
    second_best_residual: float
    margin: float


def find_best_rigid_correspondence(
    candidate_points: list[Point], reference_points: list[Point]
) -> RigidCorrespondenceResult:
    """Brute-force search over all N! orderings of candidate_points against
    reference_points, fitting a RIGID (rotation+translation-only,
    fit_rigid_transform) transform for each candidate assignment and
    recording its residual -- the rigid-fit analogue of
    find_best_correspondence (1.4), for the LMD-measured-vs-LMD-intended
    comparison in Section 2.6 (see the module-level design note above for
    why rigid rather than affine).

    Raises ValueError if len(candidate_points) != len(reference_points).
    """
    if len(candidate_points) != len(reference_points):
        raise ValueError(
            "find_best_rigid_correspondence requires candidate_points and "
            f"reference_points to have the same length; got "
            f"{len(candidate_points)} and {len(reference_points)}."
        )

    n = len(candidate_points)
    scored: list[tuple[float, tuple[int, ...]]] = []
    for perm in itertools.permutations(range(n)):
        reordered = [candidate_points[i] for i in perm]
        transform = fit_rigid_transform(reordered, reference_points)
        _, rms = compute_residuals(transform, reordered, reference_points)
        scored.append((rms, perm))

    scored.sort(key=lambda item: item[0])
    best_residual, best_assignment = scored[0]
    second_best_residual, _ = scored[1]

    return RigidCorrespondenceResult(
        best_assignment=best_assignment,
        best_residual=best_residual,
        second_best_residual=second_best_residual,
        margin=second_best_residual - best_residual,
    )


# ---------------------------------------------------------------------------
# 2.6 identify_missing_fiducial -- fewer-measured-than-intended rescue flow
# ---------------------------------------------------------------------------


def _best_rigid_correspondence_residual(a: list[Point], b: list[Point]) -> float:
    """Return the best (smallest) rigid-fit correspondence residual between
    `a` and `b` (same length) -- a thin convenience wrapper around
    find_best_rigid_correspondence's `best_residual` field, kept separate
    since identify_missing_fiducial only ever needs the residual itself
    (not the winning assignment), as both `a` and `b` here are already-
    reduced leave-one-out subsets, not the original point sets.
    """
    return find_best_rigid_correspondence(a, b).best_residual


class MissingFiducialResult(NamedTuple):
    """Result of identify_missing_fiducial (plan Section 2.6).

    `identified` is True iff exactly one candidate exclusion of an
    intended fiducial was decisively better (by rigid-fit residual) than
    every other candidate exclusion, judged against a pure-geometry
    decisiveness threshold (see identify_missing_fiducial's docstring).

    `excluded_intended_index` is the index into the original `intended`
    list identifying which fiducial is believed missing (meaningful only
    when `identified` is True).

    `margin` is the gap between the best and second-best candidate
    exclusions' rigid-fit correspondence residuals (meaningful only when
    `identified` is True; analogous to CorrespondenceResult.margin).
    """

    identified: bool
    excluded_intended_index: int | None
    margin: float | None


def identify_missing_fiducial(
    measured: list[Point], intended: list[Point], margin_fraction: float
) -> MissingFiducialResult:
    """Attempt to identify which single intended fiducial is missing from
    `measured`, when exactly one fewer fiducial was measured than intended
    (plan Section 2.6's fiducial-count-mismatch rescue flow).

    For each of the len(intended) candidate exclusions (removing one
    intended fiducial at a time to match len(measured)), finds the best
    RIGID-fit correspondence (_best_rigid_correspondence_residual above)
    between `measured` and that reduced intended set. The exclusion
    yielding a decisively better residual than every other candidate
    exclusion identifies the missing fiducial.

    Decisiveness threshold (a pure function of `intended`'s own geometry,
    no measured data involved -- directly analogous to R_worst_case,
    Section 1.2.3): for every pair of DIFFERENT candidate exclusions i, j,
    compute how well the two resulting (len(intended)-1)-point
    "leave-one-out" shapes can be rigidly fit to each other (best
    permutation). The smallest such pairwise similarity across all i != j
    pairs is the worst-case baseline; margin_fraction * that baseline is
    the threshold the real best-vs-second-best margin must exceed. If two
    leave-one-out shapes are themselves nearly indistinguishable under a
    rigid fit, no measurement -- however precise -- could reliably tell
    those two exclusion stories apart.

    Requires len(measured) == len(intended) - 1 exactly; raises ValueError
    otherwise (this rescue flow only handles the "exactly one fiducial
    short" scenario -- the more-measured-than-intended and off-by-more-
    than-one cases are handled, or hard-failed, elsewhere per Section 2.6).

    If no exclusion is decisive, returns identified=False (the caller
    treats this as an unrecoverable ambiguous mismatch -- hard fail, no
    rescue, per Section 2.6).
    """
    if len(measured) != len(intended) - 1:
        raise ValueError(
            "identify_missing_fiducial requires len(measured) to be "
            f"exactly one fewer than len(intended); got "
            f"{len(measured)} measured and {len(intended)} intended."
        )

    n = len(intended)
    reduced_sets = [intended[:i] + intended[i + 1 :] for i in range(n)]

    candidate_results = [
        (_best_rigid_correspondence_residual(measured, reduced_sets[i]), i)
        for i in range(n)
    ]
    candidate_results.sort(key=lambda item: item[0])
    best_residual, best_excluded_index = candidate_results[0]
    second_best_residual, _ = candidate_results[1]
    margin = second_best_residual - best_residual

    # Pure-geometry decisiveness threshold: worst-case (smallest) pairwise
    # rigid-fit similarity between any two DIFFERENT leave-one-out shapes
    # of `intended` -- no measured data involved.
    worst_case_pairwise_similarity: float | None = None
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            similarity = _best_rigid_correspondence_residual(
                reduced_sets[i], reduced_sets[j]
            )
            if (
                worst_case_pairwise_similarity is None
                or similarity < worst_case_pairwise_similarity
            ):
                worst_case_pairwise_similarity = similarity
    assert worst_case_pairwise_similarity is not None  # n >= 2 guarantees >=1 pair

    threshold = margin_fraction * worst_case_pairwise_similarity

    if margin <= threshold:
        return MissingFiducialResult(
            identified=False, excluded_intended_index=None, margin=None
        )

    return MissingFiducialResult(
        identified=True,
        excluded_intended_index=best_excluded_index,
        margin=margin,
    )


# ---------------------------------------------------------------------------
# 1.7 Transform application
# ---------------------------------------------------------------------------


def apply_transform(
    transform: TransformResult, target_points: list[Point]
) -> list[Point]:
    """Apply `transform` to target_points, returning NEW Points (names
    preserved, is_fiducial forced to False) without mutating the input.

    Pure function: target_points is never modified in place.
    """
    if not target_points:
        return []

    xy = _points_to_xy(target_points)
    homo = np.column_stack([xy, np.ones(len(xy))])
    transformed_xy = (transform.matrix @ homo.T).T[:, :2]

    return [
        Point(name=p.name, x=float(x), y=float(y), is_fiducial=False)
        for p, (x, y) in zip(target_points, transformed_xy)
    ]


# ---------------------------------------------------------------------------
# 1.8 Leave-one-out cross-validation
# ---------------------------------------------------------------------------


class LooCvResult(NamedTuple):
    """Leave-one-out cross-validation results.

    `per_point_errors` maps each fiducial's name to its LOO prediction
    error (Euclidean distance between the held-out point's actual
    position and the position predicted by refitting on the remaining
    N-1 fiducials).

    `center_point_name` / `center_point_error` single out the fiducial
    closest to the centroid of the full set -- a heuristic for "the
    interior point," since the corner fiducials are at the extremes of
    the working area and the center point is most sensitive to any
    nonlinearity an affine model can't capture (see the module docstring
    note below and plan Section 4.2, item 1.8).
    """

    per_point_errors: dict[str, float]
    center_point_name: str
    center_point_error: float


def leave_one_out_cv(
    src_fiducials: list[Point], dst_fiducials: list[Point]
) -> LooCvResult:
    """Leave-one-out cross-validation of the src -> dst affine
    registration's generalization accuracy.

    For each index i, hold out the pair (src_fiducials[i], dst_fiducials[i]),
    refit the affine transform on the remaining N-1 pairs, apply that
    refit transform to src_fiducials[i] to get a PREDICTED destination
    position, and compare it to dst_fiducials[i]'s ACTUAL (ground-truth)
    position. The Euclidean distance between predicted and actual is that
    point's LOO error.

    This requires TWO coordinate frames because that is the actual
    registration problem being validated: src_fiducials are (e.g.) in the
    non-LMD instrument's frame, dst_fiducials are in the LMD's frame, and
    LOO-CV answers "if this fiducial were actually an unknown target
    instead of a known reference point, how far off would the transform's
    prediction land?" A single-point-set formulation cannot measure this,
    since fitting a point set to itself is always a perfect/identity-like
    fit regardless of input.

    Requires N >= 4 (enforced by the caller via determine_fiducial_count;
    this function itself just needs len(...) - 1 >= 3, the minimum for an
    affine fit) and len(src_fiducials) == len(dst_fiducials).

    The "center"/interior point is identified via a centroid-distance
    heuristic applied to dst_fiducials (the LMD frame, where the physical
    4-corners+1-center constellation layout is defined): the fiducial
    closest to the centroid of the full dst set is assumed to be the
    interior point. This is a heuristic, not metadata-driven --
    documented explicitly since it assumes the specific
    4-corners+1-center physical layout.
    """
    if len(src_fiducials) != len(dst_fiducials):
        raise ValueError(
            "leave_one_out_cv requires src_fiducials and dst_fiducials to "
            f"have the same length; got {len(src_fiducials)} and "
            f"{len(dst_fiducials)}."
        )

    n = len(src_fiducials)

    per_point_errors: dict[str, float] = {}
    for i in range(n):
        held_out_src = src_fiducials[i]
        held_out_dst = dst_fiducials[i]
        remaining_src = src_fiducials[:i] + src_fiducials[i + 1 :]
        remaining_dst = dst_fiducials[:i] + dst_fiducials[i + 1 :]

        transform = fit_affine_transform(remaining_src, remaining_dst)
        predicted = apply_transform(transform, [held_out_src])[0]

        error = float(
            np.hypot(predicted.x - held_out_dst.x, predicted.y - held_out_dst.y)
        )
        per_point_errors[held_out_dst.name] = error

    dst_xy = _points_to_xy(dst_fiducials)
    centroid = dst_xy.mean(axis=0)
    distances_to_centroid = np.linalg.norm(dst_xy - centroid, axis=1)
    center_index = int(np.argmin(distances_to_centroid))
    center_point_name = dst_fiducials[center_index].name
    center_point_error = per_point_errors[center_point_name]

    return LooCvResult(
        per_point_errors=per_point_errors,
        center_point_name=center_point_name,
        center_point_error=center_point_error,
    )


# ---------------------------------------------------------------------------
# 1.9 Transform persistence
# ---------------------------------------------------------------------------


def save_transform(
    transform: TransformResult, metadata: dict[str, Any], path: str | Path
) -> None:
    """Serialize `transform` and `metadata` to a YAML file at `path`.

    The matrix is stored as a plain nested list (YAML/JSON-safe; numpy
    arrays are not directly YAML-serializable), alongside scale, rotation,
    shear, and flip_detected. `metadata` is stored as-is under its own key
    (e.g. timestamp, input filenames, fiducial names used -- whatever the
    caller provides; this function doesn't impose a schema on it).
    """
    data = {
        "transform": {
            "matrix": transform.matrix.tolist(),
            "scale": list(transform.scale),
            "rotation": transform.rotation,
            "shear": transform.shear,
            "flip_detected": transform.flip_detected,
        },
        "metadata": metadata,
    }
    # Explicit UTF-8, and allow_unicode=True so a non-ASCII character is
    # written as itself (readable) rather than as a YAML escape, on every
    # machine regardless of the operating system's default code page.
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(
            data,
            f,
            default_flow_style=False,
            sort_keys=False,
            allow_unicode=True,
        )


def load_transform(path: str | Path) -> tuple[TransformResult, dict[str, Any]]:
    """Load a (TransformResult, metadata) pair previously written by
    save_transform, round-tripping exactly (matrix recovered as a numpy
    array, scale as a tuple).
    """
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    t = data["transform"]
    transform = TransformResult(
        matrix=np.array(t["matrix"], dtype=float),
        scale=tuple(t["scale"]),
        rotation=t["rotation"],
        shear=t["shear"],
        flip_detected=t["flip_detected"],
    )
    metadata = data["metadata"]

    return transform, metadata


# ---------------------------------------------------------------------------
# 2.6 compare_measured_vs_intended -- the main orchestrating check
# ---------------------------------------------------------------------------
#
# A thin orchestrator only: wires together find_best_rigid_correspondence,
# identify_missing_fiducial, fit_rigid_transform, compute_residuals, and
# compute_r_worst_case (all already built above) in the order described by
# plan Section 2.6's "Severity -- always hard fail, no override" paragraph.
# No new permutation search or fitting math is introduced here.
#
# Per the design decision recorded in PROGRESS.md (2026-10-27 entry),
# following the same pattern already established by
# resolve_fiducial_correspondence (1.5): this function returns a
# ComparisonResult ONLY on success. Every failure path raises instead of
# returning a passed=False sentinel -- ambiguous correspondence, a
# declined interactive confirmation, a more-measured-than-intended count,
# an unrecoverable count mismatch, and an excessive rigid-fit residual are
# all hard failures, consistent with the project's "fail hard, fail fast,
# no overrides" principle.


class ComparisonResult(NamedTuple):
    """Result of compare_measured_vs_intended (plan Section 2.6).

    Only ever returned on success -- see the module-level note above.

    `resolved_correspondence` is the RigidCorrespondenceResult used (over
    whatever N applied after any missing-fiducial rescue).
    `transform` is the fitted rotation+translation-only TransformResult.
    `residual` is that fit's RMS residual (already confirmed <=
    rigid_residual_threshold).
    `missing_fiducial_excluded` is the index (into the ORIGINAL `intended`
    list) of the fiducial excluded by the rescue flow, or None if
    len(measured) == len(intended) and no rescue was needed.
    """

    resolved_correspondence: RigidCorrespondenceResult
    transform: TransformResult
    residual: float
    missing_fiducial_excluded: int | None


def compare_measured_vs_intended(
    measured: list[Point],
    intended: list[Point],
    margin_fraction: float,
    rigid_residual_threshold: float,
    prompt_fn=None,
) -> ComparisonResult:
    """Compare freshly re-measured LMD fiducials against the intended/
    etched reference, as a redundancy check on the LMD's own
    re-measurement step (plan Section 2.6).

    Handles, in order:
      0. Fiducial count mismatch:
         - len(measured) == len(intended): no rescue needed, proceed
           directly to correspondence resolution below.
         - len(measured) == len(intended) - 1: attempt the
           identify_missing_fiducial rescue flow. If a single missing
           fiducial is decisively identified, prompt the operator
           interactively; on confirmation, proceed using `intended` with
           that one fiducial excluded (N' = N - 1). On decline, or if no
           exclusion is decisive, hard-fail.
         - len(measured) > len(intended): hard-fail immediately, no
           rescue attempted (no plausible benign explanation for *extra*
           measured fiducials).
         - any other relationship (more than one short): hard-fail.
      1. Resolve correspondence via find_best_rigid_correspondence over
         whatever `intended` set applies after step 0. Hard-fail if the
         margin does not decisively exceed
         margin_fraction * compute_r_worst_case(intended_for_fit).
      2. Fit the rotation+translation-only alignment (fit_rigid_transform)
         on the resolved correspondence.
      3. Compare the resulting RMS residual against
         rigid_residual_threshold. Hard-fail if exceeded.

    Raises RuntimeError for every judgment-call failure (ambiguous
    correspondence, declined confirmation, unrecoverable count mismatch,
    excessive residual) and ValueError for pure input-shape problems,
    consistent with the error-type conventions already used elsewhere in
    this module. Returns a ComparisonResult only when every step passes.
    """
    missing_fiducial_excluded: int | None = None
    intended_for_fit = intended

    if len(measured) == len(intended):
        pass  # no rescue needed
    elif len(measured) == len(intended) - 1:
        rescue = identify_missing_fiducial(measured, intended, margin_fraction)
        if not rescue.identified:
            raise RuntimeError(
                "Measured fiducial count "
                f"({len(measured)}) is one fewer than the intended/etched "
                f"count ({len(intended)}), but no single missing fiducial "
                "could be decisively identified. Refusing to proceed with "
                "an ambiguous fiducial-count mismatch."
            )
        if prompt_fn is None:
            raise ValueError(
                "compare_measured_vs_intended needs to ask the operator to "
                "confirm proceeding with one fiducial excluded, but no "
                "prompt_fn was provided. This tool is only ever run "
                "interactively -- pass a prompt_fn callable "
                "(message: str) -> bool that asks a real human for a y/n "
                "answer."
            )
        excluded_index = rescue.excluded_intended_index
        excluded_name = intended[excluded_index].name
        confirmed = prompt_fn(
            f"Fiducial '{excluded_name}' appears to be missing from the "
            f"measured set (best match found by excluding it). Continue "
            f"using only the remaining {len(intended) - 1} fiducials? [y/N]"
        )
        if not confirmed:
            raise OperatorStop(
                "Stopped: you chose not to continue without fiducial "
                f"'{excluded_name}'.",
                detail="(Operator declined the missing-fiducial rescue.)",
            )
        missing_fiducial_excluded = excluded_index
        intended_for_fit = intended[:excluded_index] + intended[excluded_index + 1 :]
    elif len(measured) > len(intended):
        raise RuntimeError(
            f"Measured fiducial count ({len(measured)}) exceeds the "
            f"intended/etched count ({len(intended)}). There is no "
            "plausible benign explanation for extra measured fiducials "
            "(e.g. a parsing bug, duplicate detection, or a measured file "
            "that isn't really a fiducials-only export) -- refusing to "
            "proceed."
        )
    else:
        raise RuntimeError(
            f"Measured fiducial count ({len(measured)}) and intended/"
            f"etched count ({len(intended)}) differ by more than one "
            "fiducial. This tool's rescue flow only handles the "
            "exactly-one-fiducial-short scenario -- refusing to proceed."
        )

    correspondence = find_best_rigid_correspondence(measured, intended_for_fit)

    r_worst_case = compute_r_worst_case(intended_for_fit)
    threshold = margin_fraction * r_worst_case
    if correspondence.margin <= threshold:
        raise RuntimeError(
            "Measured-vs-intended fiducial correspondence is ambiguous: "
            f"the best assignment's margin over the second-best "
            f"({correspondence.margin:.6g}) does not decisively exceed "
            f"the threshold ({threshold:.6g} = margin_fraction "
            f"{margin_fraction} x R_worst_case {r_worst_case:.6g}). This "
            "may indicate a wrong/damaged slide or a scrambled "
            "re-measurement -- refusing to proceed."
        )

    resolved_measured = [measured[j] for j in correspondence.best_assignment]
    transform = fit_rigid_transform(resolved_measured, intended_for_fit)
    _, residual = compute_residuals(transform, resolved_measured, intended_for_fit)

    if residual > rigid_residual_threshold:
        raise RuntimeError(
            f"Measured-vs-intended rigid-fit residual ({residual:.6g}) "
            f"exceeds rigid_residual_threshold ({rigid_residual_threshold:.6g}) "
            "after correspondence resolution. This may indicate a "
            "damaged/wrong slide -- refusing to proceed."
        )

    return ComparisonResult(
        resolved_correspondence=correspondence,
        transform=transform,
        residual=residual,
        missing_fiducial_excluded=missing_fiducial_excluded,
    )
