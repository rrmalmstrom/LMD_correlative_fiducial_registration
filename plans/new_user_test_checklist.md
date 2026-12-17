# New-user test (check K): one-page checklist

Purpose: find the places where the instructions confuse a person who has never
used the tool. Not a test of the tester. Written 2026-12-17.

**Before the test is a normal release, the tester must use the `development`
branch** (because `main` still has the old code). That is the only difference
from QUICKSTART.txt. Delete this note after `development` is merged into `main`.

## For the observer (the operator)

- Give the tester ONLY: `QUICKSTART.txt` (printed or sent) and the single extra
  line in step 2 below. Explain nothing else. Say nothing while they work.
- Needs: a Mac with conda (Miniconda) and internet. Best: a Mac that has never
  had this tool.
- Write down every place the tester pauses, asks "what does this mean?", sees an
  error, or does something different from the text. Note the time it takes.
- Do not help unless they are completely stuck for more than 5 minutes. Note what
  you told them.

## For the tester: what to do

1. Open QUICKSTART.txt. Do step 1 (clone, create the environment, activate,
   `pip install -e .`, `lmd-register --help`).
2. EXTRA LINE, only for this test. Right after `cd LMD_correlative_fiducial_registration`
   and BEFORE creating the environment, paste:

       git checkout development

   Success: it says it switched to (or set up) branch `development`.
3. Step 3 of QUICKSTART, Mode A (preview) on the example files.
   Success: the first line is `Version: ...`, the second is `Packages: python ...`,
   then `Overall Result: PASS`, and a folder `example_preview` appears.
4. Step 3 of QUICKSTART, Mode B (register) on the example files. Answer `y` and
   `y` to the two questions.
   Success: `Overall Result: PASS`, and a folder `example_register` with three files.
5. The page: with the environment on, type `lmd-web` (QUICKSTART step 8, the
   "without the launcher" way). Success: an address is printed and a form opens
   in the browser. Do one Preview run on the page (instrument type `palmrobo`,
   the intended-fiducials and instrument example files, tick "Ignore barcode
   check", type an output folder, press Run). Success: the black panel ends with
   `Overall Result: PASS`.
   (Do NOT double-click the launcher in this test: it fetches `main`, the old
   code, until `development` is merged. The launcher was already tested on the
   operator's Mac.)
6. Close the Terminal window (or press Ctrl-C) to stop the page.

## Questions to ask at the end (write the answers down)

- Which step was the most confusing? Which sentence did you read twice?
- Did you understand what "Overall Result: PASS" means? What would FAIL mean to you?
- Did you understand the two questions in Mode B ("Proceed?" and "Include ...")?
  What did you think they were asking?
- Did anything take much longer than you expected (environment creation can take
  several minutes; that is normal)?
- Was there anything you were afraid to type or click?
- Would you know what to do if the tool printed "Stopped: ..." ?

## Results (fill in)

| Step | Worked? | Time | Notes (where they paused, what they said) |
|---|---|---|---|
| 1 Setup | | | |
| 2 Extra line | | | |
| 3 Mode A | | | |
| 4 Mode B | | | |
| 5 Page | | | |

Send the filled page back; the stuck points become fixes to QUICKSTART.txt and
the tool.
