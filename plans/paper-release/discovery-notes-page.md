# Discovery: area "page" (mason:discoverer, read-only, tree equals main at 3b40aad)

All paths are under /Users/drayensor/dev/gizzstream/. Contrast ratios are computed by hand from the WCAG 2 formula (nothing was run), so treat the last digit as approximate. Nothing was modified.

## Brief claims checked
| Claim (plans/paper-release/BRIEF.md) | Verdict |
|---|---|
| The phone page is made in wifi/web/layout.py, served only while the hotspot is up | holds (layout.py; docs/ARCHITECTURE.md:75, docs/UI.md:1535; wifi/setup.py itself not read) |
| wifi/web must not import the UI, so six colors are repeated by hand; test/test_wifi_web.py:417 holds them equal to ui/theme.py | holds (layout.py:1-14; test :417-422; ARCHITECTURE.md:48) |
| README has no picture of the screen | holds (README.md, 123 lines, no image) |
| S04b-dial, S06a-playing, S10a-menu exist in test/reference/papermoon/screens/ | holds (opened) |
| S12-info.png shows a sample Wi-Fi name and hardware address that must not be used | holds (network name, IP, version and hardware address visible) |
| test/reference/papermoon/ holds no band artwork | not fully checked (only four images opened) |
| Today `ui_look.py now` takes `look` (and `paper_fps`) out of ui.json | holds (tools/ui_look.py:94-100) |
| GZ-D-055/065/066 are used by rulings 1/7/8; newer from GZ-D-067 | holds; those three appear only in the brief; highest in docs/ is GZ-D-064 |
| Ruling 4: fixed paper colors (Appendix A "Fixed colors" and gel `canyon`) | both exist. Note: OV-54 (SPEC-OVERHAUL.md:575-577) says "Its colors come from the show that plays: `gel(0.96)` behind ... Buttons are paper with the lamp behind them. Its layout is a job of its own." That differs from ruling 4; the brief governs |

## 1. The phone page today
- HTML and CSS come from two files only. timemachine/wifi/web/layout.py: `page(title, body_html)` :42-49 (doctype, charset, viewport, escaped title, one inline `<style>`, `<main>`). timemachine/wifi/web/setup.py builds the body. router.py sends redirects; server.py sends `Cache-Control: no-store`, `text/html; charset=utf-8`, and empty 400/413/500.
- Loaded from outside: nothing (no link, src, url(), @import, @font-face). Font stack `-apple-system,Helvetica,Arial,sans-serif`. No color-scheme or theme-color meta.
- Colors layout.py:9-14: BLACK (0,0,0), INK (255,255,255), MUTE (178,178,192), FAINT (92,92,108), OFF (46,46,58), AMBER (255,190,40). Written as hex by `hexcolor` :17-19.

Rules, layout.py:22-39:

| Selector | Foreground / background | Size |
|---|---|---|
| body | INK on BLACK | 18px/1.4 |
| h1 ("Wi-Fi setup") | INK on BLACK (inherited) | 24px |
| h2 | MUTE on BLACK | 18px (browser bold) |
| .note | MUTE on BLACK | 15px |
| .notice (errors and failed join) | AMBER text, 2px AMBER border, on BLACK | 18px |
| label.row (network rows, "Show password") | INK on OFF | 18px |
| label.row span.lock | MUTE on OFF (content is the emoji U+1F512, which color CSS hardly affects) | 18px |
| input text/password | INK on OFF, 1px FAINT border | 18px |
| button "Join" | BLACK on AMBER, bold, no border | 18px |

No focus, hover, disabled, placeholder or accent-color style, and no separate error color. The placeholder "Network name" and the radio and checkbox marks use browser defaults.

Page words and fields (setup.py): TITLE "Wi-Fi setup"; six PROBES paths; SHORT, BAD_NAME, OPEN, BUSY, REFUSED messages; inline show-password script :30-36 (ids `show`, `password`); `joining_text` :44-45; `network_row` :48-50; `form_html` :53-68 (POST to `http://<bound>/join`; "Networks found when setup began"; "This list is from when setup began."; "No networks were found."; radio `ssid`; "My network isn't listed"; `typed` maxlength 32; "Password"; `password` maxlength 63; "Show password"; "Join"); `render` :71-83 ("Couldn't join {network}. Check the password."); `register` :97-124 (GET /, probes, POST /join).

