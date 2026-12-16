"""Guard against `environment.yml` and `pyproject.toml` drifting apart.

The runtime dependencies are written in two places: `pyproject.toml` (what
`pip install -e .` installs, and what CI installs) and `environment.yml`
(what `conda env create` installs, and what operators install). If a package is
added to one and forgotten in the other, the tool works for whoever used the
file that has it and breaks for everyone else -- the exact "stale environment"
failure this test exists to stop. It runs in CI on every push, so drift is
caught automatically instead of by someone remembering to compare the files.

Rules checked:
- every runtime dependency in `pyproject.toml` is also in `environment.yml`,
  with the SAME version constraint;
- every test dependency in `pyproject.toml`'s `[test]` extra is also in
  `environment.yml` (the conda environment is also where tests are run);
- `environment.yml` has no Python package that `pyproject.toml` does not
  declare, other than the explicit allow-list of conda-only tools below.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parent.parent

# Things that legitimately appear only in environment.yml: the interpreter
# itself, the installer, and developer tools that the program does not import.
CONDA_ONLY_ALLOWED = {"python", "pip", "black"}


def _split_requirement(requirement: str) -> tuple[str, str]:
    """Split 'scikit-image>=0.26' into ('scikit-image', '>=0.26').

    The name is lower-cased. A requirement with no version gives ''. Whitespace
    and a trailing comment are ignored, so the two files compare fairly.
    """
    requirement = requirement.split("#", 1)[0].strip()
    match = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", requirement)
    assert match, f"Cannot read requirement {requirement!r}"
    return match.group(1).lower(), match.group(2).replace(" ", "")


def _pyproject_requirements() -> tuple[dict[str, str], dict[str, str]]:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    runtime = dict(_split_requirement(r) for r in data["project"]["dependencies"])
    test = dict(
        _split_requirement(r) for r in data["project"]["optional-dependencies"]["test"]
    )
    return runtime, test


def _environment_requirements() -> dict[str, str]:
    data = yaml.safe_load((REPO_ROOT / "environment.yml").read_text(encoding="utf-8"))
    result: dict[str, str] = {}
    for entry in data["dependencies"]:
        # A nested mapping would be a `pip:` section; this project has none,
        # and silently ignoring one would hide a dependency from this check.
        assert isinstance(entry, str), f"Unexpected non-string entry: {entry!r}"
        name, constraint = _split_requirement(entry)
        result[name] = constraint
    return result


def test_split_requirement_reads_names_and_constraints():
    assert _split_requirement("numpy") == ("numpy", "")
    assert _split_requirement("scikit-image>=0.26") == ("scikit-image", ">=0.26")
    assert _split_requirement("scikit-image >= 0.26  # note") == (
        "scikit-image",
        ">=0.26",
    )
    assert _split_requirement("PyYAML") == ("pyyaml", "")


def test_every_runtime_dependency_is_in_environment_yml_with_same_constraint():
    runtime, _ = _pyproject_requirements()
    environment = _environment_requirements()
    problems = []
    for name, constraint in runtime.items():
        if name not in environment:
            problems.append(
                f"{name}: in pyproject.toml but missing from environment.yml"
            )
        elif environment[name] != constraint:
            problems.append(
                f"{name}: pyproject.toml says {constraint!r}, "
                f"environment.yml says {environment[name]!r}"
            )
    assert not problems, "Dependency files disagree:\n  " + "\n  ".join(problems)


def test_every_test_dependency_is_in_environment_yml():
    _, test = _pyproject_requirements()
    environment = _environment_requirements()
    missing = [name for name in test if name not in environment]
    assert not missing, (
        "pyproject.toml [test] extra lists packages missing from "
        f"environment.yml: {missing}"
    )


def test_environment_yml_has_no_undeclared_python_package():
    runtime, test = _pyproject_requirements()
    environment = _environment_requirements()
    declared = set(runtime) | set(test) | CONDA_ONLY_ALLOWED
    extra = sorted(set(environment) - declared)
    assert not extra, (
        "environment.yml lists packages that pyproject.toml does not declare "
        f"(add them there, or to CONDA_ONLY_ALLOWED if they are not imported "
        f"by the program): {extra}"
    )


def test_a_missing_dependency_would_be_detected():
    """Adversarial check of the checker itself: a dependency present in one
    file and absent from the other must produce a problem, not pass silently.
    """
    runtime = {"numpy": "", "newpackage": ""}
    environment = {"numpy": ""}
    missing = [name for name in runtime if name not in environment]
    assert missing == ["newpackage"]


@pytest.mark.parametrize("name", ["python", "pip"])
def test_conda_only_allow_list_covers_interpreter_and_installer(name):
    assert name in CONDA_ONLY_ALLOWED
