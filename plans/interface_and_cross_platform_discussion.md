# Ultimate interface and cross-platform delivery: discussion notes

Status: DISCUSSION, nothing decided yet. Written 2026-12-15 during an
Architect-mode design conversation. Open questions about data from other
instruments are deliberately parked until that data exists.

## Who and where

- Users: LMD operators and lab technicians, mostly NOT comfortable in a
  terminal. They run it at the LMD workstation.
- Platforms: wants Mac and Windows. Not assumed to be locked down.
- Developer constraint: develops on a Mac, cannot test on Windows.
- Docker was tried before and rejected: bad experience when files must be
  uploaded and selected.

## Findings from the existing design that affect the interface

1. The tool needs a human present: three interactive y/n gates (missing
   fiducial rescue, out-of-bounds targets proceed, include/exclude). No
   `--force`, no `--assume-yes`. A UI must not add a "run anyway" button.
2. Outputs people actually read: Markdown QC report, multi-page plots PDF,
   LMD import file. The operator's real job is reading the QC verdict.
3. Inputs: 3 PALMRobo files, a config, a few scalars. Planned additions
   (Plan Section 1.2.4): `--barcode`, `--fiducial-designation`.
4. Most of `QUICKSTART.txt` exists to work around conda / pip / activate /
   "do not type python". That is a packaging problem, not an interface
   problem, and a GUI alone does not fix it.

## Interface options considered

| Option | Verdict |
|---|---|
| A. Keep CLI, improve docs | Poor fit for the audience |
| B. Native desktop GUI (Tk/Qt) | Good UX, but un-testable on Windows from a Mac; packaging is the hard part |
| C. Local web UI (NiceGUI / FastAPI+HTML) | Leading candidate: browser rendering is uniform across OSes; reads local paths directly (no Docker upload problem) |
| D. Hosted web app | Wrong: data leaves the lab, hosting/auth overhead |
| E. Notebook | Wrong audience |

Leaning: keep the Python engine and CLI, add a thin local web UI on top.
Prefer NiceGUI (event-driven, maps to mid-run prompts) over Streamlit
(rerun model fits mid-run prompts badly).

## Key design change regardless of UI: separate engine from interface

`run_registration` and `run_preview_qc` currently call `input()` / `print`
directly. Inject a small interface (ask y/n, report, output location) so
CLI and UI are two thin adapters over one engine, and the UI layer can be
tested headlessly on the Mac. `prompt_fn` injection already exists and is
the pattern to extend.

## GitHub Actions (new to the developer)

Config file at `.github/workflows/*.yml`. GitHub supplies Windows/macOS/
Linux runners; a `strategy.matrix.os: [macos-latest, windows-latest]`
runs the same steps on both. Levels:

1. Run `pytest` on Windows + macOS on every push (small, biggest win).
2. Smoke-test the app starts on both OSes.
3. Build per-OS bundles (PyInstaller cannot cross-compile; the Windows
   build must happen on a Windows runner) and upload as artifacts.

Limits: cannot see or click a GUI on Windows; unsigned apps trigger
Gatekeeper / SmartScreen warnings. Defer signing.

Suggested order: (1) CI tests on both OSes, (2) engine/interface split,
(3) web UI + smoke test, (4) decide on bundling after real operators try it.

## Cross-platform audit of the current engine (2026-12-15)

Pure Python, `pathlib` throughout, matplotlib forced to `Agg`. No
subprocess / os.path / sys.platform / hard-coded paths found in `src/`.

Issues to fix (all small):

| # | Location | Issue |
|---|---|---|
| 1 | `cli.py` report `write_text` (two places) | no `encoding="utf-8"`; report contains the micro sign; Windows default is the locale code page |
| 2 | `cli.py` `print(report)` | legacy Windows console may fail or garble the micro sign |
| 3 | `config.py` `open(path)`; `core.py` `save_transform`/`load_transform` | no `encoding="utf-8"`; operators edit configs in Notepad |
| 4 | `parsers.py` generic CSV `open(..., newline="")` (two places) | no encoding; Excel on Windows may add a UTF-8 BOM; use `utf-8-sig` |
| 5 | `writer.py` output uses LF; real PALMRobo exports are CRLF | UNCONFIRMED whether the LMD accepts LF-only. Test a real import. Not Windows-specific. |
| 6 | File `simplifed_PALM_import:export_format.txt` | colon is illegal in Windows filenames; breaks checkout. Rename (tests/docs reference it) |
| 7 | `pyproject.toml` | `scipy` (and test-only `pypdf`) not declared; a plain pip install in CI would fail |

