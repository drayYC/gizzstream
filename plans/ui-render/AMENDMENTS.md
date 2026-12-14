# Amendments and decisions: ui-render

Implementation decisions, numbered, each with its reason. Behaviour choices are in `MEMO.md` (answered) and in spec section 6. Later changes are added at the end.

## Display (first architect)

- **D-1** One reader of `~/.screen_desc`, `screen_flags()`, lives in `display.py`; `controls.py` and `pi_bench.py` use it. Reason: three copies would drift apart.
- **D-2** `display.py` loads only the standard library on import. Reason: the classic program now imports it and must not load more than today.
- **D-3** The early returns for keys already set, the log lines and the defaults stay in `controls.py`. Reason: `calibrate.py` and `connect_network.py` rely on them.
- **D-4** A region is turned with `np.rot90` and sent with one `_block` call, by the table in S2. Reason: it gives exactly what the driver sends for a full frame.
- **D-5** The rectangle is not moved for the psychedelic offset. Reason: the driver adds the offset inside `_block`; adding it twice would shift the picture.
- **D-6** The display keeps the whole picture it last showed. Reason: the fallback can send only whole pictures, and finding changed rows needs it.
- **D-7** After one failed `_block` the display stays on the fallback. Reason: trying again on every frame would be slow and fill the log.
- **D-8** The exact-bytes test packs `viz.to_rgb` and compares it with `viz.to_panel_bytes`. Reason: the screens' own conversion rounds differently, and a second dither changes pixels.
- **D-9** Any error while making `PWMLED` leads to the plain `LED`. Reason: the type of error depends on the pin library.

## Renderer and animations (first architect)

- **D-10** All drawing is on the renderer thread. Reason: the art cache, the fonts and the scenes are not safe across threads.
- **D-11** The renderer keeps the scene objects. Reason: `scene_for` makes a new one each time, and `trails` is slow on its first frame.
- **D-12** Tiers use the average over a full 2 s window of pushed frames. Reason: one slow frame must not change the speed.
- **D-13** The text over the record is drawn once per show. Reason: drawing it on each frame takes about 35 ms on the Pi in place of 19 (estimated).
- **D-14** A11 blends at 1/4, 2/4 and 3/4. Reason: with 1/3, 2/3, 1 the third blend would repeat the final picture.
- **D-15** A9 takes its angle from the closed-form sum. Reason: skipped frames must not change where the record stops.
- **D-16** A detent pushes everything that changed once; the roll then pushes the reel's box only. Reason: the day dots, bars and counts change with the detent, not with the roll.
- **D-17** In A13 the scene stands at t=0 for 22 frames. Reason: the reference strip shows that.
- **D-18** In A15 the new scene starts at t=0 and has made its first frame beforehand. Reason: no visible frame may carry that cost.
- **D-19** The hold bar goes over the live record, and both boxes are pushed. Reason: they overlap at rows 0 to 16.
- **D-20** The menu's counter is pushed with the changed rows. Reason: it changes on every detent.

## Updater and installer (first architect)

- **D-21** The rule holds whole literal commands with full paths. Reason: a wildcard after `systemctl` would amount to root.
- **D-22** The updater asks for the rule before it changes anything. Reason: ruling 10 wants the failure at once, not after the files have moved.
- **D-23** `follow_update` logs why the start failed. Reason: today the error text is thrown away.
- **D-24** The installer writes a temporary name with a dot, checks it with `visudo`, then renames it. Reason: `sudo` must never read a broken or half-written file.
- **D-25** `release: docs/` with the files named in the spec. Reason: a release path cannot hold a space (as in ui-screens).

## Second architect

