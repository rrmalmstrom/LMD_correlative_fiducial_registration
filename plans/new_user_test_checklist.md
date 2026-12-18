# New-user test (check K): one-page checklist

Purpose: find the places where the instructions confuse a person who has never
used the tool. It is not a test of the tester. Written 2026-12-17.

THIS PAGE IS SELF-CONTAINED. The tester needs nothing else: not the QUICKSTART
file, not the repository (they do not have it yet). They get it in step 2.

The test uses the `development` branch, because `main` still has the old code.
Delete the "development" parts of this page after `development` is merged into
`main`.

---------------------------------------------------------------------------

## For the observer (the operator)

- Give the tester ONLY the "For the tester" part of this page (print it or
  send it). Explain nothing else. Say nothing while they work.
- The Mac must have conda (Miniconda) and internet. Best: a Mac that has never
  had this tool. To check conda, the tester types `conda --version` in the
  Terminal (step 1).
- Write down every place the tester pauses, asks "what does this mean?", sees an
  error, or does something different from the text. Note how long each step takes.
- Do not help unless they are stuck for more than 5 minutes. Note what you said.

---------------------------------------------------------------------------

## For the tester

HOW TO READ THIS: lines indented by 4 spaces are commands. Copy ONLY those
lines, paste them into the Terminal app, press Return. Do the steps in order.
Each command is ONE line (long lines wrap on screen; do not press Return in
the middle of one).

### Step 1. Open the Terminal and check that conda exists

Open the Terminal app (press Command + Space, type Terminal, press Return).
Paste:

    conda --version

Success: it prints a version number, for example "conda 24.5.0".
If it says "command not found": install Miniconda first
(https://docs.conda.io/en/latest/miniconda.html), close the Terminal, open it
again, and repeat this step. Tell the observer if you had to do this.

### Step 2. Get the tool

Paste these lines one at a time (press Return after each):

    git clone https://github.com/rrmalmstrom/LMD_correlative_fiducial_registration.git
    cd LMD_correlative_fiducial_registration
    git checkout development

Success: the last line says it switched to (or set up) branch 'development'.

### Step 3. Build the environment (a few minutes, needs internet)

    conda env create -f environment.yml
    conda activate lmd-fiducial-matching
    pip install -e .
    lmd-register --help

Success: the last line prints text starting with "usage: lmd-register".
(The first line takes several minutes and prints a lot. That is normal.)
The start of your Terminal prompt should now show (lmd-fiducial-matching).

### Step 4. Try the preview check on the example files

    lmd-preview-qc --intended-fiducials test_input_files/refiducialcoordinates_3/20261211_fiducial_measurement1.txt --instrument test_input_files/refiducialcoordinates_3/20261211_ROI_marks.txt --instrument-type palmrobo --ignore-barcode --output-dir example_preview

Success: the first line printed is "Version: ...", the second is "Packages: python ...",
and near the top you see "Overall Result: PASS". A folder called example_preview
appears.

### Step 5. Try the full registration on the example files

    lmd-register --lmd-fiducials test_input_files/refiducialcoordinates_3/20261211_fiducial_measurement2.txt --intended-fiducials test_input_files/refiducialcoordinates_3/20261211_fiducial_measurement1.txt --instrument test_input_files/refiducialcoordinates_3/20261211_ROI_marks.txt --instrument-type palmrobo --ignore-barcode --output-dir example_register

THIS ONE STOPS TO ASK TWO QUESTIONS. That is expected. Each question appears
between two rows of "=" signs and ends with ">>> Your answer (y/n):".
Type the answer and press Return:

    1st question ("Proceed?"):                       type  y
    2nd question ("Include these ... in the output?"): type  y

Success: "Overall Result: PASS", and a folder example_register with three files
(lmd_targets.txt, lmd_targets_qc_report.md, lmd_targets_plots.pdf).

### Step 6. Try the page (a form in the browser)

    lmd-web

Success: it prints an address like http://127.0.0.1:12345/abc.../ and your
browser opens a form. Then, on the form:

- Instrument type: choose "palmrobo".
- Intended fiducials file: choose
  test_input_files/refiducialcoordinates_3/20261211_fiducial_measurement1.txt
  (inside the folder you cloned in step 2).
- Instrument file: choose
  test_input_files/refiducialcoordinates_3/20261211_ROI_marks.txt
- Leave the "LMD fiducials" file EMPTY (that makes it a preview).
- Tick "Ignore barcode check".
- Output folder: type a folder path, for example  /Users/YOURNAME/Desktop/page_test
  (use your own user name).
- Press Run.

Success: the black panel ends with "Overall Result: PASS".

### Step 7. Stop

Close the Terminal window, or press Ctrl-C in it. You are done. Thank you.

---------------------------------------------------------------------------

## Questions for the observer to ask at the end (write the answers down)

- Which step was the most confusing? Which sentence did you read twice?
- Did you understand what "Overall Result: PASS" means? What would FAIL mean to you?
- Did you understand the two questions in step 5? What did you think they asked?
- Did anything take much longer than you expected?
- Was there anything you were afraid to type or click?
- If the tool printed "Stopped: ...", would you know what to do?

## Results (observer fills in)

| Step | Worked? | Time | Notes (where they paused, what they said) |
|---|---|---|---|
| 1 conda check | | | |
| 2 get the tool | | | |
| 3 environment | | | |
| 4 preview | | | |
| 5 register | | | |
| 6 page | | | |

Send the filled page back; the stuck points become fixes to QUICKSTART.txt and
the tool.

Note for the observer: this test does NOT use the double-click launcher,
because the launcher fetches `main` (the old code) until `development` is
merged. The launcher was already proven on the operator's Mac.
(2026-12-17: the launcher now also updates the conda environment by itself when
`environment.yml` / `pyproject.toml` change. That was proven against the real
conda in a throw-away environment, not by this tester. A tester who later pulls
a new version and uses the launcher should see "The tool's requirements changed;
updating the setup" once, only if the packages changed.)
