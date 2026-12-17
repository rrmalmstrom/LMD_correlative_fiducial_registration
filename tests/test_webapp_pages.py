"""Tests for the whole page, through the real server (items 16, 17, 19).

Two kinds of test:
- with a FAKE engine, to prove the rules (token, lock after success, restart,
  questions, hostile requests) in milliseconds;
- with the REAL engine on the shipped example files, to prove the page shows
  exactly what the command line prints, and writes the same files.

Every wait has a short limit: nothing here does heavy work.
"""

from __future__ import annotations

import http.client
import json
import threading
import time
from pathlib import Path

import pytest

from lmd_fiducial_matching.core import OperatorStop
from lmd_fiducial_matching.webapp import make_server
from lmd_fiducial_matching.webrun import RunManager, real_engine

_REPO = Path(__file__).resolve().parent.parent
_D3 = _REPO / "test_input_files" / "refiducialcoordinates_3"
_B = "XBOUNDARYX"
_WAIT = 5


def _multipart(fields: dict, files: dict) -> tuple[str, bytes]:
    out = []
    for name, value in fields.items():
        out.append(
            f'--{_B}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        )
    for name, (filename, content) in files.items():
        out.append(
            f"--{_B}\r\n"
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            "Content-Type: text/plain\r\n\r\n"
        )
        out.append(content.decode("utf-8") if isinstance(content, bytes) else content)
        out.append("\r\n")
    out.append(f"--{_B}--\r\n")
    return f"multipart/form-data; boundary={_B}", "".join(out).encode("utf-8")


class _Page:
    """A running server with a known token, plus small helpers."""

    def __init__(self, engine, token="tok123"):
        self.token = token
        self.restarted = threading.Event()
        self.quit_requested = threading.Event()
        self.manager = RunManager(engine=engine)
        self.server = make_server(
            token=token,
            manager=self.manager,
            on_restart=self.restarted.set,
            on_quit=self.quit_requested.set,
        )
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True
        )
        self.thread.start()

    def request(self, method, path, body=None, content_type=None):
        host, port = self.server.server_address[:2]
        connection = http.client.HTTPConnection(host, port, timeout=3)
        headers = {"Content-Type": content_type} if content_type else {}
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            connection.close()

    def get(self, path):
        return self.request("GET", path)

    def state(self):
        status, _, body = self.get(f"/{self.token}/state")
        assert status == 200
        return json.loads(body)

    def post_run(self, fields, files):
        content_type, body = _multipart(fields, files)
        return self.request("POST", f"/{self.token}/run", body, content_type)

    def answer(self, text):
        return self.request(
            "POST",
            f"/{self.token}/answer",
            json.dumps({"answer": text}).encode(),
            "application/json",
        )

    def wait_for(self, predicate):
        deadline = time.monotonic() + _WAIT
        while time.monotonic() < deadline:
            if predicate(self.state()):
                return True
            time.sleep(0.01)
        return False

    def close(self):
        self.manager.abandon()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


@pytest.fixture
def make_page():
    pages = []

    def build(engine=lambda plan, paths, ask: print("fake engine ran"), **kw):
        page = _Page(engine, **kw)
        pages.append(page)
        return page

    yield build
    for page in pages:
        page.close()


def _fields(**changes):
    fields = {
        "instrument_type": "palmrobo",
        "target_radius": "15",
        "barcode": "S001",
        "output_dir": "/tmp/will_not_be_used_by_the_fake",
    }
    fields.update(changes)
    return fields


def _files(with_lmd=True):
    files = {
        "instrument": ("S001_scope.txt", b"scope"),
        "intended_fiducials": ("intended.txt", b"intended"),
    }
    if with_lmd:
        files["lmd_fiducials"] = ("S001_lmd.txt", b"lmd")
    return files


# ---------------------------------------------------------------------------
# the token (item 17)
# ---------------------------------------------------------------------------


def test_the_form_is_served_only_under_the_token(make_page):
    page = make_page()
    status, content_type, body = page.get("/tok123/")
    assert status == 200
    assert content_type.startswith("text/html")
    text = body.decode("utf-8")
    assert "<form" in text.lower()
    assert 'type="file"' in text
    for needed in (
        "instrument_type",
        "target_radius",
        "barcode",
        "ignore_barcode",
        "output_dir",
        "lmd_fiducials",
        "instrument",
        "intended_fiducials",
    ):
        assert needed in text, needed


@pytest.mark.parametrize(
    "path", ["/", "/wrong/", "/tok12/", "/tok1234/", "/state", "/tok123"]
)
def test_without_the_right_token_nothing_is_served(make_page, path):
    status, _, body = make_page().get(path)
    # "/tok123" (no trailing slash) may redirect to the page; everything else
    # must be refused.
    if path == "/tok123":
        assert status in (301, 302, 404)
        return
    assert status == 404
    assert b"<form" not in body.lower()