- **D-26** *Changes a first-architect decision.* The extra black push at the start goes only to psychedelic panels; on others the first picture always covers the whole panel. Reason: only the psychedelic panel has a row and a column that no picture reaches. An extra push on others would break the brief's "one push" test and the bench's pinned pushes.
- **D-27** Three slots: picture, hold bar, light. Reason: with one slot a new picture could swallow a `sleep()` or `wake()`.
- **D-28** `step()` does one round and says when the next is due; the thread only waits. Reason: tests drive it with a fake clock and need no sleeps.
- **D-29** The frame number is always `elapsed x 20`, at every tier. Reason: a slower tier then shows fewer frames of the same motion, at the same speed.
- **D-30** A transition hands over at its planned end. Reason: lateness would add up otherwise, and the record would jump.
- **D-31** An ordinary update for the same show does not cut a transition short. Reason: progress updates arrive every second and would cut each 0.6 to 1.1 s transition. Ruling 2's "at once" still holds for every other request.
- **D-32** `Landing` waits until `Travel` has run 24 frames. Reason: the brief and the design ask for at least 24. Any other request replaces `Travel` at once.
- **D-33** The speed climbs at 30 and 50 ms, lower than the limits for dropping (35 and 55). Reason: one shared limit would make it switch back and forth.
- **D-34** The ambient guard is off when `fps_cap` is under 12. Reason: it would always fire.
- **D-35** The guard fires once for each scene shown. Reason: after a melt, the next scene may be slow too.
- **D-36** A drawing error drops the request, keeps the last picture and calls `on_error`. Reason: trying again would repeat the error 20 times a second.
- **D-37** Callbacks run on the renderer thread, outside the lock. Reason: another thread only for them adds nothing; the rule "return quickly" is enough.
- **D-38** The spin cache is also keyed by the text over the spin box. Reason: a changed label would otherwise show the old text.
- **D-39** Brightness is limited to 0.1 to 1.0. Reason: 0 would look like a dead box.
- **D-40** `pi_bench.py` runs at full brightness. Reason: it keeps its light as today.
- **D-41** `ui_demo.py` also has `--no-panel`. Reason: the brief asks for timings on the Mac, which has no panel.
- **D-42** The rule is installed before the units. Reason: if it fails, the box is exactly as it was.
- **D-43** `poweroff` and `reboot` carry `""`. Reason: without it `sudo` would allow any option.
- **D-44** A test compares the rule with the commands in `updater.py` and `livemusic.py`. Reason: they must match letter for letter, and a later edit to one side would break the update without a sign.
- **D-45** The early check does not run while an earlier update is being undone. Reason: going back must always be possible.
- **D-46** The Month hold's `sudo` command gets no rule. Reason: no button is connected to it (found by the orchestrator).

## Validation plan (third architect)

- **D-47** V1 counts a test only in its key's own file, by `test_<key>` or `test_<key>__<detail>`, parameter cases included; the same name twice counts once. Reason: a sudo test in the wrong file, or one case reported twice, must not fill a gap.
- **D-48** pytest's limit is 245 s and `timeout_s` is 260. Reason: today's suite took 113 s and 135 s at load 9 to 14 (138 s at most in ui-screens). The new tests may add about 30 s on a busy Mac, so a slow run takes about 168 s; 260 s is over 1.5 times that.
- **D-49** The spec carries the `Close limit: expected to exceed` line, and no `close.json` is added. Reason: V1's limit is above Close's default 180 s, and `close.json` would change the limit for every feature (as in ui-screens D-45).
- **D-50** V1 does not check the 15 s limit of `test_ui_render.py`. Reason: it depends on how busy the Mac is; PLAN T13 checks it.
- **D-51** H3 asks for Update code within 10 minutes of the `sudo` command. Reason: `stable` has no password rule yet and works only through a recent SSH `sudo`, so a later try would fail for a reason that is not this build's.
- **D-52** H4 starts the first update over SSH, then runs the installer. Reason: that update is still done by the old updater, without the rule (spec S24).
- **D-53** H5 turns the box off with `sudo poweroff` over SSH before unplugging, and checks the shutdown with `ping`. Reason: pulling the plug while it runs can damage the card, and a dark screen alone does not prove that the box is off.

## Plan review, round one (rulings by the orchestrator)

