# Decision memo: updater (choices the brief leaves open; its Rulings stand)
1. **When the main loop hits an error.** Brief gap: ruling 6 says the loop stops after about 100 `KeyError`s. In the code the first one stops it, and any other error freezes the box the same way.
   - a) Restart the program on the first error of any kind. Music stops; the box is back on the same date, silent, once it has loaded.
   - b) Ignore a `KeyError` and carry on, and restart only after 100 of them or on any other error. Music may survive a one-off error, but the box runs on in an unknown condition.
   - Recommendation: a.
2. **A new version that starts, then crashes.** Brief gap: ruling 3 writes the health mark just before the main loop runs, so a version that crashes seconds later can still count as good and stay on the box, restarting forever.
   - a) After the mark appears, the program must also stay up for 30 s without a restart, or the box rolls back. An update is confirmed 30 s later; the box is usable meanwhile.
   - b) Count it good as soon as the mark appears.
   - Recommendation: a.
3. **Power cut, or the updater killed, mid-update.** Brief gap: not mentioned. The box can be left with half of each version and may not start, and git's leftover lock file can block every later update.
   - a) The next time the program starts, the box first clears the leftover lock and goes back to the version it had. No network needed, except perhaps if the update was changing installed packages. Someone then runs Update code again.
   - b) Do nothing: you repair it over Raspberry Pi Connect.
   - Recommendation: a.
4. **Telling people about a rollback.** Brief gap: ruling 5 shows `Rolled back`, but the restart ends the program that was showing the status, so nobody would see it.
   - a) After a rollback, the program shows `Rolled back` once for about 5 s as it starts, then the normal screen.
   - b) Show nothing: the box just comes back, and only `update.json` and the journal say why.
   - Recommendation: a.
5. **The update branch does not exist** (deleted, or a typo in `UPDATE_BRANCH`). Brief gap: it counts as "could not check", whose screen text is `No network`.
   - a) Show `Update failed` (state `failed`); the message in `update.json` names the missing branch. `No network` then always means GitHub could not be reached.
   - b) Show `No network`, which could send someone to reset a working router.
   - Recommendation: a.
6. **Music after Update code in the menu.** Brief gap: opening the menu pauses the show; ruling 5 puts back the screen but does not mention the music.
   - a) If it was playing, it resumes when the attempt ends without a restart, as when you leave the menu any other way. If the update is still running after 200 s it stays paused, because a restart is coming. A Stop hold still leaves it stopped.
   - b) It stays paused until someone presses Play/Pause.
   - Recommendation: a.
## Facts from the brief check
- Small differences only: the `ast` line is `docs/ARCHITECTURE.md:111`, not `:110`; the menu's Update code restores neither screen nor music today; CODEMAP's `bin`, `timemachine`, `test`, `plans` and root counts change too.
- Doc lines the brief does not name also go stale: `docs/Trixie Setup.md:76-101`, `docs/ARCHITECTURE.md:13` and its files table, `docs/ASSUMPTIONS.md:42`. The spec will include them.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:

> As recommended, all six (a). One amendment to 3: the mid-update recovery must not live in the program's own start-up, because a half-updated tree may not get that far (an import error would stop it before recovery runs). Run it as `gizzstream-update --recover` from timemachine.service as an ExecStartPre with the `-` prefix (so a failed recovery never blocks start-up), and have install_service.sh fill it in like the other paths. Keep the recover step stdlib-only and small. Include the extra stale doc lines it found.

Owner ruling at the approval card (replaces ruling 2 for a failed fetch; B5 of the spec):

> Change the failed-download case as you suggest: if the fetch fails, nothing has been checked out yet, so record `failed` (message names the fetch error), show `Update failed`, do not restart, and resume the music as in decision 6. Rollback with a restart stays only for failures after checkout (pip, health wait). Keep everything else as it stands.
