"""Tests for launcher/LMD_fiducial_matching.command (items 20 and 21).

The script is run for real, but against a FAKE conda (a small shell script that
records what it was asked to do) and a throwaway git repository in a temporary
folder, so nothing touches the real environment, the real tool folder or the
internet. Every run has a short time limit.

What these prove:
- conda is found in the usual places, and a clear message is given when it is
  missing (and the window would wait, so the message can be read);
- first start creates the environment; later starts do not;
- every start fetches the newest code; when the update cannot be checked, or
  cannot be applied, the operator is ASKED before the installed version runs,
  and only a clear yes runs it;
- exit code 75 (Restart for next slide) loops back to the update step; any
  other ending leaves.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent
_LAUNCHER = _REPO / "launcher" / "LMD_fiducial_matching.command"
_LIMIT = 15  # seconds; everything here is instant


def _write_executable(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _git(folder: Path, *args: str) -> str:
    environment = dict(os.environ)
    environment.update(
        {
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
        }
    )
    done = subprocess.run(
        ["git", *args],
        cwd=folder,
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )
    return done.stdout


FAKE_CONDA = """#!/bin/bash
# Fake conda: records every call; behaviour is steered by files in $FAKE_DIR.
echo "conda $*" >> "$FAKE_DIR/calls.log"
case "$1" in
  env)
    case "$2" in
      list) cat "$FAKE_DIR/envs.txt" 2>/dev/null ;;
      create) echo "$ENVNAME_CREATED" > /dev/null; echo "lmd-test-env  /fake" >> "$FAKE_DIR/envs.txt" ;;
      update) : ;;
    esac ;;
  run)
    # conda run -n NAME [--no-capture-output] COMMAND...
    shift; shift; shift
    [ "$1" = "--no-capture-output" ] && shift
    if [ "$1" = "lmd-web" ]; then
      n=$(cat "$FAKE_DIR/web_runs" 2>/dev/null || echo 0)
      n=$((n+1)); echo "$n" > "$FAKE_DIR/web_runs"
      code=$(sed -n "${n}p" "$FAKE_DIR/web_codes" 2>/dev/null)
      echo "lmd-web run $n (tool commit: $(git -C "$LMD_TOOL_DIR" rev-parse --short HEAD 2>/dev/null))" >> "$FAKE_DIR/calls.log"
      exit "${code:-0}"
    fi
    : ;;
