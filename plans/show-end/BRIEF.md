# Brief: show-end

size: small
build-type: fix
prompt-token-budget: 30M

## Why

Follow-up to this-day (PR 14). On unit 1 the owner's check H2 failed: with TOUR MODE on and
the headphone jack as output, the last track of a show finished but the box never knew the show
had ended. The record kept spinning, the bottom rail said OFFLINE, the progress bar stopped just
short, and no next show played. On Sonos the end is seen (it reports `None`).

The cause is in the this-day brief's facts, which were wrong: the jack player does not report
`None` at the end. Since mpv 0.33 `playlist-pos` "can return and accept -1, and are never
unavailable" (mpv `DOCS/interface-changes.rst`; `DOCS/man/input.rst`: "if it's non-empty, but no
entry is 'current', this property returns -1"). Trixie ships a newer mpv, so the jack sends
`("track", -1)`, which `App._receive` passes to `on_track`, never `on_ended`. So the Ended screen
(S07c) has never shown on the jack on Trixie, and tour mode can't start there. The agent tests
passed because they call `on_ended()` directly.

The owner's log from that check shows a second, worse effect. After the jack's show ended, a
Play press reached `GDPlayer.play` (`GD.py`: `reset_audio_device`, then `pause=False`, then
python-mpv `wait_until_playing()` with no timeout). An idle mpv (playlist position -1) never
starts playing again on `pause=False`, so `wait_until_playing` waits forever and holds
`ui-player`: every later load ("won't load shows"), band switch ("just spinning") and save
queued behind it. The last log line was `in reset_audio_device` at 07:59:59, then nothing.

The same build changes the THIS DAY rows (S22), as the owner chose from a mockup: the band name
alone on the big line (never cut off), and the year before the venue on the small line.

## Facts about the repo (read 2026-12-17 at build/this-day = bf3527b, PR 14)

PR 14 merges to `main` before this build starts, so `main` holds these lines. A line number that
has moved is a fact to correct, not a stop.

- `ui/app.py` `wire_player` (`:125`) observes `playlist-pos` for both players and posts
  `("track", value)`. `App._receive` (`:383` before this-day; find `c.on_ended() if index is None
  else c.on_track(index)`) treats only `None` as the end.
- `GD.GDPlayer` (`timemachine/GD.py`): `insert_tape` -> `create_playlist` calls `playlist_clear`
  and then `loadfile`, so mpv can also pass through -1 while a NEW show loads (and on a speaker
  switch or eject). Such a -1 is not an end.
- `SonosPlayer._pos` (`sonos.py:535`) returns `None` when `_ended`; `_publish` (`:684`) sends it.
  Sonos is unchanged by this build.
- `Controller.on_track` (`states.py:359`) stores `_player_track`; `on_ended` (`:363`) holds the
  Ended screen and the tour start. `self.track` and `len(self.tape.titles)` say which track the
  box thinks is playing.
- `AppAdapter.track_index` (`ui/adapters.py:252`) reads `playlist-pos` for the 5 s save
  (`TRACK_NUM`), so after the end the save can write `-1`.
- `menus.thisday_rows` (`ui/menus.py:69`) builds S22 rows as `RowView(f"{year} {name}", venue
  or "...")`; `states.py:1269` calls it. References `S22a-this-day`, `S22b-this-day-scrolled`.
- The classic UI (`livemusic.py:1212`) has the same `None`-only end check. Not in this build.

## Rulings

1. **The jack's end.** A `playlist-pos` of `-1` (or any negative) from the jack counts as the
   end of the show only when ALL hold: a show is loaded and playing or paused (not loading,
   switching or stopping), the last track the player reported was the show's last track, and no
   load, jump or switch is in flight. Then it goes to `on_ended` exactly as a Sonos `None` does
   (Ended screen, tour mode). Any other `-1` is ignored (no `on_track(-1)`, no Ended). Decide
   this in `ui/app.py` (where the message is read) or the controller, not in `GD.py`.