## DECISION (2026-12-16): macOS only

Windows (and Linux) are explicitly NOT supported. Reason: the developer can
only test on a Mac and cannot accept a deliverable running on a machine that
cannot be tested or supported remotely. Hosting was considered as a way to
serve Windows users through a browser, but a public upload endpoint adds a
"compromised host becomes a gateway into a larger network" risk (the concern
is the blast radius of the host, not data sensitivity), which is unacceptable
unless the host is fully isolated from the lab/institution network (managed
platform or separate cloud account). That option is not currently available,
so it is parked.

Consequences:
- The tool consumes and produces plain text files, so it does not have to run
  on the LMD workstation; any Mac can run it and files can be carried over.
- MUST CONFIRM: that operators have access to a Mac (the LMD control PC is
  likely Windows), and whether the lab Macs are Apple Silicon or Intel (a
  bundle built on one may not run on the other).
- The Windows items in the audit table above (items 1-4 encodings/BOM/console,
  6 colon filename) drop from "must fix" to "nice to have". Renaming the colon
  filename is still cheap insurance. Item 5 (LF vs CRLF in the LMD import
  file) is NOT platform-specific and still needs a real LMD import test. Item
  7 (scipy/pypdf not declared in pyproject.toml) is a real packaging bug on
  any OS.
- README and QUICKSTART should state "macOS only" plainly.
- A GitHub Actions pytest run on macos-latest remains a cheap safety net; a
  Windows runner is no longer needed.

Mac + Linux was raised as an alternative pairing (2026-12-16). Assessment:
much easier than Mac + Windows. Both are Unix-like (same path separator, LF
line endings, UTF-8 default, colon filenames legal), so the Windows audit
items mostly vanish. Key advantage: Linux failures are REPRODUCIBLE by the
developer, via GitHub Actions `ubuntu-latest` (free, the best-supported
runner) and via a Linux Docker container on the Mac used only as a TEST
environment (not as a delivery mechanism). Caveats: "Linux" varies by
distro/desktop (matters for native GUI windows, barely for CLI or
browser-based UI); floating-point results can differ in the last digits
between BLAS libraries (Accelerate vs OpenBLAS), so near-threshold
decisions are worth checking in CI; a Linux bundle depends on the base
distro's C library. Suggested stance: macOS = supported for users; Linux =
tested in CI (and a possible future server OS); Windows = unsupported.

CLARIFICATION (2026-12-16): the "browser-only UI" below is NOT a website and
nothing is hosted. The program runs entirely on the user's own computer and
simply uses their browser as its window; the small internal "server" only
answers that one computer (127.0.0.1), exists only while the program runs,
and is unreachable from any other machine. "Upload" below means the user
picking files from their own disk into the same local program.

Browser-only local UI on Mac + Linux (raised 2026-12-16): assessed as the
most predictable interface option for this platform pair. No native window,
web-view runtime or GUI toolkit; only a browser is needed, and Linux desktop
variety stops mattering. The UI can be tested end to end in CI on
macos-latest and ubuntu-latest with a headless browser (e.g. Playwright:
open page, supply files, click Run, check result). Failures are reproducible
by the developer from server logs.
- File selection: browsers never expose full paths. Either (a) an upload
  widget (the local server copies small text files into a per-run temp
  folder; the Docker pain does not recur because the server is on the user's
  own machine) or (b) a server-side file browser backed by Python listing the
  user's disk (real paths, no copy, some code to write and test).
