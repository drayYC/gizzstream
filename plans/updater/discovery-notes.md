# Discovery notes: updater (index)

Full reports, saved as returned: `discovery-notes-classic-app.md`, `discovery-notes-install-git.md`, `discovery-notes-tests-docs.md`. Where this index and a report differ, this index wins: it holds what the orchestrator checked by running it.

## Brief claims checked

Everything the three reports checked is true except:

1. **DIFFERS, and ruling 6 rests on it.** The brief says the classic loop stops after repeated `KeyError`s (`key_error_count > 100`). In the source the `except KeyError` is outside the `while` (`livemusic.py:774`, `:868-873`), so the FIRST `KeyError` ends the loop and the count is never above 1. Any other exception escaping `event_loop` leaves the same live process with a frozen screen, because `Archivary_Updater` is a non-daemon thread. Checked by the orchestrator in the source; not reproduced.
2. DIFFERS, small: `docs/ARCHITECTURE.md:110` should be `:111` (the `ast` line).
3. DIFFERS, small: ruling 5 puts the previous screen back. Today the menu path skips both the screen restore and the playback resume (`launched_update`, `livemusic.py:1096`, `:1107`).
4. DIFFERS, small: adding the files also changes CODEMAP's `bin` (13 to 14), `timemachine` (56 to 58) and `test` (12 to 13) counts, and the root and `plans` counts.

Owner setup is done: `origin/stable` and `origin/main` are both at becbbae.

## Facts checked by running them (Mac, git 2.43.2, Python 3.13.18, throwaway repos and venv)

| Fact | Result |
|---|---|
| `git ls-remote origin stable` | also matches `refs/heads/x/stable`; `refs/heads/stable` matches only itself |
| `ls-remote`, branch missing | exit 0, empty output |
| `ls-remote`, unreachable or DNS failure | exit 128 |
| `git status --porcelain --untracked-files=no` with a stray untracked file | empty |
| `checkout --detach`, untracked file in the way | exit 1, HEAD not moved, file kept |
| `checkout --detach`, IGNORED file in the way, default | exit 0, **file silently overwritten** |
| the same with `--no-overwrite-ignore` | exit 1, HEAD not moved, file kept |
| stale `.git/index.lock` | `checkout` exits 128; `status` and `fetch` still work |
| `pip install -e .` again after an entry point was removed | pip **deletes** that console script from the venv |
| `pip install --no-index -e .` (build isolation on) | fails |
| `pip install --no-index --no-build-isolation -e .`, dependencies present | works |

Not checkable here: systemd behaviour on the Pi, `sudo` inside the unit, git and pip versions on the Pi.

## Gaps the brief does not cover

- Power loss or a killed updater in mid-update: nothing rolls back, and `.git/index.lock` can block every later update.
- Playback was paused by opening the menu: after a final state with no restart, does it resume?
- "Branch missing" falls under `offline`, whose screen text is `No network`.
- Doc lines that go stale and are not in the brief's list: `docs/Trixie Setup.md:76-86`, `:92`, `:100-101`; `docs/ARCHITECTURE.md:13` and its "Files on disk" table; `docs/ASSUMPTIONS.md:42`.
- `release: docs/Trixie Setup.md` cannot be read by the approval gate (space in the path). Earlier builds used `release: docs/` and held the edits to named files.
- `agents/IMPLEMENTATION.md` gets an entry in every build but is not in the brief's release list.
