# Discovery notes: ui-app (index)

Five areas, each report saved verbatim:
- `discovery-notes-wiring.md`: main/config/options, `Time_Machine_Board`, `date_knob_reader`, livemusic pieces, Archivary, updater, sudo rule
- `discovery-notes-players.md`: GDPlayer, SonosPlayer, the skip path and trust window, fake speaker, stall/errors/titles/SBD/FLAC
- `discovery-notes-render.md`: Renderer API, Landing/Opening/Closing pre-build shape, `_Tiers`, full-frame push cost, Display/ui_demo/pi_bench
- `discovery-notes-flow.md`: SPEC state table, `input.py`, screens and requests, Ambient, theme overrides, import tests
- `discovery-notes-tests.md`: conftest fakes, lifting livemusic, validation plan form, tests that must keep passing, docs to update

## Brief claims checked

Every line number the brief quotes holds or has moved by a few lines (corrections in each report). Claims that differ or are incomplete:

| Claim | Finding | Requirement resting on it |
|---|---|---|
| `config.save_options` keeps keys it doesn't know | Differs: it writes only the keys of the dict passed in (`config.py:128-152`). `serve_options.save_options` does keep them. Startup keeps `UI` only because `load_options` merges file keys into `optd`. | Ruling 1: `ui_switch.py` must edit the JSON file itself (read, set `UI`, temp file + `os.replace`), not call `save_options`. |
| `theme.py` per-band overrides "as `theme.py` already reads them" | Differs: `theme.band`/`year_range`, `scenes.band_scenes`, `viz.show_scenes` take an `overrides` argument, but no caller in `screens`/`records`/`anim` passes one, so a loaded `ui.json` override changes nothing. | Ruling 4. |
| Ruling 9: no post "while any button with a hold is down" | Differs in scope: the renderer needs silence only while the hold bar is up (D-106). Read literally, the FFwd/Rew seek display (S06e), which posts on `hold`/`repeat` while the button is down, can never show. | Rulings 5 (S06e) and 9. |
| Ruling 8 vs "every existing Sonos test passes unchanged" | Conflict: `test_poll__just_after_a_command_is_thrown_away` (`test_sonos.py:2501-2510`) expects a poll at +1.9 s reporting slot 2 after a seek to slot 1 to move `_slot`. Ruling 8 as written ignores it. | Ruling 8 and its validation bullet. |
| Sonos player gives the app elapsed/duration | Not stated, but S06 progress, S06e seek display and the `OFFLINE` stall rule need it: `SonosPlayer.get_prop` returns None for `time-pos`, `duration`, `pause`; polls discard position. | Ruling 5 (S06, S06e, OFFLINE on Sonos). |
| Fake speaker at `test_sonos.py:173`, lags after a seek | Differs: `:173` is a name stub; the seekable `Speaker` is `:981`, driven by `World` (`:1140`). No lag exists; an opt-in `seek_lag` is needed. `World.press` advances 5 s per press. | Sonos validation bullet (test only). |
| `Display` default 0.65 "so the demo tool matches" | Incomplete: `ui_demo.py` has its own `--brightness` default 0.8 (`:83`). About 30 asserts of 0.8 in `test_ui_render.py` and three lines of `docs/UI.md`. | Ruling 4 (both defaults change). |
| `Archivary_Updater` at `Archivary.py:2413` | Moved: class `:2349`, `__init__` `:2359-2367`. `scr=None` is already safe. It needs a `state` with `date_reader.archive` and `get_current()`. | Ruling 13. |
| Month press notice | Not in SPEC (SPEC opens S10). Fit of the 42-character hint in `screens.notice` (2-line cap) is unverified. | Ruling 5 (Month press). |
| `main.py:76-86` | Moved to `:76-88`. `main.py` cannot be imported in a test (it parses argv and rewrites the options file). | Switch validation bullet. |

## Findings that need a decision (candidates for the memo)

1. Date logic: move out of `date_knob_reader` or reimplement in `adapters.py` with a parity test. The wiring discoverer recommends reimplementing (classic state lives in the encoders; `controls.py` may not import any `ui` module).
2. Theme overrides: wire them (a module-level setter in `theme.py`, or an argument through every screen) or drop overrides from `settings.py` this build.
3. D-106 scope: suppress posts only while a hold bar is up (from `hold_progress` until that control's `hold`/`tap`/`hold_cancel`), letting `hold`/`repeat` post the seek display.
4. Ruling 8 stale-read rule: amend the one test, or narrow "another slot" to a read on the old side of the sent slot.
5. Sonos progress: store polled position/duration in `SonosPlayer` (new behaviour in `sonos.py`), or show no progress/seek/OFFLINE on Sonos.
6. Pre-built frames keyed on the full `ShowView` (`frac` changes each second) vs on text parts only; Opening built for one spin angle with a live fallback.
7. Hold labels per screen (only S04, S06/S07; None on Ambient so R10 "acts at once" holds; None on S14 so wake is immediate).
8. "Day press onto a show with no audio loaded" (SPEC:357): stage only, or start Travel.
9. S18/S19/Month notice end conditions and durations; pause during Closing.
10. Archive lock: the app never takes `Archivary_Updater`'s lock on its thread (network under the lock breaks R1); `Archivary.dates` is not refreshed by an update (existing).
11. S14 sleep: also point mpv at the null device as classic does, or not.
12. Full-frame push: likely cause is the float64 dither + pack inside the timed push (pi_bench times bytes made outside the timer), plus a per-call `np.tile` and a `rot90` copy; PWM below brightness 1.0 is unproven and needs a box measurement.
