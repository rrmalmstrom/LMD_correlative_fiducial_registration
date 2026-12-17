"""Tests for webrun.py: one run at a time, in the background, with the engine's
questions answered by button clicks (items 16d, 17 partly, 19).

The engine is replaced by a tiny fake here so every test is instant; the real
engine through the real server is exercised in tests/test_webapp_pages.py.

Rules proven here:
- ONE RUN PER START: after a SUCCESSFUL run the form is locked; a failed or
  stopped run leaves it open for a retry.
- Questions block the run until answered; a blank/odd answer is "no"; no
  answer ever means "yes".
- The text shown is exactly what run_captured captured, in order.
"""

from __future__ import annotations

import threading
import time

import pytest

from lmd_fiducial_matching.webform import RunPlan, UploadedFile
from lmd_fiducial_matching.webrun import RunManager, plain_file_name

_WAIT = 3  # seconds; nothing here does real work


def _plan(mode="register"):
    return RunPlan(
        mode=mode,
        instrument_type="palmrobo",
        target_radius=15,
        barcode="S001",
        ignore_barcode=False,
        output_dir="/tmp/out",
    )


def _files(with_lmd=True):
    files = {
        "instrument": UploadedFile("S001_scope.txt", b"scope"),
        "intended_fiducials": UploadedFile("intended.txt", b"intended"),
    }
    if with_lmd:
        files["lmd_fiducials"] = UploadedFile("S001_lmd.txt", b"lmd")
    return files


def _wait_until(predicate):
    deadline = time.monotonic() + _WAIT
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


def _finished(manager):
    return _wait_until(lambda: manager.state()["status"] in ("done", "stopped"))


def _engine(body):
    """Build a fake engine: body(plan, paths, prompt_fn) runs in the thread."""
    return body


def test_a_new_manager_is_idle_with_an_empty_panel():
    manager = RunManager(engine=lambda plan, paths, ask: None)
    state = manager.state()
    assert state["status"] == "idle"
    assert state["text"] == ""
    assert state["question"] is None
    assert state["locked"] is False


def test_a_successful_run_shows_the_engine_text_and_locks_the_form():
    def engine(plan, paths, ask):
        print("hello from the engine")

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    state = manager.state()
    assert state["status"] == "done"
    assert "hello from the engine" in state["text"]
    assert state["exit_code"] == 0
    assert state["locked"] is True


def test_the_engine_gets_the_plan_and_the_saved_files():
    seen = {}

    def engine(plan, paths, ask):
        seen["plan"] = plan
        seen["paths"] = dict(paths)
        seen["content"] = {k: open(v, "rb").read() for k, v in paths.items()}

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    assert seen["plan"].mode == "register"
    assert set(seen["paths"]) == {"lmd_fiducials", "instrument", "intended_fiducials"}
    assert seen["content"]["instrument"] == b"scope"
    assert seen["content"]["lmd_fiducials"] == b"lmd"


def test_a_plain_original_name_is_kept_so_the_barcode_check_can_read_it():
    seen = {}

    def engine(plan, paths, ask):
        seen["name"] = paths["instrument"].name

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    assert seen["name"] == "S001_scope.txt"


@pytest.mark.parametrize(
    "hostile",
    ["../../x.txt", "/etc/passwd", "a/b.txt", "a\\b.txt", "..", ".", "x\x00y.txt"],
)
def test_a_hostile_name_never_decides_where_a_file_is_written(hostile):
    seen = {}

    def engine(plan, paths, ask):
        seen["path"] = paths["instrument"]
        seen["parent"] = paths["instrument"].parent.parent

    manager = RunManager(engine=engine)
    files = _files()
    files["instrument"] = UploadedFile(hostile, b"scope")
    manager.start(_plan(), files)
    assert _finished(manager)
    # Whatever name was sent, the file landed inside the run's own folder
    # (two levels up from the file is the temporary run folder) and its name
    # is the tool's own.
    assert seen["path"].name == "instrument.txt"
    assert ".." not in seen["path"].parts


@pytest.mark.parametrize(
    "name,expected",
    [
        ("S001_scope.txt", "S001_scope.txt"),
        ("scope data (1).csv", "scope data (1).csv"),
        ("../x", None),
        ("a/b", None),
        ("a\\b", None),
        ("..", None),
        (".", None),
        ("", None),
        (" padded.txt ", None),
        ("x" * 500, None),
        ("tab\there.txt", None),
        ("nul\x00.txt", None),
    ],
)
def test_plain_file_name_accepts_only_plain_names(name, expected):
    assert plain_file_name(name) == expected


def test_the_temporary_folder_is_deleted_after_the_run():
    seen = {}

    def engine(plan, paths, ask):
        seen["folder"] = next(iter(paths.values())).parent.parent

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    assert not seen["folder"].exists()


def test_the_temporary_folder_is_deleted_even_when_the_engine_crashes():
    seen = {}

    def engine(plan, paths, ask):
        seen["folder"] = next(iter(paths.values())).parent.parent
        assert seen["folder"].exists()
        raise RuntimeError("boom")

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    assert not seen["folder"].exists()


def test_a_crash_is_shown_with_its_traceback_like_a_terminal_and_does_not_lock():
    def engine(plan, paths, ask):
        raise RuntimeError("boom")

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    state = manager.state()
    assert state["status"] == "stopped"
    assert "Traceback" in state["text"] and "boom" in state["text"]
    assert state["exit_code"] == 1
    assert state["locked"] is False


