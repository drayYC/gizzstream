---
brief: plans/show-end/BRIEF.md
briefSha256: 28c8ed56c8ee9f933f6c877b683d7ef5900995f081b6e63b0f0d5b5c76114414
validationSha256: 1573e6a4d599ddffe9210b603974448d669bbdde6b7c0aaefce7aea4b5dca4e2
---
<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: show-end
size: small
build-type: fix
release: timemachine/ui/
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_show_end.py
Close limit: expected to exceed; Close cites the validator's run (R5).

No memo: Rulings 1-5 settle the behaviour. Decisions D-517..D-529, reasons and residuals: `AMENDMENTS.md`. No PLAN.md. After-merge checks: none. Every requirement is proved in `test/test_show_end.py` through `App._receive` / `App.execute` with a fake jack, never by calling `on_ended()`.

## Added
- **R1, the end rule** (`ui/states.py`, new `Controller.on_player_idle()`). Returns at once if the latch `_end_told` is set. Else the show ended only when ALL hold: `tape` set; `play_state` in (`play`, `pause`); `loading is None`; no `_pending` count for `play`, `jump_to`, `switch` or `stop`; `_burst is None`; `state != "switching"` and not `_player_stopping()`; `tape.titles` not empty and `_player_track == len(tape.titles) - 1`. Then set `_end_told`, set `offline = False`, call `on_ended()`. Otherwise nothing changes. A pending `seek`, `pause` or `resume` does not block it: a held FFwd (H1) is still in flight when mpv goes idle. A silent set break that is last in `titles` counts as the last track.
  Tests: Ended (`paused` / `ended`, S07c) with tour off, also with `seek` pending and for a one-track show; Travel with tour on; repeated -1, or -1 then `None`, starts one tour load; ignored, with `track` and `_player_track` unchanged: during a load, a switch, after Stop, a pending `jump_to`, an open burst, track 3 of 10.
- **R2, play on the jack** (`ui/adapters.py`, `PlayerAdapter`, constant `PLAY_WAIT = 10.0`). New `at_end()`: not Sonos and `track_index()` is an int below 0. `play()`, Sonos: `self.player.play()` as today. Jack: if `at_end()`, first `player._set_property("playlist-pos", 0)`; then `player.play(wait=False)`; then wait for `core-idle` to be `False`, at most `PLAY_WAIT`. Returns True when playing; else logs a WARNING and returns False.
  Tests: after the end a Play press sends `playlist-pos` 0, the screen is Playing, and the next `track`/`position` 0 shows track 1; a plain resume does not touch `playlist-pos`; a jack that never starts returns False after 10 s of fake clock, and the next queued `play` runs.