- **D-54** A8 eases from the last of the given `years` with `travel_years(years[-1], show's year, 12)`, and `Travel` then holds the show's year without counting again (finding 2). Reason: the design names no start for the ease. Its sample eases from a fixed 2012 after a last random year of 2016; that fits one show only and makes the year jump.
- **D-55** A9 shows `boot` with `SEE YOU` / `SOON`, `Shutting down`, `Unplug when it goes dark`, and composes what stands still once (finding 2). Reason: those are the design's words (S13). Drawing the text on each frame would cost more than turning the record. The 36 cached frames cannot serve, because the slowing angles are not whole steps.
- **D-56** The A5 box limits `done` to 0..n-1, and with no bands nothing is boxed or moves (finding 3). Reason: `screens.collecting` draws it that way, and `150 // 0` would raise.
- **D-57** These cases belong to the key `collecting_box`, whose least count stays 1. Reason: the spec and PLAN T6 name the cases, so the validation files and their pin need no change. V1 therefore does not count them; T13's review does.
- **D-58** The spec says plainly that the early check does not prove the rule, and section 9 no longer relies on it for a rule that has become out of date. `sudo -l` output is not parsed (finding 1). Reason: the check catches the common case, H4 proves the rule, and with `-n` a missed case still fails at once.
- **D-59** H3, H4 and H5 in spec section 5 now say what `plan.json` says (finding 4). Reason: the plan is what the owner follows.
- **D-60** Finding 5 is rejected, with no change. Reason: `livemusic.py:1261-1281` connects no button to `month_button_longpress`, and spec section 7 already lists that command as out of scope.

## Build: T11, carried-over screen tests

- **D-61** The outside-the-picture check counts only text drawn on a full 160x128 picture. Reason: the Dial's record label is drawn on a smaller layer and would fail a blanket size check.
- **D-62** The cut titles are pinned as whole literal strings. Reason: the spec names no strings; these are what today's code draws, and a break changes them.
- **D-63** A one-word title leaves the first caption line empty and cuts the second; the test pins that. Reason: it is today's behaviour, `screens.py` is out of scope, and the line positions still follow the spec.
- **D-64** The year-bar test allows black gaps between bars and requires row 122 to be black. Reason: that is what bars two rows high look like.
- **D-65** The empty seek bar is tested with `playing(..., seek=(30, 0, 0))`. Reason: the ambient bar uses a black track, not `OFF`.
- **D-66** The resolving import check is a new helper beside the new tests; the older import test stays as it is. Reason: smallest change that closes the gap.

## Build: T3, display

- **D-67** The light's pin number is written in `display.py` and a test keeps it equal to `config.screen_led_pin`. Reason: ui modules import nothing from the package.
- **D-68** A stand-in light counts as PWM when it has a settable `value`. Reason: tests and the demo pass their own light.
- **D-69** `shown` does not change after a failed push. Reason: the next push must be judged against what is really on the panel.
- **D-70** A brightness value already set is not written again. Reason: a fade to the present level needs no work.
- **D-71** The black edge push is left out on the `image()` path. Reason: `image()` covers the whole panel.
- **D-72** `Display.path` and `Display.light_kind` are public. Reason: the demo prints both.
- **D-73** The word `psychedelic_row` is matched as written, only `true` in any case. Reason: the classic code does that, and its results must stay the same.

## Build: T10, updater and installer

- **D-74** The restart command is one constant in `updater.py`. Reason: the five `sudo` calls must not drift apart.
- **D-75** A failed start with no error text is logged as `exit code N`. Reason: the spec leaves that case open.
- **D-76** The installer's refusal and failure lines go to stdout. Reason: its older refusals do.
- **D-77** The test pins one comment line and the five exact rule lines, not the comment's words. Reason: only the rules have an effect.
- **D-78** The refused user name is printed with `printf '%q'`. Reason: an odd name must not disturb the terminal, and bash 3.2 on the Mac has no newer form.
- **D-79** The fake `sudo` calls its tools by full path. Reason: the script's own PATH in the tests then stays as small as today.
- **D-80** The test that compares rule and code leaves out `service timemachine restart`. Reason: no button reaches it, and it is out of scope.
- **D-81** `sudo_rule_refused` has a fourth case, `chmod` fails. Reason: the spec names step 3 as one that can fail.

## Build: T4, renderer core

