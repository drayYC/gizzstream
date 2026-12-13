# AMENDMENTS: sonos

Details the architect decided where the brief and memo leave them open. R numbers refer to `spec.md`. Questions for the owner are B1-B3 there, not here.

From the memo step:

- D-1 (R11): one header is read per lossless label in a show, all within one 6 s limit. Reason: some shows mix `Flac` and `24bit Flac`, so the first track alone does not prove the rest.
- D-2 (R12): addresses are encoded only on the Sonos path. Reason: what mpv gets must not change.
- D-3 (R28): the headphone jack keeps its own saved volume; a Sonos level is never saved over it. Reason: H4 says the jack plays as before.
- D-4 (R6, R24): changing the speaker stops the old room only if the box has a show loaded there. Reason: ruling 2 says the same as Artist, and other people's music is spared.
- D-5 (R6): long room names may run off the screen. Reason: ruling 13 keeps the menu code as is.
- D-6 (R7): the startup lookup shows `Searching...`. Reason: it reuses ruling 2's wording.
- D-7 (R7): the not-found message comes after the "Powered by" screen. Reason: anything earlier is overwritten.
- D-8 (R3): a missing `soco` means no rooms, and the jack. Reason: it fits rulings 2 and 3 and avoids a restart loop.
- D-9 (R2): the whole lookup has one deadline, with retries inside it. Reason: SoCo's own calls can take 20 s each, and it gives up at once when there is no network.
- D-10 (R24): the group's coordinator is looked up for every command and poll. Reason: this replaces the memo step's "on load and on command failure"; it also covers a room that leaves a group, where the old coordinator would raise no error, and costs one request per 5 s at most.
- D-11 (R9, R14): a show with no file Sonos can fetch raises an error in `insert_tape`. Reason: it is then handled as an unplayable tape is today.
- D-12 (contracts, R20): volume and position reads come from remembered values. Reason: the screen loop reads them about 100 times a second.
- D-13 (R26): the end is reported only after the last track stops without our own stop, seen in two polls. Reason: Sonos can report a short stop between tracks.
- D-14 (R9): only the tracks the room plays are listed. Reason: positions and titles stay aligned after a break.
- D-15 (R29): `audio-device` reads as `null`. Reason: it skips the hour-paused workaround while the screen still sleeps.
- D-16 (R32): 78 RPM mode stays on mpv. Reason: it is not in the brief.

From the spec step:

- D-17 (R30): `player.tape` is a view of the tape that lists only queued tracks. Reason: index and title then agree without editing `controls.py`.
- D-18 (R8): the shared function takes an explicit format order. Reason: today's fallback takes the first file in list order, which would give Ogg before MP3, against ruling 5.
- D-19 (R8, R11): lossless candidates also come from `track.files`. Reason: Plex shows have no saved file list.
- D-20 (R11): a track with both labels uses `Flac`. Reason: it is more often within Sonos's limit.
- D-21 (R12): a header that starts with an ID3 tag counts as failed. Reason: MP3 is the safe answer, and none of eight shows looked at had one.
- D-22 (R14): addresses are worked out before anything is sent, and a failed load leaves the box on the show it had. Reason: the screen stays true and both Select and Play can recover.
- D-23 (R15, R16): Stop followed by Play uses "play from queue at track 1"; Play after a pause uses plain play. Reason: plain play after a stop would resume where it stopped.
- D-24 (R17): next and previous jump to a track number instead of using Sonos's own next and previous. Reason: Sonos's previous can restart the current track, and a number cannot overshoot.
- D-25 (R19): a held Rewind stops at the start of the track. Reason: ruling 8 says clamped; mpv goes back into the previous track.
- D-26 (R22, R25): polls overtaken by a command are thrown away, and the poller does not hold the command lock. Reason: a slow poll must not delay a button.
- D-27 (R23): 5 s per request, 10 s for adding a track. Reason: normal answers take well under a second, and 20 s would freeze the buttons.
- D-28 (R25): polls that start within 1 s of a command are dropped. Reason: the speaker can still report the old track for a moment.
- D-29 (R24): a takeover is recognised by the file name in the reported address. Reason: it still matches if Sonos reports the address it was redirected to.
- D-30 (R26): pause and play reports repeat on every agreeing poll. Reason: one skipped while a button was in use is then made good.
- D-31 (R15): Play loads the show again once if the speaker answers with an error. Reason: it recovers from a queue that was cleared in the Sonos app.
- D-32 (R7): the jack player is built only when it is needed. Reason: building it stops `pulseaudio` on the Pi.
- D-33 (R13): tracks are queued with a title and no file type. Reason: it is SoCo's long-used form; only a speaker can show whether more is needed.
- D-34 (R13): turning shuffle and repeat off is logged, not fatal, when it fails. Reason: a playing show matters more.
- D-35 (R21): logs give file names, not addresses. Reason: a Plex address holds an access key.
- D-36 (all `livemusic.py` requirements): tests lift functions out of the source with `ast`. Reason: importing the file runs the program, and the wiring still needs proof.
- D-37 (R3): two rooms with the same name show as one entry. Reason: the saved option is a name, so the box could not tell them apart.

