"""The local web page: a form in the operator's browser instead of typing
command-line arguments (plan: plans/interface_and_cross_platform_discussion.md).

Everything runs on the operator's OWN computer. Nothing is hosted, and no
other device can reach the page.

Design choices, and why:

- Python's built-in web server only. No framework: nothing extra to install,
  nothing that can go stale in the operator's conda environment.
- The address is NOT a parameter of `make_server`. The server is always bound
  to 127.0.0.1 (this computer only), so no caller, and no later edit to the
  page, can accidentally open the tool to other devices on the network.
- The port is chosen by the operating system (port 0), so a busy port can
  never stop the tool from starting.
- A random per-run TOKEN is part of every address (http://127.0.0.1:PORT/TOKEN/).
  Another program or web page on the same computer cannot guess it, so it
  cannot start a run or press Restart. Anything without the token is 404.
- Unknown paths and wrong request types get a short plain refusal with no
  detail about the computer (no file paths, no Python traceback).
- The page adds NO wording of its own about the run: the text panel shows
  exactly the text the engine produced (see session.run_captured). The only
  sentence the page shows by itself, the Register/Preview banner, is served by
  Python from `webform.mode_banner`.
"""

from __future__ import annotations

import json
import secrets
import socketserver
import sys
import threading
import webbrowser
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlsplit

from lmd_fiducial_matching.parsers import INSTRUMENT_REGISTRY
from lmd_fiducial_matching.webform import (
    MAX_UPLOAD_BYTES,
    FormProblem,
    mode_banner,
    parse_multipart,
    plan_run,
)
from lmd_fiducial_matching.webrun import RunManager, real_engine

# The one address the server may ever use: this computer only.
LOCAL_ADDRESS = "127.0.0.1"

# The program ends with this exit code when the operator presses "Restart for
# next slide". The launcher (item 20) treats exactly this code as "pull the
# latest code and start again"; any other ending means "the operator is done".
RESTART_EXIT_CODE = 75

# Questions are tiny; refuse anything bigger than this for them.
_MAX_ANSWER_BYTES = 4096

_PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LMD fiducial matching</title>
<style>
  body { font-family: -apple-system, Helvetica, Arial, sans-serif; margin: 24px auto;
         max-width: 880px; padding: 0 16px; color: #111; }
  h1 { font-size: 1.4em; }
  fieldset { border: 1px solid #bbb; margin: 12px 0; padding: 10px 14px; }
  legend { font-weight: 600; }
  label { display: block; margin: 8px 0 2px; }
  input[type=text], input[type=number], select { width: 100%; box-sizing: border-box;
         padding: 6px; font-size: 1em; }
  .drop { border: 2px dashed #999; border-radius: 6px; padding: 10px; margin-top: 4px; }
  .drop.over { background: #eef5ff; border-color: #2a6fdb; }
  #banner { font-weight: 600; padding: 10px; background: #f0f4ff; border-radius: 6px; }
  #problem { color: #a00; white-space: pre-wrap; margin: 8px 0; }
  #panel { background: #111; color: #eee; padding: 12px; border-radius: 6px;
           min-height: 160px; max-height: 520px; overflow: auto;
           white-space: pre-wrap; font-family: Menlo, Consolas, monospace;
           font-size: 0.85em; }
  button { font-size: 1em; padding: 8px 18px; margin: 6px 6px 6px 0; }
  #answers { display: none; }
  #answers.show { display: block; }
  .small { color: #555; font-size: 0.85em; }
</style>
</head>
<body>
<h1>LMD fiducial matching</h1>
<div id="banner">Loading...</div>
<form id="form" autocomplete="off">
<fieldset id="fields">
  <legend>Slide</legend>
  <label for="instrument_type">Instrument type</label>
  <select id="instrument_type" name="instrument_type">__INSTRUMENT_OPTIONS__</select>
  <label for="target_radius">Target radius</label>
  <input id="target_radius" name="target_radius" type="number" step="any" min="0" value="15">
  <label for="barcode">Barcode</label>
  <input id="barcode" name="barcode" type="text" maxlength="64">
  <label><input id="ignore_barcode" name="ignore_barcode" type="checkbox" value="on">
    Ignore barcode check</label>
</fieldset>
<fieldset id="filebox">
  <legend>Files (choose, or drag onto the box)</legend>
  <div class="drop" data-slot="lmd_fiducials">
    <label for="lmd_fiducials">LMD fiducials file (optional: leave empty for Preview)</label>
    <input id="lmd_fiducials" name="lmd_fiducials" type="file"></div>
  <div class="drop" data-slot="instrument">
    <label for="instrument">Instrument file</label>
    <input id="instrument" name="instrument" type="file"></div>
  <div class="drop" data-slot="intended_fiducials">
    <label for="intended_fiducials">Intended fiducials file</label>
    <input id="intended_fiducials" name="intended_fiducials" type="file"></div>
</fieldset>
<fieldset id="outbox">
  <legend>Results</legend>
  <label for="output_dir">Output folder (type or paste the folder path)</label>
  <input id="output_dir" name="output_dir" type="text">
  <div class="small">A web page cannot open a folder chooser that tells the tool where
    the folder really is, so the path must be pasted here. The easy way on a Mac:
    <ol>
      <li>In Finder, find the folder where the results should go (make a new folder first if needed).</li>
      <li>Right-click the folder, then HOLD DOWN the <b>Option</b> key. The menu item
        "Copy" changes to <b>Copy "&lt;folder name&gt;" as Pathname</b>. Click it.</li>
      <li>Click in the box above and paste (Command + V).</li>
    </ol>
    You can also drag the folder from Finder into the box. The folder is created if it does not exist.</div>
</fieldset>
<div id="problem"></div>
<button id="run" type="submit">Run</button>
</form>
<h2>Output</h2>
<div id="panel"></div>
<div id="answers">
  <label for="answer_text">Your answer (y/n), then press Return:</label>
  <input id="answer_text" type="text" autocomplete="off" maxlength="200">
  <button id="answer_send" type="button">Answer</button>
</div>
<div id="afterrun" style="display:none">
  <button id="restart" type="button">Restart for next slide</button>
</div>
<hr>
<button id="quit" type="button">Quit the tool</button>
<div id="quitnote" class="small"></div>
<script>
const BASE = "__BASE__";
const $ = (id) => document.getElementById(id);
const lmd = $("lmd_fiducials");

async function showBanner() {
  const r = await fetch(BASE + "banner?lmd=" + (lmd.files.length ? "1" : "0"));
  $("banner").textContent = await r.text();
}
lmd.addEventListener("change", showBanner);
showBanner();

// Drag and drop onto each file box.
document.querySelectorAll(".drop").forEach((box) => {
  const input = box.querySelector("input[type=file]");
  box.addEventListener("dragover", (e) => { e.preventDefault(); box.classList.add("over"); });
  box.addEventListener("dragleave", () => box.classList.remove("over"));
  box.addEventListener("drop", (e) => {
    e.preventDefault(); box.classList.remove("over");
    if (e.dataTransfer.files.length) {
      input.files = e.dataTransfer.files;
      input.dispatchEvent(new Event("change"));
    }
  });
});

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("problem").textContent = "";
  const r = await fetch(BASE + "run", { method: "POST", body: new FormData($("form")) });
  if (!r.ok) {
    let msg = "The run could not be started.";
    try { msg = (await r.json()).problem; } catch (_) {}
    $("problem").textContent = msg;
  }
});

async function answer(text) {
  await fetch(BASE + "answer", { method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answer: text }) });
}
// Like the command line prompt: the operator TYPES the answer; the program
// decides what it means (only y or yes is yes).
async function sendTypedAnswer() {
  const box = $("answer_text");
  const typed = box.value;
  box.value = "";
  await answer(typed);
}
$("answer_send").addEventListener("click", sendTypedAnswer);
$("answer_text").addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); sendTypedAnswer(); }
});

$("restart").addEventListener("click", async () => {
  await fetch(BASE + "restart", { method: "POST" });
  $("panel").textContent = "Restarting. You can close this tab; the launcher opens a new page.";
});

// Quit: needs a clear yes (never one stray click), and the program refuses
// while a run is going, so a run is never cut off half way.
$("quit").addEventListener("click", async () => {
  if (!confirm("Quit the tool? The page will stop working and the program will end.")) return;
  const r = await fetch(BASE + "quit", { method: "POST" });
  if (r.ok) {
    $("quitnote").textContent = "The tool has stopped. You can close this tab.";
    $("quit").disabled = true;
    quitting = true;
  } else {
    let msg = "The tool could not be stopped.";
    try { msg = (await r.json()).problem; } catch (_) {}
    $("quitnote").textContent = msg;
  }
});