- **D-82** What follows a request is named on the request (`after`). Reason: an error while starting it can then still show what follows.
- **D-83** A box is dithered from its own crop, anchored at its corner. Reason: it gives the same pixels as a crop of the whole picture.
- **D-84** The plain grey frame is RGB565 0x2104. Reason: dark, but visibly not off.
- **D-85** The 1 s pause after an unexpected error waits on an event of its own. Reason: posts must not shorten it, and `stop()` must.
- **D-86** After a failed push the whole picture goes again at most once a second; a new request replaces that. Reason: the new picture is sent anyway.
- **D-87** `stop()` called on the renderer thread returns False. Reason: it has not ended yet and cannot wait for itself.
- **D-88** `screens` is imported by the renderer only when the notice is needed. Reason: nothing else in it needs the screens.
- **D-89** A frame that was skipped is not drawn later when something else wakes the thread. Reason: late frames are skipped, never queued.
- **D-90** The last frame of a sequence that nothing follows is always shown, however late. Reason: it is the picture that stays.

## Build: T5, tiers, guard, light, numbers

- **D-91** A run names the scene it shows in `watch`; the guard follows that. Reason: the renderer needs no list of request names.
- **D-92** Climbing is judged on the average of the last 5 s of frames. Reason: the plainest reading of "5 s at or below".
- **D-93** A `wake()` with nothing to draw only fades in, and a `wake(request)` while awake just shows the request. Reason: neither may fail or go dark.
- **D-94** Frames drawn while the light fades out for sleep are not counted. Reason: nobody sees them, and the window starts again anyway.
- **D-95** The numbers are logged at `DEBUG` for still pictures too. Reason: one rule for every request; `DEBUG` is off on the box.
- **D-96** `stats()` copies a finished set of numbers that the renderer swaps in whole. Reason: the lock then guards one assignment only.
- **D-97** When the trouble notice does not reach the panel either, it goes again once a second, then the grey frame. Reason: the spec asks for this of any whole frame.

## Build: T6, records, menus, hold bar

- **D-98** The caches keep dithered RGB565 rows in landscape order, sent with `Display.push`. Reason: one cache serves both rotations, and turning 10 KB per frame is cheap.
- **D-99** A frame's whole picture is made on demand: for a first frame, under a hold bar, and for sending it whole again. Reason: a cached frame must cost only its push.
- **D-100** A playing `Spin` that follows a playing `Spin` of the same show, and any `Boot` that follows a `Boot`, keeps the running clock. Reason: progress arrives about once a second, and starting the clock again would stop the record for up to a frame each time.
- **D-101** A5 draws the whole `collecting` screen for each frame and pushes its 22x22 box. Reason: a neighbour's record or ring can overlap the box, so the order of painting matters.
- **D-102** The dots of A6 start again when a menu is posted again. Reason: simplest, and the row is redrawn anyway.
- **D-103** Menus with two lines per row go through `Static`. Reason: `ListMenu` is for `list_menu`, as the spec's table says.
- **D-104** `Boot(collection=...)` uses the words of the switching screen; the other arguments are not used. Reason: that screen has fixed words.
- **D-105** `hold()` while asleep is dropped and `sleep()` ends a bar; before any picture it waits for one. Reason: nobody holds a button in the dark.
- **D-106** Any new post ends the hold bar, a progress update included. Reason: the spec says so. The app build must not post progress while a button is held; `REPORT.md` says this.
- **D-107** A resend after a failed push sends the picture of that moment, not the one that failed. Reason: a later frame is only newer.

## Build: T7, dial, travel, landing, crossfade

- **D-108** The incoming request says what it replaces (`replaces_follow_up`) and what it waits for (`waits_for`). Reason: the renderer then holds no list of names.
- **D-109** Of two waiting posts the newer wins; a post that takes over at once drops the waiting one; an update for the waiting request goes along with it. Reason: the newest request wins everywhere else too.
- **D-110** A request that waits when the box goes to sleep is what `wake()` shows. Reason: it is where the transition was heading.
- **D-111** `Travel` joins a running `RandomTrip` only for the same show. Reason: another show is another request.
- **D-112** `Landing` waits for any running `Travel`, of whatever show. Reason: the 24 frames are about the picture, not about the show.
- **D-113** The frames of a roll are drawn unsettled, as in the reference strip; the text under the reels comes with the next `Dial`. Reason: the design keeps that area empty until 250 ms after the last detent.
- **D-114** `Dial` is a plain frozen class. Reason: it takes the open list of dial options.
- **D-115** Crossfades run on posts only, not on hand-overs. The new request's first frame is made once, and its clock starts when the blends end. Reason: the animation must not lose its first frames under the blend.
- **D-116** Blends are not counted in the numbers or by the guard. Reason: they belong to neither request.
- **D-117** A post during a crossfade fades from the blend on the panel. Reason: no jump.