def test_a_stopped_run_shows_the_stop_message_and_leaves_the_form_open():
    from lmd_fiducial_matching.core import OperatorStop

    def engine(plan, paths, ask):
        print("working")
        raise OperatorStop("Stopped: you chose not to proceed.")

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    state = manager.state()
    assert state["status"] == "stopped"
    assert "Stopped: you chose not to proceed." in state["text"]
    assert state["exit_code"] == 1
    assert state["locked"] is False


def test_after_a_failed_run_the_form_can_be_submitted_again():
    calls = []

    def engine(plan, paths, ask):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("first try fails")

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _finished(manager)
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["status"] == "done")
    assert len(calls) == 2
    # the second run starts with a clean panel
    assert "first try fails" not in manager.state()["text"]


def test_after_a_successful_run_a_second_start_is_refused():
    manager = RunManager(engine=lambda plan, paths, ask: None)
    manager.start(_plan(), _files())
    assert _finished(manager)
    with pytest.raises(RuntimeError, match="[Rr]estart"):
        manager.start(_plan(), _files())


def test_a_start_while_a_run_is_going_is_refused():
    release = threading.Event()

    def engine(plan, paths, ask):
        release.wait(_WAIT)

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    try:
        with pytest.raises(RuntimeError, match="already"):
            manager.start(_plan(), _files())
    finally:
        release.set()
        assert _finished(manager)


# ---------------------------------------------------------------------------
# questions
# ---------------------------------------------------------------------------


def _asking_engine(answers_seen):
    def engine(plan, paths, ask):
        answers_seen.append(ask("Proceed with this?"))

    return engine


def test_a_question_waits_for_a_click_and_yes_continues():
    answers = []
    manager = RunManager(engine=_asking_engine(answers))
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    state = manager.state()
    assert state["status"] == "asking"
    assert state["question"] == "Proceed with this?"
    assert answers == []  # still waiting
    manager.answer("yes")
    assert _finished(manager)
    assert answers == [True]


def test_no_means_false_and_the_run_can_stop_on_it():
    answers = []
    manager = RunManager(engine=_asking_engine(answers))
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    manager.answer("no")
    assert _finished(manager)
    assert answers == [False]


@pytest.mark.parametrize("odd", ["", " ", "maybe", "YES PLEASE", "1", "true"])
def test_anything_that_is_not_a_clear_yes_counts_as_no(odd):
    answers = []
    manager = RunManager(engine=_asking_engine(answers))
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    manager.answer(odd)
    assert _finished(manager)
    assert answers == [False]


def test_the_question_text_is_framed_like_the_terminal_shows_it():
    manager = RunManager(engine=_asking_engine([]))
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    assert "QUESTION" in manager.state()["text"]
    assert "Proceed with this?" in manager.state()["text"]
    manager.answer("yes")
    assert _finished(manager)


def test_the_answer_is_echoed_into_the_panel_like_a_typed_answer():
    manager = RunManager(engine=_asking_engine([]))
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    manager.answer("yes")
    assert _finished(manager)
    assert "yes" in manager.state()["text"].lower().split("proceed with this?")[-1]


def test_an_answer_with_no_question_waiting_is_refused():
    manager = RunManager(engine=lambda plan, paths, ask: None)
    with pytest.raises(RuntimeError, match="[Nn]o question"):
        manager.answer("yes")


def test_two_questions_in_a_row_are_each_answered_in_turn():
    answers = []

    def engine(plan, paths, ask):
        answers.append(ask("first?"))
        answers.append(ask("second?"))

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] == "first?")
    manager.answer("yes")
    assert _wait_until(lambda: manager.state()["question"] == "second?")
    manager.answer("no")
    assert _finished(manager)
    assert answers == [True, False]


def test_a_question_nobody_answers_never_becomes_yes():
    """Closing the page leaves the question open; stopping the manager makes
    the waiting run end as a STOP, never as an assumed yes."""
    answers = []
    manager = RunManager(engine=_asking_engine(answers))
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    manager.abandon()
    assert _finished(manager)
    assert answers == []  # the engine never got a yes (it was stopped)
    assert manager.state()["status"] == "stopped"
    assert manager.state()["locked"] is False


def test_a_real_operator_stop_through_the_fake_engine_shows_the_short_message():
    from lmd_fiducial_matching.core import OperatorStop

    def engine(plan, paths, ask):
        if not ask("Continue?"):
            raise OperatorStop("Stopped: you chose not to proceed.")

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _wait_until(lambda: manager.state()["question"] is not None)
    manager.answer("no")
    assert _finished(manager)
    assert "Stopped: you chose not to proceed." in manager.state()["text"]
    assert manager.state()["locked"] is False


def test_the_state_text_grows_while_the_run_goes_on():
    release = threading.Event()

    def engine(plan, paths, ask):
        print("step one", flush=True)
        release.wait(_WAIT)
        print("step two", flush=True)

    manager = RunManager(engine=engine)
    manager.start(_plan(), _files())
    assert _wait_until(lambda: "step one" in manager.state()["text"])
    assert "step two" not in manager.state()["text"]
    assert manager.state()["status"] == "running"
    release.set()
    assert _finished(manager)
    assert "step two" in manager.state()["text"]