- SECURITY (local browser UI, nothing hosted): the only real exposure is who
  can connect to the program's small internal server.
  1. Bind to 127.0.0.1 explicitly, never 0.0.0.0. NiceGUI defaults to
     0.0.0.0 outside native mode, which would let anyone on the user's
     Wi-Fi/campus network connect while the tool is open (the "accidental
     gateway" scenario). Add an automated test asserting the bind address so
     a later change cannot undo it.
  2. Require a random per-run token in the URL, which also defeats a hostile
     web page in another tab calling localhost.
  3. Write outputs only to a user-chosen folder, never use an input filename
     as a path, and cap fiducial count / file size (the correspondence search
     is O(N!), so this also stops a mistaken file from freezing the program).
  Not needed because nothing is hosted: logins, passwords, TLS certificates,
  rate limiting, host hardening. Pick a free port automatically.
- Residual (~1-2%) risk: very old browsers (state a minimum), extensions or
  proxies interfering with localhost, port conflicts, the Python install
  step itself (a launcher command or Mac .app can wrap it), and BLAS
  floating-point noise between platforms (caught by CI on both OSes).

Security notes gathered while discussing hosting (kept for reference if
hosting is ever revisited):
- The parsers never execute file content; config uses yaml.safe_load; no
  eval/exec/pickle/subprocess in src/. QC already fails hard on bad data.
- The main abuse risk of an upload endpoint is resource exhaustion: the
  correspondence search is O(N!) in fiducial count, so any hosted version
  needs a hard cap on N, file size and request time.
- Never use uploaded filenames on disk; per-job temp folders; auth in front
  of the app so scanners never reach it; host must be isolated from any
  network with anything valuable on it.

## DECISIONS (2026-12-16): UI form and fiducial limit

Mode selection (browser UI, runs locally):
- ONE form, not two screens. The LMD fiducials file is OPTIONAL: if given, the
  tool runs in Register mode; if omitted, it runs in Preview mode (preview's
  required inputs are a subset of register's). Most use will be Register.
- A banner always states the current mode and what it will produce.
  Operator accepted the banner as sufficient protection against running the
  wrong mode.

Form inputs (replaces today's CLI arguments):
- Instrument type is chosen from a list; the matching QC config is premade,
  ships with the tool and is looked up automatically. Operators no longer pick
  or pass a config file. (Today's --config stays as an admin/CLI option.)
- Target radius is typed by the operator.
- NO operator-typed fiducial-count field (rejected: duplicates what the file
  contains and can be mistyped).

Fiducial limit (verified against the code):
- N is NOT hardcoded; it is the row count of the LMD fiducial file
  (cli.py run_registration -> determine_fiducial_count, core.py). The
  instrument file only contributes its first N rows as fiducial candidates,
  so a big instrument file is harmless. But a fiducial file with too many rows
  drives an uncapped N! permutation search (find_best_correspondence,
  compute_r_worst_case, find_best_rigid_correspondence, and
  identify_missing_fiducial, which runs it N + N*(N-1) more times). 12 rows =
  479 million orderings = effectively a hang. Only a minimum (4) exists today.
- DECISION: hard limit of FIVE fiducials for now, built into the tool (not
  operator-entered, not on the form). More than 5 rows in a fiducial file
  stops the run immediately with a clear message, before any search starts.
  Fewer is still allowed down to the existing minimum of 4 (needed for the
  missing-fiducial rescue, which runs with 4 of 5). Applies to both
  lmd-register and lmd-preview-qc, and to the intended-fiducials file too,
  since it also drives the search. Implement next to MIN_FIDUCIALS in
  core.py determine_fiducial_count, with a named constant (MAX_FIDUCIALS = 5)
  so it is easy to raise later if the physical design changes, and tests
  for 4 and 5 (pass) and 6 (fails with the clear message).
- Note: plan Section 1.2.4 (designed, not implemented) will replace the
  positional "first N rows" split with an explicit fiducial designation from
  the imaging lab. The MAX_FIDUCIALS check is independent of that change.

## DECISION (2026-12-16): barcode check on the form

- Matches plan Section 1.2.4 (Option 1): the OPERATOR types or scans the
  slide's barcode; the tool checks that exact text (case-sensitive substring)
  appears in the filename of each covered file (LMD fiducials, instrument file,
  and the fiducial designation file when one exists). The intended-fiducials
  file is exempt (a generic pattern reused across slides).
- Rejected: deriving the barcode from the files (it would only prove the files
  agree with each other, not that they belong to the slide in hand) and the
  hybrid fallback (it weakens the check exactly when the operator skips it).
- ON BY DEFAULT: the barcode field is shown and required. An explicit
  "Ignore barcode check" checkbox turns it off.
- When the check is skipped, the banner and the QC report must say so
  prominently, so a result can never be mistaken for a verified one.
- In Preview mode (no LMD fiducials file) the barcode is checked against the
  instrument file (and designation file if any) when the field is filled in.
- Not yet implemented in the engine (Section 1.2.4 is design only); the UI
  field depends on that work.

## DECISION (2026-12-16): run-time output and prompts = "pseudo terminal" panel

- Barcode failure behavior: a clear error naming which file is missing the
  barcode and which barcode was expected; the run stops and nothing is
  produced (consistent with the tool's fail-hard design).
- Run-time display: NOT a real terminal emulator (xterm.js + pty is heavy and
  platform-sensitive). Instead a scrolling monospace text panel in the page
  that shows the same text the tool prints today, with the y/n questions
  shown inline in the same framed "=====" style, with Yes / No BUTTONS right
  under the question (buttons instead of typing y/n removes the typo risk;
  today any mistyped answer counts as "no" and stops the run).
- Why this is easy here: all output goes through a handful of print() calls
  (cli.py QC report banners) and all questions go through ONE function,
  _interactive_prompt, already injected as prompt_fn. The UI needs only
  (1) to capture/stream the engine's text into the panel and (2) to supply
  its own prompt_fn that shows the question and waits for a button click.
  Wording stays identical, so QUICKSTART/README text remains accurate.
- At the end the QC report appears in the same panel, with links to the plots
  PDF and the Markdown report.

REVISION (same day): prompts must NOT be limited to yes/no. Future questions
may need numbers or alphanumeric text (and possibly choices from a list).
Design: a question is a small piece of DATA handed from the engine to the
interface, carrying (a) the text, (b) the kind of answer (yes/no, free text,
number, choice from a list) and (c) optional limits (allowed options, numeric
range, text pattern). The engine never knows whether it is talking to a
terminal or a browser; it receives a VALIDATED answer.
- Browser: yes/no = two buttons; choice = buttons or dropdown; number = a
  number box that rejects text; free text = a text box.
- Terminal (kept for power users): y/n, a numbered list, input() that repeats
  until valid.
- Today's seam: cli._interactive_prompt(message) -> bool, injected as
  prompt_fn and called from core.py (resolve_out_of_bounds_targets twice,
  compare_measured_vs_intended once) and faked in tests. Generalize it while
  keeping the old yes/no calls working through a convenience wrapper (e.g.
  ask_yes_no) so existing callers and test fakes keep working.
- Rule 1: validation lives in the ENGINE, not the interface, so terminal and
  browser behave identically.
- Rule 2: no silent defaults; a question with no answer (page closed, blank
  box) counts as a stop (OperatorStop), never an assumed answer.

SIMPLIFICATION (2026-12-16, operator's direction): item 9 ("one entry point")
needs NO new engine code. The page looks at what the operator filled in when
Run is pressed: LMD fiducials file given -> call the existing run_registration;
not given -> call the existing run_preview_qc. That choice is a few lines in the
page layer (item 16). The two terminal commands are unchanged.

SIMPLIFICATION (2026-12-16, operator's direction, supersedes the "question as
data" design in the REVISION above): NO new prompt/validation module. The page
only has to behave like the command line: show the question text, hand back
exactly what the operator typed (as `input()` does), and let each question
apply its own rule to that text where it asks. The three existing yes/no
questions keep working as they do now (`prompt_fn(message) -> bool`), so
nothing in core.py or the existing tests changes. When the first question that
needs a number or text appears, handle the typed text for that question at that
point. Still binding: a blank or missing answer is a stop (OperatorStop), never
an assumed answer. Known existing exception, left as is and flagged for a later
decision: the second out-of-bounds question treats a blank answer as "exclude".
So item 8 (general prompt mechanism) needs no code now.

## DECISION (2026-12-16): outputs

- The GUI is for RUNNING the tool, not for browsing results. Operators do not
  get their outputs from the page; they open the saved files themselves.
  Showing results in the page is only worth doing if there is a simple way
  (e.g. the same text panel already used for run output, which will show the
  QC report text at the end). No embedded PDF/plot viewer.
- The operator picks an OUTPUT FOLDER on the form every run (no remembered
  folder, no automatic location), consistent with the "no silent defaults"
  principle. The three files (LMD import file, QC report .md, plots PDF) are
  written there, using the existing naming (<name>.txt, <name>_qc_report.md,
  <name>_plots.pdf); Preview mode writes preview_qc_report.md and
  preview_plots.pdf and NO LMD file.
- Today's --output is a FILE path and --output-dir (preview) is a folder; the
  form's single folder field maps to both, so the engine needs a base file name
  for Register mode (e.g. derived from the barcode, or a fixed name).
  DECIDED: with a barcode, the files are named after it:
  BARCODE_lmd_targets.txt, BARCODE_lmd_targets_qc_report.md,
  BARCODE_lmd_targets_plots.pdf. If the operator ticks "Ignore barcode check"
  and leaves the barcode empty, fall back to the fixed names lmd_targets.txt,
  lmd_targets_qc_report.md, lmd_targets_plots.pdf (a rerun then overwrites the
  earlier results in that folder). Preview mode: preview_qc_report.md and
  preview_plots.pdf (prefixed with the barcode when one is given, to be
  confirmed at implementation).
- Note: a barcode used in a filename must be checked for characters that are
  unsafe in filenames (slashes, "..", etc.) because it is typed or scanned by
  the operator; reject unsafe barcodes with a clear message.

## DECISION (2026-12-16): choosing input files

- Use the standard "Choose file" button (browser upload), with drag-and-drop
  onto the form as well. Each small text file is copied by the local program
  into a per-run temporary folder and deleted afterward. Rejected: a
  home-made folder browser (own code to build, test and maintain on every
  machine) and native dialogs (not available in browser-only mode).
- The Docker pain does not recur: the program runs on the same machine as
  the files, so the "upload" is a local copy.
- The tool learns only the file NAME, not its original location. The name is
  used for the barcode check and for display only. SAFETY RULE: an uploaded
  filename is never used to decide where anything is written; the tool
  generates its own safe temporary names (a name like ../../x must not write
  outside the temp folder).
- DECIDED: a browser cannot offer a native "choose folder" dialog that
  returns a path, so the OUTPUT FOLDER is a TEXT FIELD where the operator
  types or pastes the folder path (on a Mac they can drag the folder from
  Finder into it). The tool creates the folder if it is missing (the engine
  already does this: run_registration and run_preview_qc call
  mkdir(parents=True, exist_ok=True)).
  Rules for this field, since the operator supplies a path the tool writes to:
  expand "~", require an absolute path (or resolve it explicitly and show the
  resolved path on screen before writing), refuse an empty value, and report
  clearly if the folder cannot be created or written to. The path is the
  operator's own and is written to only by the local program, so there is no
  traversal concern like the uploaded-filename case; the files written inside
  it use the tool's own fixed names.
- DECIDED overwrite behavior: if files with the output names already exist in
  the chosen folder (e.g. a rerun for the same barcode), ASK the operator
  whether to overwrite, and overwrite ONLY on an explicit yes. A no (or no
  answer) stops the run and leaves the existing files untouched. This is one
  more question through the general prompt mechanism (yes/no kind) and is
  asked BEFORE any work or writing begins, so a declined run produces nothing
  (no partial set of old and new files).
  Note the QC-fail case: the QC report and plots PDF are written even when QC
  fails (the LMD file is not). The overwrite question therefore covers all
  three names, and a failed rerun must not leave a stale LMD file from an
  earlier PASS sitting next to a new FAIL report. DECIDED: when the operator
  confirms the overwrite, the old LMD file is DELETED at that point (together
  with the old report and plots), so a FAIL report can never sit next to an
  old PASS file. A declined overwrite deletes nothing.

## DECISION (2026-12-16): the page shows ALL terminal output

Audit of where terminal output comes from today (so nothing is missed):
1. y/n questions: input() in cli._interactive_prompt.
2. QC report banners + text: print() in cli.run_registration and preview_main.
3. "Stopped: ..." messages (operator said no, QC failed, file not found,
   Ctrl-C): print(..., file=sys.stderr) in cli._exit_with.
4. Parser warnings (e.g. file looks like a different instrument type than the
   one selected): logger.warning in parsers.select_parser. This is a real
   safety signal and must not be lost.
5. Unexpected Python tracebacks.
Rule (operator's direction, supersedes any browser-side styling idea): the
pseudo-terminal panel captures ALL of these channels (stdout, stderr, and the
logging system) in the order they happened and shows them EXACTLY as the
command line would. The operator sees the same output they would get running
from the command line. THE GUI ADDS NO WORDING OF ITS OWN: all text is
produced by the Python code, so everything is coded and tested in Python and
not in the browser, and the QUICKSTART/README descriptions of the output stay
accurate for both. A print() added later appears automatically.
- No red text, no collapsed "Details" section, no browser-side interpretation
  of errors. Tracebacks appear as they do in a terminal.
- _exit_with currently calls sys.exit; the UI needs those same messages as
  output it can show, without terminating the whole program. Part of the
  engine/interface split.

## DECISION (2026-12-16): install and launch = conda is a prerequisite

Operator's direction: conda is the install path. If an operator does not have
conda, they install it first; that's all. One install story, the one the
project already has (environment.yml + pip install -e .). The self-contained
options below (A: .app, B: installer script) are NOT being pursued; they are
kept only as a record of what was considered. Consequences:
- The QUICKSTART must say plainly "install conda first if you don't have it"
  (a Miniconda/Miniforge link and the one command to check `conda --version`).
- Ideally ONE launcher command (or double-clickable .command file) that
  activates the environment and starts the tool, so operators never type
  "conda activate" themselves. It must work even when the operator's shell
  has not been set up for conda (the QUICKSTART's "command not found" cases).
- A launcher should print clear, plain instructions if conda or the
  environment is missing, instead of a raw error.
- pyproject.toml must declare scipy (and the test-only pypdf as an extra)
  so `pip install -e .` inside the environment is complete.

Options considered and set aside (record only):
- A. Mac .app built with PyInstaller: nothing to install or type. Best match
  for "operators never see a setup failure". Must be built on macOS (GitHub
  Actions macos runner can build and smoke-test it). Apple Silicon vs Intel
  builds differ; confirm what the lab owns or build both. Unsigned apps show a
  Gatekeeper warning the first time (right-click > Open once; needs a
  half-page instruction sheet); signing/notarization needs an Apple developer
  account. Download is hundreds of MB (numpy/scipy/scikit-image/matplotlib).
- B. One-click installer script (.command) that installs a private Python
  (e.g. via uv) and a private environment, then a second double-click starts
  the tool. Works on Mac and Linux, easier to build/debug and update; needs
  internet at install time and shows a terminal window the first time.
(Superseded: an earlier "suggested path" of B for testers and A for operators
was dropped when conda was chosen as the prerequisite above.)

## DECISION (2026-12-16): launcher

- ONE double-clickable launcher (Mac: a .command file, which opens Terminal;
  the Terminal window shows the same output as the page and closing it stops
  the tool). It does BOTH jobs: on the first double-click it creates the conda
  environment and installs the tool (needs internet, a few minutes); after
  that it just starts. It must find conda by looking in the usual places
  (~/miniconda3, ~/anaconda3, ~/miniforge3, and what `conda` on PATH reports)
  because a double-clicked file does not inherit the operator's shell setup.
  If conda is not found it prints a plain message with the install link and
  says to double-click again afterwards, and it waits so the window does not
  vanish before the message can be read.
- First open of a downloaded .command file on macOS may be refused as from an
  "unidentified developer"; the operator right-clicks and chooses Open once.
  One line in the QUICKSTART.
- Workflow: slides are processed ONE AT A TIME. Slide on the LMD, measure LMD
  fiducials, run the tool, use the output target file to dissect the targets,
  then repeat with the next slide. The tool is restarted (or refreshed)
  between slides, and that triggers a fetch/pull from GitHub so each slide is
  processed with the latest code.
- ONE RUN PER START (operator's rule): a browser REFRESH does NOT start a new
  run and does NOT trigger an update. After a SUCCESSFUL run the form is
  LOCKED: the operator cannot process the next slide just by changing the
  inputs and pressing Run again. The only way to process another slide is to
  restart the tool, either by closing it and double-clicking the launcher
  again, or with a "Restart for next slide" button on the page, which ends the
  program and starts it again through the launcher (which does the pull). The
  restart clears the form and the output panel. This matters: a leftover
  barcode or file from the previous slide is exactly the silent mistake the
  barcode check exists to catch, and the restart guarantees every slide is
  processed with freshly updated code, a clean form and a clean log.
  (A plain refresh cannot safely update code in a running program, which is
  another reason it is not the trigger.)
- DECIDED: a run that does NOT succeed (QC failed, or the operator answered no
  and stopped it) leaves the form EDITABLE so the operator can fix the input
  and retry without restarting. ONLY a SUCCESSFUL run locks the form.
  Note for implementation: a retry can in principle be run on a different slide
  by changing the files and barcode; the barcode check (filenames must contain
  the typed barcode) is what guards that, and the overwrite question protects
  earlier results in the output folder. Raised, not decided: whether the
  barcode field should stay locked once any run has started.
- SAFEGUARDS because the code that judges every registration can change
  between slides without anyone choosing it:
  1. DECIDED (operator's call): operators pull the MAIN branch. No separate
     release branch or tags; the developer takes responsibility for what is
     pushed to main. (The risk, recorded: anything pushed to main reaches the
     lab on the next start, so main must always be in a releasable state.
     Safeguards 2-5 below still apply and partly offset this.)
  2. Print the version (commit id and date) at the top of the output panel and
     put it in every QC report, so every result says which code made it.
  3. If the update cannot be checked (no internet, GitHub unreachable), say so
     plainly and ASK: "Could not check for updates. Run the version you have
     (abc1234, date)?" It never silently runs an old version. CONFIRMED by the
     operator: the installed version runs only on an explicit yes.
  4. If the pull would conflict with local changes, stop with a plain message.
  5. After a pull, reinstall only if the dependency list changed.

## DECISION (2026-12-16): testing approach for this work

- TDD-LITE with automated tests: for each item, write the few tests that
  matter FIRST (see them fail), then implement, then see them pass. Not an
  exhaustive sweep; one test per real decision branch, as the project already
  does.
- ADVERSARIAL tests are required wherever input comes from a person or a file
  the tool does not control: over-long or wrong-type answers, blank answers,
  barcodes or uploaded names containing "../" or slashes, a 12-row fiducial
  file (must fail instantly, never reaching the factorial search), a path that
  is a file or read-only folder, a request without the token, a BOM or
  non-ASCII text in inputs. Keep each to the cheapest test that proves the
  tool refuses cleanly.
- MANUAL CHECKS at named points (A to K in the todo list): fresh environment,
  GitHub Actions run, real LMD import of an LF-only file, version stamp vs git
  log, the page in Safari and Chrome, a second device unable to reach the
  page, page output compared with the command line, two slides back to back,
  the launcher on Macs with and without conda, the network unplugged during
  update, and a first-time user following the QUICKSTART.
- The Windows-motivated quick fixes (UTF-8 encodings, BOM-tolerant CSV,
  colon-free filename, scipy/pypdf declared, UTF-8 console output) are
  INCLUDED as todo items 1 to 3; they are done because they make the code
  less environment-specific (and fix a real missing-dependency bug), not to
  support Windows.

## Parked / open

- Data and format questions about other instruments (awaiting data).
- Whether the LMD requires CRLF on import (needs a real test).
- Confirm that operators have access to a Mac (the LMD control PC is likely
  Windows); Mac/Linux only, Windows unsupported.
- Launcher details: one command or double-clickable .command file that
  activates the conda environment and starts the tool, with plain messages if
  conda or the environment is missing.
- Implementation order and the staged todo list (not yet written). Engine
  work implied by the decisions above: MAX_FIDUCIALS = 5 limit; barcode check
  (plan Section 1.2.4); general prompt mechanism; output capture (stdout,
  stderr, logging) without sys.exit; overwrite question; instrument-type to
  premade-config lookup (operators no longer pass --config); Preview/Register
  chosen by whether the LMD fiducials file is given; pyproject dependencies.

## DECISIONS AND FACTS RECORDED 2026-12-17 (built since the notes above)

- Item 22 (a test that drives a REAL browser, run in CI) is SKIPPED by the operator's
  decision: it needs Playwright (downloads whole browsers) which must then be kept up
  to date. Instead every request and button is tested at server level
  (tests/test_webapp_pages.py, test_webrun.py, test_webform.py), the page's script
  syntax was checked with node, and the operator's own look in Safari/Chrome covers the
  rest (manual checks E and G).
- The page: built-in `http.server` only (no framework). Bound to 127.0.0.1 only; the
  address is not a parameter of `make_server`. Free port chosen by the operating system.
  Every address contains a random per-run token (`secrets.token_urlsafe`); anything
  without it is 404 and does nothing. The text panel shows exactly what `run_captured`
  captured (live, via a shared buffer); the only sentence the page shows by itself is the
  Register/Preview banner, served from Python (`webform.mode_banner`).
- Questions on the page: the run blocks until a click; only "y"/"yes" is yes; anything
  else (blank, odd) is no; a question left open when the page goes away ends the run as a
  stop (`abandon`), never as yes.
- One run per start: a SUCCESSFUL run locks the form (`start` is refused with "Restart for
  next slide"); a failed or stopped run leaves it editable. Refresh does nothing.
- Uploads: size limits (2 MB per file, 8 MB per request, 2000 characters per field). Each
  upload is saved in its own private sub-folder of a per-run temporary folder, deleted
  afterwards. A plain original file name is kept (so the barcode check, which reads file
  NAMES, works unchanged); a name with a folder part, "..", control characters, padding
  or over 120 characters is replaced by the tool's own name.
- `lmd-web` ends with exit code 75 on "Restart for next slide" and 0 on a normal close.
  The launcher treats exactly 75 as "update and start again".
- Launcher (`launcher/LMD_fiducial_matching.command`): looks for conda on PATH and in
  ~/miniconda3, ~/anaconda3, ~/miniforge3, ~/mambaforge, /opt/..., Homebrew Caskroom;
  creates the environment on the first start; fetches `main` and fast-forwards on every
  start; if the fetch or the fast-forward fails it says so and asks "Run the version you
  have (id, date)?" (only a clear yes runs it); keeps the environment in step with
  environment.yml + pyproject.toml automatically: a stamp file (launcher/.env_stamp_<env
  name>, git-ignored) records the checksum it was last built from, and any mismatch (new pull, manual pull,
  or an earlier interrupted update) triggers `conda env update --prune` + `pip install -e`
  before the tool starts. Test hooks: LMD_CONDA,
  LMD_TOOL_DIR, LMD_ENV_NAME, LMD_ANSWER, LMD_NO_WAIT, LMD_BRANCH (used by the tests
  only; never needed by operators).
- The version stamp (item 15) is a LABEL, never a gate: unsaved changes are labelled, an
  unreadable git gives "Version: UNKNOWN (could not read git)", and the run still goes on.

## CORRECTIONS 2026-12-17 (found when the operator first tried the page)

- NO Yes/No BUTTONS. The earlier "pseudo terminal" note above that says "Yes / No
  BUTTONS" is SUPERSEDED by the operator's later direction (see "SIMPLIFICATION ...
  supersedes the question-as-data design"): the page behaves like the command line.
  A question shows a text box ("Your answer (y/n), then press Return:"); what the
  operator TYPES is handed to the question exactly as `input()` would hand it; only
  "y" or "yes" is yes, anything else (blank included) is no. Built wrongly first
  (buttons), fixed in d97ee96. When two notes disagree, the LATER operator direction
  wins; check for that before building.
- NO DEFAULT INSTRUMENT TYPE. The page's instrument list starts on an empty
  "Choose..." line; a run without a choice is refused in plain words (the command line
  already required --instrument-type). General rule: the tool never picks an answer
  for the operator (same principle as the barcode, the output folder and the
  overwrite question).
- A file that does not fit the chosen instrument type stops with ONE plain sentence
  ("Stopped: The instrument file 'x' cannot be read as type 'generic_csv': it has no
  'name' column ... Check that Instrument type matches the file."), via
  `parsers.InstrumentFileProblem` (a ValueError subclass) and `session.stop_message`.
  Same text on the page and the command line. Only the generic CSV reader was changed;
  the PALMRobo reader already raised plain ValueErrors (those still show as a
  traceback and could get the same treatment later).
- TEST SPEED: `tests/conftest.py` replaces the QC plots drawing with an instant
  placeholder file in every test except tests/test_plotting.py and tests marked
  `@pytest.mark.real_plots` (two in tests/test_cli.py). The whole suite went from
  about 58 s to about 25 s. Real PDF drawing is still checked (page counts 3 and 2).
- THE OPERATOR'S POINT ABOUT TESTING (2026-12-17, he was annoyed): do NOT make a tiny
  change and then run the whole suite out of reflex. It is wasteful and overly
  paranoid: in an interactive session every full run makes him wait about a minute,
  and nearly all of the ~700 tests have nothing to do with the small change. After a
  small change run at most the one or two test files that cover it, or nothing for an
  obviously safe change (wording, notes). Do not run the full suite as a habit, and not
  before every commit either, unless the change was wide.