let quitting = false;
async function poll() {
  if (quitting) return;
  try {
    const r = await fetch(BASE + "state");
    const s = await r.json();
    const panel = $("panel");
    const atBottom = panel.scrollTop + panel.clientHeight >= panel.scrollHeight - 20;
    if (panel.textContent !== s.text) {
      panel.textContent = s.text;
      if (atBottom) panel.scrollTop = panel.scrollHeight;
    }
    const asking = s.question !== null;
    const wasShown = $("answers").classList.contains("show");
    $("answers").classList.toggle("show", asking);
    if (asking && !wasShown) $("answer_text").focus();
    const running = s.status === "running" || s.status === "asking";
    const frozen = s.locked || running;
    document.querySelectorAll("#form input, #form select, #form #run").forEach((el) => {
      el.disabled = frozen;
    });
    $("afterrun").style.display = s.locked ? "block" : "none";
  } catch (_) { /* the program was closed; nothing to show */ }
  setTimeout(poll, 300);
}
poll();
</script>
</body>
</html>
"""


def _instrument_options() -> str:
    """The instrument list. It starts on an EMPTY "Choose..." line and no real
    type is pre-selected: the operator must choose one, and the run is refused
    (webform.plan_run) until they do. A silent default here could read a file
    with the wrong reader."""
    choose = '<option value="" selected disabled>Choose...</option>'
    return choose + "".join(
        f'<option value="{escape(name)}">{escape(name)}</option>'
        for name in sorted(INSTRUMENT_REGISTRY)
    )


def render_page(token: str) -> str:
    """The form page for this run's token."""
    return _PAGE_TEMPLATE.replace(
        "__INSTRUMENT_OPTIONS__", _instrument_options()
    ).replace("__BASE__", f"/{token}/")


class _Server(HTTPServer):
    """HTTPServer that carries the token, the run manager and the restart hook."""

    def server_bind(self) -> None:
        """Bind the socket WITHOUT Python's usual "what is this computer's full
        name?" lookup (`socket.getfqdn`). That lookup is a network question; on
        some machines (GitHub's Mac test machines were the proof) it can take a
        very long time, so the page never opened. The tool never uses that
        name: the address is always the fixed local address."""
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = port

    token: str
    manager: RunManager
    on_restart: Callable[[], None]
    on_quit: Callable[[], None]


class _Handler(BaseHTTPRequestHandler):
    server: _Server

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

    def _json(self, status: int, payload: dict) -> None:
        self._send(
            status,
            "application/json; charset=utf-8",
            json.dumps(payload).encode("utf-8"),
        )

    def _problem(self, status: int, message: str) -> None:
        self._json(status, {"problem": message})

    def _route(self) -> str | None:
        """The part of the path after the token, or None if the token is
        missing or wrong (the caller then answers 404 and does nothing)."""
        path = urlsplit(self.path).path
        prefix = f"/{self.server.token}/"
        if not path.startswith(prefix):
            return None
        if not secrets.compare_digest(path[: len(prefix)].encode(), prefix.encode()):
            return None
        return path[len(prefix) :]

    def _read_body(self, limit: int) -> bytes | None:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            return None
        if length < 0 or length > limit:
            return None
        return self.rfile.read(length)

    # -- GET ---------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 (name fixed by http.server)
        route = self._route()
        if route is None:
            self._refuse(404, "Not found.")
        elif route == "":
            self._send(
                200,
                "text/html; charset=utf-8",
                render_page(self.server.token).encode("utf-8"),
            )
        elif route == "state":
            self._json(200, self.server.manager.state())
        elif route == "banner":
            query = parse_qs(urlsplit(self.path).query)
            has_lmd = query.get("lmd", ["0"])[0] == "1"
            self._send(
                200,
                "text/plain; charset=utf-8",
                mode_banner(has_lmd).encode("utf-8"),
            )
        elif route in ("run", "answer", "restart", "quit"):
            self._refuse(405, "This request type is not allowed.")
        else:
            self._refuse(404, "Not found.")

    # -- POST --------------------------------------------------------------

    def do_POST(self) -> None:  # noqa: N802
        route = self._route()
        if route is None:
            self._refuse(404, "Not found.")
        elif route == "run":
            self._post_run()
        elif route == "answer":
            self._post_answer()
        elif route == "restart":
            self._json(200, {"ok": True})
            self.server.on_restart()
        elif route == "quit":
            self._post_quit()
        else:
            self._refuse(404, "Not found.")

    def _post_quit(self) -> None:
        """End the program, but never in the middle of a run: while a run is
        going or a question is waiting, the request is refused in plain words
        and nothing changes."""
        if self.server.manager.state()["status"] in ("running", "asking"):
            self._problem(
                409,
                "A run is still running. Wait for it to finish (or answer the "
                "question), then quit.",
            )
            return
        self._json(200, {"ok": True})
        self.server.on_quit()

    def _post_run(self) -> None:
        body = self._read_body(MAX_UPLOAD_BYTES)
        if body is None:
            self._problem(413, "The upload is too large or could not be read.")
            return
        try:
            fields, files = parse_multipart(self.headers.get("Content-Type", ""), body)
            plan = plan_run(fields, files)
        except FormProblem as problem:
            self._problem(400, str(problem))
            return
        try:
            self.server.manager.start(plan, files)
        except RuntimeError as problem:
            self._problem(409, str(problem))
            return
        self._json(200, {"ok": True})

    def _post_answer(self) -> None:
        body = self._read_body(_MAX_ANSWER_BYTES)
        if body is None:
            self._problem(400, "The answer could not be read.")
            return
        try:
            text = json.loads(body.decode("utf-8"))["answer"]
            if not isinstance(text, str):
                raise TypeError
        except (ValueError, KeyError, TypeError, UnicodeError):
            self._problem(400, "The answer could not be read.")
            return
        try:
            self.server.manager.answer(text)
        except RuntimeError as problem:
            self._problem(409, str(problem))
            return
        self._json(200, {"ok": True})

    # -- everything else ------------------------------------------------------

    def _method_not_allowed(self) -> None:
        self._refuse(405, "This request type is not allowed.")

    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_PATCH = _method_not_allowed

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # The operator's terminal shows the tool's own output only; the
        # per-request log lines of http.server would be noise there.
        return