2. **Play after the end, and no endless wait.** On the jack, a Play/resume when the show has
   ended (mpv idle, position -1) starts the show again from track 1 (as Sonos does: its armed
   slot is 0), with the Playing screen, not Ended. And no player call the new UI makes on
   `ui-player` may wait without a limit: the gizz adapter calls `play(wait=False)` and then
   waits at most 10 s for playback (log a WARNING and return if it does not start), so a stuck
   mpv can never hold the queue. `GD.py` stays unchanged (classic keeps its own path).
3. **The save.** `TRACK_NUM` is never saved as a negative; after the end it saves the last
   track (as Sonos does today, which saves `None` -> look at what it writes and match it).
4. **S22 rows.** Row name: the band's screen name only. Row value: `<year> · <venue>` (middle
   dot U+00B7 with a space each side), `<year> · ...` until the venue is known. Order, BACK,
   highlight and the rest of THIS DAY unchanged. Regenerate S22a and S22b; nothing else in the
   reference set changes.
5. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
   change is made once with Edit or Write and reported; any other denial is final: stop and
   report). Never try a denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes. Classic UI, Sonos and `GD.py` unchanged.

## Owner setup before the build

PR 14 merged to `main` (merge commit), NOT pushed to `stable`. Nothing by hand on git on the
Mac (`start.sh` returns to `main`).

## Work (paths the build may touch)

release: timemachine/ui/
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_show_end.py

## Validation

- **Close limit.** The whole suite ran over 190 s at this-day (3510 tests), so the spec carries
  `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if `test/test_show_end.py` ran and nothing failed (planted pass, from the base output:
  the jack `-1` test must fail on `main`). The tests drive the APP's message path
  (`("track", -1)` into `_receive` with the fake jack), not `on_ended()` directly. Cover:
  - `-1` after the last track -> Ended (S07c) with tour off; next show via Travel with tour on;
  - `-1` during a new show's load, a speaker switch, a stop, or while on track 3 of 10 -> ignored;
  - Sonos `None` at the end unchanged;
  - Play after the jack's end restarts at track 1 and shows Playing; a fake mpv that never
    starts makes `play` return within 10 s (fake clock) and the next queued load still runs;
  - the save never writes a negative `TRACK_NUM`;
  - S22 rows: band name as the row name, `1977 · Barton Hall, Ithaca, NY` and `1977 · ...` as
    values; S22a/S22b match `render_screens.py`.
- **Owner-run (human) checks** on unit 1, on the build branch. Deploy:
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/show-end && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/show-end";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone | Sound on the jack |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | no | no | yes |
  | H1b | no | yes | no | no | yes |
  | H2 | no | yes | no | no | yes |
  | H3 | no | yes | no | no | no |

  - **H1 (Ended on the jack):** Speaker THIS BOX, TOUR MODE off. Play a show, FFwd to the last
    track, hold FFwd to near its end, wait: the record stops, the screen shows Ended, no
    OFFLINE.
  - **H1b (Play after the end):** with the show Ended, press Play: the show starts again at
    track 1. Then turn the Dial and Select another date: it loads (no endless spinning).
  - **H2 (tour on the jack):** TOUR MODE on, same steps: Travel to the same band's next show,
    which plays. `sudo journalctl -u timemachine -b | grep "tour: next show"` shows one line.
  - **H3 (THIS DAY rows):** on a date with shows (the box's own date), Menu > THIS DAY: band
    names whole on the big line, `year · venue` under them. Pick one: it plays.
  - Merge (merge commit) only when Close's last line says `pr: <url> ready`. Then
    `git push origin origin/main:stable` (this releases this-day and the fix together), and set
    `UPDATE_BRANCH` back to `stable`, `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The exact rule that turns a jack `-1` into the end, and where it lives.
1b. How Play after the end restarts the show, and the 10 s limit on waiting for playback.
2. Every `-1` case the tests prove is ignored.
3. What `TRACK_NUM` is saved as after the end, on the jack and on Sonos.
4. The S22 row text before and after (reference PNG names).
