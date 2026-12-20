# Memo: artists

1. Where Jerry Garcia Band comes from (gap: ruling 1 searches for performer "Jerry Garcia Band", but archive.org files almost all of that band's shows under "Jerry Garcia"; the ruled search keeps 4 recordings on 3 dates, under your own floor of 10).
   a. Search "Jerry Garcia" and "Jerry Garcia Band", and keep only recordings with `jgb` in their archive.org name: 1,123 recordings on 589 dates, 1975-1995. This adds one optional key to the list shape you agreed (`"identifier": "jgb"` inside `find`), used by this artist only.
   b. Take everything filed under "Jerry Garcia" in 1975-1995: 1,448 recordings on 758 dates. No new key, but about 320 are other line-ups (Legion of Mary, duos with Kahn or Grisman, Reconstruction) and interviews, all shown as Jerry Garcia Band.
   c. Leave the search as ruled: the band falls under the floor, is left out and reported, and H2 loses its Jerry Garcia Band step.
   Recommendation: a (you get the band's real shows and nothing else, for one small key).
2. Last year of a band that still plays (gap: the list gives fixed years, such as Osees 1997-2026; from January 1 a 2027 show by a performer-search band would not be loaded).
   a. The last year may be written `null`, meaning "still playing": new shows keep arriving and the Dial's years grow with the calendar. Used for Osees, Gov't Mule and the other new bands with 2026 shows. This also changes the agreed shape slightly.
   b. Fixed years as ruled: each January someone edits the list and releases, or Osees and Gov't Mule stop getting new shows.
   Recommendation: a (the box keeps working with nobody remembering to edit it).
3. Set breaks for Jerry Garcia Band, if 1 is a or b (gap: ruling 4 expects set breaks to work, but the box's set-break file writes this band's name with spaces, so they would not match; fixing it is a small change outside the brief's limits for `Archivary.py`).
   a. Match them: the pause between sets plays on the box's own output as for the Dead, and the file's venue names show. It covers 580 of the 589 dates.
   b. Leave it: sets run straight on, and venues come from the recordings.
   Recommendation: a (it is what ruling 4 describes).
4. Osees recordings that are not concerts (gap: ruling 1 has a `skip` list but does not say what goes in it; 5 of the 22 found are not concerts).
   a. Skip four: two various-artists radio shows, the "Peanut Butter Oven" EP and the "OCS 3+4" album. Keep the Daytrotter studio session. 18 stay.
   b. Skip only the two radio shows, which are mostly other bands. 20 stay.
   Recommendation: a (every Osees date on the Dial is then a live performance).

## Facts from the brief check
- Gov't Mule stays: 450 recordings, 1994-2026, by performer (three spellings); archive.org has no collection for it. The other 14 picks have one; three ids differ from the band name: `Ratdog`, `Drive-ByTruckers`, `GalacticFunk`.
- Year bars also show on one more reference screen (S15), so 9 pictures are redrawn. Vesper's sheet is not in the repo, so the build follows ruling 10's words: the height counts drawn rows, years with no shows stay a 1 px dark grey mark, and a footer has gaps only if all its bars stay 3 px or wider.
- A box on ALL BANDS keeps the bands it had when the list grows (unit 1 will read "8 bands") until you pick ALL BANDS again, because the options file is not changed. If archive.org fails during that first long download, the box restarts and carries on with the missing lists, as today.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
A, a, a, a

One detail the memo leaves out: if the chosen year falls outside a band's listed years, the spec will stretch the footer to include it, so the amber marker always shows. Say so if you'd rather it didn't. - how would this happen? Why would we be allowed to go outside the bounds of a bands years they have performed in?
