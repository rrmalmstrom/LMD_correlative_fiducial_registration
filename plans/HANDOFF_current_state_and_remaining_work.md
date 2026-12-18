# HANDOFF: current state and remaining work

## HOW TO COMMUNICATE WITH THE OPERATOR (READ FIRST, added 2026-12-16)

The operator could NOT see most of the agent's ordinary text replies in the
VS Code chat panel (Zoo Code). Only the text inside an `ask_followup_question`
box reliably reached them. They became very frustrated after repeatedly asking
questions that seemed to be ignored. Follow these rules:

1. Put EVERY answer to the operator in the `ask_followup_question` question
   text. Do not rely on ordinary assistant text, and never write anything
   important only there.
2. When the operator asks something, ANSWER IT FIRST, in full, inside that
   box. Do not run commands or edit files in the same turn unless they told
   you to. Rejected commands mean "talk to me first".
3. Ask at most one question, only after the answer, and only if really needed.
   The suggested replies are options only; they are not the answer.
4. Plain, short language. No jargon. If they say they do not understand, say it
   again more simply instead of asking a new question.
5. When the operator proposes a change of plan, discuss it (is it better? any
   problem? simpler or more complicated?) before acting.
6. Give the exact text to paste for any terminal command, INSIDE the box, and
   say exactly what success looks like. Never assume they saw it elsewhere.
7. Never use `attempt_completion`; this is an interactive session.
8. (added 2026-12-17) COMMANDS AND TESTS MUST BE QUICK AND FEW. The operator watches an
   interactive session and every command can need his approval. After a small change
   run at most the one or two test files that cover it, or nothing for an obviously
   safe change (wording, notes). NEVER run the whole suite out of reflex after a tiny
   change; he called that annoying and overly paranoid. No throw-away scripts that start
   servers or wait on programs (two of them hung and cost him minutes). Do not run extra
   checks he did not ask for. Keep every command to seconds.
9. (added 2026-12-17) WHEN NOTES DISAGREE, THE LATER OPERATOR DIRECTION WINS. The page was
   first built with Yes/No buttons from an older note, but his later direction said the
   page must behave like the command line (he types the answer). Re-read the notes for a
   conflict BEFORE building. He also does not want the tool to pick any answer for him
   (no default instrument type, no assumed barcode, and so on).
10. (added 2026-12-17) Say what a technical word means the first time ("parser" confused
   him). When he asks "what are you doing?", stop and answer in plain words first.

Written 2026-12-16 so a new agent can continue. Read this first, then
`plans/interface_and_cross_platform_discussion.md` (the full decisions record).

## RULES THE OPERATOR HAS SET (follow these exactly)

1. **Do not mark anything complete until the operator has confirmed it.** Items
   that need a manual check by the operator stay "in progress" until the operator
   reports the result. The operator was angry that items were marked done early.
2. **Work one step at a time.** Give ONE instruction, wait for the answer, then
   the next. Do not stack questions, and do not ask a question when the operator
   has asked one: **answer the operator's question first, in plain words.**
3. **Do not push to `main` on your own.** All work goes on the `development` branch.
   Operators pull `main`, so merging to `main` is effectively a release and only the
   operator decides that. (2026-12-17: the operator told the agent to fast-forward `main`
   to `development`; `main` is now `0487859`, the same as `development`.)
   (2026-12-17: the operator said `development` may be pushed ANY time, without asking.)
4. **Do not wait on the GitHub macOS CI job.** It is slow (queues for minutes).
   The operator decided: macOS CI is checked ONCE at the END of all the work, not
   after each step. Ubuntu CI is fast and is the one to check.
5. Use TDD-lite (a few tests first, see them fail, then implement), include
   adversarial tests for anything that takes outside input, and give manual
   checks at sensible points. Do not go overboard.
6. The platform decision: **macOS is supported, Linux is tested in CI, Windows is
   explicitly unsupported.** Everything runs locally on the user's own computer;
   nothing is hosted.
7. The operator is not comfortable in a terminal. When asking them to run
   something, give the exact line to paste and say exactly what a success looks
   like. Note: a command that succeeds may print NOTHING (that happened with
   `conda env remove`); say so up front so they are not left guessing.

## BRANCH / REPO STATE (updated 2026-12-17, end of session)

