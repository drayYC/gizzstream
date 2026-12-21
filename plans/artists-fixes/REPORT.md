# REPORT: artists-fixes (Standard)

## Built
- The Year knob steps only over years with a show, and an empty date keeps the chosen band's footer.
- Venue lines come from the archive.org title when a date has no other venue; `tools/artists.py check` prints them.
- MP3-only tapes play. Couldn't play says how to leave: Stop goes to the Dial, Month opens the menu.
- Collecting: no faded picture, a count that climbs during a download, one record at a time, and a 7-record window from 9 bands.
- A speaker switch keeps its place when a song title appears twice. Docs updated.
- Final run 20261221T220651Z-run-4c1b8f: V1 PASS (7307 tests, none failed or skipped, no network), V2 PASS (only S18, S03b and S03c changed). H1 to H5, the checks on unit 1, are recorded on the pull request.

## Decisions made
- D-641 to D-646 and the planning choices: `AMENDMENTS.md` 1 to 21, in the approved spec.
- Freeze fix (25, 26, 44): Python's thread switch interval is 0.5 ms during a load, then restored, because pauses inside the loops made a load take 16 to 50 s. It is safe if two loads overlap.
- Collecting (27 to 30): the turning angle and the row's window are each computed in one place, so the picture and the updated area cannot disagree.
- Empty-date band (32) uses the same name string as a show date. Stop and Month share one exit (33), so a show already playing keeps playing. A repeated title maps by its count, else by position (34).
- Titles (38, 40): names also match without "Band"; a title that is only an identifier or a date gives no venue; stored titles are cut at 200 characters.
- The tool prints the whole title's venue, uncut, and loads `showdata.py` by path so the box's code is not started (39).
- Venue order (42): any scraped venue on a date beats every title on that date, as the spec's "as today" says.
- H4 uses a tape chosen from the Tapes list (37), because no date with only a silent tape turned up within the one allowed query.
- Tests (22 to 24, 31, 35, 36, 45 to 48): fake clocks; year turns checked by their own tests; one test renamed since Stop and Month now work; the two-set FLAC case built from a saved page; no Jerry Garcia Band set-break test, as the data has no rows for it; one duplicate picture test deleted.
- Code map counts (41, 49) cover the files this build commits.

## Open findings
- If archive.org lists a converted copy before its original, the track starts with no title. It was so before this build, so it was left alone (43).
- `test_date_parity__empty_year_is_passed_through` keeps its old name, though it now checks the skip, because the pinned validation lists it.
- The freeze test uses real clocks and passes the best of 3 runs. It caught the old freeze in only about half its runs. H5 is the real check on the Pi.
- 1,000-show pages added about 1.4 s to a Grateful Dead first download on the Mac; the Pi was not measured.

## Brief's list
1. Each click moves to the next year with a show for the chosen bands, in the direction turned, then lands as before (first show at or after the month, else the year's last). At either end nothing moves. Changed: `test_date_parity__empty_year_is_passed_through` and the helper `parity_turn` in `test_ui_app.py`.
   - Changed for the other rulings: the Couldn't play test in `test_ui_app.py`; the Collecting box tests and picture counts in `test_ui_screens.py`, `test_ui_render.py` and `test_fix_pack.py`; the field and marker tests in `test_artists.py` and `test_best_tape.py`.
2. With one band chosen, an empty date takes the band from the loaded list and passes it to the footer. ALL BANDS is unchanged.
3. The band's names, dates, words such as "Live at", bracketed notes and separators are dropped; the rest is the venue. A set-data or scraped venue always wins.
   - Allman Brothers Band 108 of 111. Without: `allman-brothers-band-1990-08-24-toronto_remaster`, `allman-brothers-07.19.96`, `allman-brothers-06.20.98`.
   - Jerry Garcia Band 1118 of 1123. Without ("Unknown Venue" in the title): `jg75-09-xx.121425`, `jg75-xx-xx.122575`, `jg75-xx-xx.134027`, `jg75-xx-xx.136764`, `jg89-12-11.023114`.
   - Osees 18 of 18.
   - Gov't Mule 429 of 446. Without: `govt-mule-` 1998-05-06.Pfeil, 1999-07-31.washick, 03.04.00, 08.05.00, 03.02.02, 2004-10-15.Johnson, 2004-10-16.johnson, 2004-10-17.Johnson, 04.23.05, 26041510; `mule2008-11-14.flac16_202604`, `mule-2025-09-06-mk4`, `govtmule2025-10-21s2t03`, `gm-20251026.4v`, `gm20251026.4015`, `mule2026-04-15-fullshow`, `GovtMule2026-09-27flac24mg21`.
4. Folders without the `fields-v3` marker download again once, one band at a time, while nothing plays. Estimate for all of them: about 51 requests, 1.5 to 2 minutes of download on the Mac's connection. The real refresh code over one saved folder took about 0.25 s. The Pi was not timed.
5. Confirmed live. `wsp2014-10-05.dpa4023.mp3v0` holds 22 original VBR MP3s and `Live_at_The_Bell_House_442009-2511` holds 11, with no FLAC. Originals carry no `original` key, and the reader skipped every file without one. About 103 of 126 MP3-only recordings now play (estimate from format lists). The other 23: 7 Grateful Dead with no playable audio, 1 WAVE, 15 AIFF or ALAC.
   - H3: 2014-10-05, Widespread Panic. If another tape is chosen, pick `wsp2014-10-05.dpa4023.mp3v0` in the Tapes list.
6. The hint reads "SELECT tries again · STOP goes back". H4: Artist Grateful Dead, 1984-10-18, hold Select for the Tapes list, choose the AUDIENCE row naming `nak701-beach` (its only audio is 64Kbps MP3, which the box does not play).
7. Freeze: building 18,000 shows and ordering the dates kept the interpreter busy, so the drawing thread waited. Longest gap, best of 3: 0.29 to 0.84 s before, 0.22 to 0.32 s after. Ghost: that wait could hold the fade from "Loading shows" half done; Collecting now comes in with no fade.
   - Up to 8 bands the row is as before; from 9 it shows 7 records, with `+N` at each end for the rest, 0.15 s per step. Pictures: S03b-collecting-many, S03c-collecting-many-start; S03-collecting is unchanged.
8. Deploy, on the Pi: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/artists-fixes && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/artists-fixes";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
   - Back to `stable`: the same line with `origin/stable` and `"stable"` in place of `origin/build/artists-fixes` and `"build/artists-fixes"`.
   - H5, first pick Artist King Gizzard, then: `cd ~/gizzstream/timemachine/metadata && mkdir ~/ids-aside && mv GratefulDead_ids Osees_ids Ween_ids ~/ids-aside/`. Now pick ALL BANDS and watch.
   - H5, put back once the Dial shows: `cd ~/gizzstream/timemachine/metadata && mkdir ~/ids-new && mv GratefulDead_ids Osees_ids Ween_ids ~/ids-new/ && mv ~/ids-aside/*_ids .`. Nothing is deleted; `~/ids-new` holds the fresh copies.
