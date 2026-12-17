"""The local web page: a form in the operator's browser instead of typing
command-line arguments (plan: plans/interface_and_cross_platform_discussion.md).

Everything runs on the operator's OWN computer. Nothing is hosted, and no
other device can reach the page.

This is step 16a: the server only starts, listens, and serves the empty front
page. Later steps add the form's behaviour, the run button, the output panel,
the safety token (item 17) and the run lifecycle (item 19).

Design choices, and why:

- Python's built-in web server only. No framework: nothing extra to install,
  nothing that can go stale in the operator's conda environment.
- The address is NOT a parameter of `make_server`. The server is always bound
  to 127.0.0.1 (this computer only), so no caller, and no later edit to the
  page, can accidentally open the tool to other devices on the network.
- The port is chosen by the operating system (port 0), so a busy port can
  never stop the tool from starting.
- Unknown paths and any request other than GET get a short plain refusal with
  no detail about the computer (no file paths, no Python traceback).
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer

# The one address the server may ever use: this computer only.
LOCAL_ADDRESS = "127.0.0.1"

FRONT_PAGE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>LMD fiducial matching</title>
</head>
<body>
<h1>LMD fiducial matching</h1>
<p>The tool is running on this computer. The form is not built yet.</p>
</body>
</html>
"""


class _Handler(BaseHTTPRequestHandler):
    """Serves the front page for GET "/" and refuses everything else."""

    # Plain words only in refusals; never echo the request back.
    server_version = "LMDFiducialMatching"
    sys_version = ""

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # The page must never be cached: it is the live state of one run.
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _refuse(self, status: int, message: str) -> None:
        self._send(status, "text/plain; charset=utf-8", (message + "\n").encode())

    def do_GET(self) -> None:  # noqa: N802 (name fixed by http.server)
        # Only the exact front page. A query string is ignored; everything
        # else (including "..", encoded "..", and "//") is "not found".
        path = self.path.split("?", 1)[0]
        if path == "/":
            self._send(
                200,
                "text/html; charset=utf-8",
                FRONT_PAGE_HTML.encode("utf-8"),
            )
        else:
            self._refuse(404, "Not found.")

    def _method_not_allowed(self) -> None:
        self._refuse(405, "This request type is not allowed.")

    do_POST = _method_not_allowed
    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_PATCH = _method_not_allowed

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # The operator's terminal shows the tool's own output only; the
        # per-request log lines of http.server would be noise there.
        return


def make_server() -> HTTPServer:
    """Create (but do not start) the local server on a free port.

    Bound to `LOCAL_ADDRESS` only. Port 0 asks the operating system for any
    free port; read it back from `server.server_address`.
    """
    return HTTPServer((LOCAL_ADDRESS, 0), _Handler)