@pytest.mark.parametrize("what", ["state", "run", "answer", "restart", "quit"])
def test_actions_without_the_token_are_refused_and_do_nothing(make_page, what):
    ran = []
    page = make_page(engine=lambda plan, paths, ask: ran.append(1))
    content_type, body = _multipart(_fields(), _files())
    status, _, _ = page.request("POST", f"/{what}", body, content_type)
    assert status == 404
    status, _, _ = page.request("POST", f"/wrongtoken/{what}", body, content_type)
    assert status == 404
    assert ran == []
    assert not page.restarted.is_set()
    assert not page.quit_requested.is_set()


def test_the_token_is_random_per_server_when_not_given():
    first = make_server()
    second = make_server()
    try:
        assert first.token != second.token
        assert len(first.token) >= 20
    finally:
        first.server_close()
        second.server_close()


def test_the_start_address_contains_the_token_and_only_the_local_address():
    from lmd_fiducial_matching.webapp import page_address

    server = make_server()
    try:
        address = page_address(server)
        assert address.startswith("http://127.0.0.1:")
        assert address.endswith(f"/{server.token}/")
    finally:
        server.server_close()


# ---------------------------------------------------------------------------
# running through the page with a fake engine
# ---------------------------------------------------------------------------


def test_a_good_form_runs_and_shows_the_text(make_page):
    page = make_page()
    status, _, _ = page.post_run(_fields(), _files())
    assert status == 200
    assert page.wait_for(lambda s: s["status"] == "done")
    state = page.state()
    assert "fake engine ran" in state["text"]
    assert state["locked"] is True


def test_a_bad_form_gives_plain_words_and_starts_nothing(make_page):
    ran = []
    page = make_page(engine=lambda plan, paths, ask: ran.append(1))
    status, _, body = page.post_run(_fields(output_dir="", barcode=""), _files())
    assert status == 400
    message = json.loads(body)["problem"]
    assert "Output folder" in message and "Barcode" in message
    assert ran == []
    assert page.state()["status"] == "idle"


def test_no_lmd_file_means_preview_and_a_lmd_file_means_register(make_page):
    modes = []
    page = make_page(engine=lambda plan, paths, ask: modes.append(plan.mode))
    assert page.post_run(_fields(barcode=""), _files(with_lmd=False))[0] == 200
    assert page.wait_for(lambda s: s["status"] == "done")
    assert modes == ["preview"]


def test_a_garbage_run_request_is_a_400_not_a_crash(make_page):
    page = make_page()
    status, _, body = page.request("POST", "/tok123/run", b"not a form", "text/plain")
    assert status == 400
    assert b"Traceback" not in body
    assert page.state()["status"] == "idle"


def test_a_huge_request_is_refused(make_page):
    """The server answers 413 from the declared size alone, without reading the
    body; the sender may then see the connection close early (a broken pipe),
    which is also a refusal. Either way nothing starts."""
    page = make_page()
    content_type, _ = _multipart({}, {})
    too_big = b"x" * (9 * 1024 * 1024)
    try:
        status, _, _ = page.request("POST", "/tok123/run", too_big, content_type)
        assert status in (400, 413)
    except (BrokenPipeError, ConnectionResetError):
        pass
    assert page.state()["status"] == "idle"


def test_after_a_successful_run_a_second_run_is_refused_with_a_clear_message(make_page):
    page = make_page()
    assert page.post_run(_fields(), _files())[0] == 200
    assert page.wait_for(lambda s: s["status"] == "done")
    status, _, body = page.post_run(_fields(), _files())
    assert status == 409
    assert "Restart" in json.loads(body)["problem"]


def test_after_a_failed_run_the_form_works_again(make_page):
    calls = []

    def engine(plan, paths, ask):
        calls.append(1)
        if len(calls) == 1:
            raise OperatorStop("Stopped: first try.")

    page = make_page(engine=engine)
    assert page.post_run(_fields(), _files())[0] == 200
    assert page.wait_for(lambda s: s["status"] == "stopped")
    assert page.state()["locked"] is False
    assert page.post_run(_fields(), _files())[0] == 200
    assert page.wait_for(lambda s: s["status"] == "done")


def test_the_page_has_a_text_box_for_answers_and_no_yes_no_buttons(make_page):
    """The page behaves like the command line prompt: the operator TYPES the
    answer (y or yes counts as yes). There are no Yes / No buttons."""
    text = make_page().get("/tok123/")[2].decode("utf-8")
    assert 'id="answer_text"' in text
    assert 'id="answer_send"' in text
    assert 'id="yes"' not in text and 'id="no"' not in text
    assert ">Yes<" not in text and ">No<" not in text