- Repo: `/Users/RRMalmstrom/Desktop/Programming/LMD_fiducial_matching`
- Remote: `https://github.com/rrmalmstrom/LMD_correlative_fiducial_registration.git`
- 2026-12-17 (end): `development` = `origin/development` = `main` = `origin/main` = `0487859`
  ("Launcher: update the conda environment automatically ..."). The operator ordered the
  merge ("merge with main and push"); it was a fast-forward. Operators who double-click the
  launcher now get this code, and their first start does ONE environment update (no stamp
  file yet). Earlier in this file, `aafc97f` / `13e554f` are history, no longer the heads.
  CI for this change: Ubuntu job green and macOS job green (both reported by the operator,
  2026-12-17); whole suite also ran locally once, 735 passed. Not validated on the real conda:
  the manual `git pull` case and the failed-update-is-retried case (fake-conda tests only).
- Conda env for developing: `lmd-fiducial-matching`. After `git pull` (or when a new
  console command such as `lmd-web` was added) run `pip install -e ".[test]"` again,
  otherwise the new command does not exist (that is exactly why `lmd-web` "did nothing"
  the first time the operator tried it).
- Tests: about 715, whole suite about 25 s (`tests/conftest.py` replaces the QC plots
  drawing by an instant placeholder in every test except `tests/test_plotting.py` and
  tests marked `@pytest.mark.real_plots`). Use the python of the env directly for speed:
  `/Users/RRMalmstrom/anaconda3/envs/lmd-fiducial-matching/bin/python -m pytest <file> -q`.
  See rule 8 above: run only the file you touched.

## WHAT IS DONE

Confirmed by the operator:
- Items 1-5 (earlier): dependency declarations, UTF-8 fixes, MAX_FIDUCIALS = 5, GitHub
  Actions. Manual checks A (fresh environment + QUICKSTART) and D (version stamp matches
  `git log`) passed. Item 14 (overwrite question) confirmed.
- Items 7-15: `session.py` (`run_captured`, `stop_message`), shipped QC settings
  (`--config` optional), barcode check, output names from the barcode, output folder
  check, overwrite question, version stamp (`version.py`).
- THE PAGE WORKS (operator: "the page worked", 2026-12-17, after the fixes below). Built
  and committed, looked at by the operator: `lmd-web` (`webapp.main`) starts a form in the
  browser. `webapp.py` (built-in `http.server`, 127.0.0.1 only, free port, random per-run
  token in every address, form, `/state` polling, `/run`, `/answer`, `/restart`,
  `/banner`), `webform.py` (multipart parsing, size limits, `plan_run`, `mode_banner`),
  `webrun.py` (`RunManager`: one run at a time in a background thread through
  `run_captured`; a question blocks the run; only "y"/"yes" is yes; the form locks after a
  SUCCESSFUL run; a failed or stopped run leaves it open; uploads in private temporary
  sub-folders, only a plain original file name is kept so the barcode check can read it).
  `lmd-web` ends with exit code 75 on "Restart for next slide".
- Fixes the operator asked for after his first try (2026-12-17): NO default instrument
  type (list starts on "Choose..."; a run without a choice is refused); questions are
  answered by TYPING in a text box (NO Yes/No buttons); a file that does not fit the chosen
  instrument type stops with one plain "Stopped: ..." sentence (`InstrumentFileProblem`).
- Docs: README.md and QUICKSTART.txt are up to date (QUICKSTART example lines were run).
- Item 22 (real-browser test in CI): SKIPPED by the operator's decision.

Built, NOT yet run by the operator:
- Items 20-21: `launcher/LMD_fiducial_matching.command` (double-click): finds conda,
  creates the environment on the first start, fetches `main` on every start, ASKS before
  running the installed version if the update cannot be checked or applied (only a clear
  yes runs it), updates the environment whenever it no longer matches `environment.yml` /
  `pyproject.toml` (stamp-based, see the newest UPDATE below), loops on exit code 75. Tested
  against a fake conda and a throw-away git repo (`tests/test_launcher.py`) and, for the
  environment step, once against the real conda in a throw-away environment. NEVER tried on
  a real Mac by double-click.

## UPDATE 2026-12-17 (latest): automatic environment update, stamp-based