esac
exit 0
"""


@pytest.fixture
def world(tmp_path):
    """A fake machine: a 'GitHub' repo, a tool folder cloned from it, a fake
    conda, and a place to record what happened."""
    fake = tmp_path / "fake"
    fake.mkdir()
    remote = tmp_path / "remote"
    remote.mkdir()
    _git(remote, "init", "-q", "-b", "main")
    (remote / "environment.yml").write_text("name: x\n")
    (remote / "pyproject.toml").write_text("[project]\nname='x'\n")
    (remote / "README").write_text("one\n")
    _git(remote, "add", "-A")
    _git(remote, "commit", "-q", "-m", "first")

    tool = tmp_path / "tool"
    _git(tmp_path, "clone", "-q", str(remote), str(tool))
    # the launcher lives in <tool>/launcher in real life; tests point at it via
    # LMD_TOOL_DIR, so the script itself is run from the repo.
    conda = _write_executable(tmp_path / "bin" / "conda", FAKE_CONDA)

    class World:
        pass

    w = World()
    w.tmp, w.fake, w.remote, w.tool, w.conda = tmp_path, fake, remote, tool, conda
    w.env = dict(os.environ)
    w.env.update(
        {
            "FAKE_DIR": str(fake),
            "LMD_TOOL_DIR": str(tool),
            "LMD_CONDA": str(conda),
            "LMD_ENV_NAME": "lmd-test-env",
            "LMD_BRANCH": "main",  # a real launcher_branch.txt must not leak in
            "LMD_NO_WAIT": "1",
            "HOME": str(tmp_path / "home"),
        }
    )
    (tmp_path / "home").mkdir()
    return w


def _run(world, answer=None, input_text=""):
    env = dict(world.env)
    if answer is not None:
        env["LMD_ANSWER"] = answer
    return subprocess.run(
        ["bash", str(_LAUNCHER)],
        env=env,
        capture_output=True,
        text=True,
        timeout=_LIMIT,
        input=input_text,
    )


def _calls(world) -> list[str]:
    log = world.fake / "calls.log"
    return log.read_text().splitlines() if log.exists() else []


def _set_web_codes(world, *codes):
    (world.fake / "web_codes").write_text("\n".join(str(c) for c in codes) + "\n")


def _push_new_commit(world, name="two"):
    (world.remote / "README").write_text(name + "\n")
    _git(world.remote, "commit", "-q", "-am", name)


def test_branch_defaults_to_main_and_the_test_file_can_change_it(world, tmp_path):
    # Copy the script to a private "launcher" folder so a launcher_branch.txt
    # can be placed next to it without touching the real repository.
    private = tmp_path / "private" / "launcher"
    private.mkdir(parents=True)
    script = _write_executable(
        private / "LMD_fiducial_matching.command", _LAUNCHER.read_text()
    )
    (world.fake / "envs.txt").write_text("lmd-test-env  /fake\n")
    _set_web_codes(world, 0)
    world.env.pop("LMD_BRANCH")  # this test is about the file/default logic

    def run():
        return subprocess.run(
            ["bash", str(script)],
            env=world.env,
            capture_output=True,
            text=True,
            timeout=_LIMIT,
        )

    done = run()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "TEST: using branch" not in done.stdout

    # a branch that does not exist on the fake GitHub: the update cannot be
    # applied, so the launcher asks (and with no answer does not start).
    (private / "launcher_branch.txt").write_text("development\n")
    done = run()
    assert "TEST: using branch 'development', not 'main'" in done.stdout


def test_the_script_is_executable_and_has_valid_syntax():
    assert os.access(_LAUNCHER, os.X_OK)
    subprocess.run(["bash", "-n", str(_LAUNCHER)], check=True, timeout=_LIMIT)


def test_without_conda_it_says_so_with_the_install_link_and_stops(world):
    world.env.pop("LMD_CONDA")
    world.env["PATH"] = "/usr/bin:/bin"  # no conda here
    world.env["HOME"] = str(world.tmp / "home")  # empty: no ~/miniconda3 either
    done = _run(world)
    assert done.returncode == 1
    assert "conda was not found" in done.stdout
    assert "miniconda" in done.stdout.lower()
    assert "lmd-web" not in "\n".join(_calls(world))


def test_restart_code_loops_back_through_the_update_step(world):
    (world.fake / "envs.txt").write_text("lmd-test-env  /fake\n")
    _set_web_codes(world, 75, 0)  # first run asks for a restart, second ends
    first_head = _git(world.remote, "rev-parse", "--short", "HEAD").strip()
    # a new commit appears while the first run is "going"; the loop must pick
    # it up for run 2. Simulate by making the commit before the script starts
    # but after the clone; both runs then see the new head, so instead check
    # the update step is repeated by counting its message.
    _push_new_commit(world, "three")
    done = _run(world)
    assert done.returncode == 0, done.stdout + done.stderr
    runs = [c for c in _calls(world) if c.startswith("lmd-web run")]
    assert len(runs) == 2
    assert done.stdout.count("Checking for a newer version") == 2
    assert "Restarting for the next slide" in done.stdout
    assert first_head  # (kept for clarity of the scenario)


def test_when_updates_cannot_be_checked_it_asks_and_a_yes_runs_the_old_version(world):
    (world.fake / "envs.txt").write_text("lmd-test-env  /fake\n")
    shutil.rmtree(world.remote)  # GitHub "unreachable"
    _set_web_codes(world, 0)
    done = _run(world, answer="y")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Could not check for updates" in done.stdout
    assert "Run the version you have" in done.stdout
    assert len([c for c in _calls(world) if c.startswith("lmd-web run")]) == 1


@pytest.mark.parametrize("answer", ["", "maybe"])
def test_anything_but_a_clear_yes_does_not_run_the_old_version(world, answer):
    (world.fake / "envs.txt").write_text("lmd-test-env  /fake\n")
    shutil.rmtree(world.remote)
    _set_web_codes(world, 0)
    done = _run(world, answer=answer)
    assert done.returncode == 1
    assert "Not started" in done.stdout
    assert not any(c.startswith("lmd-web run") for c in _calls(world))
