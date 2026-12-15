# Decision memo: ui-render (choices the brief leaves open; its Rulings stand)
1. **Shutdown and Restart in the menu.** Brief gap: ruling 10 lets the box run only the update's `systemctl` commands without a password. The menu's Shutdown and Restart run `sudo poweroff` and `sudo reboot`, which the rule would not cover. They would probably fail after a cold boot just as the update did: the screen says "Shutting down..." and nothing happens. This comes from reading the code; nobody has tried it on a box.
   - a) Add those two commands to the rule, with no options allowed: five commands in all. Any program running as your user could then turn the box off without a password. It gets no other new power.
   - b) Keep the rule to the update's three commands, as the brief says. Shutdown and Restart stay as they are, probably broken on a gift box until a later build.
   - Recommendation: a.
   - To test it on unit 1 today: turn it off and on, do not use SSH, then choose Menu > Restart. If it restarts, b costs nothing.
2. **Smoothness after a slow spell.** Brief gap: ruling 2 says when animations slow down (20 to 15 to 10 frames a second) if the Pi is busy, but not whether they speed up again.
   - a) Speed up again one step at a time, after the Pi has kept up for about 5 seconds. The wait stops it switching back and forth.
   - b) Stay slow until the program restarts. Simpler, but one busy moment leaves the motion choppier for days.
   - Recommendation: a.
## Facts from the brief check
- The update's commands name `timemachine.service`, not `timemachine`. The rule must match them letter for letter, so it will use the full name.
- The 19 ms record frame leaves out the text drawn over the record. Drawing the text every time makes a frame about 1.8 times slower on the Mac, perhaps 35 ms on the Pi. The text will be drawn once per show instead; the picture is identical.
- The exact-bytes test for a whole art frame can only use the engine's fast conversion. The screens' own conversion rounds differently (5 to 27% of pixels in a sample frame, by one small colour step; the tunnel also gets its dark centre there), so the test will compare like with like.
- A missing password rule is found today only after the files have moved. To give ruling 10's "`Update failed` at once", the updater will check for the rule before it changes anything.
- The old Month hold (switch to 78 rpm) also contains a `sudo` command, but no button is connected to it, so it needs no rule. (Corrected by the orchestrator: the first draft said the button was live.)
- The approval gate cannot read a path with a space, so `docs/Trixie Setup.md` will be released as the folder `docs/`, with the files that may change named. That also covers `docs/ARCHITECTURE.md` and `docs/CODEMAP.md`, which this build makes out of date.
- The spec will ask to add two files the brief does not list: `timemachine/ui/__init__.py` (its module list) and `agents/IMPLEMENTATION.md` (the build record).

Reply with the numbers you want changed, or 'as recommended'.

Owner answer: as recommended
