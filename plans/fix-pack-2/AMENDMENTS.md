# Amendments: fix-pack-2

Behaviour the brief leaves open, chosen as defaults (D1 to D16 of the spec, in this order). D-661, D-664 and D-665 are the owner's since 2026-12-28. None adds a path.

- D-657. Chosen without the owner: from when do the 60 s of the wait count? From the end of the speaker change, also when the show is paused. The change itself takes seconds, and the old speaker plays no part in the wait.
- D-658. Chosen without the owner: does a Pause or a skip during the wait end it? No, only sound, the 60 s, a new show or a new change. The jack is still silent after either.
- D-659. Chosen without the owner: does a failed change that brings the jack back get the wait too? Yes. The jack starts the show anew there, just as after a change that succeeds.
- D-660. Chosen without the owner: what happens to an "offline" that is on the screen when the change to the jack succeeds? It goes. The jack counts as loading from then on.
- D-661. Replaced by the owner's answer of 2026-12-28: whenever the show on the screen is loaded again, it is the same tape as before, by its row when the date has more than one tape, by its band when that band is not chosen.
- D-662. Chosen without the owner: does Stop on Playing or Paused cancel a chosen show that still loads? Yes, as on the Dial. Else it would start by itself after a Stop.
- D-663. Chosen without the owner: what if tour mode is on and there is no next show? The end stays unmarked where it is today. The ruling speaks of tour mode off.
- D-664. Replaced by the owner's answer of 2026-12-28: choosing the show on the screen in Favorites or This day while another one loads follows the rule of the Dial. It is loaded again and the other one is dropped; if the other one failed before it reached the player, the show plays on.
- D-665. Replaced by the owner's answer of 2026-12-28: after the cancel of a load that may have reached the player, Play loads the show on the screen again from its first song, until a show plays again. It never resumes the other show, and skips and seeks send nothing until then.
- D-666. Chosen without the owner: does a tape list opened after the end mark the show? No, and the highlight still starts on it. It matches the list that was open when the show ended.
- D-667. Chosen without the owner: which FLAC badge shows after a change while the player has another show than the screen? To the jack none, to a room the old one until the new show sounds. The jack never plays to a room; a room's answer belongs to the other show.
- D-668. Chosen without the owner: what if the loading show is not cancelled but replaced by a third one, or tried again, and that load fails? Play then loads the show on the screen again too. The player may hold the replaced show.
- D-669. Chosen without the owner: does the same hold for tour mode's own load, when it is given up after it may have reached the player? Yes. One Play loads the show that ended again, through Travel, instead of resuming the tour's show.
- D-670. Chosen without the owner: has a show reached the player if loading it failed there? Yes on the jack, whose list is cleared first, and in a room whose queue was already touched. A room that failed before that still plays the earlier show.
- D-671. Chosen without the owner: which tape is loaded again if its row is no longer in the date's list? The saved tape of that band and date, else the band's best. Nothing closer can still be named.
- D-672. Chosen without the owner: what if a refresh of the archive reorders the date's tapes in between? The row number counts, as the owner's answer says, so it can be another tape. Remembering the tape's name would change more code, for a rare case.

Decided while building (implementation details):

- D-673. (T1) A change to the jack clears "offline" also when the screen has already left the notice of the change: the player has changed, whichever screen gets the report.
- D-674. (T1) In the R1 tests of a paused A the sound comes with the Play, as mpv gives none while paused; a test of its own covers a Play followed by a late sound.
- D-675. (T2) Trying the same load again while its first play may be on its way counts as having lost A too: the first try may be in the player.
- D-676. (T2) The R6 tests reach Playing, Paused and the art by a direct call: with GZ-D-074 no control leads there with a chosen load still open, so the 60 s there are a net only.
- D-677. (T2) "B silent across a change to a room that works" is not a case of its own: a room reports a show as soon as its play returns. Covered instead: a change before B, one that fails while B is silent on the jack, and a room's B whose report is not read yet.
- D-678. (T3) Play/Pause got a way to load A again from the tape list and from Info (`_load_lost`): R17 wants Play there, and neither had a way to `_toggle`. With A still in the player both screens act as before.
- D-679. (T3) R17 has no "Stop in Travel with B never in the player": there the screen says "This show didn't load", and a Travel whose play still waits counts as having reached the player. In R17 the speaker change comes after the way out; R7 has no change while a room loads, as a room reports B as soon as its play returns.
- D-680. (T3) R19 with A of a band that is not chosen runs through Play and Favorites only: no other choice can name such a band.
- D-681. (T4) An open tape list is drawn again at any end with tour mode off, also when it had no mark: one path, and the same picture then.
- D-682. (T4) A tape list opened from the ended screen has no mark either: the rule is read when the list opens (D10).
- D-683. (T5) The change-log entry stands second in `agents/IMPLEMENTATION.md`, not on top as the spec says: two r13 tests of `test_box_memory.py` read the newest entry and may not change. The brief's table decides it: change the new work, not the older test.
- D-684. (T5) `docs/UI.md` has one new part, "While a show loads", and the other places point to it, so the rule stands once.
- D-685. (T6) "Tried again" in the R17 tests goes through the 60 s limit, the one way that retries while the first play is still pending. The ways out of the no-Wi-Fi notice are tested on the jack only: its cleared list is what the case is about.
- D-686. (review) A load that fails after it touched the player marks A as stopped at once, not only when the load is given up: else a speaker change starts A anew. It follows from R17 with D14. The stop goes to the jack and to a room alike, but not behind a later play, which it would silence.
- D-687. Chosen without the owner: what does A show when C replaced B and C then fails before the player? Stopped, and one Play loads A. B may be in the player by then, and the box cannot tell; so A also stops in the rare case where neither B nor C ever touched the player.
