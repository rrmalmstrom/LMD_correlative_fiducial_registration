#!/bin/bash
# Double-click launcher for the LMD fiducial matching tool (macOS).
#
# What it does, in order:
#   1. Finds conda (a double-clicked file does NOT inherit your shell setup,
#      so it looks in the usual places itself).
#   2. First time only: creates the tool's conda environment (needs internet,
#      a few minutes).
#   3. Every start: fetches the latest tool code from GitHub (the "main"
#      branch). If that cannot be done, it says so and ASKS before running the
#      version already installed. It never silently runs an old version.
#      Then it checks the conda environment still matches environment.yml and
#      pyproject.toml (a small stamp file next to this launcher records what it
#      was built from) and updates the environment automatically if they changed.
#   4. Starts the tool (it opens your browser). When you press "Restart for
#      next slide" on the page, the tool ends with exit code 75 and this file
#      goes back to step 3 so the next slide gets fresh code and a clean form.
#
# Plain messages only. If anything goes wrong the window stays open until you
# press Enter, so the message can be read.
#
# Settings below can be overridden from the environment; the automatic tests
# use that to run this file against a fake conda and a fake git folder.

ENV_NAME="${LMD_ENV_NAME:-lmd-fiducial-matching}"
RESTART_CODE=75
CONDA_LINK="https://docs.conda.io/en/latest/miniconda.html"

# The folder this file lives in is the tool's folder's "launcher" folder; the
# tool itself is one level up.
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL_DIR="${LMD_TOOL_DIR:-$(cd "$SELF_DIR/.." && pwd)}"

# Which branch to fetch. Normal users get "main". TEST ONLY: a double-click
# cannot pass settings, so if a file named "launcher_branch.txt" exists in the
# launcher folder (it is ignored by git), its first line is the branch to use
# instead, for example "development". The LMD_BRANCH setting wins over the file.
# The chosen branch is always printed so it cannot be missed.
BRANCH="${LMD_BRANCH:-}"
if [ -z "$BRANCH" ] && [ -f "$SELF_DIR/launcher_branch.txt" ]; then
  BRANCH="$(head -n 1 "$SELF_DIR/launcher_branch.txt" | tr -d '[:space:]')"
fi
BRANCH="${BRANCH:-main}"

say() { printf '\n%s\n' "$*"; }

wait_and_exit() {
  # Keep the window open so the message can be read, then leave.
  code="$1"
  if [ -z "$LMD_NO_WAIT" ]; then
    printf '\nPress Enter to close this window. '
    read -r _
  fi
  exit "$code"
}

ask_yes_no() {
  # ask_yes_no "question" -> returns 0 only for a clear yes.
  printf '\n%s [y/N] ' "$1"
  if [ -n "$LMD_ANSWER" ]; then
    answer="$LMD_ANSWER"; echo "$answer"
  else
    read -r answer
  fi
  case "$answer" in y|Y|yes|YES|Yes) return 0 ;; *) return 1 ;; esac
}

# ---------------------------------------------------------------- 1. conda
find_conda() {
  # What `conda` on the PATH reports, then the usual install folders.
  if [ -n "$LMD_CONDA" ] && [ -x "$LMD_CONDA" ]; then echo "$LMD_CONDA"; return 0; fi
  if command -v conda >/dev/null 2>&1; then command -v conda; return 0; fi
  for base in "$HOME/miniconda3" "$HOME/anaconda3" "$HOME/miniforge3" \
              "$HOME/mambaforge" "/opt/miniconda3" "/opt/anaconda3" \
              "/opt/homebrew/Caskroom/miniconda/base" \
              "/opt/homebrew/Caskroom/miniforge/base" \
              "/usr/local/Caskroom/miniconda/base" \
              "/usr/local/Caskroom/miniforge/base"; do
    if [ -x "$base/bin/conda" ]; then echo "$base/bin/conda"; return 0; fi
  done
  return 1
}

CONDA="$(find_conda)"
if [ -z "$CONDA" ]; then
  say "conda was not found on this computer."
  say "The tool needs conda. Install Miniconda first:  $CONDA_LINK"
  say "Then double-click this file again."
  wait_and_exit 1