- **R3, no endless wait inside `GD.py`** (`ui/adapters.py`, `PlayerAdapter.__init__`). `GDPlayer.seek_to` (so `jump_to`, `fseek` and a switch's restore) calls its own `play()`, and `reset_audio_device` waits for a property, both with no limit. When a non-Sonos player's class has `wait_for_property`, shadow it on the instance with `object.__setattr__(player, "wait_for_property", bounded)` (plain assignment would try to set an mpv property). `bounded` calls the class's method with `timeout=PLAY_WAIT` when none is given, turns `TimeoutError` / `concurrent.futures.TimeoutError` into a WARNING and False, else returns True. python-mpv's `wait_until_playing` goes through it. Read it from `type(player)`, so a second adapter does not wrap twice. R2 waits through it; a class without it counts as started.
  Tests: with a fake `wait_for_property` that fails on `timeout=None`, `jump_to`, `seek`, a switch back to the jack and a play from the `null` device all return, 10 s at most per wait; two adapters on one jack wrap once.
- **R4, a load that is slow to start** (`ui/app.py`). When `adapter.play()` returns False in `_do_play`, set `_playing` and `_tape` as today but keep `(made, shown)` in `_late`, and post neither `playing` nor `("done", "play")`. New `_settle()` clears `_late`, posts `playing` if `made >= self._cancelled`, then posts `("done", "play")`. `_idle` calls it once the player's `core-idle` is False and posts no `position` while `_late` is set; `execute` calls it before any `COUNTED` command. So Travel, "Couldn't play" at 20 s and a cancel's `stop` work as today, with the queue free.
  Tests: start at 12 s gives Playing; never starting gives `cantplay` at 20 s; Stop during it sends `stop` and no late Playing; a fake whose `play` returns None counts as started.

## Modified
- **R5, the message path** (`ui/app.py` `_receive` :386, `ui/states.py`). `track`: `None` -> `on_ended()` (Sonos, unchanged); below 0 -> `on_player_idle()`; else `on_track(index)`, which also clears `_end_told`. `on_position` with a track below 0: call `on_player_idle()` before the `pos is None` return and never store or adopt it (this catches, within about 1 s, a real end that was ignored while a jump ran); a `None` track is handled as today. `on_playing` sets `_player_track = track` and clears `_end_told`, so a track of the old show never counts; `on_switched` and `_reset_play` clear `_end_told`; a position never does. The `on_playing` changes come after its `_is_current_load` check.
  Tests: a -1 ignored during `jump_to` to the last track ends the show at the next position; an old show's last index plus a stale -1 does not end a new show; a stale -1 position after a Play press does not bring Ended back; Sonos `None` gives Ended as before.
- **R6, skip and hold-skip after the end** (`ui/adapters.py` `jump_to`, `ui/app.py` `_do_seek`): do nothing when `at_end()`, as an ended Sonos room does (RB2). Test: neither reaches the fake jack.
- **R7, the save** (`ui/app.py` `_do_save` :886): a negative `track_index()` is written as `None` (JSON `null`), which is what Sonos writes after its end (`SonosPlayer._pos`). `track_index()` itself stays raw. Tests: the saved file after the jack's end and after the Sonos end both hold `null`; a normal track is written as before; a saved `-1` or `null` still boots to the Dial.
- **R8, S22 rows** (`ui/menus.py` `thisday_rows` :69 and its docstring): `RowView(name, f"{iso[:4]} · {venue or '...'}")`, with U+00B7. BACK, order and highlight unchanged. `test/ui_samples.py` `THIS_DAY_ROWS` follows; regenerate only `test/reference/ui/screens/S22a-this-day.png` and `S22b-this-day-scrolled.png` with `tools/render_screens.py`. Tests: row text and value with a venue and with `...`; every name in `theme.BANDS` fits the big line uncut; the existing reference tests.
- Existing tests: new row text in `test/test_this_day.py` (:383, :566); fake jacks take `wait` in `play` (`test/test_ui_app.py`, `test/test_ui_menus.py`, `test/test_best_tape_app.py`, `test/ui_fakes.py`). Their other assertions stay.
- Docs: `docs/ARCHITECTURE.md` :149 (jack -1, Sonos `None`, the 10 s limit), `docs/UI.md` :825 (S22 rows) plus a GZ-D-029 bullet, `agents/IMPLEMENTATION.md` entry. The `PlayerAdapter` docstring no longer says "without limit".

## Removed
- Nothing.

## Out of scope (asserted absent from the diff)
- `timemachine/GD.py`, `sonos.py`, `controls.py`, `livemusic.py` (classic), `tools/`; any reference PNG but S22a and S22b; `menus.thisday_rows` order; tour rules; new threads.

## Decisions beyond the brief (the default applies unless the owner changes it)
- RB1. Ruling 3 says "the last track" and also "match Sonos"; Sonos writes `null`, not a track number. Default, recommended: `null`. Nothing in the new UI starts playing from it.
- RB2. Rewind or FFwd on an Ended jack does nothing (R6), as on Sonos. Default, recommended: as stated; Play restarts the show.
- RB3. With tour off, a show that ends while the Dial, Tapes, a notice or sleep is up is not marked Ended (`on_ended` today, Sonos too), so Play there first pauses. Default, recommended: leave it.

## Risks
- No new input, network or secret. If the network drops, mpv can run through the remaining tracks and report the last one, which reads as the end. If the last track fails before mpv reports it, the end is missed and Play or Select still works.
- Not limited by R3, because it would need `GD.py`: libmpv's own synchronous calls and `os.system("sudo service pulseaudio ...")`. From the `null` device one play can take two 10 s waits. The real mpv is proved only by H1, H1b and H2.

## Validation (`plans/show-end/validation/`, pinned above)
- V1 (agent-run, `timeout_s` 830): pytest over `test/`, JUnit XML. The planted pass is real output of 9 tests at base 0ded49c plus two `test_show_end` cases. Phase 5 runs the -1 end test on `main` first: it must fail there.
- Owner-run, unit 1, in order: H1 Ended on the jack, H1b Play after the end then another date, H2 tour on the jack, H3 THIS DAY rows.
</CRITICAL>
