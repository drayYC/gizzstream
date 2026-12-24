# paper-lists discovery: tests and validation

Read-only. No tests or commands were run. Paths are under /Users/drayensor/dev/gizzstream.

## Brief claims checked (How it runs, Validation, test rows of the fork table)

| Claim | Verdict | Evidence / what is there |
|---|---|---|
| `main` = 945c356, builds 1 and 2 merged | holds | session git status |
| `after-merge: H1..H4` lines, each at line start | holds (format) | plans/paper-stage/spec.md:19-22 |
| suite.py, V1, V2 are in plans/paper-stage/validation/ | holds, list incomplete | The copy also needs count_collected.py, no_network.py, plan.json, v1-base-cases.json, v1-planted-additions.json, v2-planted-pass.json, and a new validation.listing with a new `validationSha256` |
| "They find their starting point from git" | holds for V2 only | v2-only-allowed-files-change.py:81-87 (merge-base with origin/main, else main). V1 and suite.py do not find a base: V1 has the literal `BASE_TESTS = 8325` (:28), also in the plan.json:7 title and v1-base-cases.json `collected` |
| Build 1 and 2 test files run with the late files | holds for build 1; build 2 follows from the rename | test_paper_engine* are not in `suite.SECONDS` (suite.py:33-43), so they run late. test_paper_stage is `NEW` today (suite.py:28) and runs alone; once `NEW` is renamed it is not in SECONDS, so it goes late |
| The two commands run nearly all of test/ | holds | test/conftest.py:262-273 keeps test_archivary.py out; test_ui_polish.py exists. The venv exists (pyvenv.cfg) |
| Under 9 minutes | holds at bf5059b | 8658 passed in 355.71 s, and 30 in 4.70 s (paper-stage/coding-flow-state.md:13) |
| Older tests pin the test/reference/ list | holds | test_artists_fixes.py:270-296 (`REDRAWN`); test_paper_engine.py:380-385 (exactly 111 screens and 12 anim) and :482-485 |
| `ALLOWED_LINES` in test_paper_engine.py | holds | :182-188, only core.py today. :199-210 also requires exactly 29 files |
| test_paper_stage.py says menus/messages stay today's, and same posts in both looks | holds | list in section 2 |
| ... "the same for the label of a random favorite" | no such older test found | Only test_paper_stage.py:1979-1992 expects "Random show", for a `RandomTrip` with two arguments. It stays true if the new field defaults to not-favorite |
| `Close limit: expected to exceed; ... (R5).` | holds as the previous wording | paper-stage/spec.md:18 |
| `test-file: test/test_paper_lists.py` | not there yet, as expected | |
| Every list and message of `samples.py` has a reference | holds | tools/papermoon/samples.py `screens()` :286, `more()` :598; references in test/reference/papermoon/screens/ |
| "every text of section 9 fits (`check.py states`)" | the mode exists; it covers sample states only | tools/papermoon/check.py:199-243; already run by test_paper_engine.py:457-460. It takes no text input. For your own strings use `look_at` (check.py:75). The samples already include "A Wi-Fi name of 32 letters" and "A long room name" (plans/paper-engine/design/tools/samples.py:623, :632) |
| "longest room name Sonos allows" | not found | I found no official figure ([Sonos room-name article](https://support.sonos.com/en-us/article/change-a-product-s-room-name), via search results only). The plan should pick a stated length and record it |
| QR read by a decoder if installed | none found in the venv | No pyzbar, cv2, zxing or qrcode. segno 1.6.6 only encodes. So compare every square with the matrix |
| No network, fake clock | holds (tools exist) | validation/no_network.py; `AppClock` at test/ui_fakes.py:129 |
| Pictures of test/reference/ui/ the same | holds (checkable) | Tolerance is in test/ui_samples.py:27-29: channel mean under 2, under 10 pixels differing by more than 24 |
| Owner table H1-H4 and the box commands | not checkable from the repo | |

## 1. Rigs and helpers

**test/test_paper_stage.py** (3933 lines, 343 tests, 38.9 s). No autouse fixtures. Cleanup is through `monkeypatch`, `tmp_path`, `caplog` and explicit `builder.stop()` / `renderer.stop()` in the threaded tests.

| Rig | Where | Use |
|---|---|---|
| `Box` | :618 | Whole app in paper look, controller to panel, fake clock. `run/turn/press/hold/play/panel`, `shown` |
| `Paper` / fixture `stage` | :584 / :601 | `paper.Front` over a never-started `PaperRenderer` |
| `recorded`, `give` | :605, :613 | Front over a recording renderer |
| `Desk` | :1242 | `Scene` alone |
| `looks_app`, `one_evening` | :1153, :1159 | App in either look, recorded requests |
| `on_panel` | :1490 | Compare a packed frame with reference/papermoon/screens/{name}.png |
| `ROOT`, `DESIGN` (samples as `paper_samples`) | :1228-1231 | Sample fixtures |
| `box_on_dial`, `pick`, `land`, `playing_box` | :2804-2827 | Ready states |
| `one_round` | :3374 | Exactly one picture while the clock stands |
| fixtures `stepped`, `unslept`, `applied` | :345, :1899, :565 | `applied` patches only the existing `Scene._to_*` methods |
| `papermoon_caches` | :3775 | Cache bounds |

- **From test_paper_engine:** `Stepped`, `Packed`, `shows`, `dithered`, `levels`, `plain`, `under_bar`, `load_file`, `noise`. `plain()` (:799) is a `Static("Plain", ...)`. Its autouse `no_ui_thread_left` (:46-54) does not come with imports, so import it by name or copy it.
- **From test_ui_app / test_ui_menus:** `make_app` (:610), `NoBuilder`, `open_dial`, `select`, `flow_tape`, `FlowRig` (:307); `sp_world`, `sp_open`, `sp_go`, `th_press`, `TH_HOME`.
- **From ui_fakes:** `MenuRig` (:247), `AppClock`, `RecordingRenderer`, `InputEvent`, `MENU_*`.
- **Naming:** `test_r<n>_...`, which V1 parses. Importing fixtures by name works. Do not import `test_*` functions, or they are collected twice.

## 2. Older tests this build affects

### Will become false (test/test_paper_stage.py)

| Test | Lines | What it asserts that changes |
|---|---|---|
| `test_r2_every_screen_of_the_paper_look_is_shown_and_counted_under_todays_name` | 665-695; only 667-671 | `Boot(status="Loading shows")` goes on as itself (`box.shown[-1] is boot`). samples S02 is that message |
| `test_r1_both_looks_post_the_same_requests` | 1192-1211 | Every field and the `draw` bytes are equal between looks. The evening ends on a menu (:1188), which has 10 rows in paper. `said()` also walks `compare=False` dataclass fields, so the new data field is compared. :1211 also needs a `Static` with `about=None` |
| `test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again` | 3105-3122; only 3115-3117 | CantPlay is a `Static` shown as today's picture |
| `test_r13_no_wifi_over_a_flight_and_back_lands_on_the_show` | 3144-3151; only 3149 | The panel is today's notice |
| `test_r19_a_save_asked_from_a_menu_is_todays_notice_and_from_a_screen_left_is_none` | 3325-3348; case "a menu", 3345-3347 (and the name) | `type(notice) is Static`, today's pixels. paper.py:1147-1150 and its comment change too |

These rest on the brief and the current code; none was run.

### Should still pass, but constrain the design (all test_paper_stage.py)

- :738-748. A hand-built `Static` without the data field still goes on as it is, so the field needs a default.
- :284. `request == Static(name, draw)`, so the field is `compare=False`.
- :891-907. The `Front` may use only `put`, `night` and `builder` of the scene.
- :1121-1140. Today's look loads no `timemachine.ui.paper*`, which covers paper_lists. So menus and states must not import it.
- :1573-1586 and :2280-2290. "menu" there is the `plain()` stand-in.
- :3332-3343. Case "left" needs the menu picture to be still after 1 s.
- :3434, :3473. A press of Month must change the panel on the very first picture.
- :3356-3368. The docs/UI.md "The paper look" table must equal `paper.KINDS` and `AFTER` (`Static` rows are skipped). Each new request class needs a row.
- :3790-3869. 500 shows must leave caches bounded, including any `lists.Looks`.
- :2888 and :3335 call `controller._row_random(None, now)` and `_emit_save(band, iso, state)` directly. Keep those signatures.
- :222-228 pins the last fields of `ShowView` and `states.Tape`.

### Other files that can break

- **Controller constructor:** `FlowRig` passes `settings=None` (test_ui_app.py:312), and `MenuRig`'s settings have no `look` (ui_fakes.py:257). Pass the look as a keyword defaulting to today's; do not read `settings.look`.
- **Menu data:** keep `menus.MAIN` at 15 rows and the `main_rows` signature: test_this_day.py:298, :331, :358-376; test_favorites.py:3119-3121; test_ui_menus.py:685-702. Add the paper order as separate data.
- **Field pins:** test_favorites.py:2962 (`fields(ShowView)[-1] == "fav"`); test_ui_screens.py pins the last three fields.
- **AST:** test_favorites.py:4005 walks states for `set_date` calls; the `import_bound` test covers any new ui file.
- **Files:** test_paper_engine.py:388-395 (tools/papermoon equals the design except listed edits, though `tools/` is a release line) and :450-454 ("123 compared, 0 differ").
- **Docs:** test_favorites.py:5031-5070, test_artists.py:1891-1921 and test_artists_fixes.py:1579-1590 pin text in UI.md, ARCHITECTURE.md and CODEMAP.

## 3. test/reference

- **ui/:** today's look, compared by the existing ui tests; pinned by sha256 (73 entries) plus `REDRAWN`.
- **papermoon/screens (111) and anim (12):** byte-equal to the design (test_paper_engine.py:380-385). Comparison is `ui_samples.compare` / `compare_strip` (:54-76), same tolerance.
- **List and message references:** M01-M23, the S01-S03, S08, S10-S13, S16-S25 families, anim strips such as menu-roll and message-fallen, and L01-L03 (kept for later features).
- **Trap:** message references are caught mid motion at set `t` values (samples.py:296-305: 0.5, 1.4, 2.2). A controller-to-panel test must reach the same `t` with the same facts.

## 4. The validation folder

**How it works**
- **suite.py:** runs pytest in 3 side-by-side groups, then the late files; own HOME and TMPDIR per process; plugins `no_network` (socket audit hook) and `count_collected`; JUnit XML. Those two plugins copy unchanged.
- **V1:** older files, then the new file alone. Checks a passing `test_r<n>_` per requirement, the `NAMED` older tests, the older count, the new file at most 60 s, no network, nothing cut. `--cases/--add` is the planted pass; `--keep-cases` saves base results.
- **V2:** compares the working tree with the merge base; `MASON_RELEASES` comes from the spec's release lines; `--planted` lays files over the base.

**Edits for the copy**

| File | Change |
|---|---|
| suite.py | `NEW` (:28), comments :27 and :40-43, temp prefix (:134) |
| V1 | `BASE_TESTS` (:28), expected 8325 + 343 = 8668, measure it; `REQUIREMENTS` (:29); `NAMED` (:30-33); docstring and messages; `LIMIT_S` (:35, see below) |
| v1-base-cases.json | Regenerate at the merge base with `--keep-cases` |
| v1-planted-additions.json | New file key and requirement numbers |
| plan.json | feature, V1/V2 titles, run paths, before signatures (:16, :45), `timeout_s`, H1-H4 (:61-96), `record paper-lists ...` |
| V2 `NEW_FILES` (:36) | The test file. paper_lists.py is conditional, so do not require it. "of 2" is hard-coded (~:263, :316), so use `len(NEW_FILES)` |
| V2 `OUT_OF_SCOPE` (:43-46) | Lists `menus`, which this build must change. Reconsider the `tools/` entries |
| V2 `PARTS` (:48-53) | states.py changes widely; `RandomTrip` gets a field; data fields are added. The method-level allowlist as it stands will fail |
| V2 `APP_KEEPS` (:55) | `_Poster`, `main`, `HEALTH_SCENES`: check this against where the look is handed to the Controller |
| V2 kept-files rule (~:265) | Every base file under test/ and plans/ must be unchanged except `PIN_TEST`. test/test_paper_stage.py must be allowed, ideally only the five tests above |
| v2-planted-pass.json | Rewrite: each old text must occur exactly once in the new base, and build 2's replacements are already there |

**Time against limits**
- The final paper-stage V1 took 184 s wall (run-446c1d report.json:70), limit 540 s, plan timeout 720 s (540 + the 180 s floor for the new file).
- Seconds by file: favorites 67, updater 55, paper_stage 39, ui_engine 29, paper_engine 22, viz_scenes 16, artists_fixes 13; all others 10 or less.
- V1's comment asks for at least 3 times the slower measured older run. This build moves paper_stage (39 s) into the late run, so measure at base; 540 may no longer meet that rule.
- The first brief command (356 s) plus up to 60 s is about 420 s of the 540 s allowed. A loaded Mac has little margin.

**spec.md lines:** `validationSha256` (line 4), five `release:` lines, `Ungated: none`, `test-file:`, the Close limit line, four `after-merge:` lines (paper-stage/spec.md:4, 11-22).

## 5. Lessons from build 2

- V1 counts requirements by test name. Wrong numbers meant 35 renames and two failed runs (AMENDMENTS 72). Give each task its requirement number in the plan.
- A method-level V2 allowlist forced engineers to avoid new helper methods. Build the lists from the real change set.
- Older field-order and message-shape pins surfaced late (AMENDMENTS 14, 29). New fields go where the pins allow, out of comparisons.
- Review found tests that could not fail (a helper cut off what was asserted), duplicates and dead expressions. No requirement numbers or plan references in code comments.
- "Equal requests" was untestable as written. Say compare class, name, fields and draw bytes.
- Spec review found unspecified returns after a menu or sleep, and "after" screens with nothing to draw. State each for lists.
- Record the human checks with `record <feature> H1 H2 H3 H4 pass`, not `all pass` (AMENDMENTS 18).
- `findings.sh` refuses a rereview for a fixed MINOR.
- Mutation-proofing was done in a scratch copy, not in the repo (AMENDMENTS 75).

## Traps, in short

1. The "a menu" save notice and both-looks tests change; `said()` also sees `compare=False` fields.
2. V2 copied unchanged blocks menus.py and the edit to test_paper_stage.py.
3. The new `Static` and `RandomTrip` fields need defaults.
4. The controller's look must be a defaulted keyword.
5. No reference file, `tools/papermoon` or `papermoon/` changes.
6. Importing from test_paper_stage does not bring the thread-leak guard.
7. There is no QR decoder and no confirmed Sonos name limit.

The orchestrator still needs to run one measurement: the V1 copy with `--keep-cases` at the merge base, for the base count, base cases and time limit.
