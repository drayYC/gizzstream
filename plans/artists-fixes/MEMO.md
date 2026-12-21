# Memo: artists-fixes

1. What makes the show count climb during a download (gap: ruling 9b says "as each year's chunk arrives", but there are no year chunks: archive.org sends a band in one piece of up to 10,000 shows, so most bands would still jump once, at the end).
   a. Ask for 1,000 shows at a time, only for the downloads the Collecting screen waits for. The count then moves every 1 to 3 seconds. The same shows arrive, a little later: measured on the Mac today, Grateful Dead 34 s instead of 14 s, Widespread Panic 8 s instead of 4 s, Ween 3 s instead of 2 s. For all 26 bands that is very roughly a minute more, once.
   b. Keep the big pieces: no added time, but the count stands still during each band (the Dead gets 2 steps). The turning record and the band's name are the only signs of work, and H5's "count climbs during each download" is dropped.
   Recommendation: a (it is what you asked to see, and it costs about a minute on a first download only).
2. From how many bands the row of records slides (gap: ruling 9d starts the sliding row above 7 bands but also keeps `S03-collecting` unchanged, and that picture has 8 bands, 18 px apart).
   a. From 9 bands. Eight bands look exactly as today and do not overlap.
   b. From 8 bands. `S03-collecting` is redrawn, an exception to ruling 12.
   Recommendation: a (the picture you know stays, and nothing piles up).
3. Where the `+N` goes (gap: ruling 9d asks for 7 records at 19 px with a `+N` at either end, but those records leave only 27 px of the 160 px row, and two labels need about 40).
   a. Just above the row's ends, on the "First time only" line, which moves to the middle: `+9  First time only  +10`. All 7 records stay.
   b. Beside the row, with 6 records in view instead of 7.
   Recommendation: a (it keeps the 7 records you ruled).
4. An empty date with one band chosen (gap: ruling 2 fixes the year bars only; today the band's name at the top is also blank there, and the small day dots turn light blue).
   a. The name and the dots also stay the band's own, so only the venue lines change on an empty date.
   b. Fix the year bars only, as written.
   Recommendation: a (same cause, same fix, and the Dial stops changing color).

## Facts from the brief check

- Collecting closes as soon as the lists are loaded, as today. When the last bands finish together, the 0.15 s steps still running are cut short; they never hold the Dial back.
- The MP3 cause is confirmed live: `wsp2014-10-05.dpa4023.mp3v0` holds 22 original MP3s, none with an `original` key, and no other audio. From the format lists, about 63 recordings have no sound today, not 69.
- About 35 more recordings have original MP3s and Ogg copies, and already play. By ruling 6 the MP3 joins the same track: the jack still plays the Ogg, Sonos can now get the MP3.
- Missing venues are mostly Jerry Garcia Band (1,122 of 1,123 recordings) and Gov't Mule (445 of 446), then Allman Brothers (102 of 110) and Osees (18 of 18). Most Jerry Garcia Band dates already show a venue from the set-break file, which keeps winning over the title.
- The class the brief calls `DialModel` is `DateModel`.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
As recommended
