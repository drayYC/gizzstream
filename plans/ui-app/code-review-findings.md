# Code review findings: ui-app (Phase 6, T15)

Reviewer verdict, round 1: CHANGES-REQUESTED. No blockers; findings 1-3 are majors. Saved by the orchestrator from the reviewer's report (the reviewer has no Write tool).

## Round 1

1. MAJOR, confidence 65%. timemachine/ui/states.py `Controller.on_playing` (~208) checks only `self.loading is None`, not the tape's date and shownum against `loading`. Travel to A, knob to the Dial, Select B while A's play is queued: A's "playing" is taken as B's, Landing shows A while B plays, B's own message is dropped. Recommendation: compare with `loading` and ignore a mismatch, or emit `cancel_play` for the old load when a new travel starts.
2. MAJOR, confidence 60%. states.py `_cancel_load` (from `_travel_stop` and the 20 s Dial path) emits `cancel_play` and `stop` but never sets `play_state = "stop"`; the Dial footer stays, the 30 s idle returns to Playing, a toggle acts on the wrong show. From S18 a knob turn cancels at once (old `started`) and its `stop` can kill unrelated audio. Recommendation: set `play_state = "stop"` as `_dial_stop` does; emit `stop` only when the cancelled load reached the player.
3. MAJOR, confidence 55-60%. states.py `_tapes_choose` passes the tape row index as `shownum`; app.py `_pick` reads `shownum` as an artist index on multi-artist dates, so the wrong tape plays; `model.set_date(..., sel)` takes it modulo the artist count; `_dial_select` compares `(date, shownum)` wrongly when a tape index is used. Recommendation: one explicit key (artist/collection and tape) through the tape list, `_pick` and the Select comparison.
4. MINOR, confidence 55%. app.py 43-69 `_Poster` (D-107) holds Ambient only until the next tick (~50 ms); a renderer round mid-frame can still lose the Opening. The Ambient is redundant since `Opening.after = Ambient(show)`. Recommendation: skip the post when `Opening.after` is set, or post only after the renderer took the Opening.
5. MINOR-MAJOR, confidence 65%. No direct tests for `ArchiveAdapter`, `load_saved_state`, `save_state`, `_first_date`, `_do_save`, `_do_play`, `_do_facts`, `_pick`, `_load`, `_idle`, `default_archive`, `default_player`, `main`; only `Snapshot.of` inside date_parity. Recommendation: saved-state round trip, `Snapshot.of` with a fake archive, `_pick` and `_do_play` with a fake player, and a controller test per finding 1-3.
6. MINOR, confidence 55%. app.py `_die` (~295) logs with `exc_info=True`; a requests error can carry a URL. D-93 (silent 20 s cancel, no S18) is not in the state table or card-items. Recommendation: log type (and status code) for loader and player errors; list D-93 for the owner.
7. MINOR, confidence 50%. app.py `_start_updater`: `found.update()` runs on `ui-loader` under `archive_lock` when `update_now` is set; an offline error reaches `_die` and restarts the box. Recommendation: catch and log by type around the updater step only.
8. MINOR, confidence 55%. D-103: classic (livemusic.py:857) skips the mute when the device is already "null" or "pulse"; the app mutes unconditionally, so with pulse the next play restarts pulseaudio. Recommendation: skip for "pulse" or "null".
9. MINOR, confidence 55%. adapters.py dead code: `ArchiveAdapter.snapshot`, `.collections`, `.tape` (differs from `App._pick`), `PlayerAdapter.next`/`.prev`; app.py `json_load` (~554) wraps a function-level `import json`. Recommendation: delete; top-level `import json`.
10. MINOR, confidence 50%. settings.py `save()` rewrites ui.json from the checked settings, so bad bands and unknown keys are dropped for good at the first `seen_dial_hint` save. Recommendation: preserve the original keys, or document the rewrite.
11. MINOR, confidence 50%. R12 timing: spec builds Opening at S06 idle and Closing when Ambient opens; `_warm` queues all three at the `play` dispatch (D-108), competing with Landing; docs/UI.md describes the spec timing. Recommendation: match code and doc.
12. MINOR, confidence 40%. app.py `_receive` "snapshot" swaps `model.snap`/`model.dates` but not `first_year`/`last_year`, `_year_counts` or knob bounds. Recommendation: refresh them, or a why-comment that bounds are fixed at boot.

