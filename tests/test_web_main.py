"""Tests for the `lmd-web` start command (webapp.main).

The start command is the one thing the launcher runs. It must: start the local
server, print the address (with the secret token) so the operator can open it
by hand if the browser does not open, open the browser, keep running until the
program is closed, and end with a SPECIAL exit code when the operator presses
"Restart for next slide" so the launcher knows to pull updates and start again.
"""

from __future__ import annotations

import threading
import time

import pytest

from lmd_fiducial_matching import webapp
from lmd_fiducial_matching.webapp import RESTART_EXIT_CODE, main


def _run_main_in_thread(monkeypatch, opened):
    monkeypatch.setattr(webapp.webbrowser, "open", lambda url: opened.append(url))
    result = {}

    def body():
        try:
            result["code"] = main([])
        except SystemExit as exit_request:
            result["code"] = exit_request.code

    thread = threading.Thread(target=body, daemon=True)
    thread.start()
    return thread, result


def _wait(predicate, seconds=3):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_the_restart_exit_code_is_a_distinct_nonzero_number():
    assert RESTART_EXIT_CODE not in (0, 1, 2, 130)
    assert 1 < RESTART_EXIT_CODE < 126


def test_main_prints_the_address_opens_the_browser_and_restart_ends_it(
    monkeypatch, capsys
):
    import http.client
    import re

    opened = []
    thread, result = _run_main_in_thread(monkeypatch, opened)
    assert _wait(lambda: opened), "the browser was not asked to open"
    url = opened[0]
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/[A-Za-z0-9_-]{20,}/", url), url
    assert url in capsys.readouterr().out  # also printed, for opening by hand

    host_port, _, path = url[len("http://") :].partition("/")
    host, port = host_port.split(":")
    connection = http.client.HTTPConnection(host, int(port), timeout=2)
    connection.request("POST", "/" + path + "restart")
    assert connection.getresponse().status == 200
    connection.close()

    thread.join(timeout=3)
    assert not thread.is_alive(), "main did not end after Restart"
    assert result["code"] == RESTART_EXIT_CODE


def test_main_works_when_the_browser_cannot_be_opened(monkeypatch, capsys):
    """No browser (or it fails): the address is still printed and the server
    keeps running; the operator can open the address by hand."""

    def broken(url):
        raise OSError("no browser here")

    monkeypatch.setattr(webapp.webbrowser, "open", broken)
    monkeypatch.setattr(webapp, "_wait_for_restart_or_close", lambda server, ev: None)
    code = None
    try:
        code = main([])
    except SystemExit as exit_request:
        code = exit_request.code
    out = capsys.readouterr().out
    assert "http://127.0.0.1:" in out
    assert code in (0, None)


def test_the_console_script_is_declared():
    import tomllib
    from pathlib import Path

    pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
    scripts = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts["lmd-web"] == "lmd_fiducial_matching.webapp:main"