- The operator asked that nobody ever has to update the conda environment by hand. The
  launcher no longer compares files "before and after the git update" (that missed a manual
  `git pull` and forgot an interrupted update). Instead a one-line STAMP file,
  `launcher/.env_stamp_<environment name>` (git-ignored, next to the launcher), holds the
  checksum (`cksum`) of `environment.yml` + `pyproject.toml` that the environment was last
  SUCCESSFULLY built from.
  On every start (after the git step, also when the operator chose to run the old version)
  the launcher compares: environment missing -> `conda env create`; stamp missing or
  different -> `conda env update --prune`; either way then `pip install -e` and only then the
  stamp is written. A failed step stops with a message and leaves the stamp alone, so the next
  start retries. If the stamp cannot be written it says so (never silent); the tool still runs.
- REAL-CONDA FINDING (why the stamp is NOT inside the conda environment): the first design
  stored the stamp in the environment folder, found by parsing `conda run -n NAME printenv
  CONDA_PREFIX`. Real conda 23.9.0 prints the path followed by an EMPTY line, so the stamp was
  silently never written (the fake conda in the tests hid this); and in a later real run the
  stamp still was not refreshed after a successful update. Parsing conda's output was judged
  fragile, so (operator agreed) the stamp now lives in the tool folder and no conda output is
  parsed. If the stamp cannot be written the launcher says so (the tool still runs).
  Validated with the real conda in a throw-away environment (`lmd-launchertest-tmp`) and a
  throw-away git repo under /tmp.
- Existing installs have no stamp, so each operator's first launch after pulling this does ONE
  environment update (slow once, then quiet).

## UPDATE 2026-12-17 (later): launcher test setting; decisions

- The launcher now reads an optional file `launcher/launcher_branch.txt` (git-ignored; first
  line = branch name, e.g. `development`) so the operator can double-click-test the launcher
  against `development` while `main` is still old. It prints "TEST: using branch ..." when
  not on `main`. DELETE that file (or merge to `main`) before real lab use. `LMD_BRANCH`
  still wins over the file. Test: `tests/test_launcher.py` (7 tests).
- DEPENDENCY DRIFT (2026-12-17, operator asked "is the environment kept up to date?"):
  Level 1 + Level 2 built at his request. Level 1: `version.packages_line()` prints
  `Packages: python ..., numpy ..., scipy ..., scikit-image ..., matplotlib ..., pyyaml ...`
  as the SECOND line of every run and in every QC report (`Packages` in Run Information).
  Level 2: loose limits in BOTH `environment.yml` and `pyproject.toml` (floor = tested
  version, ceiling = next major: numpy>=2.5,<3, scipy>=1.18,<2, scikit-image>=0.26,<0.27,
  pyyaml>=6,<7, matplotlib>=3.11,<4); the existing test keeps the two files identical.
  Level 3 (an exact lock file) is NOT built; the plan is to freeze versions when the QC
  thresholds are calibrated. Because the launcher re-runs the environment update only when
  those two files change, the next launcher start on his Mac will update the environment
  once (expected, harmless: the installed versions already satisfy the limits).
  OPERATOR CONFIRMED the Packages line on screen in the page (Version: 2ef1815 then Packages:
  python 3.14.8, numpy 2.5.4, scipy 1.18.1, scikit-image 0.26.0, matplotlib 3.11.2, pyyaml 6.0.3).
  The launcher's "requirements changed, updating the setup" step has still NOT been seen on a
  real Mac (his Mac already had the commit because it was made there); the new-user tester's
  first run, or a later pull on another Mac, will show it.
- MACOS CI FIXED AND CONFIRMED 2026-12-17: the operator re-ran the GitHub jobs for commit 94455f8
  (the first attempt was cancelled by GitHub or by hand, which proves nothing) and the macOS job
  COMPLETED SUCCESSFULLY. So the `getfqdn` hypothesis below was right (or at least the fix cured it).
  It had been red since the web page code was added (the operator noticed: green until about 10:30 pm
  on 2026-12-16). The Ubuntu job was always green. The old end-of-project step "check macOS CI once"
  is therefore DONE for this commit; look at the macOS job again after any later push that touches
  the web start code.
