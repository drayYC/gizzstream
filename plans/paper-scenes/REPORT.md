# Report: paper-scenes

## Built

- In the paper look the full-screen art shows all sixteen scenes, not only the rose. `program.py` decides which one comes, by show, song and time in the song.
- A new song, and every 3 minutes of playing, brings the next scene, opened by the record from the middle of the screen. After a seek, a menu or a message the scene stays.
- A scene that is too slow is left out until the next start; the third one turns the art off. One that cannot be made is passed over for that show.
- `ui.json` takes old and new scene names in both looks. `tools/art_pack.py sheet` draws the paper look; `--look now` gives today's sheet.
- Today's look changes only in how it reads scene names.
- **Checked:** final run `20261225T003710Z-run-483669` on f4ca3c8. V1 pass: 9,668 tests passed, 0 failed, 300 of them new (36.8 s and 61.9 s, limits 60 and 90). V2 pass: only allowed files changed.
- **Not checked:** nothing has run on a box. H1 to H4 come after the merge and are recorded on the pull request.

## Decisions made

- **B1 to B13,** as on the approved card, unchanged; the texts are in `spec.md` section 8.
- **The drive's stops** reach the scene by one more optional argument of `paper.Front`, because the spec did not say how (AMENDMENTS 1).
- **Going back to a show** gives the same order of scenes: the deal of each show is kept until the next start.
- **While a command, a skip or another track is under way** the position counts as unknown, so an old reading brings no wrong scene.
- **After a cover** the old scene is drawn once before a change to a scene that was picked only then.
- **With the art off** after three slow scenes, the picture on the screen stays until the next control, as today.
- **No new D numbers:** the new decisions are GZ-D-054 and GZ-D-062 to 064 in `docs/UI.md`.
- **The memory test** leaves out the packing for the panel, which no scene holds; with it the file came close to its 90 s.
- **The first long command** was split: the memory test ran as a third command, to stay under 9 minutes.
- The small details of each task, with their reasons, are entries 2 to 16 of `AMENDMENTS.md`.

## Open findings

- None from the reviews: 14 found, 14 fixed (1 blocker and 2 major in the spec, 1 major in the tests, 10 minor).
- **`docs/CODEMAP.md`** says 788 files in `plans/`; it was 813 before this build too. Left.
- **Lapses:** the session changed two plan files (`AMENDMENTS.md`, the state file) with `sed` and heredocs until E1, against "Edit and Write only"; no code, test or doc was changed that way. Three engineers ran an empty heredoc that changed nothing. Commit ab1acbc names Claude Opus 5.6 as co-author, but Claude Sonnet 5.6 wrote it.

## Brief's list

1. **From a new song to the scene.** `ui-app`: the Controller sees the song and asks `paper_art.Chooser`, which answers with names in order; they travel in the field `data` of the request. `ui-renderer`: the Scene takes the first name it can show and orders it; the song's name rises at once. `ui-prebuild`: the scene is made with its first picture. `ui-renderer`: the record opens onto it from the middle. `ui-player` only reads venues for the drive, when idle.
2. **Order of jobs.** A landing's stage and the postmark first, then the Dial, then one scene: the one wanted now, else the next song's. No scene begins during a flight. A control's job waits at most for one scene that has already begun: poured paint, 148 ms on the Mac and about 1.4 s on the box (an estimate; not measured there).
3. **Names.** Paper look: old names are read through `program.OLD`; a name in both tables is the new scene. Today's look: the ten paper-only names are skipped, and a list of nothing else gives the band's normal list; a cue row naming one is ignored. A name in neither table drops the field, as before. The file is never rewritten.
4. **On the Mac,** ms to make with the first picture / ms for one picture: rose 2.9/1.3, art 56.6/1.1, tiedye 8.4/1.7, liquid 147.9/1.6, dish 1.9/0.8, drive 130.8/1.0, sea 88.5/0.5, works 40.9/2.1, feathers 32.4/1.3, scope 2.5/1.4, tunnel 2.7/1.7, kaleido 2.6/1.4, rays 4.7/1.8, donuts 8.4/2.5, scales 8.7/1.2, bounce 2.9/0.9.
5. **A slow scene** (under 12 a second) stays until the next is made, then is out for all shows until the next start, with one log line such as `paper: sea left out, 9.8 a second`; the third turns the art off. **One that cannot be made** is tried once, passed over for this show, and tried again in the next. Until another is ready the present scene, or Playing, stays.
6. **Changes to `papermoon/`:** none.
7. **Commands,** unit 1 only, in the order H1 to H4. The full steps and when each passes stand in `validation/plan.json` and on the pull request.
   - Log in, on the Mac: `caffeinate -i ssh drayensor@tm1.local`
   - Deploy, once, after the merge: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
   - H1: `sudo systemctl stop timemachine; cd ~/gizzstream && ~/tm-env/bin/python tools/papermoon/bench.py; sudo systemctl start timemachine`
   - H2, your art. Grateful Dead 1977-05-08: song 3 (El Paso) is Band art, song 4 (They Love Each Other) the icon. King Gizzard 2024-09-01: song 6 (Sad Pilot) is Band art, song 7 (Rats In The Sky) the icon. Each from its start until 3 minutes in. Another tape may number songs differently: go by the number. Your own `scenes` or `cues` can change it.
   - H3: a King Gizzard show of 2017, then one of 2022.
   - H4, on the box, `sudo -v` first: `nohup sudo bash -c 'for i in $(seq 600); do date "+at %F %H:%M"; journalctl -u timemachine --since=-70s -o cat --no-pager | grep " paper: "; vcgencmd measure_temp; grep VmRSS /proc/$(systemctl show -p MainPID --value timemachine)/status; sleep 60; done' > ~/paper-scenes-night.txt 2>&1 &`
   - Back to today's look at any time: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py now`
   - To `stable`, only when all four have passed. On the Mac: `cd ~/dev/gizzstream && git fetch origin && git push origin origin/main:stable`. On the box: the Deploy line with `origin/stable` and `"stable"` in place of `origin/main` and `"main"`; it keeps the paper look. If one fails, `stable` stays where it is.
8. **Older tests that changed,** all named in the spec. In `test/test_art_packs.py`, `test_r12_sheet_first_tile…` and `test_r12_sheet_band_without_a_pack…`: the call gets `--look now`, the claims are the same. In `test/test_paper_stage.py`:
   - helper `open_rose`: drew the rose; now a fresh scene of the shown name for the show's night.
   - `test_r20_each_control_closes_the_rose…`: waited for the one rose; now for the scene the art opens with.
   - `test_r20_the_rose_opens_after_the_delay…`: with visuals off no rose is made; now no scene at all.
   - `test_r20_with_no_rose_to_show…`: one rose was tried; now each failed scene is followed by the next.
   - `test_r20_a_rose_too_slow…`: one slow scene turned the art off; now the third does.
   - **Forks taken.** The older tests that held the rose: as above. Minor findings: all fixed. Something else open: AMENDMENTS 1 to 16. Not needed: changed references, changes to `papermoon/`, leaks, real time, paths outside the list, denied calls.