## 2. Paper colors and contrast
Appendix A (SPEC-OVERHAUL.md:655-656) fixed colors: ink FFF3DE, amber FFBE28, heart FF5658, sign paper FFECBE, sign letters 280E28, lit windows FFE8AA, record lamp FFF6E4. Gel `canyon` (:613), lamp 1 to front 7: FFF2DC FFC682 EE7846 AC3C48 60225C 28144C 0C081E.

As code, timemachine/ui/papermoon/ (not to be touched):
- looks.py:27, `"canyon"` in the dict `POOL` (:19-32), seven RGB tuples equal to the spec. It is in POOL, not GELS (`G = dict(GELS)` :65).
- letters.py:221 `AMBER = (255, 190, 40)`; :222 `INK = np.asarray((255, 243, 222), np.float32)` (a numpy array, not a tuple).
- standing.py:22 `HEART`; night.py:212, :218 sign colors (inline literals); core.py:151 `ramp` (OKLab).

AMBER (FFBE28) is already exactly today's page AMBER.

`gel(0.96)` is between stops 6 and 7, about #130B2A (my estimate, not computed by the code). Stop 7 exact is #0C081E.

Text colors on candidate grounds (ratio; * is under 4.5):

| Text \ ground | 0C081E (stop 7) | ~130B2A (gel .96) | 28144C (stop 6) | 60225C (stop 5) |
|---|---|---|---|---|
| FFF3DE ink | 17.9 | 17.2 | 14.8 | 10.2 |
| FFBE28 amber | 11.7 | 11.3 | 9.7 | 6.7 |
| FFC682 stop 2 | 12.8 | 12.3 | 10.6 | 7.3 |
| EE7846 stop 3 | 6.9 | 6.7 | 5.7 | 3.9* |
| AC3C48 stop 4 | 3.3* | 3.2* | 2.7* | 1.9* |
| FF5658 heart | 6.3 | 6.1 | 5.2 | 3.6* |

Button text on amber: 0C081E 11.7, 28144C 9.7, 280E28 10.6. All pass.

Candidate mapping per name, with the page's pairs:

| Name | Candidates | Pairs and result |
|---|---|---|
| BLACK (ground and button text) | 0C081E, or gel(.96) | passes with ink, amber, stop 2, stop 3 |
| INK | FFF3DE | on ground 17.9, on OFF=28144C 14.8, on OFF=60225C 10.2 |
| AMBER | FFBE28 | on ground 11.7; ground on it 11.7 |
| MUTE | FFC682 | passes on every ground above (12.8 ground, 10.6 on 28144C) |
| MUTE | EE7846 | 6.9 on ground, 5.7 on 28144C, 3.9* on 60225C |
| OFF | 28144C | against ground 1.2 (row boxes faint; today 1.57) |
| OFF | 60225C | against ground 1.8; restricts MUTE to FFC682 or lighter |
| FAINT (border only, no text) | AC3C48 | 3.3 on ground, 2.7 on 28144C (today 3.2 on ground, 2.0 on OFF) |
| FAINT | 60225C | 1.8 on ground |

Today for comparison: INK/BLACK 21.0, INK/OFF 13.4, MUTE/BLACK 10.0, MUTE/OFF 6.4, AMBER/BLACK and BLACK/AMBER 12.6.

Placeholder: the browser default gray is not controlled by the six colors. If it is about #757575 (browser-dependent, not verified) it is about 2.9 on today's OFF and 3.5 on 28144C, both under 4.5. "Every text" in ruling 4 would include it.

