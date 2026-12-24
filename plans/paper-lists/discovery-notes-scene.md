# paper-lists discovery: UI engine side (paper.py, render.py, push.py, prebuild.py)

Repo `/Users/drayensor/dev/gizzstream` at 945c356. All findings are from reading the code; nothing was run. Paths below are relative to `timemachine/ui/` under that repo unless they start with `test/`, `docs/` or `plans/`.

## Brief claims checked
| Claim / ruling | Verdict | Evidence |
|---|---|---|
| Front (ui-app) turns KINDS into a Screen, others pass; Scene (ui-renderer) holds one Part; Jobs on ui-prebuild | holds | paper.py:33-34, 1133-1145, 758, 166 |
| `Static.about` carries what a save notice says | holds | anim.py:132-143; states.py:1233-1244; paper.py:254 |
| A foreign request drops the scene; Screens do not crossfade | holds | paper.py:1137-1139; render.py:520-526 |
| Hold bar over non-Screen is today's; over a Screen it is `Scene.held` | holds | render.py:944-962; paper.py:226-227 |
| Controller does not know the look | holds | app.py:261-271, 1380-1390 |
| RandomTrip does not say it is a favorite; `_to_flight` writes "Random show" | holds | paper.py:941 |
| Lists carry a picture, not rows; only ListMenu and Collecting carry data | holds | anim.py:132-143, 871-874, 895-904 |
| Static lines states.py:907, 1105, 1147, 1420, 1488, 1657-1674, 1902 | holds | 1488 is the QR/words Setup post |
| ShutDown 40 frames (2.0 s), light 0.6 s, SHUTDOWN_SECONDS 2.6 | holds | anim.py:81; render.py:34; states.py:51 |
| Restart waits for `on_shown` of its own request | holds today | states.py:271-274; app.py:490-494 (breaks if Boot becomes a Screen, trap 1) |
| R1 data beside `draw`, out of comparisons | holds as feasible | `about` is the precedent (compare=False, repr=False) |
| R3 `motion.roll`, `lists.rows` exist | holds | papermoon/motion.py:149; lists.py:81 |
| R4 `lists.Looks`, `adapter.face` with theme years | holds, with a caveat | lists.py:65-78 makes a look synchronously on the caller's thread; adapter.py:66-70; theme.py:257 |
| R6 a still message stops drawing | holds as a mechanism | paper.py:230-246; render.py:668-682 |
| R7 moon sets, then light goes | needs new Screen attributes | trap 2 |
| R8 QR never under a hold strip | differs from current mechanism | `Screen.hold_bar` is class-level and always draws over (paper.py:226-227); needs a per-message exemption |
| R11 fallback to today's picture | no fallback exists today | render.py:754-773 |

R2 (controller told the look) is a change, not a claim; today it is not told. R10 holds: "Screen trouble" uses `screens.notice` only (render.py:1058-1079).

## 1. Life of a request
- Path: `Controller._post` (states.py:246-254) -> `_Poster` (app.py:66-85) -> `Front.post` (paper.py:1116) -> `_queued` (1133-1145) -> renderer one-slot "newest wins" (render.py:351-362) -> `_begin` (566-608) -> `Screen.start` -> `Scene.take` (paper.py:790-819) -> `_Run.frame` (230-246) -> `Scene.draw` (1037-1047) -> packed frame -> `PaperRenderer._frame_out` (push.py:449-455) -> Pusher, `on_shown` once per posting on ui-push (push.py:258-263).
- `KINDS` is keyed by exact type (paper.py:33-34). `AFTER` (36): Landing->Spin, Opening->Ambient, Closing->Spin. Boot, ShutDown, Collecting, ListMenu are absent; Static only qualifies as "saving" when `about` is set (1147-1150).
- Ordering: `_queued` puts the Message before the renderer gets the Screen. `take` applies every queued message up to its own, in order, so knob turns are not lost. Errors in earlier batch messages are logged and swallowed with a drop (811-816).
- The renderer has no token. `on_shown` gets the Screen, not the controller's request.
- `Front.sleep` does `put(drop=True)` and marks asleep (1128-1131); while asleep `put(drop=True)` keeps only the newest (781-788). `wake` (1119-1126) with a request queues it; without one, after sleep, it drops. `take` replays its own message if the part is gone (803-807).
- Foreign request: `put(drop=True)` clears the queue and adds `_DROP`; `drop` (821-829) loses the part (Dialer position and motion, PlayingPart, ArtPart, flight), the dial job and an unfinished rose job. It keeps `last`, the dial message, `show`, `state`, `kept_night`, `picture`, `night`, a finished rose job, `t0`/`up`.

