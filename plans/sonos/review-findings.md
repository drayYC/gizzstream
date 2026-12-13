# Review findings: sonos, Phase 3 round one

Spec blob a951d23e (sha256 ca8794c0). Reviewer's report, verbatim.

CHANGES-REQUESTED (no hard blockers found. Four MAJOR findings need a spec change before build. The verdict line is CHANGES-REQUESTED because of the majors; the closing verdict is "blockers: none".)

Review was static only. I changed nothing and ran nothing.

FINDINGS

1. MAJOR, high. The jack and not-found fallback paths can crash at import, because nothing says how `play_state_observer` is guarded. [fixed]
- Evidence: the spec lists `play_state_observer` only on `SonosPlayer` (R27, R32). livemusic.py registers the existing mpv observer at /Users/drayensor/dev/gizzstream/timemachine/livemusic.py:1134-1144, at module level, after `player = GD.GDPlayer()` (line 1128).
- Failure: an unguarded `@player.play_state_observer` on the mpv `GDPlayer` raises AttributeError at import. The box would not start on the jack, nor after the startup fallback to the jack. This is the default configuration. No fake-based test can catch it, because livemusic.py cannot be imported (it runs the program), and tests only lift functions with `ast`.
- Fix: spell out the guard in the spec (`isinstance(player, SonosPlayer)`) or, better, put the registration in a named function that tests lift with `ast`. Add a test that it does nothing for the jack. R32's "two observers" should name them.

2. MAJOR, medium. B3, Plex addresses and the Plex access key. My view: refuse Plex shows on Sonos by default. [fixed: Plex refused by default; stays owner question B3]
- Evidence: `PlexTrack.add_file` builds the address with `includeToken=True` (/Users/drayensor/dev/gizzstream/timemachine/Archivary.py:1663), so the X-Plex-Token is in the URL. The spec's default queues it on the speaker. The speaker's queue is readable over unauthenticated UPnP by any device on the LAN, which is more exposure than the Pi's own logs. The spec itself strips addresses from logs (R21). The brief covers archive.org only, and Ruling 13 says no other behaviour changes.
- Fail-closed default: treat Plex tapes like the `file://` break tracks (skip or refuse) and let the owner opt in later. The cost is small.
- If refusing, the spec must also say:
  - What the owner sees. R14 only logs, so a refusal currently shows nothing on screen.
  - How R11 handles Plex "Flac" entries. As written they become lossless candidates, and the header fetch carries the token.
  - That `tape.meta_path` is None for Plex (PlexTape never sets it). R11's saved-list read must treat None as missing, because `os.path.exists(None)` raises TypeError.
  - That R24's "file name at the end of the reported address" is ambiguous for Plex URLs with a `?X-Plex-Token=` query.
- This is a behaviour-level owner choice. Put it on the approval card as a question rather than letting the architect settle it.

3. MAJOR, medium. H1 needs the branch on the remote, and the plan has no push step. [fixed: H1-H6 come after Close; lock file out of scope]
- Evidence: H1 runs `git fetch && git checkout build/sonos` on the Pi in /Users/drayensor/dev/gizzstream/plans/sonos/validation/plan.json. PLAN.md has no push before T12, and T13 says "Commit and push only when the owner's flow calls for it".
- Failure: the owner reaches H1 and the branch is not on the remote.
- Fix: add an explicit push step before T12, or give the Pi another way to get the branch.
- Related, not checkable here: `pip install soco==0.33.0` pulls `lxml`. A compiled dependency may need a wheel on the Pi.
- Also, /Users/drayensor/dev/gizzstream/timemachine/bin/update.sh:19 installs from `requirements.lock.txt`, not `requirements.txt`. The lock file has `python-mpv==0.5.2` and `requests==2.31.0` pins. The spec's release lines list `requirements.txt` and `setup.py` but not `requirements.lock.txt`. A device updated through update.sh would not get soco. Either add the lock file to scope and the release lines, or state that Sonos is deployed by the manual H1 route only.

4. MAJOR, medium. One mpv-path claim in R32 and R27 cannot be proven by the planned tests. [fixed]
- The planned fake-based tests cannot show that the module-level startup order (player built, pulse step at lines 1129-1131, observer registration, `state` at line 1176, `load_saved_state` through `main`) still works for the jack after `choose_player` is added. Only H-checks on hardware can. Say in the spec which of R27-R32 rest on H-checks. Alternatively, move the choice into a liftable function and test that it returns the `GDPlayer` when `SONOS_SPEAKER` is empty.

5. MINOR, high. PLAN.md line 32 "Commit after each of T3-T9, once its check passes" conflicts with this workflow. [fixed]
- The Close step makes the commit. T13 says to commit and push only when the owner's flow calls for it, so the plan contradicts itself.
- Fix: remove the line, or say "leave changes uncommitted until Close". Also check who owns creating branch `build/sonos` (T3 says the engineer does).

6. MINOR, high. The spec front matter has only `validationSha256`. It has no `brief: plans/sonos/BRIEF.md` and no `briefSha256`. [fixed]
- The architect rule asks for the pin by default, and other specs in the repo carry it (for example /Users/drayensor/dev/gizzstream/plans/test-harness/spec.md). BRIEF.md is untracked, so without the pin approval cannot detect drift in the Rulings.
- Fix: add both lines. After any validation-file change made in response to this review, `validationSha256` and the listing hashes need re-pinning (PLAN T0 says pins are applied after review).