From the validation-plan step:

- D-38 (V1): tests are tied to the brief's behaviours by name, `test_<key>` or `test_<key>__<detail>`. Reason: the JUnit XML carries names without any change to `conftest.py`, and the double underscore stops `test_play_state...` from counting as `play`.
- D-39 (V1): the brief's bullets are split into 20 keys. Reason: a single key such as "format choice" could pass with most of its cases untested.
- D-40 (V1): the check blocks network use and fails if a test tries it. Reason: the code under test searches the network by design and swallows errors, so one unfaked test could reach the owner's speakers unseen.
- D-41 (V1): pytest runs with its home and temporary folders inside the run's own folder. Reason: the options file is in the home folder, and a test must not overwrite the real one.
- D-42 (V1): the planted pass is labelled `synthetic`. Reason: the new tests in it are empty stand-ins, so calling it base output would overstate it.
- D-43 (V1): an expected failure (`xfail`) counts as skipped. Reason: pytest reports it that way, and it would hide a behaviour that does not work.
- D-44 (H1): H1 carries the deploy steps, noting the current branch first, and the way back. Reason: H1 is done first, and the Pi may be on `trixie`.
- D-45 (H3): H3 also covers a pause made in the Sonos app. Reason: memo answer 5a added it, and spec section 7 puts it under H3.
- D-46 (H5): H5 gives commands that set a made-up room name in the options file. Reason: the menu only offers rooms that exist.
- D-47 (H6): H6 names two shows, 2022-10-05 and 2022-10-22. Reason: discovery found 16/44.1 and 24/48 recordings of them; the box may pick another recording, so there is a second try.

From the spec-review fixes (`review-findings.md`):

- D-48 (R27, R32): the play-state observer is registered in `follow_player`, which does nothing for a jack player. Reason: the jack player has no such member, so an unguarded registration would stop the box starting in its default setting.
- D-49 (R7): the choice at start-up is in `start_player`. Reason: tests can then show that the default option gives the jack and makes no search.
- D-50 (R9, B3): reverses the earlier default for B3. Plex shows are refused on Sonos unless the owner says otherwise. Reason: the address holds an access key that any device on the network could read from the queue.
- D-51 (R9): Plex is recognised by the tape's class, before its tracks are read. Reason: the address is then never built for Sonos, and one check at the door cannot miss a file.
- D-52 (R14): a show Sonos cannot play shows `No Audio` for 2 s, through one extra `except` in `select_tape`. Adds to D-11, which only logged it. Reason: the box already uses that message when a date has no usable recording, and a silent refusal looks like a broken button.
- D-53 (R14): a random show (holding Play/Pause) that cannot play gives no message. Reason: that path is a button handler, and the spec leaves those unedited; B3 tells the owner.
- D-54 (R8, R11): replaces D-19's reason, which was Plex. Lossless files listed in `track.files` still count. Reason: ruling 5 names them there, and they appear there when `PLAY_LOSSLESS` is on.
- D-55 (R21): replaces D-35's reason, which was Plex. Logs and errors still give file names only. Reason: it costs nothing, and it stays safe if the owner later allows Plex.
- D-56 (R23): a press costs at most five requests, not four. Reason: `play_from_queue` makes three by itself.
- D-57 (PLAN T12-T14): Close commits, pushes and opens the pull request; H1-H6 follow, before the merge. Engineers do not commit, and the orchestrator creates the branch. Reason: the Pi can only fetch a pushed branch.
- D-58 (spec section 9): `requirements.lock.txt` is out of scope. Reason: only `update.sh` reads it, and the Trixie setup does not run that script.
- D-59 (V1): pytest gets `PATH`, `LANG`, `LC_ALL` and `LC_CTYPE` from the caller and nothing else. Reason: the tests need no more, and an allowlist cannot miss a secret.
- D-60 (V1): the script removes its temporary folder and no longer prints the XML's path. Reason: the file is gone by then; failures are already printed by name.
- D-61 (V1): the `test_archivary` exception for skips stays. Reason: it is harmless, and removing it is more than one line.
- D-62 (H1): H1 also says to stop if pip reports an error. Reason: `soco` brings in `lxml`, and the build has not tried installing that on the Pi.