## 2. Parts, hand-over, closing a list at once
- One Part at a time (base 284-308: kind, night, moving, still, watch; picture, current, leave, cancel). `_bring` (891-895) cancels the old part. Between Screens there is never a crossfade (one class), so hand-overs are cuts or whatever the Part draws. Foreign<->Screen does crossfade unless knob=True or the other side has `crossfades=False`.
- What today's list-over-Playing costs on return: `_to_playing` -> `play(_on_stage(view, kept_night))` (953-986). The stage is reused, but `t0`/`up` reset, so record angle, sign and song pages restart. A Dial return builds a new Dialer on ui-renderer (899-913). A rose return goes `_to_art` (997-1011) and reuses a finished rose for the same show. `plans/paper-stage/spec.md:170` gives about 17 ms for a new Night plus prepare (Mac); `REPORT.md:21` about 8 ms for a rose. Nothing measured on a box.
- Smallest extension point: a new kind string returned by `Front._kind`, `Scene._to_<kind>` (dispatched by `_apply`, 831-840), and a new Part subclass.
- To close back at once: list and message parts must not call `_bring` over the part underneath. Keep it aside, as ArtPart keeps `under` (647-755, and 1011 assigns the part without `_bring`), for example `Scene.under`; restore it before `_to_dial`/`_to_playing` test `part.kind`, else they rebuild. On restore:
  - `DialPart.picture` computes dt from the last picture time (311-399), so reset it or the Dial jumps.
  - `_belong` (831-840 path) drops dial and rose jobs when the show changes under a list; the under part has to follow or be discarded then.
  - `_to_saving` (988-995) assumes a Playing/Dial/flight/art part and `last`. `_apply` sets `last` for every non-saving kind, so menu messages will overwrite it.
  - `Scene.night` comes from `part.night` (1043) and is used by the save mark and postmark job; list parts should not overwrite it with a different show.
- A Part persists across posts even though each post is a new `_Run`. That is where the highlight position (R3), an un-restarted bus (R6) and the Collecting walk and moons (R9) should live, timed from `scene.clock`. Today's walk lives in renderer `shared` (anim.py:824-861).

## 3. Hold bar
- A hold goes `renderer.hold` -> `Front.hold` (1098-1106: postmark job only for "HOLD: SAVE SHOW", paper on and awake) -> `_barred` (render.py:944-962) -> `request.hold_bar(blend, text, frac)` with `bar_rows=24` -> `Scene.held` (1024-1035) -> `trip.hold` over a copy of `scene.picture`. A non-Screen request gets today's 17-row bar. Any new picture ends the bar (render.py:442-455), and the controller holds posts back while a bar is up (states.py:246-264).
- After a hold: "Favorite added" / "Couldn't add it" are paper "saving" (about "", hint or "failed"; states.py:1233-1244). Every other notice has `about=None` and is today's.
- Once menus and notices are Screens, the paper bar appears over them too. `Front._paper` would then be True over a menu, so a save notice must not be classed "saving" just because `about` is set; test what the screen under it actually is.
- The new list data must be a separate field from `about`.

