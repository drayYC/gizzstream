# Discovery notes: ui-menus (index)

Five read-only discoverer dispatches, run in parallel at `main` e9ee943. Each report is saved word for word:

| Area | File |
|---|---|
| Controller, screens, app wiring, visuals, tests | `discovery-notes-menus-ui.md` |
| Players, speaker switch, discovery, skip rule | `discovery-notes-players.md` |
| Options, saved state, update, info, restart/shut down, default | `discovery-notes-system.md` |
| Pre-built transitions, `ui_demo` | `discovery-notes-render.md` |
| Classic menu fixes, owner's log, docs and docs tests | `discovery-notes-classic.md` |

## Brief claims checked (merged)

Most claims are CONFIRMED. Line drifts of 1 to 5 lines are not listed; each area file has them. These differ:

**A requirement rests on it (these go to the memo first):**
1. **Ruling 5, the shared options helper.** `tools/ui_switch.py` must work when the package cannot load. A test pins that it imports nothing from `timemachine` (`test_ui_app.py:186-189`). So it cannot import a helper from `config.py`, which also imports `utils` at module level. The helper needs a home that `ui_switch.py` can load by file path, such as a standard-library-only module. The brief's releases do not name a new file in `timemachine/`, but a stdlib-only file under `timemachine/ui/` is inside the releases. (system, item 1)
2. **Ruling 13, pre-build every frame.**
   - Landing frames 0-3 blend the last Travel picture, which is unknown until Landing starts. So they cannot be built exactly, the same as Closing's first 3. The brief names only Closing's as the exception. (render, item 2)
   - Landing 12-15 and Closing 9-11 are text frames, and Opening 0-3 fades the text out. They need the track title, n/N, tags, room and progress, known only at `on_playing`, and progress changes every second. So "Landing built at Dial settle" cannot hold its text frames, and an Opening built at Playing start goes stale by the time ambient opens. (render, items 2 and 4)
3. **Ruling 9, "a notice-style screen with the record spinning".** No such view exists. `notice` has no record, and `Static` doesn't spin. `Boot` spins but has a different layout. (menus-ui, item 2)

**Fact only (work continues; noted in the memo under "Facts from the brief check"):**
- **Ruling 12, the jump-back cause.** Jumps never queue, because `_flush_skip` waits while `busy`. The real hole: the 3 s check is anchored to an earlier return and ignores `busy`, so it can fire while a later jump runs and adopt the previous target. With 1.5 s jumps the brief's test may pass on today's code, so a slow-jump variant is needed. (players, item 4)
- **Restart hook.** The new UI has no `restart_with_options` or `execv`. It is only in `livemusic.py:1009-1016`, so `app.py` needs its own injectable hook. (system, item 5; menus-ui)
- **Speaker discovery.** SoCo has no callback API. `discover()` returns the whole household at the first answer, and only the `player_name` reads come one by one. `find_rooms` already returns at the first non-empty set when `want=None`. (players, item 2)
- **Sonos has no absolute seek.** Restoring the position on a room is `jump_to`, `play`, then a relative `fseek`. `SonosPlayer.stop/play/pause` never raise; only the constructor and `insert_tape` do. (players, item 3)
- **The jack's player.** `GDPlayer.__init__` runs `sudo service pulseaudio stop` through `os.system`, not `sudo pulseaudio stop`. (players)
- **Classic Speaker bug.** The cause cannot be pinned from the log. The missing "year knob steps" lines are DEBUG and say nothing at INFO level. The leading candidate is that the menu closed through Cancel/None, with low confidence. Add the fix and INFO logging. (classic, item 2)
- **More tests pin the old default.** `test_ui_app.py:86-90` pins `default_options()["UI"] == "classic"`, beyond the brief's `:65-76`. (system, menus-ui)
- **A stale docs line.** `ARCHITECTURE.md:86` says classic startup writes `classic` when the key is missing. No code does. (classic)
- **More code moved than the brief says.** `run_month_menu`'s Speaker branch is at `:1071-1080`. `STATUS_TEXTS` is at `updater.py:730-741`. `pick_ui` is at `config.py:89-99`. `MenuRun` is at `test_sonos.py:3124`. (classic, system)

## Decision candidates by area (details in each file)

- **menus-ui:** one Controller state per menu level; one origin record; Month from Ambient cuts straight to S10; menu variants of toggle and skip that keep the menu open; skipping muted and searching rows is pure in `menus.py`; `main_menu` learns `kind="muted"`; Restart is `Boot`, Shut down is `ShutDown`; a second worker thread for discovery, Info, update and sudo; one player factory; notices with runtime text; D-115 artists per tape row; a menu rig in `ui_fakes.py`.
- **players:** swap the adapter in place on `ui-player`; cache one `GDPlayer`; wire the observers per player with an identity guard; `SonosPlayer.close()` drops its observers; `switch` is a counted command; take track, position and play state before the stop; "Couldn't switch" fires when the constructor or `insert_tape` raises; a discovery callback; the skip window rule; a slow-jump test.
- **system:** where the options helper lives; file types in the helper; fsync in `ui_switch`; `save_state` via temp file, fsync and rename; the IP wait in the UI's worker, so `updater.py` stays unchanged; an injected `run` for the sudo commands; an injected restart hook; the default flips; the Info version comes from `git rev-parse --short HEAD`.
- **render:** build the record frames at settle and the text frames when the view is known; pre-build keys include the view fields; patch the progress rows; treat Landing 0-3 like Closing 0-2; measure contention before moving the build to a separate process; `ui_demo` adds wait, skipped and built counts; strip tests run on the pre-built path.
- **classic:** wrap `stop()` inline (Speaker and Artist branches); add INFO logging; turn the old pause test into its opposite; leave the stale `sonos.py:840` docstring alone; decide what an unknown `UI` value does; the full list of stale docs lines.