7. MINOR, medium. The V1 script gives the child pytest the full environment. [fixed]
- /Users/drayensor/dev/gizzstream/plans/sonos/validation/v1-sonos-tests-pass.py strips only `GIZZ_*` and `PYTEST_*`. The child still sees `MASON_SESSION_STATE` and any secrets. The network hook limits exfiltration, but the child can still read and write files.
- Fix: pass an allowlist environment (PATH, LANG, HOME and TMPDIR as redirected) or strip `MASON_*`.
- The mkdtemp folders are never cleaned. Minor hygiene.
- `no_network.py` does not cover subprocesses, and "0.0.0.0" counts as non-local. Both are edge cases, not worth a change.

8. MINOR, medium. R23 counts "four short requests", but `play_from_queue` is itself three SOAP calls (SetAVTransportURI, Seek, then Play). A press may cost about six. Probably fine for the "about 2 s" ruling, but only H3 settles it. Reword R23 or state the count. [fixed]

9. MINOR, low-medium. The `test_archivary` carve-out in V1's skip handling is unnecessary, because conftest ignores that file at collection. It is harmless. [rejected: harmless, and more than a one-line change]

ANSWERS TO THE THREE SPECIFIC VIEWS
- B3: refuse Plex on Sonos by default (finding 2). The owner can opt in later.
- "Commit after each of T3-T9": yes, it conflicts with the Close step (finding 5).
- No brief pin: add it (finding 6).

CHECKED AND SOUND
- Every Ruling, memo answer (1a, 2b, 3a, 4a, 5a, 6a) and Validation bullet is covered. The 20 BEHAVIOURS keys in V1 match the brief's bullets. Nothing in the spec is forbidden by them. Every path in scope is on a `release:` line, and `Ungated: none` is present.
- Walk-throughs against the real code agree with R13-R18, R24 and R26:
  - `select_tape` (livemusic.py:237-269)
  - `play_pause_button` with `insert_tape(player.tape)` on replay
  - stop-then-play (arm 0, `play_from_queue(0)`, then prev as a no-op at slot 0)
  - ffwd on the last track (stop, `config.PLAY_STATE = ENDED`, with no double end)
  - rewind at track 0
  - menu close using `play(wait=False)`
- The end-of-show path (None, ENDED, `select_button` in a button thread) does not deadlock, because observers run with no lock held and `button_handler` spawns a thread.
- `state.get_current` in controls.py:1113-1146 works with a view or with None, because of its try/except.
- R28's saved-volume design (`jack_volume`, `state_to_save`) matches livemusic.py lines 171, 258 and 398-400.
- `extract_urls` (GD.py:137-153) uses nothing from self, so delegating to a module function leaves the mpv path unchanged. The `audio-device` workaround at livemusic.py:825-837 behaves as R29 says.
- SoCo claims verified against the installed SoCo:
  - `play_from_queue(index, start=True)` runs SetAVTransportURI, Seek, then optional Play.
  - `seek` only works when the queue is the active source.
  - The `add_uri_to_queue` kwargs reach `send_command`, which pops `timeout`.
  - The `play_mode` setter accepts "NORMAL".
  - `get_current_track_info` gives `playlist_position` as a 1-based string.
  - `group` is None for a stereo-pair slave.
  - `player_name` makes a network call.
- Validation files:
  - V1 has `target_free: true`, which is right. It has no secret-store calls, no server or git access, no reads outside the repo apart from the venv interpreter and its own temp folders, and no copying, printing or sending of `MASON_SESSION_STATE`.
  - The planted pass is a real pytest run of 7669dfe's tests plus empty tests with the right names. It is labelled `synthetic`, which is correct because no base output exists.
  - `no_network.py` hook argument indexes look right.
  - V1 judges names and results only, so empty tests pass. The header says so, so code review must read the tests. This is accepted, not a defect.
- H1-H6 match the brief's H1-H6 (H3 adds the app pause per memo 5a; H4 adds usual volume). The H5 `sed` command works for the `json.dump(indent=1)` options format. H6 names real shows.
- docs/Trixie Setup.md and the systemd commands in H1 match the file.

COULD NOT CHECK
- Running anything: pytest, V1, or the planted xml.
- `validationSha256` and the listing hashes in /Users/drayensor/dev/gizzstream/plans/sonos/validation.listing (no way to recompute).
- Sonos hardware behaviour, including redirect following and FLAC without a mime type (D-33).
- archive.org Range and redirect behaviour.
- Speaker queue speed and the states reported between tracks and at show end.
- Installing soco and lxml on the Pi.
- python-mpv's `property_observer` semantics.
- The text of `agents/architect.md` item 7. I applied the check rules as described in my instructions.
- The area notes I did not read: discovery-notes-player.md, discovery-notes-soco.md, discovery-notes-menu-startup-tests.md, memo-report.md and coding-flow-state.md.

VERDICT: blockers: none (four MAJOR items to fix before build: findings 1-4).