fi

# --------------------------------------------------- 2. environment up to date
# The environment is considered up to date when a "stamp" file next to this
# launcher (launcher/.env_stamp_<environment name>, ignored by git) matches a
# checksum of environment.yml + pyproject.toml. The stamp is written only after
# a successful install, so:
#   - a changed requirements file (after any update, including a manual
#     `git pull`) is always noticed;
#   - an update that was interrupted (no internet, window closed) is retried
#     on the next start instead of being forgotten.
deps_checksum() {
  cat "$TOOL_DIR/environment.yml" "$TOOL_DIR/pyproject.toml" 2>/dev/null | cksum | awk '{print $1 "-" $2}'
}

env_exists() {
  "$CONDA" env list 2>/dev/null | awk '{print $1}' | grep -qx "$ENV_NAME"
}

# Kept in the tool folder (not inside the conda environment) so that finding it
# never depends on what conda prints.
STAMP="$SELF_DIR/.env_stamp_$ENV_NAME"

ensure_environment() {
  # Creates or updates the environment when needed; returns non-zero on failure.
  wanted="$(deps_checksum)"
  if ! env_exists; then
    say "First start: setting up the tool (needs internet, a few minutes)..."
    "$CONDA" env create -n "$ENV_NAME" -f "$TOOL_DIR/environment.yml" || return 1
  else
    have=""
    [ -f "$STAMP" ] && have="$(cat "$STAMP" 2>/dev/null)"
    if [ "$have" = "$wanted" ]; then
      return 0
    fi
    say "The tool's requirements changed; updating the setup (needs internet, may take a few minutes)..."
    "$CONDA" env update -n "$ENV_NAME" -f "$TOOL_DIR/environment.yml" --prune || return 1
  fi
  "$CONDA" run -n "$ENV_NAME" --no-capture-output pip install -e "$TOOL_DIR" || return 1
  if ! echo "$wanted" > "$STAMP" 2>/dev/null; then
    # Not fatal (the tool works), but never silent: without the stamp the next
    # start will repeat the setup check.
    say "Note: could not record that the setup is up to date; the next start may repeat the setup check."
  fi
  return 0
}

# ------------------------------------------------------------ 3. update, 4. run
while true; do
  if [ "$BRANCH" = "main" ]; then
    say "Checking for a newer version of the tool..."
  else
    say "Checking for a newer version of the tool (TEST: using branch '$BRANCH', not 'main')..."
  fi
  update_ok=1
  if ! git -C "$TOOL_DIR" fetch origin "$BRANCH" >/dev/null 2>&1; then
    update_ok=0
    say "Could not check for updates (no internet, or GitHub cannot be reached)."
  elif ! git -C "$TOOL_DIR" merge --ff-only "origin/$BRANCH" >/dev/null 2>&1; then
    update_ok=0
    say "The update could not be applied (this copy of the tool has local changes)."
  fi

  if [ "$update_ok" -eq 0 ]; then
    installed="$(git -C "$TOOL_DIR" log -1 --format='%h, %cs' 2>/dev/null)"
    if ! ask_yes_no "Run the version you have (${installed:-unknown version})?"; then
      say "Not started. Fix the problem above, then double-click this file again."
      wait_and_exit 1
    fi
  fi

  # Runs after every update attempt (also when the update was skipped, so a
  # manual `git pull` or an earlier interrupted setup is still caught).
  if ! ensure_environment; then
    say "Setting up the tool did not finish. Check the internet connection and double-click this file again."
    wait_and_exit 1
  fi

  "$CONDA" run -n "$ENV_NAME" --no-capture-output lmd-web
  code=$?
  if [ "$code" -eq "$RESTART_CODE" ]; then
    say "Restarting for the next slide..."
    continue
  fi
  if [ "$code" -ne 0 ]; then
    say "The tool stopped with a problem (code $code). The message above says why."
    wait_and_exit "$code"
  fi
  break
done
say "The tool has been closed. You can close this window."
exit 0
