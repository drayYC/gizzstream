# Decision memo: sonos (choices the brief leaves open; its Rulings stand)
1. **Finding the lossless files.** Brief gap: ruling 5 expects each track to list its `Flac` file, but with `PLAY_LOSSLESS` off `Archivary.py` drops those files, so every show would play as MP3 or Ogg and H6 would fail.
   - a) `sonos.py` looks them up in the file list the box already saves for each show. Nothing the headphone jack uses changes, and no new file is released.
   - b) `Archivary.py` keeps the lossless files beside the others. You would hear the same, but it edits code every show passes through and needs a new line, `release: timemachine/Archivary.py`.
   - Recommendation: a.
2. **How long to wait for the quality check.** Brief gap: ruling 5 says about 3 s, but 2 of 8 King Gizzard shows we timed took 3.3 s and 5.2 s.
   - a) Keep 3 s: no show waits longer than that, but slow ones like those two play as MP3 although Sonos could play them lossless.
   - b) Wait up to 6 s: those two stay lossless. Most shows still take about 1 s; at worst a show starts about 3 s later than with a.
   - Recommendation: b.
3. **Set breaks.** Brief gap: for the Grateful Dead and related bands the box adds 10 minutes of silence between sets, from a file on the box that a Sonos speaker cannot reach.
   - a) Skip it: the next set follows straight on, and the screen does not list the break. Likewise, shows stored only on the box's own disk will not play on Sonos.
   - b) Have the box serve the silence, and any local shows, over your network: the gap stays, but it adds a small web server to the box.
   - Recommendation: a.
4. **Shuffle or repeat left on in the room.** Brief gap: not mentioned. Shuffle would play the show out of order; repeat would loop it, so the box never sees it end.
   - a) Turn both off whenever the box loads a show. They stay off until someone turns them on again in the Sonos app.
   - b) Leave the room's setting alone, and accept shuffled or looping shows.
   - Recommendation: a.
5. **Pausing the show from the Sonos app or the speaker.** Brief gap: ruling 10 covers someone playing something else, not pausing your show.
   - a) The box follows: its screen changes to paused or playing within a couple of seconds, and one press of Play/Pause resumes.
   - b) The box does not notice: it still shows playing, and Play/Pause needs two presses to resume.
   - Recommendation: a.
6. **The box loses power or crashes mid-show.** Brief gap: not mentioned. The room plays on without the box, which comes back with no show loaded, so its Stop button does nothing.
   - a) Let the room play on. Stop it from the Sonos app, or start a new show on the box. (Shutdown and Restart in the menu do pause the room first.)
   - b) Stop the room when the box starts, if it is still playing an archive.org show. This also cuts off a show you were happy to let finish.
   - Recommendation: a.
## Facts from the brief check
- Archive.org labels 24-bit files `24bit Flac`, not `Flac`. The spec counts both labels, because the 24/48 shows H6 names have only that one; 24/96 still plays as MP3.
- Many file names contain spaces. Sonos gets the same archive.org address with those encoded (`%20`); mpv's addresses do not change.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
as recommended
