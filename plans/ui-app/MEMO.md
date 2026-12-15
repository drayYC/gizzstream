# Decision memo: ui-app (choices the brief leaves open; its Rulings stand)
1. **One build or two.** Brief gap: over 15 files in four areas (app, renderer, Sonos, docs); the brief fixes the scope.
   - a) One build as briefed; the Sonos fix and the renderer fixes are separate tasks with their own tests inside it.
   - b) First a small build with only the Sonos skip fix (`sonos.py`, the jump on both players, their tests), then the rest.
   - Recommendation: a. You check both on unit 1 in one visit (H2, H6), build 6 waits on this one anyway, and the Sonos part stays isolated.
2. **Seek display while FFwd/Rew is held.** Brief gap: ruling 9 (no screen updates while a hold button is down) would hide the seek display ruling 5 asks for. The renderer needs quiet only while the hold bar fills.
   - a) Quiet only while a hold bar fills (0.25 s to the hold at 0.7 s, or release); after that the seek display updates while you hold.
   - b) Quiet for as long as any hold button is down; the seek display never shows while holding.
   - Recommendation: a. The validation bullet becomes "no post reaches the renderer while a hold bar is up".
3. **Sonos: the room reports a track beyond the skip inside the 4 s window.** Brief gap: ruling 8 ignores every other track for 4 s, but an existing test (kept unchanged by the brief) expects a newer track reported at 1.9 s to be taken.
   - a) Ignore only reports on the old side of the skip (behind it after FFwd, ahead of it after Rew); others are taken at once. Every Sonos test passes unchanged.
   - b) Ignore any other track for 4 s as written, and change that one test.
   - Recommendation: a. The lag always reports old tracks, so a fixes the ten-press problem just as well.
4. **Band overrides in `ui.json`.** Brief gap: ruling 4 says the screens already read them; nothing passes them on, so editing them would change nothing.
   - a) Wire them: read once at start and handed to `theme.py`; a bad entry (unknown scene, bad colour) is dropped with a log line.
   - b) Leave overrides out of `ui.json` this build.
   - Recommendation: a. A small change, and `docs/UI.md` already tells artists they work.
5. **Day knob press on the Dial.** Brief gap: the design lists "Day press onto a show with no audio loaded" as a way into the tunnel, and also calls the Day press "next show".
   - a) Day press moves the Dial to the next show (another tape that date, else the next date) only; Select plays it, as on classic.
   - b) Day press moves to the next show and starts it at once (tunnel), stopping what plays.
   - Recommendation: a. Browsing never cuts off music, and it matches classic.
6. **How long notices stay.** Brief gap: the design times only "Sonos room not found" (4 s).
   - a) Month notice 4 s; "Rolled back" 5 s as today; no Wi-Fi (S19) stays and retries every 10 s, then plays on its own; "Couldn't play" (S18) stays until Select (retry) or a knob (Dial). Any other control closes a notice and does nothing else.
   - b) Every notice stays until a control.
   - Recommendation: a.
## Facts from the brief check
- `config.save_options` drops keys it is not given, so `ui_switch.py` edits the JSON itself. `tools/ui_demo.py` has its own 0.8 default; it moves to 0.65 too, with one demo test line.
- Sonos keeps no track position, so its progress bar, seek display and `OFFLINE` need `sonos.py` to remember the position its 1 s poll already reads (no new network calls; classic unchanged).
- Moved lines: `Archivary_Updater` is `Archivary.py:2349`, `main()` is `main.py:76-88`, the seekable fake speaker is `test_sonos.py:981` and has no lag (the new tests add one). The Month notice text is not in the design; its fit is checked when drawn.
Reply with the numbers you want changed, or 'as recommended'.

Owner answer: as recommended