- MACOS CI DIAGNOSIS 2026-12-17 (was a hypothesis, now confirmed by the green run above): the operator
  pasted the macOS log. 723 of 726 tests PASS; the ONLY failures are 3 tests that start the web
  server through `webapp.main` (`test_web_main.py`: browser never asked to open / nothing printed
  within 8 s). All other web tests (they use `make_server` directly) pass, so the server works
  but `main()` was slow to get going on the runner. Best guess: `http.server.HTTPServer.server_bind`
  calls `socket.getfqdn()` (a network name lookup) which can hang on GitHub's Mac runners. Fix
  pushed: `_Server.server_bind` binds without `getfqdn` (test: `test_starting_the_server_never_asks_
  the_network_for_the_computers_name`). If the 3 tests STILL fail on macOS after this push, the cause
  is something else (next suspects: `webbrowser`/the runner's missing display, 8 s limits too short
  on a slow runner); ask the operator for the new log (only the FAILURES section is needed).
- OPERATOR REPORT 2026-12-17: the output-folder helper text and the Quit button WORK (manual
  test, confirmed). He ALSO reported that the GitHub macOS test job has NEVER passed, while the
  Ubuntu job always passes. The cause is UNKNOWN (the agent cannot read GitHub logs; `gh` is not
  installed). The earlier plan to "check macOS CI once at the end" is therefore superseded: it
  is a real open problem to diagnose. Needed from him: the red step's error text from the macOS
  job (Actions tab -> newest run -> the macOS job -> the red step). Local Mac tests all pass, so
  suspects are CI-runner differences (Python 3.12 vs local 3.14, a different macOS/BLAS, git or
  browser behaviour on the runner), not the tool itself.
- (earlier entry, now confirmed working) OPERATOR REQUEST 2026-12-17: (1) output folder: a web page
  cannot learn a folder's real path, so no folder chooser; the Results box now shows the Finder
  steps (right-click, hold Option, "Copy ... as Pathname", paste), nothing pre-filled, no
  remembered folder (operator chose "option A, helper text"). (2) "Quit the tool" button at the
  bottom of the page: asks `confirm()`, POST `/quit` (token-protected), refused with 409 while a
  run is running or asking, otherwise `main()` ends with exit code 0 (NOT 75) so the launcher
  prints "The tool has been closed. You can close this window." and stops. Tests added in
  `tests/test_webapp_pages.py` and `tests/test_web_main.py`. Option B (a real Mac folder window
  opened by the local program) was offered and NOT chosen; it can be built later if wanted.
- CHECK K CONFIRMED (2026-12-17): a colleague followed `plans/new_user_test_checklist.md`
  (clone, `git checkout development`, environment, preview, register, `lmd-web`) and the operator
  reports "it worked fine" (no stuck points reported). Not covered by that test: the double-click
  launcher against `main` (main is still old).
- OPERATOR DECISIONS 2026-12-17: NO barcode lock after a run starts (item 24 closed). Check K
  (first-time user) will be done on `development` with one extra `git checkout development`
  line, because `main` is still old and a clone gives `main`.
- OPERATOR CONFIRMED (2026-12-17): launcher double-click works on his real Mac: opened the
  page, and the UPDATE step was proven (Mac one commit behind GitHub `development`; after
  the double-click the page showed the new commit id and the new file was in the folder).
  ALSO CONFIRMED: "Restart for next slide" after a successful Preview run: the launcher looped
  back through the update step and a new browser page opened by itself with an empty form.
  CHECK F CONFIRMED (2026-12-17): with the page running, curl to the Mac's own Wi-Fi address
  (192.168.4.209) failed to connect while curl to 127.0.0.1 returned the page, and a separate
  computer on the network could not load it. (VPN was off for the test.)
  CHECK H CONFIRMED (2026-12-17): operator confirmed two slides back to back work on the page.
  Still NOT tried: the network-unplugged "Run the version you have?" question, and the
  launcher against `main` (main is still old until the operator merges).
- Operator decisions: Check C (LF vs CRLF on the real LMD) is DEFERRED; he is testing it
  separately and says a change would be simple. Apple Silicon vs Intel: NOT a concern (only
  one Mac type is sold now), do not plan for both.

## WHAT THE OPERATOR STILL HAS TO DO (manual checks)

- Manual check C (item 6): does the real LMD accept an LF-only output file?
  `write_palmrobo` in `src/lmd_fiducial_matching/writer.py` writes LF; real PALMRobo
  exports use CRLF. Needs a real import on the LMD. If it refuses: make the writer emit
  CRLF (test first: bytes contain `\r\n` and `parse_palmrobo` still reads the file).
