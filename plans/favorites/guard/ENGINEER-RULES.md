# Rules for every engineer of the favorites build

Repo: /Users/drayensor/dev/gizzstream, branch build/favorites (checked out). The spec approval is recorded; the build is active.

Read first, in full: plans/favorites/spec.md, plans/favorites/PLAN.md (your task's row and its "Acceptance and risk"
entry), plans/favorites/AMENDMENTS.md, and the module docstring of test/test_favorites.py (the harness).

## Running tests
The user has allowed, for the rest of this build, running test/test_favorites.py, test/test_art_packs.py and the project's
other tests. The user's condition: tests create and delete files only inside temporary test folders; if a test would touch
anything outside, stop and tell them. Run tests only through this launcher, from the repo root, never bare pytest:

    python3 plans/favorites/guard/run_tests.py -j 4 test/test_favorites.py@4

- It gives each process a temporary HOME and TMPDIR and refuses deletes, renames and writes outside them.
- "@4" splits a file's tests over 4 processes, each test run once. "-k EXPR" and "file.py::test" work too. Put several
  files in one command to run them side by side; never start a second launcher while one runs, and keep -j at 4 or less.
- Files with tight time limits run in a command of their own with -j 1: test_showdata, test_artists_fixes, test_art_packs,
  test_ui_app, test_ui_menus, test_sonos. One rerun is allowed for a pure timing failure; report it.
- Do not change the launcher or its plugin. If it prints "REFUSED:", stop and report it.
- If a test run is denied to you, do not retry it in another form: finish the code, leave it uncommitted and report the
  exact launcher command for the orchestrator.
- Never set GIZZ_ARCHIVE_TESTS=1. Do not run the full suite (that is T12). Never drop, skip or shorten a test to save time.

## Code
- Tests first. Test names carry the requirement (test_r<n>_...). No real sleeps: clocks and waits are injected.
- For the riskiest rules of your task, prove that the tests can fail: break the code in a throwaway copy in your scratch
  folder (run the launcher from the copy's root) or with a monkeypatch, never in the working tree.
- Comments say why, give units or contracts, or warn of a trap. No comment restates code or cites the spec, requirement
  numbers, amendments or plan tasks. Durable decision IDs such as D-647 are fine.
- No outside network, no secrets loaded, no .env files. Logs hold no address and no key.
- Stay inside your task's paths. Do not edit anything under plans/. Add no code path that deletes a folder.

## Limits
- If a tool call is denied, quote the denial verbatim, report it and do not route around it. Sole exception: if the auto-mode
  classifier denies a scripted file edit, make that same edit once with Edit or Write and report it.
- Implementation details the spec leaves open: decide, and list them under "Decisions made" with one-line reasons. A
  behaviour-level choice left open, or anything about deleting or changing stored data that the spec does not settle: stop
  and report it with one recommendation.
- Scratch goes in the folder printed by `bash ~/dev/mason/plugin/scripts/scratch.sh new`; clean only inside it.

## Commit
When everything passes, one local commit with only your task's paths, staged by name (never `git add -A`; plans/favorites/
stays untracked). Do not push. End the message with your Co-Authored-By trailer (the model you actually are) and:
Claude-Session: https://claude.ai/code/session_01T9V3drCuqwsqAut6yvyEDE

## Report
Commit sha, files changed, the API later tasks build on, tests added, each launcher command with counts and durations, the
breaks you tried and what caught them, Decisions made, any denial or refusal, any leftover process PIDs.