def make_server(
    token: str | None = None,
    manager: RunManager | None = None,
    on_restart: Callable[[], None] | None = None,
    on_quit: Callable[[], None] | None = None,
) -> _Server:
    """Create (but do not start) the local server on a free port.

    Bound to `LOCAL_ADDRESS` only (there is no address parameter, on purpose).
    Port 0 asks the operating system for any free port; read it back from
    `server.server_address`. A random token is made when none is given.
    `on_restart` is called when the operator presses "Restart for next slide"
    (the launcher, item 20, ends the program and starts it again).
    `on_quit` is called when the operator presses "Quit the tool" and no run is
    going (the program then ends normally, so the launcher does NOT start again).
    """
    server = _Server((LOCAL_ADDRESS, 0), _Handler)
    server.token = token if token is not None else secrets.token_urlsafe(24)
    server.manager = manager if manager is not None else RunManager(engine=real_engine)
    server.on_restart = on_restart if on_restart is not None else (lambda: None)
    server.on_quit = on_quit if on_quit is not None else (lambda: None)
    return server


def page_address(server: _Server) -> str:
    """The address the operator opens: local address, this run's port, token."""
    host, port = server.server_address[:2]
    return f"http://{host}:{port}/{server.token}/"


def _wait_for_restart_or_close(
    server: _Server, restart_requested: threading.Event
) -> None:
    """Serve until `restart_requested` is set (the operator pressed "Restart
    for next slide" or "Quit the tool"; `main` tells them apart) or the program
    is closed (Ctrl-C in the terminal window). The server runs in a helper
    thread so this function can wait on the signal; a wait with a timeout keeps
    Ctrl-C responsive."""
    thread = threading.Thread(
        target=lambda: server.serve_forever(poll_interval=0.1), daemon=True
    )
    thread.start()
    try:
        while not restart_requested.wait(timeout=0.2):
            pass
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def main(argv: list[str] | None = None) -> int:
    """Entry point for the `lmd-web` console script: start the page.

    Prints the address (so it can be opened by hand if the browser does not
    open), asks the browser to open it, and runs until the operator closes the
    program (exit code 0) or presses "Restart for next slide" (exit code
    `RESTART_EXIT_CODE`, which the launcher treats as "update and start
    again"). The page and the terminal window show the same tool output.
    """
    # One signal ends the waiting; which button set it decides the exit code.
    stop_requested = threading.Event()
    restart_requested = threading.Event()

    def on_restart() -> None:
        restart_requested.set()
        stop_requested.set()

    server = make_server(on_restart=on_restart, on_quit=stop_requested.set)
    address = page_address(server)
    # flush=True everywhere: the tool now sits and waits, so text held back in
    # Python's buffer (it is buffered whenever the output is not a plain
    # screen) would look exactly like "nothing happens".
    print(
        "LMD fiducial matching is running. Open this address in your browser:",
        flush=True,
    )
    print(address, flush=True)
    print("To stop the tool, close this window or press Ctrl-C.", flush=True)
    try:
        webbrowser.open(address)
    except Exception:  # noqa: BLE001 - the address is printed; opening is a convenience
        print(
            "(Your browser could not be opened automatically; use the address above.)",
            flush=True,
        )
    try:
        _wait_for_restart_or_close(server, stop_requested)
    except KeyboardInterrupt:
        server.manager.abandon()
        print("\nStopped.", flush=True)
        return 0
    return RESTART_EXIT_CODE if restart_requested.is_set() else 0


if __name__ == "__main__":
    sys.exit(main())
