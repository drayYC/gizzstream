# REPORT: favorites (Standard)

## Built
- Hold YEAR on the Dial, Playing or Paused to save the show; hold it again to remove it, after a question. A heart marks a favorite.
- Menu > FAVORITES lists every band's favorites and plays any of them without changing the Artist.
- A background copy of each show goes to `~/.gizzstream/favorites/`, one file per track. 2 GB of the card stays free.
- The headphone jack plays saved tracks from the card. A Sonos room gets the box's own files only when archive.org does not answer and the copy is whole.
- Tapes whose copies are listed before their originals now show their song titles.
- H1 to H5, the checks on unit 1, are recorded on the pull request.

## Decisions made
- The planning choices are `AMENDMENTS.md` 1 to 38, in the approved spec; the build's are 39 to 78, each with its reason. New numbers: GZ-D-045, GZ-D-046, D-647 to D-651.
- Copies are MP3 first, and Ogg only for a track with no MP3 (your memo answer).
- Safety: only shows you removed are ever deleted, and only when no player still has them loaded. A broken list is set aside and its folders are kept.
- The copier uses Python's own web client, so a stop can end a waiting download; proxy settings are not used (51). A look-up or connect in progress can outlive the 2 s stop, and does nothing late (56).
- A removed show that is still loaded keeps its files on a speaker switch (75). A refused switch goes back to the old speaker, not always the jack.
- Two old tests in `test/test_ui_app.py` now work in a temporary folder (your ruling, 62). `plans/favorites/guard/`, the test launcher, is committed with the plan files (your ruling).
- Denied calls: T3's engineer was denied twice by auto mode (an edit combined with a test run, made once with Edit; a test run, which waited for your ruling). T8's was denied a needless delete in its scratch folder, which was dropped. Nothing was routed around.
- Two slips: T9's engineer ran `rm -f /dev/stderr` against its rules; it removed nothing. The final hands-on check loaded the box's options on the Mac, and that code tried `sudo` to turn off a Pi light; it was refused a password, so nothing ran.
- Final validation: run 20261223T161844Z-run-d3dbb1, V1 PASS and V2 PASS. By hand, with a made-up local archive: a copy cut in mid-file went on after a restart, and an unlisted folder was left alone.

## Open findings
- A file that archive.org always answers with a server error is tried for ever, at most every 10 minutes, and the shows saved after it wait until that show is removed. The spec settles it so (R21, R23).
- spec-3.1: the spec says the jack resumes after a refused room switch. The code does the right thing: the old speaker resumes.
- Keeping each tape's record costs about 1.8 KB per tape, about 37 MB at 20,000 tapes. Measured on synthetic records, not on the Pi. The review judged it acceptable.
- Not proven on a real room: Ogg files served from the box (H3 asks you to try one if you have one).
- `test/test_archivary.py` was not run, as it needs the real internet.

## Brief's list
1. `index.json` holds the list; each show has a folder of finished files under `shows/`. Files and list are written to a temporary name, synced, then renamed. After a power cut mid-copy, whole files are kept and the cut file is copied again from its start.
2. Dial, THIS DAY, RANDOM SHOW, RANDOM FAVORITE, Tour mode, the Favorites list and Select after a stop all play the saved tape. Retry repeats the load that failed. A row picked in the Tapes list plays that tape. For a stream-only favorite, the copied other tape plays only when archive.org does not answer and that copy is whole.
3. One small request to the show's first file, 5 s at most in all; any answer below 500 counts as answering. It is made only for a whole copy, on a load in a room or of a stream-only favorite, and on a switch to a room. Online it adds one short round trip; with archive.org down, up to 5 s. Other loads, and ordinary favorites on the jack, add nothing.
4. The favorite carries its own band. Playing, skip, seek, pause, speaker switch and the heart work. The Dial stays on its own date and band, the Tapes list is not offered, and Tour mode ends at End of show.
5. The port is any free one the system gives, never 80 or 9090. The address is the box's own towards that room, never all addresses. It starts when a room first needs it. It refuses every path but the exact, random address of a finished file (404), any method but GET and HEAD (501), and more than 16 connections (503). A request must arrive within 10 s.
6. Full shows in the fixtures take 195 to 304 MB as MP3 (128 to 204 minutes), so 20 GB holds about 65 to 100 shows. An 11-track set takes 70 MB.
7. Titles and numbers are read from all originals first, then the tracks are added in the listed order. Proof: the golden track lists are unchanged but for 25 missing track numbers of one Cornell tape, in both its lists; with those put back to empty, the file's digest equals the one before the build. Open finding 43 of `artists-fixes` is closed.
8. Added: `S25a` to `S25h` (heart on Playing and on the Dial twice, the list three times, the added notice, the remove question). Changed: `S10a`, `S10b`, `S10c`, for the 15th menu row. The other pictures are byte-equal.
9. Commands, on the Pi:
   - Block, for H2 and H3: `echo '127.0.0.1 archive.org' | sudo tee -a /etc/hosts`
   - Unblock: `sudo sed -i '/^127\.0\.0\.1 archive\.org$/d' /etc/hosts`
   - Free space, and what favorites use: `df -h ~ && du -sh ~/.gizzstream/favorites`
   - Clear all favorites (deletes every saved copy): `sudo systemctl stop timemachine; rm -r ~/.gizzstream/favorites; sudo systemctl start timemachine`
   - Which source played: `journalctl -u timemachine | grep 'favorites: playing' | tail`
   - Deploy: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/favorites && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/favorites";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
   - Back to `stable`: the same line with `origin/stable` and `"stable"` in place of `origin/build/favorites` and `"build/favorites"`.
