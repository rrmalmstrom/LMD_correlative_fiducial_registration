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

Written 2026-12-16 so a new agent can continue. Read this first, then
`plans/interface_and_cross_platform_discussion.md` (the full decisions record).

## RULES THE OPERATOR HAS SET (follow these exactly)

1. **Do not mark anything complete until the operator has confirmed it.** Items
   that need a manual check by the operator stay "in progress" until the operator
   reports the result. The operator was angry that items were marked done early.
2. **Work one step at a time.** Give ONE instruction, wait for the answer, then
   the next. Do not stack questions, and do not ask a question when the operator
   has asked one: **answer the operator's question first, in plain words.**
3. **Do not push to `main`.** All work goes on the `development` branch.
   `main` must stay at `13e554f`. Operators will later pull `main`, so merging
   to `main` is effectively a release and only the operator decides that.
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

## BRANCH / REPO STATE (updated 2026-12-17)

- Repo: `/Users/RRMalmstrom/Desktop/Programming/LMD_fiducial_matching`
- Remote: `https://github.com/rrmalmstrom/LMD_correlative_fiducial_registration.git`
- `development` = `origin/development` = `f6f5e65` (pushed at the operator's request
  on 2026-12-17). Later commits on `development` are NOT pushed unless the operator
  says so.
- `main` = `origin/main` = `13e554f` (untouched; the operator alone decides a merge).
- Conda env for developing: `lmd-fiducial-matching`. Run tests with
  `conda run -n lmd-fiducial-matching pytest tests/ -q` (719 pass; about 64 s, of which
  the launcher tests are about 13 s because they run real git and bash).
- Operator wants SHORT command time limits (15 s for one test file, 60 s for the suite).
  Run the full suite and READ the result BEFORE `git commit`.

## WHAT IS DONE (all confirmed by the operator unless marked "built, not yet looked at")

- Items 1-5 (earlier session): dependency declarations, UTF-8 fixes, MAX_FIDUCIALS = 5,
  GitHub Actions (checks B done).
- Manual check A (fresh environment + QUICKSTART examples) passed; dependency-drift
  test (`tests/test_dependency_files.py`) keeps `environment.yml` and `pyproject.toml`
  in step.
- Item 7: `session.py` (`RunOutput`, `stop_message`, `run_captured(body, buffer=None)`).
- Items 8, 9: no new engine code by decision (see the decisions file).
- Item 10: shipped QC settings file; `--config` is optional.
- Item 11: barcode check (`--barcode` / `--ignore-barcode`; `BarcodeProblem`).
- Item 12: output names from the barcode; `--output-dir` for lmd-register.
- Item 13: output folder checked, created, announced (`prepare_output_folder`).
- Item 14: overwrite question (`confirm_overwrite`), confirmed 2026-12-16.
- Item 15: version stamp (`version.py`; first line of every run and a "Version" line in
  every QC report; unsaved changes labelled; unreadable git says UNKNOWN). Manual check D
  passed (the printed id and date matched `git log`).
- Items 16a-16d, 17, 18, 19 (BUILT, 698+ tests, NOT yet looked at by the operator in a
  browser): `webapp.py` (built-in `http.server`, bound to 127.0.0.1 only, free port,
  random per-run token in every address, form page, `/state` polling, `/run`, `/answer`,
  `/restart`, `/banner`), `webform.py` (multipart parsing, size limits, `plan_run`,
  `mode_banner`), `webrun.py` (`RunManager`: one run at a time in a background thread
  through `run_captured`, Yes/No questions block the run, only a clear yes is yes, form
  locks after a SUCCESSFUL run, failed/stopped run leaves it open, uploads saved in
  private sub-folders and only a plain original name is kept so the barcode check can
  read it). The black text panel (item 18) shows exactly the engine's text.
- `lmd-web` start command (`webapp.main`): prints the address, opens the browser, ends
  with exit code 75 (`RESTART_EXIT_CODE`) when the operator presses "Restart for next
  slide".
- Items 20, 21 (BUILT, not yet run by the operator): `launcher/LMD_fiducial_matching.command`
  finds conda, creates the environment on the first start, fetches `main` every start,
  ASKS before running the installed version if the update cannot be checked or applied
  (only a clear yes runs it), updates the environment only when `environment.yml` or
  `pyproject.toml` changed, loops on exit code 75. Tested against a fake conda and a
  throwaway git repo (`tests/test_launcher.py`).
- Item 22 (real-browser test in CI): SKIPPED by the operator's decision (needs Playwright,
  a heavy tool to keep up to date); every request and button is tested at server level
  and the page script's syntax was checked with node.

## WHAT THE OPERATOR STILL HAS TO DO (manual checks)

- FIRST LOOK at the page (checks E and G): in the repo folder, environment active, run
  `lmd-web`. A browser opens. Without a LMD file the banner says Preview mode; choosing
  the LMD file changes it to Register mode. Use files in
  `test_input_files/refiducialcoordinates_3/` (LMD = `20261211_fiducial_measurement2.txt`,
  instrument = `20261211_ROI_marks.txt`, intended = `20261211_fiducial_measurement1.txt`,
  type palmrobo, tick "Ignore barcode check", output folder `~/lmd_page_check`), press Run,
  press Yes twice; expect "Overall Result: PASS", the form greying out and a
  "Restart for next slide" button. Delete `~/lmd_page_check` afterwards.
- Manual check C: does the real LMD accept an LF-only output file? `write_palmrobo` in
  `src/lmd_fiducial_matching/writer.py` writes LF; real PALMRobo exports use CRLF. Needs a
  real import on the LMD. If it refuses: make the writer emit CRLF (TDD: bytes contain
  `\r\n` and `parse_palmrobo` still reads the file). This is item 6.
- Later: F (second device cannot reach the page), H (two slides back to back), I (launcher
  on Macs with and without conda), J (launcher update with the network unplugged), K (a
  first-time user follows the QUICKSTART). Plus: **check the macOS CI job once at the very
  end**, and check the Ubuntu job for the pushed commits.

## REMAINING WORK

- Item 6: LMD line endings (depends on manual check C).
- Item 23: update README and QUICKSTART. They still say `--config` is required and have
  no barcode, `--output-dir`, overwrite-question, `lmd-web` or launcher text. The
  QUICKSTART example commands now NEED `--ignore-barcode` (or a barcode in the file
  names). Add: install conda first; `pip install -e ".[test]"` after `git pull`;
  macOS/Linux only, Windows unsupported; first open of a downloaded `.command` file may
  need right-click > Open once.
- Item 24: open decisions: lock the barcode field once a run has started?; Apple Silicon
  vs Intel; confirm operators have a Mac; revisit when data from other instruments
  arrives. Known existing exception: the second out-of-bounds question treats a blank
  answer as "exclude". Plan section 1.2.4 `fiducial` column / designation file is NOT
  built.
- Item 25: END: check the macOS CI job once.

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
