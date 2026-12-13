# Plan: sonos

Order of work for `plans/sonos/spec.md`. The spec says what; this says who, where and in what order. One engineer dispatch per build task. Tasks run one after the other, because they share `sonos.py` and one checkout.

**Check** below means: `cd ~/dev/gizzstream && ~/.venvs/gizzstream/bin/python -m pytest test/ -q`, with nothing failing.

**Naming rule for `test/test_sonos.py` (validation check V1 fails without it).** Each key below needs at least one passing test in that file named exactly `test_<key>` or `test_<key>__<detail>`, with two underscores before the detail. So `test_pause` and `test_pause__sends_one_pause` cover `pause`; `test_pause_sends_one_pause` does not. Parameters and test classes are fine. Every other test may have any name. What each key must show is in the `BEHAVIOURS` list in `plans/sonos/validation/v1-sonos-tests-pass.py`.
- T4: `room_list_is_sorted_after_this_box`, `saved_room_found`, `saved_room_missing_uses_jack`
- T5: `flac_16_44_accepted`, `flac_24_48_accepted`, `flac_24_96_rejected`, `failed_header_falls_back_to_mp3`, `shorten_never_sent`
- T6: `load_clears_queue`, `load_queues_one_url_per_track`, `play`, `pause`, `stop_then_play_starts_at_track_1`, `next`, `prev`, `seek_back_stops_at_track_start`, `seek_past_end_goes_to_next_track`, `volume_write_not_sent`
- T7: `poll_reports_index_from_0`, `poll_reports_none_at_end`

V1 also fails on any skipped or `xfail` test, and on any test that tries to reach another machine, even if the code swallows the error. **Check** has neither the network block nor V1's temporary home folder, so the R1 save-and-load test must point `config.OPTIONS_PATH` at `tmp_path`, or it overwrites the real options file. To run V1 by hand: `python3 plans/sonos/validation/v1-sonos-tests-pass.py`.

| # | Task | Files | Requirements | Done when | Risk and watch-for | Owner | After |
|---|---|---|---|---|---|---|---|
| T0 | Validation plan and pins | `plans/sonos/validation/`, the pin lines in `spec.md` | all agent-run checks | `validate.sh pin sonos` succeeds | Pin the spec only after review changes are in | architect | - |
| T1 | Review the spec and this plan | none | all | Findings settled or answered in `AMENDMENTS.md` | Thread and poll rules (R22-R26) need the closest reading | reviewer | T0 |
| T2 | **Owner approves** the spec and answers B1-B3 | none | all | Approval recorded by the owner | No code before this | owner | T1 |
| T3 | (The orchestrator creates branch `build/sonos` first.) Packaging, option default, shared URL function | `setup.py`, `requirements.txt`, `timemachine/config.py`, `timemachine/GD.py`, `test/test_sonos.py` | R1 (default), R8, R33 | Check; a test compares old and new `extract_urls` results on mixed tapes | Write the comparison against a copy of today's method before moving it. `default_options()` fails on the Mac unless the test sets `config.os_version` | engineer | T2 |
| T4 | Rooms, menu list, player choice | `timemachine/sonos.py` (new), `test/test_sonos.py` | R1 (`saved_speaker`), R2-R5, R7 (`choose_player`) | Check; the hanging-`discover` test returns within its short test deadline | Tests must never reach the real `soco_discover`. Read `player_name` inside the thread | engineer | T3 |
| T5 | Format choice and addresses | `timemachine/sonos.py`, `test/test_sonos.py` | R9-R12 | Check; every header and show in spec section 11 has a test | One 6 s limit for all headers together, not each. Never encode twice. Refuse a `PlexTape` before reading its tracks | engineer | T4 |
| T6 | `SonosPlayer`: interface, loading, commands | `timemachine/sonos.py`, `test/test_sonos.py` | R13-R24, R29, R30 | Check; real `controls.state.get_current()` gives the right titles on a show with a break | No real sleeps in tests: inject `clock` and `sleep`. Build the fake speaker here; T7 uses it | engineer | T5 |
| T7 | Poller and play-state follower | `timemachine/sonos.py`, `test/test_sonos.py` | R25-R27, R28 (helpers) | Check; every cell of the R26 table has a test; a test holds a poll open while a command runs | Drive `poll_once()` directly, plus one test of the real thread | engineer | T6 |
| T8 | Wiring | `timemachine/livemusic.py`, `test/test_sonos.py` | R5-R7, R14 (`No Audio`), R27-R32 | Check; `start_player` and `follow_player` are each tested for both players; `python -m py_compile timemachine/livemusic.py`; `git diff` shows no edit in `event_loop`, the button handlers or the menu drawing | The file runs the program at import, so tests lift functions out with `ast`. Nothing at import may use a member only `SonosPlayer` has, or the box will not start on the jack. `player` must exist before both observers; `state` does not exist yet when they are registered | engineer | T7 |
| T9 | Docs | `docs/Trixie Setup.md` | R34 | The section covers every point in R34 | Plain words; the reader is the owner | engineer | T8 |
| T10 | Code review, then fixes | the diff | all; spec section 9 | No open finding | Look hardest at: anything that can raise out of `SonosPlayer`, addresses in logs, mpv behaviour | reviewer, engineer | T9 |
| T11 | Run the validation plan | none | all agent-run checks | A verdict per check | Run once, in the foreground | validator | T10 |
| T12 | **Phase 8: owner review** of the build and the validation result | none | all | Owner's answer recorded | H1-H6 come later, in T14: the Pi can only fetch the branch once it is pushed | owner | T11 |
| T13 | `REPORT.md`, then **Close (Phase 12)**: commit, push `build/sonos`, open the pull request | `plans/sonos/REPORT.md` | the brief's six questions | All six answered in order; the branch is on the remote; the pull request is open and not merged | Note that `DEVELOP.md:47` does not install `soco`, and that H1-H6 are still open | orchestrator | T12 |
| T14 | **H1-H6 on the box**, then the owner merges | none | spec section 7, owner list | Owner records each result before the merge | The Pi may be on branch `trixie`, not `main`; find out before giving the commands to go back. A failed check is fixed on the branch before the merge | owner | T13 |

Engineers leave their changes uncommitted. Close makes the commit.

**Assumptions the plan rests on**
- `soco==0.33.0` is in the Mac's test venv (seen there), and tests use fakes only.
- `GDTape.get_metadata()` writes the full file list to `meta_path`, and lossless files join to tracks through `original` (run on five live shows in the memo step).
- `play(wait=False)` is called on the main player only when the menu closes (checked in `livemusic.py`).
- Nothing compares `player.tape` with the archive's tape object (checked by search).

**Unknowns left for the owner checks**: how fast a room accepts 30 tracks, whether it follows archive.org's redirect, and the exact states it reports between tracks. If H6 is slow because of queueing, adding 16 tracks at a time is the next step, as a follow-on.