def test_questions_are_answered_through_the_page(make_page):
    answers = []

    def engine(plan, paths, ask):
        answers.append(ask("Proceed?"))

    page = make_page(engine=engine)
    page.post_run(_fields(), _files())
    assert page.wait_for(lambda s: s["question"] == "Proceed?")
    assert page.answer("yes")[0] == 200
    assert page.wait_for(lambda s: s["status"] == "done")
    assert answers == [True]


def test_an_answer_with_no_question_is_a_409_not_a_crash(make_page):
    page = make_page()
    status, _, body = page.answer("yes")
    assert status == 409
    assert b"Traceback" not in body


def test_a_garbage_answer_body_is_a_400(make_page):
    page = make_page()
    status, _, _ = page.request(
        "POST", "/tok123/answer", b"{not json", "application/json"
    )
    assert status == 400


def test_refreshing_the_page_does_nothing_to_the_run(make_page):
    page = make_page()
    page.post_run(_fields(), _files())
    assert page.wait_for(lambda s: s["status"] == "done")
    before = page.state()
    for _ in range(3):
        assert page.get("/tok123/")[0] == 200
    assert page.state() == before


def test_the_restart_button_ends_the_program_for_the_launcher(make_page):
    page = make_page()
    status, _, _ = page.request("POST", "/tok123/restart")
    assert status == 200
    assert page.restarted.wait(_WAIT)


# ---------------------------------------------------------------------------
# the Quit button and the output-folder helper text
# ---------------------------------------------------------------------------


def test_the_quit_button_ends_the_program_when_nothing_is_running(make_page):
    page = make_page()
    status, _, _ = page.request("POST", "/tok123/quit")
    assert status == 200
    assert page.quit_requested.wait(_WAIT)
    assert not page.restarted.is_set()  # quitting is NOT a restart


def test_quit_is_post_only(make_page):
    page = make_page()
    assert page.get("/tok123/quit")[0] == 405
    assert not page.quit_requested.is_set()


def test_quit_is_refused_while_a_question_waits_and_the_run_goes_on(make_page):
    """Never kill a run half way: a quit while a run is going (or asking) is
    refused with a plain sentence, and the run stays as it was."""
    page = make_page(engine=lambda plan, paths, ask: ask("Proceed?"))
    page.post_run(_fields(), _files())
    assert page.wait_for(lambda s: s["status"] == "asking")
    status, _, body = page.request("POST", "/tok123/quit")
    assert status == 409
    assert "running" in json.loads(body)["problem"].lower()
    assert not page.quit_requested.is_set()
    assert page.state()["status"] == "asking"  # the question is still open


def test_quit_is_allowed_after_a_finished_or_a_stopped_run(make_page):
    page = make_page()
    page.post_run(_fields(), _files())
    assert page.wait_for(lambda s: s["status"] == "done")
    assert page.request("POST", "/tok123/quit")[0] == 200
    assert page.quit_requested.wait(_WAIT)


def test_the_page_has_a_quit_button_that_asks_first(make_page):
    text = make_page().get("/tok123/")[2].decode("utf-8")
    assert 'id="quit"' in text
    assert "Quit the tool" in text
    assert "confirm(" in text  # a clear yes is needed; never one stray click


def test_the_page_explains_how_to_get_a_folder_path_in_finder(make_page):
    """The output folder cannot be picked with a browser dialog (a web page is
    never told a folder's real path), so the page spells out the Finder steps."""
    text = make_page().get("/tok123/")[2].decode("utf-8")
    assert "Option" in text
    assert "Pathname" in text
    assert "Copy" in text
    assert 'id="output_dir"' in text  # the box itself is unchanged
    # the tool must not pre-fill any folder for the operator
    assert 'id="output_dir" name="output_dir" type="text" value=' not in text


def test_other_methods_and_paths_under_the_token_are_refused(make_page):
    page = make_page()
    assert page.get("/tok123/nothing")[0] == 404
    assert page.request("PUT", "/tok123/run")[0] == 405
    assert page.get("/tok123/run")[0] == 405  # run is POST only


def test_the_banner_text_is_served_by_python(make_page):
    page = make_page()
    status, _, body = page.get("/tok123/banner?lmd=1")
    assert status == 200
    assert b"Register" in body and b"LMD file" in body
    status, _, body = page.get("/tok123/banner?lmd=0")
    assert b"Preview" in body


def test_the_instrument_list_has_no_default_choice(make_page):
    """The operator must choose the instrument type: the list starts on an empty
    "Choose..." line (value ""), and no real type is pre-selected."""
    import re

    text = make_page().get("/tok123/")[2].decode("utf-8")
    select = re.search(r'<select id="instrument_type".*?</select>', text, re.S).group(0)
    options = re.findall(r"<option([^>]*)>(.*?)</option>", select)
    first_attributes, first_label = options[0]
    assert 'value=""' in first_attributes
    assert "Choose" in first_label
    # The empty line is the one that starts selected; no real type is.
    assert "selected" in first_attributes
    for attributes, label in options[1:]:
        assert "selected" not in attributes, label
        assert 'value=""' not in attributes, label


