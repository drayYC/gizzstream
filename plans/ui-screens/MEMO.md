# Decision memo: ui-screens (choices the brief leaves open; its Rulings stand)
1. **Letter spacing, and which pictures the tests compare with.** Brief gap: ruling 3 expects at most a small font difference on the Mac. In fact 44 of the 46 reference screens fail there with the untouched design code. The letters are the same; the spacing is not. The references were made with a text-layout feature ("raqm") that gives true letter widths and kerning. Your Mac has it switched off, because a small library, `fribidi`, is missing.
   - a) You run `brew install fribidi` on the Mac. The references stay as designed. Any computer that runs these tests then needs the library; without it they fail with one message that says what to install. If some screens are still over the limit, only those are regenerated on the Mac, as ruling 3 says, with each change reviewed; if it is most of them, the build stops and asks you. The limit is never loosened.
   - b) Ruling 3 to the letter: regenerate the failing references on this Mac as it is. The tests then accept looser spacing than designed, fail on a computer that has `fribidi`, and the box may not look like the tested pictures.
   - c) Switch the feature off in the code (`theme.py`, which the brief does not list) and regenerate. Every computer spaces text the same way, but never as designed.
   - Recommendation: a.
   - Evidence for a: I imitated the missing spacing by hand on this Mac. All 46 screens and 6 strips came under the limit of 2 (worst 1.36; 34 screens exact).
   - Not confirmed: the real library has not been tried here, and nobody has checked whether the box has it. If the box lacks it, its text will be spaced more loosely than designed until it is installed (probably `sudo apt install libfribidi0`). Nothing shows on the box until build 4 or 5, so that can wait.
   - Checks, each prints `True` or `False`. Mac, after the install: `~/.venvs/gizzstream/bin/python -c "from PIL import features; print(features.check('raqm'))"`. Box, any time: `~/tm-env/bin/python -c "from PIL import features; print(features.check('raqm'))"`.
2. **The amber label while rewinding.** Brief gap: the design shows `−15s`, but the font has no such minus sign, so the label reads ` 15s` with an empty space in front. No reference picture shows rewinding.
   - a) Use the font's en dash, `–15s`. It looks like the intended minus sign.
   - b) Use a plain hyphen, `-15s`. It is shorter and fainter.
   - c) Copy the design code as it is: ` 15s`, with no sign that you are going backwards.
   - Recommendation: a.
## Facts from the brief check
- The brief says any Mac difference comes from its FreeType (font drawing) build. It comes from text layout: see 1.
- Small differences only: `travel_years` returns 20 values and the caller does the holding; the design package has 3x single pictures and 2x contact sheets, and the tool will make the 3x sheet ruling 5 asks for; CODEMAP's ranges are 38-45, 76-87 and 89-91; "nothing outside 160x128" is tested as picture size plus text measured against its box.
- The spec will ask to add files the brief does not list: `timemachine/ui/__init__.py` (its module list), `.gitignore` (`ui-renders/`) and, with 1a, the setup steps in `DEVELOP.md` and `docs/Trixie Setup.md`.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer: as recommended

Added after the answer (2026-12-13): choice 1's remark about installing `libfribidi0` on the box is withdrawn. With it, the classic screen crashes on any text with a line break, its first startup text included. Question to the owner: add the classic font fix in `timemachine/controls.py` (basic text layout for the seven classic fonts) to this build? Owner answer: "Yes, add the classic font fix in controls.py to this build."
