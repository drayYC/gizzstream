# CONTEXT

Purpose: what this product is, who it is for, and what its words mean.
Style: business and domain only, short sentences. How it works is in `docs/ARCHITECTURE.md`. Update it when the product changes, not when the code does.

## What it is

- gizzstream is the software for a Time Machine: a small box with three knobs that also press in, five buttons and a little color screen.
- You turn the knobs to a month, day and year. The box plays the concert a band gave on that date.
- Recordings come from archive.org, phish.in, a Plex server, or files on the box.
- Sound comes out of the box's own output or a Sonos room.

## Relation to upstream

- It is a fork of `eichblatt/deadstream`, the Grateful Dead Time Machine, under GPL-3.0.
- The fork runs on current Raspberry Pi OS (Trixie), lets you choose other bands from the box, and adds Sonos. It has a new screen design, now the default.
- Only a Raspberry Pi 4B on Trixie is supported. The upstream SD card image is not.
- Inherited and not maintained: 78 rpm mode, the cloud server and the SD card image. 78 rpm mode can no longer start from a button.
- `README.md` and `docs/Building Pi Image.md` describe upstream. Use `docs/Trixie Setup.md` for this fork.

## Who it is for

- People at home who want to play live concerts without a phone or computer.
- The build plans expect a small number of boxes: the first unit, a second one, and one as a gift. The Sonos brief says both households that will have one use Sonos.
- The owner plans to share the work with the Time Machine community. Artists should be able to add record art; `docs/UI.md` is written for them.

## Domain terms

- **Show**: one concert by one band on one date.
- **Tape**: one recording of a show. A date can have several. The box picks the best (soundboard and matrix recordings first, then by star rating); holding Select steps through the others.
- **Soundboard / audience**: recorded from the mixing desk, or by someone in the crowd.
- **Collection**: the archive's name for a band's recordings, such as `GratefulDead`. The Artist menu shows friendlier names.
- **Artist list**: the list shipped with the program (`timemachine/metadata/artists.json`) of the artists every box offers. An artist is found on archive.org by collection, by phish.in, or by the performer's name (Jerry Garcia Band, Osees, Gov't Mule).
- **Set break**: the pause between sets. The box plays silence there. On Sonos it is skipped. Encore, location and record-flip breaks work the same way.
- **Staged date**: the date the knobs are set to. Select loads and plays it.
- **Playing date** (or selected date): the date of the loaded show. After 30 s without a turn, the screen shows it again in place of the staged date (20 s on the classic screen). The new screen waits while a show you chose is still loading.
- **Today in history**: pressing the Year knob moves to today's month and day, then to the next year with a show.
- **78 rpm mode**: upstream's second app, which plays old 78 rpm records by decade. Not maintained here.
- **This day**: the shows any band gave on today's month and day, in any year.
- **Favorite**: a show you saved (hold the Year knob). The box keeps a copy on its card, so it can play when archive.org cannot be reached.
- **Tour mode**: when on, the next show of the same band plays after a show ends. When off, the box stops at the end.
- **Jack**: the box's own sound output, as opposed to a Sonos room.

## Live now

- Choosing a date, playing, skipping, seeking, and a random show (hold Play/Pause).
- Dates with no show are skipped while turning.
- The menu (press the Month knob). Classic: Artist, Speaker, Update code, Shutdown, Restart, Info. New screen: Artist, Speaker, Random show, Favorites, This day, Tour mode, Tapes, Visuals, Volume, Info, Wi-Fi, Update, Restart, Shut down (this is the earlier look's menu; "Paper Moon" has a shorter one: see the design intent below).
- This day (new screen): lists the shows from today's date across the years and plays the one you pick. Tour mode keeps the music going from show to show. Volume sets the box's own output from a menu; for a Sonos room it is still set in the Sonos app.
- Favorites (new screen): hold Year to save or remove a show; Menu > Favorites lists them. Each is copied to the card, except a recording that may only be streamed, for which another of the same date is copied if there is one. Plex shows and shows stored on the box cannot be saved. The owner has not yet checked this on a real box.
- "Update code" (in the menu, or hold Stop). The box follows the `stable` branch, which the owner moves forward by hand. If the new version does not start and stay up, the box goes back by itself and shows "Rolled back" once.
- Sonos playback. It replaces that room's queue. Volume is set in the Sonos app. Plex shows and shows stored only on the box do not play there.
- The new screen. It is the default: a box runs it when the option `UI` is `gizz` or missing. The box boots, browses, plays, pauses, skips, sleeps, shows the moving art and has the menu above. Speaker switches live, with no restart. One command switches to classic and back (`tools/ui_switch.py`). The owner has not yet checked the menus on a real box.
- The classic upstream screen, when the option `UI` is `classic`. It no longer pauses the music while its menu is open.
- The Artist menu shows the shipped artist list, with names and years, and ALL BANDS is every artist on it. Some artists are found by performer name, and only wanted recordings are kept. The Dial's year bars are dimmer, with an amber triangle on the chosen year. The owner has not yet checked this on a real box.
- Quick skips on Sonos are meant to move exactly the number of tracks pressed, on both screens. The owner has not yet checked this on a real box.

"Live" means merged. The owner has checked Sonos playback and the new art engine on a real box.

## Not live

- Calibration and the options-page services are not adapted. Wi-Fi setup exists only on the new screen (a box with no network makes its own Wi-Fi, and you pick your network from a phone); the classic screen has none. The owner has not yet checked it on a real box.
- The Power button showing the Restart / Shut down confirm.

## New screen: design intent

- It should feel like a record player for concerts. Each show has its own generated record art, the same every time.
- Black background, one accent color per band. Amber marks what you are turning or what needs attention.
- The date is the hero, written `MAY 8 1977`. No scrolling text.
- Fetching a show is an animation, not a wait. Knobs and buttons always answer at once.
- Music keeps playing while a menu is open, on both screens.
- Band names appear as text only. No logos or borrowed artwork ship with the program. The owner can put their own art for a band on the box's card (`~/.gizzstream/art`); the box only reads it, and a program update never touches it. The built-in drawings are original.
- The new screen is the default. The classic screen stays as a choice, for at least one release. The option `UI` chooses between them.
- Full design: `plans/ui-engine/design/`. The design code decides pixels; the written spec decides behaviour.
- "Paper Moon" is the chosen new look: a cut-paper stage with one lamp behind it. Its design is `plans/paper-engine/design/`. The points above describe the earlier look.
- A box shows "Paper Moon" unless its owner switched the earlier look on (`tools/ui_look.py now`). If "Paper Moon" cannot start, the box shows the earlier look. "Paper Moon" draws the date knobs' screen, the way to a show, the playing screen, sixteen art scenes of its own, the menus and the messages. A scene that runs too slowly is left out until the next start, and the third such scene turns the art off. Its menu is shorter: ten rows, with Visuals, Wi-Fi, Info, Update, Restart and Shut down under Settings. The owner has not yet checked this on a real box.