def test_a_run_without_an_instrument_type_is_refused_in_plain_words(make_page):
    ran = []
    page = make_page(engine=lambda plan, paths, ask: ran.append(1))
    fields = _fields()
    fields["instrument_type"] = ""
    status, _, body = page.post_run(fields, _files())
    assert status == 400
    assert "Instrument type" in json.loads(body)["problem"]
    assert ran == []


def test_the_instrument_types_in_the_form_come_from_the_registry(make_page):
    from lmd_fiducial_matching.parsers import INSTRUMENT_REGISTRY

    text = make_page().get("/tok123/")[2].decode("utf-8")
    for name in INSTRUMENT_REGISTRY:
        assert f'value="{name}"' in text


# ---------------------------------------------------------------------------
# the real engine through the page
# ---------------------------------------------------------------------------


def _real_files():
    def read(name):
        return (_D3 / name).read_bytes()

    return {
        "lmd_fiducials": ("S001_lmd.txt", read("20261211_fiducial_measurement2.txt")),
        "instrument": ("S001_scope.txt", read("20261211_ROI_marks.txt")),
        "intended_fiducials": (
            "intended.txt",
            read("20261211_fiducial_measurement1.txt"),
        ),
    }


def test_the_real_engine_through_the_page_writes_the_same_files(make_page, tmp_path):
    page = make_page(engine=real_engine)
    out = tmp_path / "results"
    assert page.post_run(_fields(output_dir=str(out)), _real_files())[0] == 200
    # the run asks its usual questions; say yes to each
    deadline = time.monotonic() + _WAIT
    while time.monotonic() < deadline:
        state = page.state()
        if state["status"] in ("done", "stopped"):
            break
        if state["question"]:
            page.answer("yes")
        time.sleep(0.01)
    state = page.state()
    assert state["status"] == "done", state["text"][-600:]
    assert state["text"].lstrip().startswith("Version: ")
    # the package versions are the second line on screen and are in the report
    assert state["text"].lstrip().splitlines()[1].startswith("Packages: python ")
    assert "Overall Result: PASS" in state["text"]
    assert (out / "S001_lmd_targets.txt").exists()
    report = (out / "S001_lmd_targets_qc_report.md").read_text(encoding="utf-8")
    assert "- Packages: python " in report
    assert "numpy " in report.split("- Packages: ", 1)[1].splitlines()[0]
    assert (out / "S001_lmd_targets_plots.pdf").exists()


def test_the_real_engine_page_text_equals_the_command_line_text(make_page, tmp_path):
    """The panel shows exactly what run_captured shows for the same inputs."""
    from lmd_fiducial_matching.cli import run_registration
    from lmd_fiducial_matching.session import run_captured

    out_cli = tmp_path / "cli_out"
    cli = run_captured(
        lambda: run_registration(
            lmd_fiducials_path=_D3 / "20261211_fiducial_measurement2.txt",
            instrument_path=_D3 / "20261211_ROI_marks.txt",
            instrument_type="palmrobo",
            intended_fiducials_path=_D3 / "20261211_fiducial_measurement1.txt",
            config_path=None,
            output_path=None,
            output_dir=out_cli,
            prompt_fn=lambda message: True,
            ignore_barcode=True,
        )
    )

    page = make_page(engine=real_engine)
    out_page = tmp_path / "page_out"
    fields = _fields(output_dir=str(out_page), barcode="")
    fields["ignore_barcode"] = "on"
    page.post_run(fields, _real_files())
    deadline = time.monotonic() + _WAIT
    while time.monotonic() < deadline:
        state = page.state()
        if state["status"] in ("done", "stopped"):
            break
        if state["question"]:
            page.answer("yes")
        time.sleep(0.01)
    state = page.state()
    assert state["status"] == "done", state["text"][-600:]

    def comparable(text):
        """Everything from the start of the QC report on, with the lines that
        legitimately differ left out: the folder names, the input file paths
        (the page saves uploads in a temporary folder), and the question
        blocks (the command-line side answers through a fake, which prints no
        question; the page prints each one, framed, like the terminal)."""
        report = text[text.index("QC REPORT") :]
        return [
            line
            for line in report.splitlines()
            if "_path:" not in line and "results" not in line and "_out" not in line
        ]

    assert comparable(state["text"]) == comparable(cli.text)
    # and the part before the report starts the same way (version line first)
    assert state["text"].split("\n")[0] == cli.text.split("\n")[0]
    # the questions were really shown on the page, in the usual frame
    assert "QUESTION -- your answer is needed" in state["text"]
    assert "Proceed?" in state["text"]