## 4. Errors and the R11 fallback
- A raise in draw: `Scene.draw` drops and re-raises -> `Renderer._fail` (render.py:754-773) logs "Drawing %s failed; the request is dropped", calls `on_error(name, error)` (app.py:1367-1368 logs "the renderer failed on %s: %s"), then follows `after` or a pending request; otherwise the last picture stays, or "Screen trouble" if nothing was ever drawn. Errors in `Screen.start` and in the hold bar take similar paths.
- Recommended place: on ui-renderer, inside the Screen run (or `Scene.draw`), before `_fail` sees it. For list and confirm kinds catch, log one line, and return `anim.Frame(message.request.draw())` (today's PIL picture, dithered as usual). The Message already holds the request. Catch `take` errors too.
- Traps: letting it re-raise produces extra log lines; the next post raises again, so "one line" per post or once needs to be settled in the spec; do not `drop()` the under part in the fallback; `Scene.held` then blends over the fallback image (render.py:956 passes it when there is no packed frame).

## 5. Pacing, prebuild, size, import rules
- Still: `_Run` sets `length=i+1` when `part.still` (or an `after` run stops moving); the renderer sends nothing more. Screen runs are 30 fps with `length=None` otherwise. PaperRenderer steps 30/20/15/10 (push.py:355-479). Busy messages that never go still will run at 30 fps and write the minute line.
- `scene.count` (1049-1059) logs `paper: <name> ...` once a minute at INFO; `_Minute` 1062-1082. The names will be "Menu", "ListMenu", "Notice", "Boot" and so on. Tiers: render.py:43, 108-168, 809-821; each Screen moves the tier by name unless it says `moves_tier=False`. Slow-scene guard (render.py:171-201) only applies if `part.watch` is set; leave it None. Health looks only at "Dial" and "Spin" (app.py:49, 500-512).
- Builder (prebuild.py:309-387): one FIFO, one job at a time, one frame per step, nice 10, 5 ms yield. Job protocol: cancelled, missing(), view, build(i, ctx), finished, kind, frames. "One at a time" fits as a small job per row when first reached (plus perhaps the next). Queuing all band looks at once would block stage, dial and postmark jobs behind them. Until a look exists, the part needs a neutral look; do not let `Looks.__getitem__` make it on ui-renderer.
- Size: paper.py is 1,158 lines; lists plus messages will very likely pass 1,500, so plan for `ui/paper_lists.py` (my estimate).
  - Avoid a cycle: class bases are needed at import time. Either put `Part` (and `Job`) in paper_lists and have paper.py import them, or keep paper_lists free of `paper` imports altogether.
  - Every `ui/*.py` except app.py and adapters.py may import at module level only stdlib, numpy, PIL and `timemachine.ui.*` (test/test_ui_app.py:3571-3680).
  - Today's look must not load it: test/test_paper_stage.py:1121-1140 filters the prefix `timemachine.ui.paper`, which covers `paper_lists`.
  - Update docs/ARCHITECTURE.md line 50 (and the threads and paper-look parts, about lines 87 and 226-234) and docs/UI.md 1100-1109.

## Traps (most important first)
1. **Restart.** If Boot becomes a Screen, `app.py:493` (`isinstance` Boot) and `states.py:271-274` (identity with `_restart[0]`) both fail, and Restart would only go via its fallback timer. Map `on_shown` back to `message.request` (or unwrap it in the app). Screens built for `after` have no message.
2. **ShutDown.** The renderer reads `dark_after` and `crossfades` from the request object (render.py:520-526, 643, 673, 772). The Screen must expose `dark_after=True`, no fade, `moves_tier=False` as today's class does, and a run that ends at about 2.0 s by clock so it fits inside 2.6 s. The renderer then sleeps itself while `Front._asleep` stays False.
3. **Refused power-off.** The notice goes out through `renderer.wake(shown[-1])`, or is held until the bar ends (states.py:2068-2083), so it must work through `Front.wake` as well as `post`.
4. `Screen` has no `crossfades` attribute. Today's Collecting, for one, sets `crossfades=False`; foreign->Screen would fade unless this is made per message.
5. Still list parts must set `still=True`, or they draw at 30 fps for ever. A rolling highlight must stay un-still until `roll` arrives.
6. Boot is the first thing posted; a paper Boot needs a Night (`adapter.stage(adapter.face(...))`) on ui-renderer at start. Cost not measured.
7. `plans/paper-stage/validation/v2-only-allowed-files-change.py:36` hardcodes NEW_FILES; a copy of that check must list the new files.
8. Tests that will need changing or watching: test/test_paper_stage.py:738-748 (asserts Menu stays today's and the queue is `[_DROP]`), 283-284 (`about` takes no part in comparison), 991 (log records from `timemachine.ui.paper`; a new module needs the logger name considered), 1035-1040, 3116-3117 (CantPlay shows today's notice).

Not covered or unverified: controller, messages, papermoon package, design folder and the rest of the tests are other discoverers' areas; no timings on a box; whether a hold bar can start on a menu (docs say holds do nothing there) was not checked on the controller side. Highest decision number seen in docs was D-651 (next D-652, per paper-stage's brief); GZ-D-058 is next.