## 3. Tests and docs on the page
test/test_wifi_web.py:
- :14 imports `timemachine.ui.theme` (used for the color test).
- :417-422 `test_layout__the_colours_equal_the_screens_colours`: the six `layout.X == theme.X`, and `layout.hexcolor(theme.X)` appears in `layout.page("t","")`. This is the test that moves to `papermoon`.
- :425-428 at least three `min-height:44px`, none smaller. :431-437 no `https://`, every `http://` starts with `http://<bound>/`. :440-443 title escaped, UTF-8. :307-311 form action. :406-411 headers.
- Words and fields: :76-84 row order and lock mark (regex on `<label class="row"><input type="radio"`), :87-92 list heading and no "scan again"/"rescan", :102-106 empty list and `name="typed"`, :109-114 password input, `id="show"`, script text, :117-122 escaping, :128-139 failed and joining pages, :150 full joining sentence, :159-236 busy, short, open, bad-name, refused messages, :256-266 empty 500, :272-292 redirects and probes, :449-464 port 80.
- test/test_wifi_setup.py fetches the page (:912, :1188-1280: status, names, password never echoed); grep showed no color claim.
- test/test_wifi_packaging.py:74-79: UI.md must contain "## The phone page: adding a page", "register(router, machine)", "networks()", "status()", "seen()", "join(ssid, password, hidden)".

