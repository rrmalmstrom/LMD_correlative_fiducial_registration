"""Tests for the local web page server (item 16a).

Nothing here does real work, so everything is quick: the server checks for
shutdown every 0.01 s (not the 0.5 s default), every network call has a 2 s
limit, and a test that waits longer than that fails instead of hanging.

The server runs on the operator's own computer. Step 16a only proves the
basics: it starts on a free port, listens ONLY on this computer (127.0.0.1),
serves the empty form at "/", and refuses everything else cleanly.
Later steps add the form's behaviour, the safety token (item 17), the run
button and the output panel.
"""

from __future__ import annotations

import http.client
import socket
import threading

import pytest

from lmd_fiducial_matching.webapp import LOCAL_ADDRESS, make_server

_NETWORK_TIMEOUT_SECONDS = 2


@pytest.fixture
def running_server():
    server = make_server()
    thread = threading.Thread(
        target=lambda: server.serve_forever(poll_interval=0.01), daemon=True
    )
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


def _request(server, method, path, body=None):
    connection = http.client.HTTPConnection(
        *server.server_address[:2], timeout=_NETWORK_TIMEOUT_SECONDS
    )
    try:
        connection.request(method, path, body=body)
        response = connection.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()
    finally:
        connection.close()


# ---------------------------------------------------------------------------
# Where it listens (safety: only this computer)
# ---------------------------------------------------------------------------


def test_the_local_address_constant_is_loopback_only():
    assert LOCAL_ADDRESS == "127.0.0.1"


def test_the_server_is_bound_to_127_0_0_1_and_nothing_wider(running_server):
    host, port = running_server.server_address[:2]
    assert host == "127.0.0.1"
    assert host not in ("0.0.0.0", "", "::")
    assert port > 0


def test_make_server_has_no_way_to_choose_a_wider_address():
    """The address is not a parameter, so no caller (and no later change to the
    page) can accidentally open the tool to other devices."""
    with pytest.raises(TypeError):
        make_server(host="0.0.0.0")  # type: ignore[call-arg]


def test_each_server_gets_its_own_free_port():
    first = make_server()
    second = make_server()
    try:
        assert first.server_address[1] != second.server_address[1]
    finally:
        first.server_close()
        second.server_close()


def test_a_busy_port_never_stops_the_server_starting():
    """Some other program already holding a port must not matter: the server
    takes a different, free one."""
    blocker = socket.socket()
    blocker.bind(("127.0.0.1", 0))
    blocker.listen()
    busy_port = blocker.getsockname()[1]
    try:
        server = make_server()
        try:
            assert server.server_address[1] != busy_port
        finally:
            server.server_close()
    finally:
        blocker.close()


# ---------------------------------------------------------------------------
# What it serves
# ---------------------------------------------------------------------------


def _front(server):
    """The address of the front page: the token is part of it (item 17)."""
    return f"/{server.token}/"


def test_the_bare_address_without_the_token_serves_nothing(running_server):
    status, _, body = _request(running_server, "GET", "/")
    assert status == 404
    assert b"<form" not in body.lower()


def test_the_front_page_is_a_html_page(running_server):
    status, content_type, body = _request(running_server, "GET", _front(running_server))
    assert status == 200
    assert content_type.startswith("text/html")
    assert content_type.lower().replace(" ", "").endswith("charset=utf-8")
    text = body.decode("utf-8")
    assert "<html" in text.lower()
    assert "LMD" in text


def test_the_front_page_does_not_change_between_requests(running_server):
    first = _request(running_server, "GET", _front(running_server))[2]
    second = _request(running_server, "GET", _front(running_server))[2]
    assert first == second


@pytest.mark.parametrize(
    "path",
    [
        "/nothing",
        "/../etc/passwd",
        "/%2e%2e/%2e%2e/etc/passwd",
        "/index.html/../../secret",
        "/static/../../x",
    ],
)
def test_other_paths_are_refused_with_404_and_leak_nothing(running_server, path):
    status, _, body = _request(running_server, "GET", path)
    assert status == 404
    assert b"root:" not in body
    assert b"Traceback" not in body


def test_a_long_query_string_on_the_front_page_is_harmless(running_server):
    status, _, body = _request(
        running_server, "GET", _front(running_server) + "?x=" + "a" * 5000
    )
    assert status == 200
    assert b"Traceback" not in body


def test_a_double_slash_still_needs_the_token(running_server):
    """Python's own request parser turns a leading "//" into "/" before our
    code sees it (a deliberate Python safety fix). So "//TOKEN/" is the same
    as "/TOKEN/" (still needs the token), and "//" alone has no token."""
    status, _, body = _request(running_server, "GET", "//")
    assert status == 404
    assert b"<form" not in body.lower()
    status, _, _ = _request(running_server, "GET", "//wrongtoken/")
    assert status == 404


@pytest.mark.parametrize("method", ["PUT", "DELETE", "PATCH"])
def test_methods_other_than_get_and_post_are_refused(running_server, method):
    status, _, body = _request(
        running_server, method, _front(running_server), body=b"x=1"
    )
    assert status == 405
    assert b"Traceback" not in body


def test_a_post_to_the_front_page_does_nothing(running_server):
    status, _, body = _request(
        running_server, "POST", _front(running_server), body=b"x=1"
    )
    assert status == 404
    assert b"Traceback" not in body


def test_a_broken_request_does_not_stop_the_server(running_server):
    host, port = running_server.server_address[:2]
    raw = socket.create_connection((host, port), timeout=_NETWORK_TIMEOUT_SECONDS)
    try:
        raw.sendall(b"this is not http\r\n\r\n")
        raw.recv(4096)
    finally:
        raw.close()
    status, _, _ = _request(running_server, "GET", _front(running_server))
    assert status == 200