Checks that passed (reviewer): test/test_sonos.py byte-unchanged; R6 on classic `next`/`prev` paths via `_skip_base`/`_seek_track`, no self-deadlock; ui_switch.py argv literal, no shell, atomic rewrite, prints only `UI` (gap below bar: an `OSError` from `write_options` shows a traceback with no option values); threads daemon and named, `ui-app` never takes `archive_lock`, `OwnedLock` correct, rotation passed; spec match for pick_ui, main.py, with_screen, GD.jump_to, Archivary progress, __init__ docstring, M7 coalescer; no plan IDs in code comments, no branch names in docs; docs brief and consistent except finding 11.

Not covered by the reviewer: plain diff, PLAN.md, BRIEF.md, agents/MEMORY.md, and diff-w from line 4157 on (modified ui modules, ui_demo, ui_switch diffs); new files read directly.

## Fix marks
1. [fixed] 2. [fixed] 3. [fixed] 4. [fixed] 5. [fixed: tests added for _pick, _do_play, settings save, updater start, mute, snapshot rebuild; dead ArchiveAdapter parts removed; load_saved_state/save_state still lack a direct round-trip test, Phase 9] 6. [fixed: log by type/code; D-93 listed in the final report's Decisions made] 7. [fixed] 8. [fixed] 9. [fixed] 10. [fixed: keys kept; broken-file overwrite open, owner question] 11. [fixed] 12. [fixed: year range and counts refresh; knob bounds fixed at boot with a why-comment]

## Round 2

Verdict: APPROVE (no blocker or major). Saved by the orchestrator from the reviewer's report.

1. MINOR, confidence 50%. states.py:533-540 `_cancel_load` sets `play_state = "stop"` even when no `stop` is sent (S18 + knob/20 s, S19 closed), while an earlier show A keeps playing; Dial and Play/Pause then misreport. Recommendation: set it only when `stop` is emitted or nothing was playing; extend the test at test_ui_app.py:695-706.
2. MINOR, confidence 40%. settings.py:152-158 `_keep_broken` returns on any `OSError` (e.g. EACCES), and `save` then replaces a file that exists but cannot be read, losing it with no copy. Recommendation: skip the save on a read `OSError` other than FileNotFoundError, or log and accept with a why-comment.
3. MINOR, confidence 40%. D-115: a tape from another artist's row travels with artist 0 until `on_playing`; Landing draws live. Acceptable; keep listed.

Round-1 status per reviewer: 1-4 fixed, 5 partly (saved-state round trip left to Phase 9; include a truncated file), 6-12 fixed.

## Fix marks, round 2
1. [fixed] 2. [fixed] 3. [rejected: kept open as D-115; Landing draws live, playback correct]

## Round 3

Verdict: APPROVE. 1. MINOR, 70%. docs/UI.md:699-702 lacks the unreadable-file case; split the run-on last line. 2. MINOR, 45%. test_ui_app.py:685-718 has no paused-earlier-show variant (optional).

## Fix marks, round 3
1. [fixed in Phase 9] 2. [fixed in Phase 9]

## Phase 10 (tests)

Verdict: APPROVE. 1. MAJOR 65%: `_do_facts`/`_idle` tests do not prove reads hold archive_lock (app.py:479, :500); record `lock.locked()` in SavedArchive/SavedTape. 2. MINOR 75%: drop the `dir(ArchiveAdapter)` pin (3467). 3. MINOR 70%: "task" wording at 3374 and the module docstring line 4. 4. MINOR 60%: weak leak check at 897; assert date value and path absent. 5. MINOR 60%: no test of settings.load on PermissionError. 6. MINOR 55%: Snapshot/ArchiveAdapter tests named date_parity; rename/move. 7. MINOR 55%: ui_fakes.py docstring overclaims. 8. MINOR 55%: redundant clause at 1235.

## Fix marks, Phase 10
1. [fixed] 2. [fixed] 3. [fixed] 4. [fixed, no break shown] 5. [fixed] 6. [fixed] 7. [fixed] 8. [fixed]