- Check I/J: double-click the launcher on a real Mac (with and without conda in the usual
  place; with the network unplugged to see the "Run the version you have?" question).
  Note: the launcher fetches `main`, which is still the OLD code until a merge, so until
  the operator merges `development` into `main` the launcher cannot update to this work.
- Later: F (a second device cannot reach the page), H (two slides back to back), K (a
  first-time user follows the QUICKSTART). Plus: **check the macOS CI job once at the very
  end**, and look at the Ubuntu job for the pushed commits.

## REMAINING WORK

- Item 6: LMD line endings (depends on manual check C).
- Item 24: open decisions for the operator: lock the barcode field once a run has started
  (so a leftover barcode from a failed run cannot be reused on another slide)?; is his Mac
  Apple Silicon or Intel?; do the lab operators have Macs? Known existing exception: the
  second out-of-bounds question treats a blank answer as "exclude". Plan section 1.2.4
  (`fiducial` column / designation file) is NOT built. Only the generic CSV reader gives
  plain messages for a wrong file; the PALMRobo reader still raises plain `ValueError`s
  that show as a traceback (could get the same `InstrumentFileProblem` treatment).
- Item 25: END: check the macOS CI job once.
- The QC thresholds are uncalibrated placeholders: the tool is NOT ready for real
  dissections.

## THINGS TO KNOW ABOUT THIS CODEBASE

- Functional style: `typing.NamedTuple` data containers with no methods; behavior in
  free functions; no mutation of inputs. Every function has a docstring that explains WHY.
- "Fail hard, fail fast, no overrides." There is no `--force` or `--assume-yes`.
  No silent defaults.
- `PROGRESS.md` (about 4000 lines) is the long design/decision history. The plan is
  `plans/LMD_fiducial_matching_development_plan.md`.
- N (fiducial count) is NOT hardcoded: it is the row count of the LMD fiducial file;
  the correspondence search is O(N!) so `MAX_FIDUCIALS = 5` guards it.
- Placeholder QC thresholds are uncalibrated; do not claim the tool is ready for real
  dissections (see the top of `PROGRESS.md`).
- Tests that sit exactly on a numeric boundary are a portability hazard (that is what
  failed on Linux). Keep scenarios well clear of an exact tie.
- GitHub CLI (`gh`) is NOT installed here and the agent cannot read GitHub logs; ask the
  operator to paste errors from the Actions page (Actions tab -> newest run -> click the
  job -> click the red step).
- Docker is not installed. The operator rejected Docker and a hosted website earlier
  (reasons are in the decisions file).

## HOW THE LAST STRETCH WENT WRONG (so it is not repeated)

The operator asked three direct questions that were not answered: (1) what the Node.js
warning is and whether it needs fixing, (2) how to re-run a GitHub job, (3) whether the
macOS CI job is necessary when developing on a Mac. Instead the agent kept asking
unrelated multiple-choice questions and marked items complete too early. The operator
became (rightly) frustrated. Answer the question that was asked, in plain language,
before doing anything else.

Short answers that were owed:
- The Node.js warning means two GitHub helper steps were built for Node 20, which GitHub
  is retiring; nothing is broken today; fix = bump the two action versions (done in `047f538`).
- To re-run a GitHub job: Actions tab -> click the run -> "Re-run jobs" button at the top right
  (if there is no button, push a new commit instead).
- macOS CI is not strictly necessary because the operator tests on a Mac; Ubuntu is the
  valuable one. Decision: check macOS once at the end.

## WHAT WENT WRONG ON 2026-12-17 (so it is not repeated)

1. The page was first built with Yes/No buttons because an older note said so; a later
   note from the operator said the opposite. He had to point it out. Check notes for
   conflicts before building; the later direction wins.
2. The page started with a default instrument type (the first one alphabetically). With a
   PALMRobo file that produced a raw Python error (`KeyError: 'name'`). The tool must
   never pick an answer for the operator.
3. `lmd-web` printed nothing at first: (a) the command did not exist until
   `pip install -e ".[test]"` was run again, and (b) the address was held back by
   Python's output buffering (fixed with `flush=True` plus a test that starts the real
   command with its output in a pipe).
4. Far too many test runs and throw-away scripts; the operator got angry. The suite is
   now about 25 s and the rule is: run only what you touched, keep commands to seconds.
5. A commit once went in with failing tests earlier (`aff97fb`, fixed in `7e9c572`):
   read the result of a test run before committing.