## Build: T8, opening, ambient, melt, closing, shutdown

- **D-118** A13: spec S17 asks both for the exact strip, whose record stands at angle 0, and for a record that coasts to a stop. The record coasts. Each frame is compared with `screens.opening` at the coasting angle, and the last frame, where no record is left, with the strip. Reason: the coasting has its own formula in the spec and is the design's movement; the strip is the same function at angle 0.
- **D-119** A scene is made and warmed when its request is taken, and is known by band, date and step. Reason: an update for the same show must not make it again.
- **D-120** The caption follows the frame number of the request. Reason: one clock for all that moves.
- **D-121** A9 starts at angle 0, not at the angle of the record before it. Reason: the spec's sum and the reference do.
- **D-122** A post during A9 takes over like any other; once it is dark a post is kept for `wake()`; `wake()` alone shows the shutdown again. Reason: the general rules, with no exception to remember.
- **D-123** For A9 only the part of the title that reaches into the spin box is drawn a second time, in `anim.py`. Reason: `screens.py` is out of scope, and a test holds the picture equal to `screens.boot` at angles between whole steps.
- **D-124** At a planned hand-over the record goes one step on; after a pause it starts at the held angle. Reason: the spec says the angle runs on, and a repeated angle is one frame of standstill.

## Build: T9, demo tool and bench

- **D-125** At a planned hand-over the transition itself says at which angle it ends (`finish()`), drawn or not; one that is cut short leaves the angle on show. Reason: the slower tiers skip last frames regularly.
- **D-126** The tour posts each knob step of the dial by itself and takes 31 s, not about 27 s. Reason: the beats of ruling 6 add up to that.
- **D-127** An animation that runs again is listed as `Name (2)`. Reason: no numbers are lost without a word.
- **D-128** Ctrl-C ends the tour with exit code 130 and still prints the block. Reason: what was measured is of use.
- **D-129** `pi_bench.py` opens the panel through `Display` at full brightness and leaves it open at the end, as before. Reason: one way to open the panel; its output lines stay.
- **D-130** The Mac's timings of S24 are taken with a wait that polls. Reason: on this Mac, on 2026-12-14, a plain 30 ms sleep woke about 147 ms late, so the tour's own fps (5 to 12) show the Mac's timers and not the renderer. With the polling wait the real thread ran at 20.0 fps in Spin, Opening, Ambient, Closing and Travel, and at 17.3 in Landing (one draw of 65 ms). The box's numbers come from H1 to H3.

## Build: T12, docs

- **D-131** The sudo rule is described once, in `docs/Trixie Setup.md` under "The password-free rule"; `docs/UI.md` points to it. Reason: one place to keep right.
- **D-132** The docs give Mac timings only as the Mac's, and say that the tour's own fps there are late timers. Reason: D-130.

## Build: T13, fixes after the review

- **D-133** Until a whole picture has reached the panel every push is a whole picture, and only a whole one cancels a resend or lets the light come on; a pending resend always sends the newest picture. Reason: box-only frames left the text missing for good after one failed first push.
- **D-134** The clock of a posted request starts when its `start()` is over; planned hand-overs keep their planned moment. Reason: warming a scene takes about 0.1 s and cost the opening its first frames.
- **D-135** A picture that cannot be made is dropped and reported wherever it is needed: post, hold release, bar, resend. Reason: a sleep or wake of the same round must not be lost.
- **D-136** An error in the demo after the panel is open still closes the panel, and is then shown as an error. Reason: the pins must be free for the program.
- **D-137** A resend whose picture cannot be made drops that picture like any drawing error. Reason: the thread would otherwise fail once a second and the light's fade would stand still.
- **D-138** Left: after a drawing error under a hold bar a picture that raises again is logged a second time. Reason: the second drop clears it, and nothing stays wrong on the panel.
