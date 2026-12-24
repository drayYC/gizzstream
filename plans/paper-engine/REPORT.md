# REPORT: paper-engine (Standard)

## Built
- The Paper Moon drawing code (29 files), 6 fonts, 7 tools and 123 reference pictures are in the app. No screen shows them yet.
- `"look": "paper"` in `ui.json` turns on a second thread, `ui-push`, that sends whole pictures while the next one is drawn, up to 30 a second.
- Without that line the box runs as before: one thread, the same bytes in the same order.
- New settings: `look`, `paper_fps` (1 to 30) and `gel` (7 colors per band). The app never adds or removes `look` or `paper_fps` by itself.
- `tools/ui_look.py paper|now` switches the look; `tools/ui_demo.py --look paper` plays the demo tour through the two threads.
- Final validation: run 20261224T013650Z-run-9ee2ec, V1 PASS (8,325 tests) and V2 PASS. H1 to H3, the checks on unit 1, are recorded on the pull request.

## Decisions made
- The planning choices are `AMENDMENTS.md` 1 to 16; the build's are 17 to 44, each with its reason. New numbers: GZ-D-047 to GZ-D-051.
- B1 and B2 are built at their defaults: the memory clean-up runs just before the Dial opens, and a stuck panel is waited for 1 second.
- The 30-a-second test never skips, though the brief allowed it (11): timers run late in agent sessions, so a skip would have left it unproven.
- A finished RGB565 frame always goes as one whole push, and an `image` given beside it is ignored (25).
- `ui_look.py now` with no `ui.json` makes no file but still restarts the program (23).
- `timemachine/fonts/README.md` lists the new fonts, and a second test file, `test/test_paper_engine_edges.py`, holds the later tests (42, 43).
- Denied calls: Mason's push rule stopped two scripted edits (T7, T8) because of words in the code text; no push was in them. Both were redone with Edit and Write, as the rule's message says.
- Slips: T8's and T9's engineers each made one small edit by script, against my instruction to use Edit and Write. T7 wrote its module before its tests.

## Open findings
- code-1.3 (minor): a comment in `app.py` says `on_shown` comes on the renderer's thread; in the paper look it comes on `ui-push`. The code is safe. The spec limits edits in that file; for build 2.
- tests-1.5 (minor): one test of `ui_look.py` has no stand-in for the restart command and relies on `--no-restart`. The test phase may not change that file.
- Older than this build: `test_ui_polish.py` leaves the artist names set, so with the whole suite in one process `test_ui_screens.py` fails on `S25b-dial-heart`. The base commit does the same. The pinned check runs the files in groups and passes.
- After a step down in speed, one frame may be drawn early, never faster than the animation's own rate.
- Speed and heat on a real box are not measured yet; H3 does that.

## Brief's list
1. The choice is made once, in `app.main`: `look: paper` makes `PaperRenderer`, anything else today's `Renderer`; `ui_demo.py` chooses by `--look`. Proof: the demo tour (419 pushes, both rotations) gives the same boxes, bytes and light through a frozen copy of the old renderer and through the new one; a separate process shows that no `ui-push` thread exists and that neither `ui.push` nor `ui.papermoon` is loaded.
2. The push in hand always finishes.
   - Picture: it takes the one waiting place. Drawing waits at most 1 second for it; then the newest picture replaces the waiting one.
   - Light: the newest wish wins. A fade out waits until the pictures before it were tried; a fade up waits until its picture, or a later one, is on the panel.
   - Stop: the renderer finishes its frame and hands it over, `ui-push` sends it and ends, within one time limit. A stuck panel gives `False`.
3. `Frame.packed`: a (128, 160) array of unsigned 16-bit RGB565, any byte order. It is sent bit for bit; the renderer keeps a copy. A run for build 2:
   ```python
   class NightRun:
       rate, length = 30.0, None
       def __init__(self, draw): self.draw = draw          # returns an RGB float or uint8 picture
       def frame(self, n):
           return anim.Frame(None, packed=core.to565(self.draw(n / self.rate)))
   ```
4. `papermoon/`: one line, `core.FONTS`, because the fonts are now in `timemachine/fonts`. Nothing was proven wrong. Tools:
   - all: imports of `papermoon` became `timemachine.ui.papermoon`; five got a new `sys.path` line; four got new command lines in their docstrings.
   - `render.py`: reads `test/reference/papermoon`, skips a strip that has no reference and says how many (44), and removes its temporary home folder.
   - `soak.py hands`: stops and names the design folder, because `hands.py` stays there.
   - Take care: `render.py` without `--out` or `--compare` writes all 56 strips into `test/reference/papermoon`.
5. `test_paper_engine.py` takes about 20 s (21.6 s in the final run) and the edges file about 3 s. The build adds about 12 MB in some 360 files; 6.0 MB of it is outside `plans/`.
6. On unit 1, after `ssh drayensor@timemachine1.local`:
   - Deploy: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/paper-engine && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/paper-engine";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
   - H1: no command. Dial, a show on the jack, the menu, the art, hold Day to sleep, wake.
   - H2, look on: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py paper`; off again: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py now`
   - H3: `bash ~/gizzstream/plans/paper-engine/design/play.sh bench --soak 20`, then `vcgencmd get_throttled`
   - Back to `stable`: the Deploy line with `origin/stable` and `"stable"` in place of `origin/build/paper-engine` and `"build/paper-engine"`.
