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

## BRANCH / REPO STATE

- Repo: `/Users/RRMalmstrom/Desktop/Programming/LMD_fiducial_matching`
- Remote: `https://github.com/rrmalmstrom/LMD_correlative_fiducial_registration.git`
- Local `development` = `origin/development` = commit `047f538`.
- Local `main` = `origin/main` = `13e554f` (untouched).
- Conda env for developing: `lmd-fiducial-matching`. Run tests with
  `conda run -n lmd-fiducial-matching pytest tests/ -q` (361 tests pass locally).

## COMMITS MADE ON `development` THIS SESSION (oldest to newest)

| Commit | What |
|---|---|
| `be5668b` | pyproject.toml: declare `scipy`, `scikit-image>=0.26`, and a `[test]` extra (pytest, pypdf); added the decisions notes file |
| `dbebab9` | Renamed `simplifed_PALM_import:export_format.txt` to `simplified_PALM_import_export_format.txt` (colon-free) and updated every reference |
| `4ea05b3` | Explicit UTF-8 for report/config/transform I/O; generic CSV read as `utf-8-sig` (tolerates a BOM); `ensure_utf8_console_output()` in cli.py; 9 new tests |
| `d4d6a53` | `MAX_FIDUCIALS = 5` in `core.determine_fiducial_count`; the intended-fiducials file is now count-checked in `run_registration` BEFORE any search; unit + adversarial (12-row file) tests |
| `ee92479` | `.github/workflows/tests.yml` (pytest on macos-latest and ubuntu-latest, `pip install -e ".[test]"`) |
| `7c414b3` | Fixed two tests that failed on Linux CI because they sat on an exact floating-point tie (`margin_fraction` 1.0 -> 2.0 in `test_identify_missing_fiducial_ambiguous_case_not_identified`; `test_run_qc_checks_blocks_overall_on_any_failing_check` now uses a genuinely imperfect fit and a 1e-6 threshold); added a lenient-fraction companion test |
| `047f538` | CI: `actions/checkout` v4->v7 and `actions/setup-python` v5->v7 to clear a Node.js 20 deprecation warning |

## WHAT IS DONE (confirmed by the operator)

- Item 5, GitHub Actions workflow: first run had Ubuntu red; after fix `7c414b3`
  the operator confirmed both jobs green (manual check B done).
- Item 5a, Node 20 warning: operator confirmed the Ubuntu job for `047f538`
  completed GREEN. (macOS job for `047f538` was still queued; deferred, see rule 4.)
  NOT confirmed: whether the Node.js 20 warning itself is gone in that run.

## WHAT THE OPERATOR STILL HAS TO DO (manual checks, in this order)

### Manual check A (was IN PROGRESS when this session ended): fresh conda environment + QUICKSTART examples

Purpose: prove that a brand-new conda environment built from `environment.yml`
(with `pip install -e .`) works and that the QUICKSTART example commands run.

Where it stopped:
- Step 1: the operator ran `conda env remove -n lmd-fresh-test -y`. It returned
  **no output** and the prompt came back. This is a normal success when the
  environment did not exist. Treat step 1 as DONE.
- Step 2 (NOT YET DONE): create the environment. From the repository folder run:
  `conda env create -n lmd-fresh-test -f environment.yml`
  This takes a few minutes and prints a lot; success ends with lines mentioning
  `conda activate lmd-fresh-test`.
- Step 3: `conda activate lmd-fresh-test`
- Step 4: `pip install -e .`  (inside the repo folder, env active)
- Step 5: `lmd-register --help` should print text starting `usage: lmd-register`.
- Step 6: run the two example commands in `QUICKSTART.txt` section 3
  (Mode A `lmd-preview-qc ...` and Mode B `lmd-register ...`). Mode B asks two
  y/n questions; answer `y` and `y`. Expect "Overall Result: PASS".
- Step 7: report results; delete the test env with `conda env remove -n lmd-fresh-test -y`.

Do NOT mark item 1 complete until the operator reports this worked.

### Manual check C: does the real LMD accept an LF-only output file?

`write_palmrobo` in `src/lmd_fiducial_matching/writer.py` writes LF (`\n`) line
endings. Real PALMRobo exports use CRLF (`\r\n`). Unknown whether the LMD
software accepts LF-only on import. Needs a real import on the LMD (or on a
machine with the LMD software): produce an output file with `lmd-register`,
import it, and see if the LMD accepts it and shows the right elements. If it
refuses or misreads: make the writer emit CRLF explicitly (TDD: a test that the
written bytes contain `\r\n` and that `parse_palmrobo` still reads the file).

### Other manual checks (later, tied to features not built yet)

D (version stamp matches `git log`), E (browser page in Safari/Chrome),
F (a second device on the network cannot reach the page), G (page output equals
command-line output), H (two slides back to back), I (launcher on Macs with and
without conda), J (launcher update behavior with the network unplugged),
K (a first-time user follows the QUICKSTART). Plus: **check the macOS CI job once
at the very end.**

## REMAINING CODE WORK (full detail is in the decisions file)

Todo items 6 to 25 are all still pending. In build order:

6. LMD line endings (depends on manual check C).
7. Engine/interface split: replace direct `print`/`input`/`sys.exit` in
   `cli.py` with an injectable layer; capture stdout, stderr and logging in order;
   `_exit_with` must return its message instead of terminating. Tests first.
8. General prompt mechanism (answer kinds: yes/no, text, number, choice; validation
   in the engine; keep a yes/no wrapper so existing `prompt_fn` callers and test
   fakes keep working; no answer = `OperatorStop`).
9. One entry point: Preview vs Register chosen by whether the LMD fiducials file is given.
10. Premade per-instrument QC config shipped with the tool (operators stop passing `--config`).
11. Barcode check (plan Section 1.2.4; on by default; explicit "ignore" box; clear error).
12. Output naming (`BARCODE_lmd_targets.txt` etc.; fixed names if barcode ignored).
13. Output folder handling (operator-typed path).
14. Overwrite question before any work; "yes" deletes old LMD file, report and plots.
15. Version stamp (commit id + date) in output and every QC report.
16. Local browser UI (form, banner, file choose/drag-drop, output folder text field).
17. UI safety: bind `127.0.0.1` only (with a test), random per-run token in the URL,
    free port, uploaded filenames never used as paths.
18. Pseudo-terminal panel that shows exactly the command-line output.
19. Run lifecycle: successful run locks the form; failed/stopped run leaves it editable;
    a "Restart for next slide" button; browser refresh does nothing.
20. Launcher `.command` (finds conda, first-run setup, plain messages).
21. Launcher update step (pull `main` each start; if it fails, ASK before running installed version).
22. Browser-level end-to-end test in CI (one happy path, one QC-fail path).
23. Update README and QUICKSTART (macOS/Linux only, Windows unsupported, install conda first, etc.).
24. Open decisions: lock the barcode field after a run starts?; Apple Silicon vs Intel;
    confirm operators have a Mac; revisit when data from other instruments arrives.
25. END: check the macOS CI job once.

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