Docs: docs/UI.md:1533-1565 (the section says the colors equal theme.py's and a test holds them; must change, as must the layout.py:1-5 docstring); ARCHITECTURE.md:265, :270. No other doc names the page's colors (grep).

## 4. docs/UI.md outline
| Lines | Heading | Look |
|---|---|---|
| 1-25 | title, What it is | both; :17-18 says paper is off by default |
| 26-73 | Layout (module tables) | both |
| 74-240 | Bands, The scenes, Colors by era, Overrides | mostly today; Overrides both (names table :228-233); eras and cues also serve paper |
| 241-328 | Adding a scene (holds the page's only ```python block :281-304) | today; :243-247 paper |
| 329-352 | What the scenes build decided | today |
| 353-415 | Input model | both |
| 416-539 | Screens, two views, scenes, text, looking at screens, references, raqm | today |
| 540-576 | Fonts and licences, Rendering | both (:540-554 today's fonts, :555-570 paper's) |
| 577-847 | One thread, two ways of sending, pictures, requests, hold bar, sleep, crossfade, frame rate, pushed, panel, errors, shutdown, box, checks | mixed: one thread, requests, pre-pushed, shutdown are today; the rest both |
| 848-953 | The app, choosing screen, screens and state table | both (UI option); mostly today's screens |
| 953-1097 | which scene next, players, threads, pre-built (today only), settings, SSH | mixed |
| 1098-1349 | The paper look (who does what, failure, adding, screens, art, log line, switching on, tools, decisions) | paper |
| 1350-1532 | The menus, Favorites | both |
| 1533-1565 | The phone page | independent of look today; colors change |
| 1566-1672 | Art packs | both |
| 1673-1743 | pi_bench, parity fixture | today |

Sentences that become wrong:
- Default / missing `look`: docs/UI.md:17-18 ("stands beside this one and is off by default"), :609 ("`now` (the default)"), :1066 (settings table, `look` default `"now"`), :1085-1087 (bad `look` gets the default), :1103-1106 ("The default stays `now`."), :1316-1317 (GZ-D-048 "`now` (the default) or `paper`"; a decision record, so supersede rather than rewrite); docs/CONTEXT.md:75 ("The points above describe today's look."), :76 ("today's look stays the default"), and "New screen: design intent" :65-73 describes today's ("Black background...").
- 20 s: docs/UI.md:880, :1449-1450; docs/ARCHITECTURE.md:178 ("Travel gives up at 20 s as before"). Code, for reference: timemachine/ui/states.py:32 `NO_AUDIO = 20.0`; test/test_ui_app.py:475 is named for 20 s. The 20 s at CONTEXT.md:36, ARCHITECTURE.md:103, ASSUMPTIONS.md:13 is the classic date revert, unrelated.
- `ui_look.py now`: docs/UI.md:1284-1296, :1295 ("`now` removes both keys"); tools/ui_look.py:2 (docstring "or the one of now"), :6 ("now remove both lines, restart the service"), :79, :81 (help), :93 (`old = "paper" if ... == "paper" else "now"`), :94-100.
- Not affected: README, DEVELOP.md (no statement); tools/ui_demo.py:92 `--look` is its own sending mode; tools/art_pack.py:436-437 already defaults to paper; agents/IMPLEMENTATION.md:20, :26, :32, :38 are dated history.

Tests that read docs (what a restructure can break):
- test_paper_engine.py:2718-2725: `- **GZ-D-047.**` to 051; section `\n### Settings\n` with rows ``| `look` |``, ``| `paper_fps` |`` and `gel`.
- test_paper_stage.py:3355-3373: "ui/paper.py" present; `\n## The paper look\n` with the `| Request | Message |` table.
- test_paper_lists.py:2864-2901: same table; `## The menus` with the ``| `menu` | S10 main menu: ...|`` row and ``- `menu`: ``/``- `settings`: `` lines; decision bullets 053, 058-061; IMPLEMENTATION.md text.
- test_paper_scenes.py:2908-2956: exact headings `## Adding a scene`, `### Overrides`, `## Art packs`, `### The full-screen art`, `## The paper look`, with required words; bullets 054, 062-064; ``| `paper_art.py` |``; fixed phrases in ARCHITECTURE and CONTEXT ("sixteen art scenes of its own", "the third such scene turns the art off"), which sit in CONTEXT.md:76, a line that must be edited.
- test_favorites.py:5016-5070: `## Favorites` needles and two shell lines; whole UI.md; ARCHITECTURE, CONTEXT, change log.
- test_ui_input.py:1696-1727: `## Input model` section, ``| `input.py` |`` row ending `| exists |`, exactly one ```python block.
- test_ui_engine.py:142, :1715-1728 (runs the ```python block), :1785-1788.
- test_artists.py:1891-1926: README.md and UI.md must keep `artists.json` (README also `tools/artists.py`); no "19 px" / "two-pixel". test_artists_fixes.py:1579-1591 similar. test_wifi_packaging.py:74-79 as above.

## 5. README, pictures, decision numbers
- README.md: title :1, intro :3-9 (:5 "This fork runs a new screen with menus by default; the classic screen is one command away."), Install :41, Uninstall :53, Build :59, tests :67-89, Upgrading :90, Services :92-119, About :120-122. Tone is plain and terse, upstream's developer readme. Natural place for three pictures: after :5. Relative link form `test/reference/papermoon/screens/S04b-dial.png`.
- S04b-dial: the Dial, May 8 1977, Barton Hall, 9 tapes. S06a-playing: the same show playing. S10a-menu: the menu. Nothing private in any of the three (public show facts only).
- Size: they appear to be 160x128 (the screen size). This is from viewing, not from reading the file header. They will look small in a README unless scaled.
- Decisions: highest GZ-D in docs/ is 064 (docs/UI.md:1338); the brief already claims 065, 066 and says new ones start at 067. Highest D number: D-651 in docs/ (ARCHITECTURE.md:259); plans/ mention D-652 as the next free one; no D-653 or higher in any .md.
- Entry format, docs/UI.md "### What was decided" (:1311-1349): `- **GZ-D-047.** Sentences.` with two-space continuation lines; not strictly in numeric order.

## Risks and traps
1. Renaming or demoting `## The paper look`, `## Favorites`, `## Input model`, `## Adding a scene`, `## Art packs`, `## The menus`, `### Settings`, `### Overrides`, `### The full-screen art` or the phone page heading breaks tests. Section splitters stop at the next heading of the same or higher level, so adding subheadings at a shallower level also cuts a section short.
2. `letters.INK` is a numpy array: an equality test needs conversion (for example `tuple(int(x) for x in letters.INK)`). A test may import papermoon; layout.py may not import the UI.
3. `canyon` is in `looks.POOL`, not `GELS`.
4. After the color test changes, the `theme` import at test_wifi_web.py:14 goes unused.
5. Browser-default placeholder and radio/checkbox colors are outside the six names; there is no focus style.
6. CONTEXT.md:76 carries both phrases a test pins and the "default" sentence.
7. S12-info.png must not be used.

## Open choices (first option in each changes less of today's code)
- Names in layout.py: keep the six names and change only values, or rename to paper names.
- Ground: the literal stop 7 (#0C081E), which a test can compare directly with `looks.POOL["canyon"][6]`, or `gel(0.96)` as OV-54 says, which needs the ramp in the test and a copied computed value in layout.py.
- Placeholder contrast: one added `::placeholder` rule (needed if ruling 4 covers it), against leaving the browser default (changes nothing, but likely under 4.5).
- UI.md: keep existing headings and levels and add "The earlier look" framing around them, or regroup them under it (breaks the tests above unless they change).
- README pictures: plain Markdown images (native size), or HTML `<img width>` to scale them up.