From the build (Phase 5):

- D-63 (R34): `docs/` is added to the releases. Reason: the spec already releases `docs/Trixie Setup.md`, but the gate reads a release as one word without spaces, so that line was dropped. `docs/` is the narrowest form it can read. Only `docs/Trixie Setup.md` is to be changed.

release: docs/

- D-64 (R2, R5): if the wanted room never answers, `find_rooms` returns the rooms it did see. Reason: the caller still checks the name, and nothing seen is lost.
- D-65 (R3): a speaker whose name cannot be read is skipped. Reason: one broken speaker must not hide the others.
- D-66 (R11): a saved file's address is built as `https://archive.org/download/<identifier>/<name>`. Reason: the saved list has no addresses, and the tape code builds them the same way.
- D-67 (R9): files that are not at a web address are dropped before a format is chosen. Reason: a file on the box listed first must not hide one Sonos can play.
- D-68 (R21): errors are logged as their type and Sonos error code, never their text. Reason: the text can hold an address.
- D-69 (R15, B1): `play(wait=False)` never loads a show again, whatever the cause. Reason: closing the menu must not replace the room's queue.
- D-70 (R15, R23): any failed connection counts as unreachable, not only a time-out. Reason: trying again at once cannot help.
- D-71 (R14, R22): a show's files are worked out before the command lock is taken. Reason: up to 6 s of header reading must not hold up a button.
- D-72 (R15): loading the same show again uses the addresses already worked out. Reason: they do not change, and no new header reading is needed.
- D-73 (R19): `fseek` waits out its 2 s after letting go of the command lock. Reason: other buttons stay quick.
- D-74 (R25): a poll checks that no command ran and writes its result under one short lock that a command also takes to start. Reason: a command's result can then never be overwritten by an older poll.
- D-75 (R22, R26): reports from commands and polls go through one queue, handed on by one thread at a time. Reason: the screen gets them in the order things happened.
- D-76 (R26): the count of agreeing polls starts again after a command, a dropped or failed poll, or a takeover. `TRANSITIONING` breaks a pair but counts as starting for the end rule. Reason: it is the literal reading of "two kept polls in a row".
- D-77 (R20, R25): the volume is read on every fifth successful poll. Reason: a failed poll has nothing to add.
- D-78 (R28): a saved volume that is true/false, not finite or not a number becomes 100.0. Reason: only a real number can be given back to the jack.
- D-79 (R7): the not-found message is on three lines: `Sonos`, the room, `not found`. Reason: the screen is narrow.
- D-80 (R6): after a speaker change `Loading` is followed by the room's name, or `This box`. Reason: it matches how Artist shows its choice.

From the test completion (Phase 9):

- D-81 (R18): the button tests are in a new file, `test/test_sonos_buttons.py`, not in `test/test_sonos.py` as spec section 3 says. Reason: V1 runs that file and had already passed, and the flow does not change such a file afterwards; V1 runs all of `test/`, so it runs the new file too.
- D-82 (R18): the button tests run a press directly instead of in a thread, with the real `controls.state` and `config`. Reason: results do not depend on timing, and "ended" is read where the screen reads it.
- D-83 (R22, R27, R28): three more tests are in a new file, `test/test_sonos_extra.py`. Reason: the same as D-81.
- D-84 (R22): the test of a waiting command uses real threads and one 0.2 s wait. Reason: only a real second thread shows that the lock holds it back.
