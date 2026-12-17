"""The version stamp: which code made this result.

The code that judges every registration can change between slides (operators
pull the latest code), so every run prints one line, and every QC report
contains it:

    Version: abc1234 (2026-12-16)

That is the short git commit id and the date of that commit. If the tool's
folder has changes that are NOT saved in git, the line says so, because then
the commit id alone does not describe the code that ran:

    Version: abc1234 (2026-12-16), with UNSAVED CHANGES

If git cannot be read (git missing, or the folder is not a git folder), the
line says so plainly instead of guessing:

    Version: UNKNOWN (could not read git)

The stamp is a LABEL, never a gate: none of these cases stops a run. A person
testing their own edit still gets a result, and the report says exactly what
kind of code made it. There is no silent default.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

UNKNOWN_VERSION_LINE = "Version: UNKNOWN (could not read git)"

# Git must answer quickly; a hung git must not hang a lab run.
_GIT_TIMEOUT_SECONDS = 10


def tool_folder() -> Path:
    """The folder holding this tool's own code (inside its git folder when
    installed in editable mode, which is how operators install it)."""
    return Path(__file__).resolve().parent


def _git_output(folder: Path, *arguments: str) -> str | None:
    """Run one git command in `folder`; return its text, or None if git could
    not answer for ANY reason (git not installed, not a git folder, folder
    missing, timeout, error)."""
    try:
        completed = subprocess.run(
            ["git", *arguments],
            cwd=folder,
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout


def describe_version(folder: str | Path | None = None) -> str | None:
    """The version text without the "Version: " prefix, for example
    "abc1234 (2026-12-16)" or "abc1234 (2026-12-16), with UNSAVED CHANGES".
    None when git cannot answer.
    """
    folder = tool_folder() if folder is None else Path(folder)

    commit_id = _git_output(folder, "rev-parse", "--short", "HEAD")
    commit_date = _git_output(folder, "log", "-1", "--format=%cs")
    changes = _git_output(folder, "status", "--porcelain")
    if commit_id is None or commit_date is None or changes is None:
        return None
    commit_id = commit_id.strip()
    commit_date = commit_date.strip()
    if not commit_id or not commit_date:
        return None

    text = f"{commit_id} ({commit_date})"
    if changes.strip():
        text += ", with UNSAVED CHANGES"
    return text


def version_line(folder: str | Path | None = None) -> str:
    """The one line printed at the top of a run and written into every QC
    report. Never raises; see the module docstring for the three cases."""
    described = describe_version(folder)
    if described is None:
        return UNKNOWN_VERSION_LINE
    return f"Version: {described}"
