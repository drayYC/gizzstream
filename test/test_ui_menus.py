"""Tests of the menus build: the levels of a Month press, saving options, the speaker switch, Update, Restart,
quick skips, pre-built transitions and the classic menu.

One section per key of the spec's test table, in that table's order. A test is named `test_<key>__<detail>` and
sits under the header of its own key, so a later task writes only under its own headers. The shared fakes are in
`test/ui_fakes.py`.
"""
import ast
import shutil
import sys
from pathlib import Path

from .test_ui_app import import_names, module_level_outside

ROOT = Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "timemachine" / "ui"
SWITCH_TOOL = ROOT / "tools" / "ui_switch.py"
MENU_FILES = ("menus.py", "optionsfile.py")


# --- import_bound: menus.py and optionsfile.py stay inside the bound --------------------------------------------


def module_imports(path):
    """The dotted names of every import in the file, function bodies included, and those at module level."""
    tree = ast.parse(Path(path).read_text())
    everywhere = [n for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                  for n in import_names(node)]
    top = [n for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom)) for n in import_names(node)]
    return everywhere, top


def reaches_states(path):
    """Whether a module-level import of the file names `states`, by `import`, `from .states import x`,
    `from . import states` or `from timemachine.ui import states`."""
    for node in ast.parse(Path(path).read_text()).body:
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = ("timemachine.ui" if node.level else "") + ("." if node.level and node.module else "") + (node.module or "")
            names = [base] + [f"{base}.{alias.name}" for alias in node.names]
        else:
            continue
        if any(n.split(".")[-1] == "states" for n in names):
            return True
    return False


def menu_file_problems(folder):
    """What breaks the bound in the two new files of `folder`, as a list of readable lines (empty when fine).

    Both stay inside the bound of every `ui` file; `optionsfile.py` imports only the standard library at any
    level, and `menus.py` imports no `states` at module level, because `states` imports it."""
    problems = [f"{name}: {mods}" for name, mods in module_level_outside(folder).items() if name in MENU_FILES]
    options_all, _ = module_imports(Path(folder) / "optionsfile.py")
    problems += [f"optionsfile.py: {n}" for n in options_all if n.split(".")[0] not in sys.stdlib_module_names]
    if reaches_states(Path(folder) / "menus.py"):
        problems.append("menus.py: imports states")
    return problems


def test_import_bound__menus_and_optionsfile_stay_inside_the_bound():
    assert all((UI_DIR / name).is_file() for name in MENU_FILES)
    assert menu_file_problems(UI_DIR) == []


def test_import_bound__a_planted_config_import_in_a_copy_of_menus_is_refused_and_ui_switch_imports_no_package(tmp_path):
    folder = tmp_path / "ui"
    shutil.copytree(UI_DIR, folder, ignore=shutil.ignore_patterns("__pycache__"))
    assert menu_file_problems(folder) == []
    planted = folder / "menus.py"
    planted.write_text(planted.read_text() + "\nfrom timemachine import config\n")
    assert menu_file_problems(folder) == ["menus.py: ['timemachine.config']"]
    (folder / "menus.py").write_text((UI_DIR / "menus.py").read_text() + "\nfrom . import states\n")
    assert menu_file_problems(folder) == ["menus.py: imports states"]
    (folder / "optionsfile.py").write_text("import timemachine.config\n")
    assert "optionsfile.py: timemachine.config" in menu_file_problems(folder)
    names, _ = module_imports(SWITCH_TOOL)  # the tool loads the options helper by file path, not by import
    assert not any(n.split(".")[0] == "timemachine" for n in names)


# --- threads: each menu command lands on its worker, and nothing waits on ui-app -----------------------------

import threading  # noqa: E402
import time  # noqa: E402
import types  # noqa: E402

from timemachine.ui import app as th_app  # noqa: E402
from timemachine.ui.input import InputEvent as ThEvent  # noqa: E402

from .test_ui_app import make_app as flow_make_app  # noqa: E402
from .test_ui_app import open_dial as th_open_dial  # noqa: E402
from .ui_fakes import LIMIT as TH_LIMIT  # noqa: E402
from .ui_fakes import AppClock as ThClock  # noqa: E402
from .ui_fakes import FakeRestart as ThRestart  # noqa: E402
from .ui_fakes import FakeSudo as ThSudo  # noqa: E402
from .ui_fakes import RecordingRenderer as ThRenderer  # noqa: E402

import pytest as th_pytest  # noqa: E402

TH_HOME = {}  # the tmp folder of the running test, set by `th_tmp_home`


@th_pytest.fixture(autouse=True)
def th_tmp_home(tmp_path, monkeypatch):
    """HOME is a tmp folder for every test of this file: nothing reads or writes the real options or state."""
    monkeypatch.setenv("HOME", str(tmp_path))
    TH_HOME["path"] = tmp_path
    yield tmp_path
    TH_HOME.clear()


def th_make_app(renderer, clock, **over):
    """`make_app` with the process-touching hooks and the settings and state paths on fakes and tmp paths, unless
    the test passes its own."""
    over.setdefault("run", ThSudo())
    over.setdefault("restart", ThRestart())
    over.setdefault("settings_path", str(TH_HOME["path"] / "ui.json"))
    over.setdefault("state_path", str(TH_HOME["path"] / "state.json"))
    return flow_make_app(renderer, clock, **over)

TH_ROWS = ("ARTIST", "SPEAKER", "RANDOM SHOW", "THIS DAY", "TOUR MODE", "TAPES", "VISUALS", "VOLUME", "INFO", "WI-FI",
           "UPDATE", "RESTART", "SHUT DOWN", "BACK")


class ThreadPlayer:
    """A player that notes the thread each `stop` ran on; any other call raises."""

    def __init__(self, log):
        self.log = log

    def stop(self):
        self.log.append(("stop", threading.current_thread().name))

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"ThreadPlayer has no {name}")


def th_event(app, kind, control, **kw):
    return ThEvent(kind, control, app.clock(), app.controller.screen, **kw)


def th_press(app, control):
    app.handle(th_event(app, "press", control))


def th_goto(app, row):
    """Turn the Month knob until S10's highlight is on `row` (bounded: a knob that overshoots fails here)."""
    want = TH_ROWS.index(row)
    for _ in range(len(TH_ROWS)):
        at = app.controller.menus.at("menu")
        if at == want:
            return
        app.handle(th_event(app, "turn", "month", direction=1 if at < want else -1, steps=1))
    assert app.controller.menus.at("menu") == want


def th_menu_app(**over):
    """An App on the Dial with S10 open, never started: a test runs the workers it needs."""
    over.setdefault("make_player", lambda post: (ThreadPlayer([]), ""))
    app = th_make_app(ThRenderer(), ThClock(), **over)
    th_open_dial(app)
    th_press(app, "month")
    assert app.controller.state == "menu"
    return app


def th_workers(app):
    """ui-player and ui-menu as `App.start` makes them, without the loader and the app thread."""
    app.died = []
    app._die = lambda thread, error: app.died.append((thread, repr(error)))  # os._exit would end pytest
    threads = [threading.Thread(target=app._player_loop, name="ui-player", daemon=True),
               threading.Thread(target=app._menu_loop, name="ui-menu", daemon=True)]
    for thread in threads:
        thread.start()
    return threads


def th_end(app, threads):
    app.work.put(None)
    app.menu_work.put(None)
    for thread in threads:
        thread.join(TH_LIMIT)
    assert not any(thread.is_alive() for thread in threads)
    assert app.died == []


def test_threads__each_menu_command_is_queued_for_its_worker_and_the_rest_for_ui_player():
    app = th_make_app(ThRenderer(), ThClock())
    for name, args in (("discover", ()), ("info", ()), ("update", ()), ("visuals", (False,)), ("save", ()),
                       ("halt", ()), ("power", ("reboot",))):
        app.controller._emit(name, *args, counted=False)
    app._dispatch()
    assert list(app.menu_work.queue) == [("discover",), ("info",), ("update",), ("visuals", False)]
    assert list(app.work.queue) == [("save",), ("halt",), ("power", "reboot")]  # the save first, as it was emitted


def test_threads__each_command_runs_on_the_thread_of_its_worker(monkeypatch):
    log, done = [], threading.Event()

    def note(name):
        def noted(*args, **kwargs):
            log.append((name, threading.current_thread().name))
            if len(log) == 6:
                done.set()
            return types.SimpleNamespace(returncode=0)
        return noted

    app = th_make_app(ThRenderer(), ThClock(), make_player=lambda post: (ThreadPlayer(log), ""),
                      run=note("power"))
    monkeypatch.setattr(th_app.ui_settings, "save", note("visuals"))
    for name in ("discover", "info", "update"):  # their handlers belong to later tasks: the thread is what counts
        monkeypatch.setattr(app, "_do_" + name, note(name), raising=False)
    threads = th_workers(app)
    try:
        for name, args in (("discover", ()), ("info", ()), ("update", ()), ("visuals", (False,)), ("halt", ()),
                           ("power", ("reboot",))):
            app.controller._emit(name, *args, counted=False)
        app._dispatch()
        assert done.wait(TH_LIMIT), f"only {log} ran"
    finally:
        th_end(app, threads)
    assert dict(log) == {"discover": "ui-menu", "info": "ui-menu", "update": "ui-menu", "visuals": "ui-menu",
                         "stop": "ui-player", "power": "ui-player"}


def test_threads__a_handler_stays_under_5_ms_while_a_worker_is_blocked(monkeypatch):
    entered, release = threading.Event(), threading.Event()

    def blocked(settings, path=None):  # the Visuals save, stuck on a slow disk
        entered.set()
        release.wait(1.0)  # a bound: on ui-app this wait would be the handler's time and the 5 ms check fails

    monkeypatch.setattr(th_app.ui_settings, "save", blocked)
    app = th_menu_app()
    threads = th_workers(app)
    try:
        th_goto(app, "VISUALS")
        started = time.perf_counter()
        th_press(app, "select")  # queues ("visuals", False) for ui-menu
        spent = [time.perf_counter() - started]  # on ui-app the stuck save would be inside this call
        assert entered.wait(TH_LIMIT), "the worker never took the save"
        for control, kind in (("play_pause", "press"), ("month", "turn"), ("month", "press")):
            started = time.perf_counter()
            if kind == "turn":
                app.handle(th_event(app, "turn", control, direction=-1, steps=1))
            else:
                app.handle(th_event(app, kind, control))
            app.tick()
            spent.append(time.perf_counter() - started)
        # the target is 5 ms; the bound is loose enough for a descheduled thread, and a real block (~1 s) still fails
        assert max(spent) < 0.25, spent
        assert app.controller.state == "dial"  # the menu closed while the save was still stuck
    finally:
        release.set()
        th_end(app, threads)


def test_threads__a_refusal_that_arrives_under_a_hold_bar_posts_nothing_until_the_bar_ends():
    rig = nav_level("confirm")
    rig.turn("month", 1)
    rig.press("select")  # RESTART
    assert rig.ctl.state == "power"
    rig.hold("select", kind="hold_progress")
    before = len(rig.renderer.calls)
    rig.ctl.on_power(False, "reboot")
    assert rig.renderer.calls[before:] == []  # no post and no wake under the bar
    rig.hold("select", kind="hold_cancel")  # the bar ends: now the newest request goes out
    assert [name for name, _ in rig.renderer.calls[before:]] == ["post"]
    assert rig.ctl.state == "notice"


# --- nav: Month, the knobs, Select, Stop and 30 s through the levels ------------------------------------------

import pytest  # noqa: E402

from timemachine.ui import anim as nav_anim  # noqa: E402
from timemachine.ui import menus as nav_menus  # noqa: E402
from timemachine.ui import screens as nav_screens  # noqa: E402
from timemachine.ui import theme as nav_theme  # noqa: E402
from timemachine.ui.input import InputEvent  # noqa: E402

from .ui_fakes import MENU_TWO, MenuRig  # noqa: E402

NAV_CONTROLS = ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year")
NAV_ROWS = ("ARTIST", "SPEAKER", "RANDOM SHOW", "FAVORITES", "THIS DAY", "TOUR MODE", "TAPES", "VISUALS", "VOLUME", "INFO", "WI-FI",
            "UPDATE", "RESTART", "SHUT DOWN", "BACK")
NAV_ORIGINS = ("dial", "playing", "paused", "ambient")
NAV_FACTS = dict(today=(5, 8), today_count=2, tour=False, jack=True, level=100, favorites=0)  # the facts main_rows is given


def nav_rig(origin="dial"):
    """A rig on the Dial or a Playing screen of the two-tape date, ready for a Month press."""
    rig = MenuRig().dial()
    rig.go_to(MENU_TWO)
    if origin != "dial":
        rig.start_show()
    if origin == "paused":
        rig.press("play_pause")
    if origin == "ambient":
        rig.run(50)
    assert rig.ctl.state == origin
    rig.commands()  # what it took to get here is not the menu's
    return rig


def nav_open(origin="dial"):
    rig = nav_rig(origin)
    rig.press("month")
    assert rig.ctl.state == "menu"
    return rig


def nav_to(rig, row):
    """Turn the knob until the row `row` of S10 is the highlight (a muted row is stepped over, so it never is)."""
    want = NAV_ROWS.index(row)
    for _ in range(len(NAV_ROWS)):  # bounded, so a knob that overshoots fails here instead of looping
        if rig.ctl.menus.at("menu") == want:
            break
        rig.turn("month", 1 if rig.ctl.menus.at("menu") < want else -1)
    assert rig.ctl.menus.at("menu") == NAV_ROWS.index(row)


def nav_level(level):
    """S10 opened from the Dial, then the level `level` (artist, speaker, confirm) on top of it."""
    rig = nav_open()
    nav_to(rig, {"artist": "ARTIST", "speaker": "SPEAKER", "confirm": "RESTART"}[level])
    rig.press("select")
    assert rig.ctl.state == level
    return rig


def nav_music(rig):
    """The player commands since the last call, without the periodic save and the room search (which runs on ui-menu)."""
    return [c for c in rig.commands() if c != ("save",) and c[0] != "discover"]


def test_nav__month_opens_s10_on_its_first_row_from_the_dial_and_both_playing_screens():
    for origin in ("dial", "playing", "paused"):
        rig = nav_open(origin)
        assert rig.ctl.menus.at("menu") == 0 and rig.ctl.menus.origin == origin
        assert isinstance(rig.last, nav_anim.Static) and rig.last.name == "Menu"
        assert nav_music(rig) == []


def test_nav__month_from_ambient_is_a_cut_with_no_closing_and_a_dead_spin_timer():
    rig = nav_rig("ambient")
    before = len(rig.renderer.posts)
    rig.press("month")
    assert rig.ctl.state == "menu"
    posted = rig.renderer.posts[before:]
    assert [type(r).__name__ for r, _ in posted] == ["Static"] and posted[0][1] is True  # knob: a cut
    assert not any(isinstance(r, nav_anim.Closing) for r in rig.renderer.requests())
    assert rig.ctl._spin_at is None
    rig.press("month")  # the scene comes back as a cut as well
    assert rig.ctl.state == "ambient" and isinstance(rig.last, nav_anim.Ambient)
    assert rig.renderer.posts[-1][1] is True and rig.ctl._spin_at is None


def test_nav__month_does_nothing_on_boot_travel_notice_and_confirm_and_sleep_only_wakes():
    rig = MenuRig()
    posted = len(rig.renderer.posts)
    rig.press("month")  # boot
    assert rig.ctl.state == "boot" and len(rig.renderer.posts) == posted
    rig.dial()
    rig.go_to(MENU_TWO)
    rig.press("select")
    assert rig.ctl.state == "travel"
    posted = len(rig.renderer.posts)
    rig.press("month")
    assert rig.ctl.state == "travel" and len(rig.renderer.posts) == posted
    rig = MenuRig().dial()
    rig.ctl.on_rolled_back()
    rig.after(0.1)
    assert rig.ctl.state == "notice"
    rig.press("month")
    assert rig.ctl.state == "dial"  # the notice took it as its close; no menu
    rig = nav_level("confirm")
    rig.press("month")
    assert rig.ctl.state == "menu"  # a level's own Month: back one level, never a second menu
    rig = MenuRig().dial()
    rig.ctl._sleep()
    rig.press("month")
    assert rig.ctl.state == "dial"  # woken, and no menu


def test_nav__each_knob_moves_one_row_a_detent_whatever_steps_says():
    for knob in ("month", "day", "year"):
        rig = nav_open()
        rig.turn(knob, 1, steps=3)
        assert rig.ctl.menus.at("menu") == 1
        rig.turn(knob, 1, steps=2)
        rig.turn(knob, -1, steps=3)
        assert rig.ctl.menus.at("menu") == 1


def test_nav__the_highlight_stops_hard_at_the_first_and_last_row():
    rig = nav_open()
    rig.turn("month", -1)
    assert rig.ctl.menus.at("menu") == 0
    for _ in range(14):
        rig.turn("month", 1, steps=5)
    assert rig.ctl.menus.at("menu") == len(NAV_ROWS) - 1  # BACK, with no wrap to the top
    posted = len(rig.renderer.posts)
    rig.turn("month", 1)
    assert rig.ctl.menus.at("menu") == len(NAV_ROWS) - 1 and len(rig.renderer.posts) == posted


def test_nav__muted_and_searching_rows_are_stepped_over_and_the_highlight_stays_when_none_is_left():
    rows = [nav_screens.RowView("A"), nav_screens.RowView("B", kind="muted"),
            nav_screens.RowView("C", kind="searching"), nav_screens.RowView("D"),
            nav_screens.RowView("E", kind="muted"), nav_screens.RowView("F", kind="searching")]
    assert nav_menus.next_row(rows, 0, 1) == 3
    assert nav_menus.next_row(rows, 3, -1) == 0
    assert nav_menus.next_row(rows, 3, 1) == 3  # nothing selectable below: it stays
    assert nav_menus.next_row(rows, 0, -1) == 0
    one = MenuRig().dial()
    one.go_to("1969-03-12")  # one tape: TAPES is muted
    one.press("month")
    for _ in range(5):
        one.turn("month", 1)
    assert one.ctl.menus.at("menu") == 5  # TOUR MODE
    one.turn("month", 1)
    assert one.ctl.menus.at("menu") == 7  # VISUALS: TAPES stepped over
    one.turn("month", -1)
    assert one.ctl.menus.at("menu") == 5


@pytest.mark.parametrize("control", ["select", "day", "year"])
def test_nav__select_and_a_press_of_day_or_year_choose_the_row(control):
    rig = nav_open()
    rig.press(control)
    assert rig.ctl.state == "artist"
    rig.press("month")
    nav_to(rig, "VISUALS")
    rig.press(control)
    assert rig.ctl.state == "menu" and rig.ctl.visuals is False  # it chose in place, and the menu stayed


def test_nav__month_goes_back_one_level_and_closes_from_s10_to_the_origin():
    for level in ("artist", "speaker", "confirm"):
        rig = nav_level(level)
        rig.press("month")
        assert rig.ctl.state == "menu"
    for origin, shown in (("dial", nav_anim.Dial), ("playing", nav_anim.Spin), ("paused", nav_anim.Spin)):
        rig = nav_open(origin)
        rig.press("month")
        assert rig.ctl.state == origin and isinstance(rig.last, shown)


def test_nav__stop_closes_from_s10_s11_s16_and_s13_to_the_origin():
    for level in ("artist", "speaker", "confirm"):
        rig = nav_level(level)
        rig.press("stop")
        assert rig.ctl.state == "dial" and isinstance(rig.last, nav_anim.Dial)
    rig = nav_open("playing")
    rig.press("stop")
    assert rig.ctl.state == "playing"
    assert nav_music(rig) == []  # the menu's Stop closes it; it does not stop the music


def test_nav__thirty_seconds_without_input_close_s10_s11_s16_and_s13_and_each_input_restarts_the_count():
    for level in ("menu", "artist", "speaker", "confirm"):
        rig = nav_open() if level == "menu" else nav_level(level)
        rig.after(29.5)
        assert rig.ctl.state == level
        rig.turn("month", 1)
        rig.after(29.5)
        assert rig.ctl.state == level
        rig.after(1)
        assert rig.ctl.state == "dial"
    rig = nav_open()
    nav_to(rig, "INFO")
    rig.press("select")
    assert rig.ctl.state == "info"
    rig.after(59)
    assert rig.ctl.state == "info"  # Info does not close at 30 s
    rig.after(1.5)
    assert rig.ctl.state == "menu"  # but at 60 s, to S10


def test_nav__the_origin_is_drawn_again_from_the_facts_as_they_are_now():
    rig = nav_open("playing")
    rig.press("play_pause")  # paused inside the menu
    rig.press("month")
    assert rig.ctl.state == "paused" and rig.last.state == "pause"
    rig = nav_open("dial")
    rig.go_to("1971-06-01")  # the Dial's date moved under the menu
    rig.press("month")
    assert rig.ctl.state == "dial" and rig.last.show.date[:2] == (6, 1)
    rig = nav_open("ambient")
    rig.press("stop")
    assert rig.ctl.state == "ambient" and isinstance(rig.last, nav_anim.Ambient)
    rig = nav_open("ambient")
    rig.press("play_pause")  # paused inside the menu: the scene does not come back
    rig.press("month")
    assert rig.ctl.state == "paused" and isinstance(rig.last, nav_anim.Spin)


@pytest.mark.parametrize("control", ["select", "play_pause", "ffwd", "rewind", "day"])
def test_nav__holds_do_nothing_in_any_level(control):
    for level in ("menu", "artist", "speaker", "confirm"):
        rig = nav_open() if level == "menu" else nav_level(level)
        posted, row = len(rig.renderer.posts), rig.ctl.menus.at(level)
        rig.commands()
        rig.hold(control)
        rig.hold(control, kind="repeat")
        assert rig.ctl.state == level and len(rig.renderer.posts) == posted
        assert rig.ctl.menus.at(level) == row and nav_music(rig) == []


def test_nav__back_is_the_last_row_and_closes_and_a_stale_token_is_dropped():
    rig = nav_open()
    rows = rig.ctl._level_rows("menu")
    assert [r.text for r in rows] == list(NAV_ROWS) and rows[-1].kind == "back"
    stale = InputEvent("press", "select", rig.clock(), "menu:0")
    rig.ctl.handle(stale)
    assert rig.ctl.state == "menu"
    nav_to(rig, "BACK")
    rig.press("select")
    assert rig.ctl.state == "dial"
    rig.ctl.handle(InputEvent("press", "month", rig.clock(), "menu:1"))  # from a screen that has gone by
    assert rig.ctl.state == "dial"


def test_nav__info_closes_to_s10_on_any_control_and_a_knob_and_the_music_controls_do_nothing_else():
    for control in NAV_CONTROLS:
        rig = nav_open("playing")
        nav_to(rig, "INFO")
        rig.press("select")
        rig.commands()
        rig.press(control)
        assert rig.ctl.state == "menu" and nav_music(rig) == []
    rig = nav_open()
    nav_to(rig, "INFO")
    rig.press("select")
    rig.turn("day", 1)
    assert rig.ctl.state == "menu"


def test_nav__the_tape_list_from_tapes_goes_back_to_s10_and_the_one_from_the_select_hold_closes_as_before():
    rig = nav_open()
    nav_to(rig, "TAPES")
    rig.press("select")
    assert rig.ctl.state == "tapes"
    rig.press("month")
    assert rig.ctl.state == "menu" and rig.ctl.menus.at("menu") == NAV_ROWS.index("TAPES")
    rig.press("select")
    rig.after(30.5)  # the list closes by itself to S10, which then waits its own 30 s
    assert rig.ctl.state == "menu"
    rig.press("select")
    rig.press("stop")
    assert rig.ctl.state == "menu"
    rig = nav_rig("dial")
    rig.hold("select")
    assert rig.ctl.state == "tapes"
    rig.press("month")
    assert rig.ctl.state == "dial"


# --- music: opening, moving in and closing a menu send no player command ---------------------------------------


def test_music__opening_moving_in_going_back_in_and_closing_send_no_player_command():
    for origin in NAV_ORIGINS:
        rig = nav_open(origin)
        rig.turn("month", 1)
        rig.turn("day", 1)
        rig.turn("year", -1)
        for level, row in (("artist", "ARTIST"), ("speaker", "SPEAKER"), ("confirm", "RESTART")):
            nav_to(rig, row)
            rig.press("select")
            assert rig.ctl.state == level
            rig.turn("day", 1)
            rig.press("month")  # back in
            assert rig.ctl.state == "menu"
        rig.press("month")  # closed
        assert rig.ctl.state == origin
        rig.after(10)
        assert nav_music(rig) == []


def test_music__play_pause_in_s10_and_s16_acts_as_on_playing_and_changes_no_screen():
    for level in ("menu", "speaker"):
        rig = nav_open("playing")
        if level == "speaker":
            nav_to(rig, "SPEAKER")
            rig.press("select")
        assert rig.ctl.state == level
        posted, row, shown = len(rig.renderer.posts), rig.ctl.menus.at(level), rig.last
        rig.press("play_pause")
        assert nav_music(rig) == [("pause",)] and rig.ctl.play_state == "pause"
        rig.press("play_pause")
        assert nav_music(rig) == [("resume",)] and rig.ctl.play_state == "play"
        assert rig.ctl.state == level and rig.ctl.menus.at(level) == row
        assert len(rig.renderer.posts) == posted and rig.last is shown


def test_music__ffwd_and_rewind_in_s10_skip_as_on_playing_and_keep_the_row():
    rig = nav_open("playing")
    nav_to(rig, "VISUALS")
    posted, shown = len(rig.renderer.posts), rig.last
    rig.press("ffwd")
    rig.after(0.7)
    assert nav_music(rig) == [("jump_to", 1)]
    assert rig.ctl.track == 1
    rig.ctl.call_done("jump_to")  # the player answered, so the next burst may go
    rig.press("rewind")
    rig.after(0.7)
    assert nav_music(rig) == [("jump_to", 0)]
    assert rig.ctl.state == "menu" and rig.ctl.menus.at("menu") == NAV_ROWS.index("VISUALS")
    assert len(rig.renderer.posts) == posted and rig.last is shown


def test_music__a_track_that_ends_in_a_menu_sets_ended_and_the_origin_draws_it_on_close():
    rig = nav_open("playing")
    rig.ctl.on_ended()
    assert rig.ctl.state == "menu" and rig.ctl.play_state == "ended"
    posted = len(rig.renderer.posts)
    rig.ctl.on_ended()
    assert len(rig.renderer.posts) == posted  # the menu is not redrawn over the row the knob is on
    rig.press("month")
    assert rig.ctl.state == "paused" and rig.last.state == "ended"


def test_music__the_menu_stays_silent_through_a_long_stay_and_the_idle_close():
    rig = nav_open("playing")
    rig.run(25)
    assert nav_music(rig) == []
    rig.run(10)  # the 30 s close
    assert rig.ctl.state == "playing" and nav_music(rig) == []


# --- rows: the rows and values of S10 ----------------------------------------------------------------------------


def rows_drawn(rig):
    """The rows of S10 as the controller has them now, as (text, value, kind)."""
    return [(r.text, r.value, r.kind) for r in rig.ctl._level_rows("menu")]


ROWS_TWO = [
    ("ARTIST", "All bands", "item"), ("SPEAKER", "This box", "item"), ("RANDOM SHOW", "Surprise me", "item"),
    ("FAVORITES", "Hold YEAR to save a show", "item"), ("THIS DAY", "May 8: 2 shows", "item"), ("TOUR MODE", "Off: stop at the end", "item"),
    ("TAPES", "2 for Mar 5 1969", "item"), ("VISUALS", "Full-screen art: On", "item"),
    ("VOLUME", "Headphone jack: 100", "item"), ("INFO", "Wi-Fi, IP address, version", "item"), ("WI-FI", "Set up a network", "item"), ("UPDATE", "Get the latest version", "item"),
    ("RESTART", "Restart the Time Machine", "item"), ("SHUT DOWN", "Turn off safely", "item"),
    ("BACK", "Back to the music", "back"),
]


def test_rows__the_eleven_rows_in_order_with_the_values_of_the_design_and_the_screen_draws_them():
    rig = nav_open()
    assert rows_drawn(rig) == ROWS_TWO
    acc = nav_theme.band("GratefulDead")[1]
    expected = [nav_screens.RowView(t, v, k) for t, v, k in ROWS_TWO]
    assert rig.last.draw().tobytes() == nav_screens.main_menu(expected, 0, acc).tobytes()
    rig.press("select")  # ARTIST: the one band the box shows today
    rig.press("month")
    nav_to(rig, "VISUALS")
    rig.press("select")
    assert rows_drawn(rig)[7] == ("VISUALS", "Full-screen art: Off", "item")
    rig.ctl.speaker, rig.ctl.installed, rig.ctl.chosen = "Kitchen", ("GratefulDead", "Phish"), ("Phish",)
    assert rows_drawn(rig)[:2] == [("ARTIST", "Phish", "item"), ("SPEAKER", "Kitchen", "item")]


def test_rows__tapes_counts_the_date_of_the_dial_from_the_dial_and_the_playing_show_from_a_playing_screen():
    rig = nav_rig("playing")  # plays the two-tape date
    rig.press("month")
    assert rows_drawn(rig)[6] == ("TAPES", "2 for Mar 5 1969", "item")
    rig.press("month")
    rig.turn("day", 1)  # the Dial over the show, turned to a date with one tape
    rig.go_to("1969-03-12")
    assert rig.ctl.state == "dial" and rig.ctl.tape.date.isoformat() == MENU_TWO
    rig.press("month")
    assert rig.ctl.menus.origin == "dial"
    assert rows_drawn(rig)[6] == ("TAPES", "Only one for this date", "muted")  # the Dial's date, not the show's


def test_rows__tapes_is_muted_with_one_tape_or_none_and_a_press_on_it_does_nothing():
    assert nav_menus.tapes_value(0, "1969-03-05") == "No show on this date"
    assert nav_menus.tapes_value(1, "1969-03-05") == "Only one for this date"
    assert nav_menus.tapes_value(9, "1977-05-08") == "9 for May 8 1977"
    for count in (0, 1):
        rows = nav_menus.main_rows("All bands", "This box", count, "1977-05-08", True, **NAV_FACTS)
        assert rows[6].kind == "muted" and [r.kind for r in rows].count("muted") == 1
    assert nav_menus.main_rows("All bands", "This box", 2, "1977-05-08", True, **NAV_FACTS)[6].kind == "item"
    rig = MenuRig().dial()
    rig.go_to("1969-03-12")
    rig.press("month")
    rig.ctl.menus.sel["menu"] = 6  # the highlight cannot get here by a knob; a press on it must still do nothing
    posted = len(rig.renderer.posts)
    rig.press("select")
    assert rig.ctl.state == "menu" and len(rig.renderer.posts) == posted
    gap = nav_screens.main_menu([nav_screens.RowView("A", "x"), nav_screens.RowView("B", "y", "muted")], 0,
                                (255, 0, 0))
    lit = nav_screens.main_menu([nav_screens.RowView("A", "x"), nav_screens.RowView("B", "y")], 0, (255, 0, 0))
    assert gap.tobytes() != lit.tobytes()  # the muted row is drawn muted, with no chevron


def test_rows__update_reads_get_the_latest_version_and_the_back_row_says_back_to_the_music():
    rows = nav_menus.main_rows("All bands", "This box", 2, "1977-05-08", False, **NAV_FACTS)
    update = next(r for r in rows if r.text == "UPDATE")
    assert update.value == "Get the latest version" and rows[-1].value == "Back to the music"
    assert next(r for r in rows if r.text == "VISUALS").value == "Full-screen art: Off"
    assert [r.text for r in rows] == list(NAV_ROWS)


# --- options: update_options, save_state and the saved COLLECTIONS ----------------------------------------------

import json
import os
import stat

import pytest

# What an options file looks like on a box: logins in it, with types a rewrite must not change
FILE_OPTIONS = {"MODULE": "livemusic", "COLLECTIONS": "GratefulDead,Phish", "AUTO_UPDATE_ARCHIVE": "true",
                "PLEX_SERVERS": '[{"login": "user-x", "password": "secret-x"}]', "SONOS_SPEAKER": "",
                "volume_step": 5, "lower_case_key": {"nested": [1, 2.5, None, True]}, "UI": "classic"}


@pytest.fixture
def options_file(tmp_path, monkeypatch):
    """An options file under a HOME in tmp_path: the real one is never read."""
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".timemachine_options.txt"
    path.write_text(json.dumps(FILE_OPTIONS, indent=1))
    return path


def update_options():
    from timemachine.ui import optionsfile  # no timemachine import needed, but the package path must resolve

    return optionsfile.update_options


class Recorder:
    """Wraps os.fsync and os.replace: records the order of the calls and whether the temp file existed."""

    def __init__(self, monkeypatch):
        self.events = []
        real_fsync, real_replace = os.fsync, os.replace

        def fsync(fd):
            self.events.append(("fsync", os.fstat(fd).st_size))
            return real_fsync(fd)

        def replace(src, dst):
            self.events.append(("replace", str(src), str(dst)))
            return real_replace(src, dst)

        monkeypatch.setattr(os, "fsync", fsync)
        monkeypatch.setattr(os, "replace", replace)


def test_options__update_keeps_every_other_key_with_its_type_and_order(options_file):
    written = update_options()(options_file, {"SONOS_SPEAKER": "Office", "NEW_KEY": 3})
    expected = {**FILE_OPTIONS, "SONOS_SPEAKER": "Office", "NEW_KEY": 3}
    assert written == expected and json.loads(options_file.read_text()) == expected
    assert options_file.read_text() == json.dumps(expected, indent=1)  # the file's own form
    assert list(expected)[:len(FILE_OPTIONS)] == list(FILE_OPTIONS)
    assert isinstance(json.loads(options_file.read_text())["PLEX_SERVERS"], str)  # a string stays a string


def test_options__temp_file_is_flushed_before_the_rename_in_the_target_folder(options_file, monkeypatch):
    recorder = Recorder(monkeypatch)
    update_options()(options_file, {"UI": "gizz"})
    kinds = [event[0] for event in recorder.events]
    assert kinds == ["fsync", "replace"]  # temp, fsync, replace, in that order
    assert recorder.events[0][1] > 0  # the text was already in the temp file when it was flushed
    _, src, dst = recorder.events[1]
    assert os.path.dirname(src) == os.path.dirname(dst) == str(options_file.parent)
    assert os.path.basename(src).startswith(".options-") and dst == str(options_file.resolve())
    assert list(options_file.parent.glob(".options-*")) == []


def test_options__existing_mode_and_a_symlink_are_kept_and_the_temp_sits_by_the_real_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    real_folder = tmp_path / "elsewhere"
    real_folder.mkdir()
    real = real_folder / "real-options.txt"
    real.write_text(json.dumps(FILE_OPTIONS, indent=1))
    real.chmod(0o640)
    link = tmp_path / ".timemachine_options.txt"
    link.symlink_to(real)
    recorder = Recorder(monkeypatch)
    update_options()(link, {"UI": "gizz"})
    assert link.is_symlink() and json.loads(real.read_text())["UI"] == "gizz"
    assert stat.S_IMODE(os.stat(real).st_mode) == 0o640
    _, src, dst = recorder.events[-1]
    assert os.path.dirname(src) == str(real_folder.resolve()) and dst == str(real.resolve())


def test_options__a_missing_file_starts_empty_and_is_created_private(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    old = os.umask(0)  # a loose umask must not widen the file: it can hold logins
    try:
        path = tmp_path / ".timemachine_options.txt"
        assert update_options()(path, {"UI": "gizz"}) == {"UI": "gizz"}
    finally:
        os.umask(old)
    assert json.loads(path.read_text()) == {"UI": "gizz"}
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert list(tmp_path.glob(".options-*")) == []


@pytest.mark.parametrize("text", ["[1, 2]", '"gizz"', "3", "null", "not json {", ""])
def test_options__a_file_that_is_not_an_object_raises_and_writes_nothing(options_file, text):
    options_file.write_text(text)
    with pytest.raises(ValueError):
        update_options()(options_file, {"UI": "gizz"})
    assert options_file.read_text() == text
    assert list(options_file.parent.glob(".options-*")) == []


@pytest.mark.parametrize("failing", ["fsync", "replace"])
def test_options__the_temp_file_is_removed_when_the_write_fails_and_the_old_file_stays(options_file, monkeypatch, failing):
    before = options_file.read_bytes()

    def boom(*args):
        raise OSError("disk full")

    monkeypatch.setattr(os, failing, boom)
    with pytest.raises(OSError):
        update_options()(options_file, {"UI": "gizz"})
    assert options_file.read_bytes() == before
    assert list(options_file.parent.glob(".options-*")) == []


def test_options__collections_is_written_as_a_comma_string_and_config_re_exports_the_helper(options_file):
    from timemachine import config  # config before utils, as everywhere

    assert config.update_options is update_options()
    bands = ["GratefulDead", "Phish"]
    saved = update_options()(options_file, {"COLLECTIONS": ",".join(bands)})  # the app joins before it writes
    assert json.loads(options_file.read_text())["COLLECTIONS"] == "GratefulDead,Phish"
    assert isinstance(saved["COLLECTIONS"], str) and saved["PLEX_SERVERS"] == FILE_OPTIONS["PLEX_SERVERS"]


def saved_state(tmp_path):
    from timemachine.ui import adapters

    return adapters, tmp_path / "etree_state.json", {"PLAY_STATE": 4, "DATE": "1977-05-08", "TRACK_NUM": 3}


def test_options__save_state_writes_a_temp_file_in_the_folder_flushes_it_then_renames(tmp_path, monkeypatch):
    adapters, path, current = saved_state(tmp_path)
    path.write_text('{"old": true}')
    recorder = Recorder(monkeypatch)
    adapters.save_state(current, object(), 100.0, str(path))
    assert [event[0] for event in recorder.events] == ["fsync", "replace"]
    _, src, dst = recorder.events[1]
    assert os.path.dirname(src) == str(tmp_path) and dst == str(path)
    assert json.loads(path.read_text()) == current and path.read_text() == json.dumps(current, indent=1)
    assert [p.name for p in tmp_path.iterdir()] == [path.name]  # no temp left


def test_options__save_state_failure_keeps_the_old_file_and_a_missing_folder_still_raises(tmp_path, monkeypatch):
    adapters, path, current = saved_state(tmp_path)
    path.write_text('{"old": true}')
    monkeypatch.setattr(os, "replace", lambda *args: (_ for _ in ()).throw(OSError("full")))
    with pytest.raises(OSError):
        adapters.save_state(current, object(), 100.0, str(path))
    assert path.read_text() == '{"old": true}' and [p.name for p in tmp_path.iterdir()] == [path.name]
    monkeypatch.undo()
    with pytest.raises(FileNotFoundError):
        adapters.save_state(current, object(), 100.0, str(tmp_path / "no_such_folder" / "etree_state.json"))
    assert [p.name for p in tmp_path.iterdir()] == [path.name]


# --- default: which UI runs when the key is missing or wrong ---------------------------------------------------


def pick_ui(optd):
    from timemachine import config  # imported here and first, as config must come before utils

    return config.pick_ui(optd)


def test_default__no_ui_key_runs_gizz_with_no_warning():
    assert pick_ui({"MODULE": "livemusic"}) == ("ui", None)
    assert pick_ui({"MODULE": "livemusic", "UI": "gizz"}) == ("ui", None)


def test_default__classic_in_the_file_stays_classic_with_no_warning():
    assert pick_ui({"MODULE": "livemusic", "UI": "classic"}) == ("livemusic", None)


@pytest.mark.parametrize("value", ["Gizz", "GIZZ", "gizzstream", "", None, 3])
def test_default__an_unknown_value_runs_classic_with_a_warning(value):
    module, warning = pick_ui({"MODULE": "livemusic", "UI": value})
    assert module == "livemusic" and warning


def test_default__default_options_say_gizz_and_other_modules_read_no_ui(monkeypatch):
    from timemachine import config

    monkeypatch.setattr(config, "os_version", 11)  # None off the Pi, as test_sonos sets it
    assert config.default_options()["UI"] == "gizz"
    assert pick_ui({"MODULE": "78rpm"}) == ("78rpm", None)


# --- artist: S11, ALL BANDS, the restart ---------------------------------------------------------------------------

import json as ar_json  # noqa: E402

from timemachine import config as ar_config  # noqa: E402

from .ui_fakes import FakeRestart as FakeRestartAr  # noqa: E402

AR_FILE = {"MODULE": "livemusic", "COLLECTIONS": "GratefulDead", "SONOS_SPEAKER": "", "volume_step": 5,
           "PLEX_SERVERS": '[{"login": "user-x"}]'}


def queued(app):
    """What the controller has asked of the workers and nobody has run yet, ui-player's queue then ui-menu's."""
    return [c for c in list(app.work.queue) + list(app.menu_work.queue) if c[0] != "facts"]


def ar_app(tmp_path, monkeypatch, installed=("GratefulDead", "Phish"), chosen=("GratefulDead",), stop_error=None):
    """An App with S10 open on the Dial, an options file under a tmp HOME, and a `log` of save, stop and restart.
    The stop logs the COLLECTIONS the file holds at that moment, so the order of save and stop shows."""
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".timemachine_options.txt"
    path.write_text(ar_json.dumps(AR_FILE))
    monkeypatch.setattr(ar_config, "OPTIONS_PATH", str(path))
    monkeypatch.setitem(ar_config.optd, "COLLECTIONS", list(chosen))
    log = []
    app = th_menu_app(restart=FakeRestartAr(log))
    app.controller.installed, app.controller.chosen = tuple(installed), tuple(chosen)

    def stop():
        log.append(("stop", ar_json.loads(path.read_text())["COLLECTIONS"]))
        if stop_error:
            raise stop_error

    app._adapter = types.SimpleNamespace(stop=stop)
    app._do_save = lambda: log.append(("save", ar_json.loads(path.read_text())["COLLECTIONS"]))
    return app, log, path


def ar_open(app):
    th_goto(app, "ARTIST")
    th_press(app, "select")
    assert app.controller.state == "artist"


def ar_rows(app):
    return [r.text for r in app.controller._level_rows("artist")]


def ar_choose(app, text):
    """Turn the knob to the row `text` of S11 and press Select."""
    for _ in range(8):  # bounded
        at = app.controller.menus.at("artist")
        if ar_rows(app)[at] == text:
            break
        app.handle(th_event(app, "turn", "month", direction=1 if at < ar_rows(app).index(text) else -1, steps=1))
    assert ar_rows(app)[app.controller.menus.at("artist")] == text
    th_press(app, "select")


def test_artist__the_rows_are_all_bands_the_installed_bands_by_name_and_back_and_the_menu_opens_on_the_current(
        tmp_path, monkeypatch):
    app, log, _ = ar_app(tmp_path, monkeypatch, installed=("Phish", "GratefulDead"), chosen=("Phish",))
    ar_open(app)
    assert ar_rows(app) == [nav_menus.ALL_BANDS, "Grateful Dead", "Phish", "BACK"]
    assert app.controller.menus.at("artist") == 2  # the band in use
    assert queued(app) == [] and log == []


def test_artist__the_current_row_closes_the_menu_and_sends_nothing(tmp_path, monkeypatch):
    app, log, _ = ar_app(tmp_path, monkeypatch)
    ar_open(app)
    th_press(app, "select")  # on Grateful Dead, the band in use
    assert app.controller.state == "dial" and queued(app) == []


def test_artist__another_band_saves_the_state_then_the_band_then_stops_then_restarts_in_that_order(
        tmp_path, monkeypatch):
    app, log, path = ar_app(tmp_path, monkeypatch)
    ar_open(app)
    ar_choose(app, "Phish")
    assert app.controller.state == "switching"
    boot = app.renderer.requests()[-1]
    assert isinstance(boot, nav_anim.Boot) and boot.collection == "Phish"  # the switching screen of that band
    assert [c[0] for c in queued(app)] == ["save", "artist"]
    pw_drain(app)
    assert log == [("save", "GratefulDead"), ("stop", "Phish"), ("restart",)]  # the band was saved before the stop
    assert ar_json.loads(path.read_text())["COLLECTIONS"] == "Phish"


def test_artist__no_periodic_save_is_queued_while_the_box_restarts_for_another_band():
    # The player is stopped by the artist item: a save queued after that stop would write track 0 paused.
    rig = pw_playing()
    rig.ctl.installed, rig.ctl.chosen = ("GratefulDead", "Phish"), ("GratefulDead",)
    rig.run(3)
    rig.press("month")
    nav_to(rig, "ARTIST")
    rig.press("select")
    rig.turn("month", 1)
    assert rig.ctl.menus.at("artist") == 2  # Phish
    rig.press("select")
    assert rig.ctl.state == "switching"
    assert [c[0] for c in rig.commands()][-2:] == ["save", "artist"]
    rig.after(2.0)
    rig.after(4.0)
    assert rig.commands() == []  # no save after the band was chosen


def test_artist__every_other_key_of_the_options_file_stays(tmp_path, monkeypatch):
    app, log, path = ar_app(tmp_path, monkeypatch)
    ar_open(app)
    ar_choose(app, "Phish")
    pw_drain(app)
    assert ar_json.loads(path.read_text()) == {**AR_FILE, "COLLECTIONS": "Phish"}


def test_artist__all_bands_saves_every_installed_collection_and_shows_the_neutral_record(tmp_path, monkeypatch):
    app, log, path = ar_app(tmp_path, monkeypatch, installed=("Phish", "GratefulDead"))
    ar_open(app)
    ar_choose(app, nav_menus.ALL_BANDS)
    boot = app.renderer.requests()[-1]
    assert boot == nav_anim.Boot(("ALL", "BANDS"), "Switching bands", "Back in a few seconds") and boot.collection is None
    pw_drain(app)
    assert ar_json.loads(path.read_text())["COLLECTIONS"] == "GratefulDead,Phish"
    assert [entry[0] for entry in log] == ["save", "stop", "restart"]


def test_artist__all_bands_is_the_current_row_when_the_chosen_set_is_the_installed_set(tmp_path, monkeypatch):
    app, log, _ = ar_app(tmp_path, monkeypatch, chosen=("Phish", "GratefulDead"), installed=("GratefulDead", "Phish"))
    ar_open(app)
    assert app.controller.menus.at("artist") == 0
    th_press(app, "select")
    assert app.controller.state == "dial" and queued(app) == [] and log == []


def test_artist__with_one_band_installed_all_bands_is_current_and_the_band_row_is_not(tmp_path, monkeypatch):
    app, log, path = ar_app(tmp_path, monkeypatch, installed=("Phish",), chosen=("Phish",))
    ar_open(app)
    assert ar_rows(app) == [nav_menus.ALL_BANDS, "Phish", "BACK"] and app.controller.menus.at("artist") == 0
    ar_choose(app, "Phish")  # not the current row: it is a switch, to the same single band
    assert app.controller.state == "switching" and [c[0] for c in queued(app)] == ["save", "artist"]


def test_artist__a_part_of_the_installed_bands_has_no_current_row_and_all_bands_can_be_chosen(tmp_path, monkeypatch):
    installed = ("GratefulDead", "Phish", "DeadAndCompany")
    app, log, path = ar_app(tmp_path, monkeypatch, installed=installed, chosen=("GratefulDead", "Phish"))
    assert nav_menus.band_label(installed, ("GratefulDead", "Phish")) == "2 bands"  # the S10 value, kept short
    assert nav_menus.current_band(installed, ("GratefulDead", "Phish")) is None
    assert nav_menus.band_label(installed, installed[::-1]) == nav_menus.ALL_BANDS  # the same set, any order
    ar_open(app)
    assert app.controller.menus.at("artist") == 0  # no row to open on: the first
    ar_choose(app, nav_menus.ALL_BANDS)  # a real choice: it is not the current row
    assert app.controller.state == "switching" and [c[0] for c in queued(app)] == ["save", "artist"]
    pw_drain(app)
    assert ar_json.loads(path.read_text())["COLLECTIONS"] == ",".join(
        nav_menus.installed_names(installed))


def test_artist__only_the_same_set_is_all_bands_a_stray_or_missing_band_is_not():
    # Edges: a chosen band that is not installed does not make a set; a lone installed band is its own row
    # only while it is not the whole installed set.
    installed = ("GratefulDead", "Phish")
    assert nav_menus.current_band(installed, ("GratefulDead", "Phish", "Stray")) is None
    assert nav_menus.current_band(installed, ("Stray",)) == nav_menus.current_band(("Stray", "Phish"), ("Stray",))
    assert nav_menus.current_band(installed, ("Phish",)) == nav_menus.current_band(("Phish", "Other"), ("Phish",))
    assert nav_menus.current_band(("Phish",), ("Phish",)) == nav_menus.ALL_BANDS
    assert nav_menus.band_label(installed, ("GratefulDead", "Phish", "Stray")) == "3 bands"


def test_artist__a_part_of_the_installed_bands_shows_its_count_as_the_artist_value():
    rig = pw_playing()
    rig.ctl.installed, rig.ctl.chosen = ("GratefulDead", "Phish", "DeadAndCompany"), ("GratefulDead", "Phish")
    assert rig.ctl._menu_facts()[0].value == "2 bands"
    rig.ctl.chosen = ("Phish",)
    assert rig.ctl._menu_facts()[0].value == "Phish"


def test_artist__a_stop_that_raises_is_logged_and_the_restart_still_happens(tmp_path, monkeypatch, caplog):
    app, log, path = ar_app(tmp_path, monkeypatch, stop_error=RuntimeError("room Office 10.0.0.9"))
    ar_open(app)
    ar_choose(app, "Phish")
    pw_drain(app)
    assert log[-1] == ("restart",) and ar_json.loads(path.read_text())["COLLECTIONS"] == "Phish"
    assert "RuntimeError" in caplog.text and "Office" not in caplog.text and "10.0.0.9" not in caplog.text


@pytest.mark.parametrize("control", NAV_CONTROLS)
def test_artist__the_controls_do_nothing_while_the_switch_screen_shows(tmp_path, monkeypatch, control):
    app, log, _ = ar_app(tmp_path, monkeypatch)
    ar_open(app)
    ar_choose(app, "Phish")
    before, shown = queued(app), len(app.renderer.requests())
    th_press(app, control)
    app.handle(th_event(app, "turn", control, direction=1, steps=1))
    assert app.controller.state == "switching" and queued(app) == before and len(app.renderer.requests()) == shown


# --- speaker: S16, the switch in process, what fails safe --------------------------------------------------------

# Fixtures of test_sonos (a real SonosPlayer on a fake room with a fake clock), named here so pytest finds them.
from .test_sonos import loaded, make_tape, playing, poll, set_data, world  # noqa: E402,F401


def test_speaker__a_closed_sonos_player_posts_nothing_even_for_a_report_already_queued(playing):
    player = playing.player
    poll(playing, track=1)
    assert playing.positions == [1]  # an open player reports a track change
    player.close()
    assert player._pos_observers == [] and player._play_observers == []
    poll(playing, "PAUSED", track=2)
    assert playing.positions == [1] and playing.plays == []  # nothing after close: the observers are gone
    late = []
    player.property_observer("playlist-pos")(lambda name, value: late.append(value))
    player._outbox.append(("pos", 2))  # a report that was in flight when close ran
    player._deliver()
    assert late == [] and player._outbox == []


import datetime as sp_dt  # noqa: E402
import queue as sp_queue  # noqa: E402

from timemachine import sonos as sp_sonos  # noqa: E402
from timemachine.ui import adapters as sp_adapters  # noqa: E402
from timemachine.ui import states as sp_states  # noqa: E402

from .test_ui_app import FLOW_TITLES as SP_TITLES  # noqa: E402
from .ui_fakes import FakeDiscovery as SpDiscovery  # noqa: E402


class SpMissing(NotImplementedError, AttributeError):
    """What a fake player raises for a call it does not implement: also an AttributeError, so `getattr` defaults work."""


class SpSource:
    """The tape a player is given: a list of titles, the same object whichever player holds it."""

    def __init__(self, titles=SP_TITLES):
        self.titles = tuple(titles)

    def tracks(self):
        return [types.SimpleNamespace(title=t) for t in self.titles]


class SpView(SpSource):
    """What a room keeps of a tape: the titles and the source it unwraps to."""

    def __init__(self, source):
        super().__init__(source.titles)
        self.source = source


class SpJack:
    """The jack player: every call goes to the shared `log` as ("jack", call, ...). Anything else raises."""

    def __init__(self, log, stop_error=None):
        self.log, self.stop_error, self.observers, self.tape = log, stop_error, {}, None
        self.props = {"playlist-pos": 0, "duration": 200.0}

    def insert_tape(self, tape):
        self.log.append(("jack", "insert", tape))
        self.tape = tape
        self.props["playlist-pos"] = 0

    def get_prop(self, name):
        return self.props.get("playlist-pos" if name == "playlist-playing-pos" else name)  # mpv acts at once

    def _set_property(self, name, value):
        self.props[name] = value
        if name == "playlist-pos":
            self.log.append(("jack", "track", value))

    def play(self, wait=True):
        self.log.append(("jack", "play"))

    def pause(self):
        self.log.append(("jack", "pause"))

    def stop(self):
        self.log.append(("jack", "stop"))
        if self.stop_error:
            raise self.stop_error
        self.props["playlist-pos"] = 0

    def seek(self, destination, reference):
        self.log.append(("jack", "seek", destination))

    def set_audio_device(self, device):
        self.log.append(("jack", "audio", device))

    def property_observer(self, name):
        def register(fn):
            self.observers[name] = fn
            return fn

        return register

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise SpMissing(f"SpJack has no {name}")


class SpRoom(sp_sonos.SonosPlayer):
    """A Sonos room player (so the adapter sees a room): every call goes to `log` as (name, call, ...)."""

    def __init__(self, log, name, insert_error=None, stop_error=None):
        self.log, self.room_name, self.insert_error, self.stop_error = log, name, insert_error, stop_error
        self.observers, self._view, self.play_observer = {}, None, None

    @property
    def tape(self):
        return self._view

    def insert_tape(self, tape):
        self.log.append((self.room_name, "insert", tape))
        if self.insert_error:
            raise self.insert_error
        self._view = SpView(tape)
        if "playlist-pos" in self.observers:
            self.observers["playlist-pos"]("playlist-pos", None)  # mpv-style: no position while a tape loads

    def jump_to(self, index):
        self.log.append((self.room_name, "jump_to", index))

    def play(self):
        self.log.append((self.room_name, "play"))

    def pause(self):
        self.log.append((self.room_name, "pause"))

    def stop(self):
        self.log.append((self.room_name, "stop"))
        if self.stop_error:
            raise self.stop_error

    def fseek(self, pos, extra):
        self.log.append((self.room_name, "fseek", pos, extra))

    def close(self):
        self.log.append((self.room_name, "close"))

    def play_state_observer(self, fn):
        self.play_observer = fn

    def property_observer(self, name):
        def register(fn):
            self.observers[name] = fn
            return fn

        return register

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise SpMissing(f"SpRoom has no {name}")


def sp_world(tmp_path, monkeypatch, start="", play=None, make_error=None, jack_stop_error=None, insert_error=None,
             find=None):
    """An App with S10 open, on the jack (`start` ""), or on the room `start`, with two rooms to find. `play` is
    None (nothing loaded) or (play_state, track, position). The options file is under a tmp HOME; `log` has every
    player call in order."""
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".timemachine_options.txt"
    path.write_text(ar_json.dumps({**AR_FILE, "SONOS_SPEAKER": start}))
    monkeypatch.setattr(ar_config, "OPTIONS_PATH", str(path))
    monkeypatch.setitem(ar_config.optd, "SONOS_SPEAKER", start)
    monkeypatch.setitem(ar_config.optd, "PULSEAUDIO_ENABLE", True)
    log, made = [], []
    rooms = {n: SpRoom(log, n, insert_error=insert_error if n == "Kitchen" else None) for n in ("Kitchen", "Den")}
    found = [(n, "spk-" + n) for n in rooms]
    disc = SpDiscovery(rooms=found)

    def make_room(speaker):
        if make_error and speaker == "spk-" + make_error:
            raise make_error_type("no route to 10.0.0.9")
        return rooms[speaker[4:]]

    make_error_type = ConnectionError

    def make_jack():
        made.append(1)
        return SpJack(log, jack_stop_error)

    clock = ThClock()
    app = th_make_app(ThRenderer(), clock, find_rooms=find or disc, make_room=make_room, make_jack=make_jack,
                      sleep=clock.sleep)
    th_open_dial(app)
    source = SpSource()
    if start:
        player, jack = rooms[start], None
        player._view = SpView(source)
    else:
        player = jack = SpJack(log, jack_stop_error)
        jack.tape = source
    app._adapter, app._jack, app._speaker_name = sp_adapters.PlayerAdapter(player), jack, start
    th_app.wire_player(player, app._players_post, bool(start))
    app.controller.on_output(start)
    if play:
        sp_start(app, source, *play)
    log.clear()
    th_press(app, "month")
    assert app.controller.state == "menu"
    return types.SimpleNamespace(app=app, log=log, path=path, rooms=rooms, made=made, disc=disc, source=source,
                                 player=player)


def sp_start(app, source, state, track, pos):
    c = app.controller
    c.model.set_date(sp_dt.date(1977, 5, 8))
    th_press(app, "select")
    c.on_playing(sp_states.Tape("GratefulDead", sp_dt.date(1977, 5, 8), titles=SP_TITLES))
    c.call_done("play")
    c.on_position(pos, 200.0, app.clock(), track)
    if state == "pause":
        th_press(app, "play_pause")
    assert c.state == {"play": "playing", "pause": "paused"}[state]
    app._tape = source
    sp_forget(app)


def sp_forget(app):
    """Drop what the controller asked for and nobody ran."""
    app.tick()
    for q in (app.work, app.menu_work):
        for _ in range(50):  # bounded
            try:
                q.get_nowait()
            except sp_queue.Empty:
                break


def sp_run(app, *names):
    """Run the queued items called `names` as their worker would (others stay queued), then one round of ui-app."""
    for q in (app.work, app.menu_work):
        keep = []
        for _ in range(50):  # bounded
            try:
                item = q.get_nowait()
            except sp_queue.Empty:
                break
            if item[0] in names:
                app.execute(item)
            else:
                keep.append(item)
        for item in keep:
            q.put(item)
    app.tick()


def sp_rows(app):
    return [r.text for r in app.controller._level_rows("speaker")]


def sp_open(w):
    """S16 from S10, with the search run to its end."""
    th_goto(w.app, "SPEAKER")
    th_press(w.app, "select")
    assert w.app.controller.state == "speaker"
    sp_run(w.app, "discover")


def sp_choose(app, text):
    for _ in range(8):  # bounded
        at = app.controller.menus.at("speaker")
        if sp_rows(app)[at] == text:
            break
        app.handle(th_event(app, "turn", "month", direction=1 if at < sp_rows(app).index(text) else -1, steps=1))
    assert sp_rows(app)[app.controller.menus.at("speaker")] == text
    th_press(app, "select")


def sp_go(w, text):
    """From S16: choose the row, let ui-player run the switch, and let ui-app take its answer."""
    sp_choose(w.app, text)
    sp_run(w.app, "switch")


def sp_calls(w, who):
    return [entry[1:] for entry in w.log if entry[0] == who]


def sp_saved(w):
    return ar_json.loads(w.path.read_text())["SONOS_SPEAKER"]


def test_speaker__the_rows_show_looking_while_it_searches_then_the_rooms_and_search_again_or_no_sonos_found(
        tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch)
    th_goto(w.app, "SPEAKER")
    th_press(w.app, "select")
    rows = w.app.controller._level_rows("speaker")
    assert [(r.text, r.kind) for r in rows] == [("THIS BOX", "item"), ("Looking", "searching"), ("BACK", "back")]
    sp_run(w.app, "discover")
    assert sp_rows(w.app) == ["THIS BOX", "Kitchen", "Den", "SEARCH AGAIN", "BACK"]
    assert w.app.controller.menus.at("speaker") == 0  # the output in use
    (tmp_path / "x").mkdir()
    empty = sp_world(tmp_path / "x", monkeypatch, find=SpDiscovery())
    sp_open(empty)
    rows = empty.app.controller._level_rows("speaker")
    assert [(r.text, r.kind) for r in rows] == [("THIS BOX", "item"), ("NO SONOS FOUND", "muted"),
                                                ("SEARCH AGAIN", "item"), ("BACK", "back")]


def test_speaker__rooms_reach_the_screen_as_their_names_are_read_in_that_order(tmp_path, monkeypatch):
    def find(on_found):
        on_found([("Den", "spk-Den")])
        on_found([("Den", "spk-Den"), ("Kitchen", "spk-Kitchen")])
        return [("Den", "spk-Den"), ("Kitchen", "spk-Kitchen")]

    w = sp_world(tmp_path, monkeypatch, find=find)
    th_goto(w.app, "SPEAKER")
    th_press(w.app, "select")
    w.app._do_discover(w.app.controller._search)
    seen = [m[2:] for m in list(w.app.inbox.queue) if m[0] == "rooms"]
    assert seen == [(("Den",), False), (("Den", "Kitchen"), False), (("Den", "Kitchen"), True)]
    w.app.tick()
    assert sp_rows(w.app) == ["THIS BOX", "Den", "Kitchen", "SEARCH AGAIN", "BACK"]


def test_speaker__the_highlight_stays_on_its_row_while_rooms_arrive_and_search_again_is_hidden_until_the_end(
        tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch)
    th_goto(w.app, "SPEAKER")
    th_press(w.app, "select")
    search = w.app.controller._search
    w.app.inbox.put(("rooms", search, ("Den",), False))
    w.app.tick()
    w.app.handle(th_event(w.app, "turn", "month", direction=1, steps=1))
    assert sp_rows(w.app)[w.app.controller.menus.at("speaker")] == "Den" and "SEARCH AGAIN" not in sp_rows(w.app)
    w.app.inbox.put(("rooms", search, ("Kitchen", "Den"), False))  # a row now sits above the highlight
    w.app.tick()
    assert sp_rows(w.app)[w.app.controller.menus.at("speaker")] == "Den"
    w.app.inbox.put(("rooms", search, ("Kitchen", "Den"), True))
    w.app.tick()
    assert sp_rows(w.app)[w.app.controller.menus.at("speaker")] == "Den" and "SEARCH AGAIN" in sp_rows(w.app)


def test_speaker__a_superseded_search_is_dropped_and_search_again_starts_a_new_one(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch)
    sp_open(w)
    first = w.app.controller._search
    sp_choose(w.app, "SEARCH AGAIN")
    assert w.app.controller._search == first + 1 and [c[0] for c in queued(w.app)] == ["discover"]
    assert sp_rows(w.app) == ["THIS BOX", "Looking", "BACK"]  # the rooms of the first search are gone
    w.app.inbox.put(("rooms", first, ("Stale",), True))  # the first search ends late
    w.app.tick()
    assert sp_rows(w.app) == ["THIS BOX", "Looking", "BACK"]
    sp_run(w.app, "discover")
    assert sp_rows(w.app) == ["THIS BOX", "Kitchen", "Den", "SEARCH AGAIN", "BACK"]


def test_speaker__jack_to_a_room_and_back_keeps_the_tape_the_track_and_the_place_and_saves_each_output(
        tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("play", 2, 42.0))
    sp_open(w)
    sp_choose(w.app, "Kitchen")
    assert queued(w.app) == [("switch", "Kitchen", 2, 42.0, "play")]
    sp_run(w.app, "switch")
    assert sp_calls(w, "jack") == [("stop",)]
    assert sp_calls(w, "Kitchen") == [("insert", w.source), ("jump_to", 2), ("play",), ("fseek", 42.0, 0)]
    assert sp_saved(w) == "Kitchen" and w.app.controller.speaker == "Kitchen"
    assert ar_json.loads(w.path.read_text()) == {**AR_FILE, "SONOS_SPEAKER": "Kitchen"}  # every other key stays
    w.log.clear()
    w.app.clock.advance(2.0)
    w.app.tick()
    th_press(w.app, "month")
    sp_open(w)
    sp_go(w, "THIS BOX")
    assert sp_calls(w, "Kitchen") == [("stop",), ("close",)]
    assert sp_calls(w, "jack") == [("insert", w.source), ("track", 2), ("seek", 42.0), ("play",)]
    assert sp_saved(w) == "" and w.app.controller.speaker == "This box"


def test_speaker__a_paused_show_goes_to_a_room_by_play_seek_then_pause(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("pause", 1, 10.0))
    sp_open(w)
    sp_go(w, "Den")
    assert sp_calls(w, "Den") == [("insert", w.source), ("jump_to", 1), ("play",), ("fseek", 10.0, 0), ("pause",)]
    assert sp_calls(w, "jack") == [("stop",)]  # the jack is not asked to play


def test_speaker__the_periodic_save_goes_on_while_the_switch_runs(tmp_path, monkeypatch):
    # The old player is not halted by a change of speaker (the artist and power paths halt it), so the save
    # that falls due while the switch is queued or running is still asked for.
    w = sp_world(tmp_path, monkeypatch, play=("play", 2, 42.0))
    sp_open(w)
    sp_choose(w.app, "Kitchen")
    assert w.app.controller.state == "switching" and queued(w.app) == [("switch", "Kitchen", 2, 42.0, "play")]
    w.app.clock.advance(6.0)  # SAVE_EVERY is 5 s
    w.app.tick()
    assert ("save",) in queued(w.app)


def test_speaker__an_old_player_whose_stop_raises_does_not_stop_the_switch(tmp_path, monkeypatch, caplog):
    w = sp_world(tmp_path, monkeypatch, play=("play", 0, 5.0), jack_stop_error=OSError(5, "room Office 10.0.0.9"))
    sp_open(w)
    sp_go(w, "Kitchen")
    assert sp_saved(w) == "Kitchen" and w.app.controller.state == "notice"
    assert ("play",) in sp_calls(w, "Kitchen") and "OSError" in caplog.text
    assert "Office" not in caplog.text and "10.0.0.9" not in caplog.text


def test_speaker__a_room_that_cannot_be_reached_says_so_saves_nothing_and_the_old_one_plays_on(
        tmp_path, monkeypatch, caplog):
    w = sp_world(tmp_path, monkeypatch, play=("play", 2, 42.0), make_error="Kitchen")
    sp_open(w)
    sp_go(w, "Kitchen")
    assert sp_saved(w) == "" and w.app.controller.speaker == "This box"
    assert sp_calls(w, "jack") == [("stop",), ("track", 2), ("seek", 42.0), ("play",)]  # restored where it was
    assert w.app._adapter.player is w.player and w.app.controller.state == "notice"
    assert "10.0.0.9" not in caplog.text and "ConnectionError" in caplog.text
    w.app.clock.advance(4.0)
    w.app.tick()
    assert w.app.controller.state == "speaker"  # back on S16 to try another row


def test_speaker__a_room_that_fails_to_load_the_show_is_closed_and_the_old_one_plays_on(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("play", 1, 7.0), insert_error=RuntimeError("could not load"))
    sp_open(w)
    sp_go(w, "Kitchen")
    assert sp_saved(w) == "" and ("Kitchen", "close") in w.log
    assert sp_calls(w, "jack")[-3:] == [("track", 1), ("seek", 7.0), ("play",)]


@pytest.mark.parametrize("broken", ["restore", "close_new", "both"])
def test_speaker__a_switch_whose_restore_also_fails_still_answers_and_the_controls_work_again(
        broken, tmp_path, monkeypatch, caplog):
    # Sequence: Den plays; the Kitchen fails to load the show (a failure); then putting Den back raises, and/or the
    # Kitchen cannot be closed. `switched` must still be posted, or the controller stays on "switching".
    w = sp_world(tmp_path, monkeypatch, start="Den", play=("play", 2, 9.0), insert_error=RuntimeError("could not load"))

    def refuse(*args):
        raise RuntimeError("room 10.0.0.9 gone")

    if broken in ("restore", "both"):
        monkeypatch.setattr(w.rooms["Den"], "jump_to", refuse)
    if broken in ("close_new", "both"):
        monkeypatch.setattr(w.rooms["Kitchen"], "close", refuse)
    sp_open(w)
    sp_go(w, "Kitchen")
    assert w.app.controller.state == "notice" and sp_saved(w) == "Den"
    assert w.app._adapter.player is w.player
    assert "10.0.0.9" not in caplog.text
    w.app.clock.advance(4.0)
    w.app.tick()
    assert w.app.controller.state == "speaker"  # the controls answer again


def test_speaker__a_failed_close_of_the_old_room_still_completes_the_switch(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, start="Den", play=("play", 2, 9.0))

    def refuse():
        raise RuntimeError("gone")

    monkeypatch.setattr(w.rooms["Den"], "close", refuse)
    sp_open(w)
    sp_go(w, "Kitchen")
    assert sp_saved(w) == "Kitchen" and w.app._speaker_name == "Kitchen"
    assert w.app.controller.state != "switching"


def test_speaker__one_jack_player_for_the_process_whichever_way_the_box_started(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("play", 1, 3.0))
    first = w.app._jack
    sp_open(w)
    sp_go(w, "Kitchen")
    w.app.clock.advance(2.0)
    w.app.tick()
    th_press(w.app, "month")
    sp_open(w)
    sp_go(w, "THIS BOX")
    assert w.made == [] and w.app._jack is first and w.app._adapter.player is first  # no second jack player
    assert [e for e in w.log if e[:2] == ("jack", "audio")] == []  # the setup of the first one ran at the start
    (tmp_path / "r").mkdir()
    w2 = sp_world(tmp_path / "r", monkeypatch, start="Kitchen", play=("play", 1, 3.0))
    sp_open(w2)
    sp_go(w2, "THIS BOX")
    made_jack = w2.app._jack
    w2.app.clock.advance(2.0)
    w2.app.tick()
    th_press(w2.app, "month")
    sp_open(w2)
    sp_go(w2, "Den")
    w2.app.clock.advance(2.0)
    w2.app.tick()
    th_press(w2.app, "month")
    sp_open(w2)
    sp_go(w2, "THIS BOX")
    assert w2.made == [1] and w2.app._adapter.player is made_jack  # made once, on the first switch to it
    assert [e for e in w2.log if e[:2] == ("jack", "audio")] == [("jack", "audio", "pulse")]  # and set up once


def test_speaker__the_output_in_use_closes_the_menu_and_sends_nothing(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("play", 1, 3.0))
    sp_open(w)
    th_press(w.app, "select")  # on THIS BOX, where the music is
    assert w.app.controller.state == "playing" and queued(w.app) == []


def test_speaker__a_late_report_of_the_old_player_posts_nothing_and_a_none_during_the_swap_is_not_adopted(
        tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("play", 2, 42.0))
    sp_open(w)
    sp_go(w, "Kitchen")
    inbox = [m for m in list(w.app.inbox.queue) if m[0] in ("track", "external_pause")]
    assert inbox == []  # the room's own None while it loaded was dropped
    w.player.observers["playlist-pos"]("playlist-pos", 5)  # the jack, no longer in use
    assert [m for m in list(w.app.inbox.queue) if m[0] == "track"] == []
    w.rooms["Kitchen"].observers["playlist-pos"]("playlist-pos", 3)  # the room in use
    assert [m for m in list(w.app.inbox.queue) if m[0] == "track"] == [("track", 3)]
    w.rooms["Kitchen"].play_observer(False)
    assert ("external_pause", True) in list(w.app.inbox.queue)


def test_speaker__done_shows_the_notice_for_2_s_and_then_the_screen_the_menu_came_from(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch, play=("pause", 1, 3.0))
    sp_open(w)
    sp_go(w, "Kitchen")
    assert w.app.controller.state == "notice"
    w.app.clock.advance(1.9)
    w.app.tick()
    assert w.app.controller.state == "notice"
    w.app.clock.advance(0.2)
    w.app.tick()
    assert w.app.controller.state == "paused"


def test_speaker__with_nothing_loaded_the_output_changes_and_is_saved_without_a_load(tmp_path, monkeypatch):
    w = sp_world(tmp_path, monkeypatch)
    sp_open(w)
    sp_go(w, "Kitchen")
    assert sp_calls(w, "Kitchen") == [] and sp_calls(w, "jack") == [("stop",)]
    assert sp_saved(w) == "Kitchen" and w.app.controller.speaker == "Kitchen" and w.app.controller.state == "notice"


@pytest.mark.parametrize("control", NAV_CONTROLS)
def test_speaker__the_controls_do_nothing_while_the_switch_runs(tmp_path, monkeypatch, control):
    w = sp_world(tmp_path, monkeypatch, play=("play", 1, 3.0))
    sp_open(w)
    sp_choose(w.app, "Kitchen")
    assert w.app.controller.state == "switching"
    before, shown = queued(w.app), len(w.app.renderer.requests())
    th_press(w.app, control)
    w.app.handle(th_event(w.app, "turn", control, direction=1, steps=1))
    assert w.app.controller.state == "switching" and queued(w.app) == before
    assert len(w.app.renderer.requests()) == shown and w.log == []


# --- discovery: find_rooms reports rooms as their names are read --------------------------------------------------

import logging
import threading

from timemachine import sonos

WAIT = 2.0  # a bound for an Event wait, never a sleep: a test that passes does not wait this long


class NamedSpeaker:
    """A speaker whose name is read on demand; `gate` holds the read until the test sets it."""

    def __init__(self, name, gate=None):
        self.name, self.gate = name, gate

    @property
    def player_name(self):
        if self.gate is not None:
            assert self.gate.wait(WAIT), "the name was never released"
        return self.name


def test_discovery__on_found_fires_as_names_are_read_not_at_the_end():
    gate, first, reports = threading.Event(), threading.Event(), []
    speakers = [NamedSpeaker("Kitchen"), NamedSpeaker("Den", gate)]  # Den's name is slow

    def on_found(rooms):
        reports.append([(name, speaker.name) for name, speaker in rooms])
        first.set()

    result = []
    search = threading.Thread(target=lambda: result.append(
        sonos.find_rooms(lambda timeout: speakers, deadline=WAIT, on_found=on_found)))
    search.start()
    try:
        assert first.wait(WAIT)
        assert search.is_alive() and result == []  # find_rooms is still waiting on Den
        assert reports == [[("Kitchen", "Kitchen")]]
    finally:
        gate.set()
        search.join(WAIT)
    assert [name for name, _ in result[0]] == ["Den", "Kitchen"]  # the result is sorted
    assert [[name for name, _ in rooms] for rooms in reports] == [["Kitchen"], ["Kitchen", "Den"]]  # in read order


def test_discovery__no_callback_gives_todays_result_and_a_callback_changes_nothing():
    speakers = [NamedSpeaker("living room"), NamedSpeaker("Bedroom"), NamedSpeaker("Bedroom"), NamedSpeaker("Den")]
    plain = sonos.find_rooms(lambda timeout: speakers, deadline=WAIT)
    seen = []
    with_callback = sonos.find_rooms(lambda timeout: speakers, deadline=WAIT, on_found=seen.append)
    assert [name for name, _ in plain] == ["Bedroom", "Den", "living room"]
    assert with_callback == plain
    assert [len(rooms) for rooms in seen] == [1, 2, 3]  # one report per new name, none for the repeated Bedroom


def test_discovery__a_failing_search_and_a_failing_callback_are_logged_by_type_and_the_search_goes_on(caplog):
    def discover(timeout):
        raise RuntimeError("no route to 10.9.8.7 (Office)")

    with caplog.at_level(logging.INFO, logger=sonos.logger.name):
        assert sonos.find_rooms(discover, deadline=0.1, pause=0.01, on_found=lambda rooms: None) == []

        def on_found(rooms):
            raise ValueError("Office at 10.9.8.7")

        rooms = sonos.find_rooms(lambda timeout: [NamedSpeaker("Office")], deadline=WAIT, on_found=on_found)
    assert [name for name, _ in rooms] == ["Office"]  # the callback's error did not lose the room
    text = caplog.text
    assert "RuntimeError" in text and "ValueError" in text
    assert "10.9.8.7" not in text and "Office at" not in text and "no route" not in text


# --- random_tapes: RANDOM SHOW and TAPES from the menu ------------------------------------------------------------

from timemachine.ui import anim as rt_anim  # noqa: E402

from .test_ui_app import SavedArchive as RtArchive  # noqa: E402
from .test_ui_app import SavedTape as RtTape  # noqa: E402
from .test_ui_app import saved_snapshot as rt_saved_snapshot  # noqa: E402
from .ui_fakes import MENU_DATES as RT_DATES  # noqa: E402

RT_BANDS = ("GratefulDead", "Phish")  # the two tapes of MENU_TWO, by band


def rt_open(origin="dial"):
    rig = MenuRig({"artists_of": lambda iso: RT_BANDS if iso == MENU_TWO else ()}).dial()
    rig.go_to(MENU_TWO)
    if origin == "playing":
        rig.start_show()
    rig.commands()
    rig.press("month")
    assert rig.ctl.state == "menu"
    return rig


def test_random_tapes__random_show_closes_the_menu_and_starts_the_show_of_the_trip():
    rig = rt_open("playing")
    nav_to(rig, "RANDOM SHOW")
    rig.press("select")
    assert rig.ctl.state == "travel"  # the menu is gone: S09 is on the panel
    assert isinstance(rig.last, rt_anim.RandomTrip)
    plays = [c for c in rig.commands() if c[0] == "play"]
    assert len(plays) == 1 and plays[0][1] in RT_DATES and plays[0][2] == 0


def test_random_tapes__tapes_opens_s08_of_the_date_the_menu_is_about():
    for origin in ("dial", "playing"):
        rig = rt_open(origin)
        nav_to(rig, "TAPES")
        rig.press("select")
        assert rig.ctl.state == "tapes" and rig.ctl._tapes.iso == MENU_TWO
        assert rig.last.name == "Tapes"
        rig.press("month")  # Back to S10, the way TAPES was entered
        assert rig.ctl.state == "menu"


def test_random_tapes__a_tape_of_another_band_shows_that_band_on_travel_not_the_playing_one():
    rig = rt_open("playing")
    nav_to(rig, "TAPES")
    rig.press("select")
    rig.turn("month", 1)  # the second tape: the other band's
    rig.press("select")
    assert rig.ctl.state == "travel"
    assert rig.last.show.collection == RT_BANDS[1] != RT_BANDS[0]
    assert ("play", MENU_TWO, 0, 1) in rig.commands()


def test_random_tapes__the_app_keeps_the_band_of_each_tape_row_for_the_controller_and_the_landing():
    archive = RtArchive({MENU_TWO: [RtTape("Grateful Dead", "gd.a"), RtTape("Phish", "ph.b")]})
    app = th_make_app(ThRenderer(), ThClock())
    app._archive = archive
    app._snap = rt_saved_snapshot((MENU_TWO,))
    assert app.artists_of(MENU_TWO) == ()  # not read yet: ui-player is asked, ui-app does not wait
    assert list(app.work.queue) == [("facts", MENU_TWO)]
    app._do_facts(MENU_TWO)
    assert app.artists_of(MENU_TWO) == ("Grateful Dead", "Phish")
    app._warm(MENU_TWO, 0, 1)  # the Landing of the second tape is built for its own band
    assert {key[1] for key in app._holders} == {"Phish"}


# --- visuals: the toggle, its save and the Opening ----------------------------------------------------------------

import json  # noqa: E402
import logging as vi_logging  # noqa: E402

from timemachine.ui import settings as vi_settings  # noqa: E402


def vi_toggle(rig):
    rig.press("month")
    nav_to(rig, "VISUALS")
    rig.press("select")
    rig.press("stop")  # leaves the menu


def vi_openings(rig):
    return [r for r in rig.renderer.requests() if isinstance(r, rt_anim.Opening)]


def test_visuals__off_there_is_no_opening_after_the_delay():
    rig = MenuRig().dial()
    rig.start_show()
    vi_toggle(rig)
    assert ("visuals", False) in rig.commands()
    rig.run(120)  # well past the 45 s delay
    assert rig.ctl.state == "playing" and vi_openings(rig) == []


def test_visuals__on_again_the_opening_comes_after_the_delay():
    rig = MenuRig().dial()
    rig.start_show()
    vi_toggle(rig)
    vi_toggle(rig)
    assert ("visuals", True) in rig.commands()
    rig.run(60)
    assert rig.ctl.state == "ambient" and len(vi_openings(rig)) == 1


def test_visuals__the_choice_is_saved_and_the_other_keys_of_the_file_stay(tmp_path):
    path = tmp_path / "ui.json"
    path.write_text(json.dumps({"visuals": True, "brightness": 0.5, "keep_me": [1, 2], "look": "now"}))
    app = th_make_app(ThRenderer(), ThClock(), settings=vi_settings.load(str(path)), settings_path=str(path))
    app._do_visuals(False)
    saved = json.loads(path.read_text())
    assert saved["visuals"] is False and saved["brightness"] == 0.5 and saved["keep_me"] == [1, 2]
    app._do_visuals(True)
    assert json.loads(path.read_text())["visuals"] is True
    assert vi_settings.load(str(path)).visuals is True  # what the next start reads


def test_visuals__a_save_that_fails_only_logs_the_type_and_the_toggle_still_holds(tmp_path, caplog):
    blocker = tmp_path / "secret-folder-name"
    blocker.write_text("a file where the folder should be")
    app = th_make_app(ThRenderer(), ThClock(), settings_path=str(blocker / "ui.json"))
    with caplog.at_level(vi_logging.WARNING):
        app.execute(("visuals", False))  # raises nothing
    assert app.settings.visuals is False
    text = caplog.text
    assert "NotADirectoryError" in text  # the folder is a file: the log names the type, never the path
    assert "secret-folder-name" not in text and str(tmp_path) not in text


# --- info: S12 and its readers ---------------------------------------------------------------------------------------

import functools as inf_functools  # noqa: E402
import logging as inf_logging  # noqa: E402

from timemachine import updater as up_release  # noqa: E402
from timemachine.ui import adapters as inf_adapters  # noqa: E402
from timemachine.ui import states as inf_states  # noqa: E402

from .ui_fakes import FakeInfoReaders as InfReaders  # noqa: E402


def inf_app(readers=None, limit=5.0):
    """S10 open with the fake readers; `shown` fills with the pairs each S12 picture is drawn from."""
    readers = readers or InfReaders()
    app = th_menu_app(info_readers=readers, info_limit=limit)
    return app, readers


def inf_pairs(app, monkeypatch=None):
    """The pairs of the S12 picture on screen now (drawn from the newest request)."""
    seen = []
    real = inf_states.screens.info
    inf_states.screens.info = lambda pairs: seen.append(list(pairs)) or real(pairs)
    try:
        app.renderer.requests()[-1].draw()
    finally:
        inf_states.screens.info = real
    return dict(seen[-1])


def inf_open(app):
    th_goto(app, "INFO")
    th_press(app, "select")
    assert app.controller.state == "info"


def inf_settle(app, threads, want, rounds=400):
    """Tick (bounded) until the Info picture holds `want` fields answered."""
    for _ in range(rounds):
        app.tick()
        if all(v != "..." for v in inf_pairs(app).values()) and want <= len(inf_pairs(app)):
            return
        time.sleep(0.005)
    raise AssertionError(f"info never settled: {inf_pairs(app)}")


def test_info__it_opens_with_dots_and_each_value_arrives_from_ui_menu():
    app, readers = inf_app()
    inf_open(app)
    assert set(inf_pairs(app).values()) == {"..."}
    threads = th_workers(app)
    try:
        inf_settle(app, threads, 4)
    finally:
        th_end(app, threads)
    assert inf_pairs(app) == {"Wi-Fi": "Test-Net", "IP address": "10.0.0.2",
                              "Version": "gizzstream v0.0 (abc1234)", "MAC address": "02:00:00:00:00:01"}
    assert app.controller.state == "info"


def test_info__a_reader_that_never_answers_never_blocks_ui_app_and_reads_unknown_after_the_limit():
    readers = InfReaders()
    release_it = threading.Event()
    readers.block["mac"] = release_it
    app, _ = inf_app(readers, limit=0.05)
    threads = th_workers(app)
    try:
        inf_open(app)
        started = time.perf_counter()
        app.tick()
        # the tick never waits for a reader: the target is 5 ms, and a reader stuck for the 0.05 s limit or more
        # must not show here, so the bound is loose for a descheduled thread but a real block still fails
        assert time.perf_counter() - started < 0.25
        inf_settle(app, threads, 4)
    finally:
        release_it.set()
        th_end(app, threads)
    assert inf_pairs(app)["MAC address"] == "unknown" and inf_pairs(app)["Wi-Fi"] == "Test-Net"
    assert readers.calls and not any(name == "ui-app" for _, name in readers.calls)


def test_info__a_reader_that_fails_or_answers_nothing_reads_not_connected_or_unknown_and_logs_no_value(caplog):
    readers = InfReaders()
    readers.fail["wifi"] = OSError(5, "secret-net-name")
    readers.fail["ip"] = ValueError("10.9.9.9")
    readers.values["version"] = ""
    app, _ = inf_app(readers)
    threads = th_workers(app)
    with caplog.at_level(inf_logging.DEBUG):
        try:
            inf_open(app)
            inf_settle(app, threads, 4)
        finally:
            th_end(app, threads)
    pairs = inf_pairs(app)
    assert pairs["Wi-Fi"] == "unknown" and pairs["IP address"] == "unknown" and pairs["Version"] == "unknown"
    assert pairs["MAC address"] == "02:00:00:00:00:01"
    assert "secret-net-name" not in caplog.text and "10.9.9.9" not in caplog.text and "OSError" in caplog.text


def test_info__the_readers_say_not_connected_for_wifi_and_time_out_after_5_seconds(tmp_path):
    asked = []

    def no_wifi(args, **kw):
        asked.append((args, kw))
        return types.SimpleNamespace(returncode=1, stdout="")

    readers = inf_adapters.InfoReaders(lambda: " 10.0.0.2 ", run=no_wifi, package=str(tmp_path),
                                       mac_path=str(tmp_path / "mac"))
    assert readers.wifi() == "Not connected" and asked[0][1]["timeout"] == inf_adapters.READ_LIMIT == 5
    assert readers.ip() == "10.0.0.2"
    (tmp_path / ".latest_tag").write_text("v1.2\n")
    (tmp_path / "mac").write_text("02:aa\n")
    assert readers.mac() == "02:aa"
    assert readers.version() == "gizzstream v1.2 (unknown)"  # the fake run has no sha: "unknown" inside the brackets
    (tmp_path / ".latest_tag").write_text("")
    with pytest.raises(ValueError):
        readers.version()


def test_info__any_control_or_60_seconds_close_it_to_s10():
    for control in ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year"):
        app, _ = inf_app()
        inf_open(app)
        th_press(app, control)
        assert app.controller.state == "menu"
    app, _ = inf_app()
    inf_open(app)
    app.clock.advance(59)
    app.tick()
    assert app.controller.state == "info"
    app.clock.advance(2)
    app.tick()
    assert app.controller.state == "menu"


def test_info__a_value_that_arrives_after_it_closed_is_dropped():
    app, _ = inf_app()
    inf_open(app)
    th_press(app, "stop")
    before = len(app.renderer.posts)
    app.controller.on_info("wifi", "late")
    assert app.controller.state == "menu" and len(app.renderer.posts) == before


# --- update: the Update row and its statuses ------------------------------------------------------------------------

import json as up_json  # noqa: E402


class UpSudo:
    """The `run` of follow_update: writes the update record the unit would, or refuses; anything else raises."""

    def __init__(self, data_dir, states=(), code=0):
        self.dir, self.states, self.code, self.calls = data_dir, list(states), code, []

    def __call__(self, args, timeout, **popen):
        self.calls.append((list(args), threading.current_thread().name))
        if self.states:
            (self.dir / "update.json").write_text(up_json.dumps({"state": self.states.pop(0)}))
        return types.SimpleNamespace(returncode=self.code, stderr="")

    def __getattr__(self, name):
        raise NotImplementedError(f"UpSudo has no {name}")


def up_app(tmp_path, states=("offline",), code=0, get_ip=lambda: "10.0.0.2"):
    sudo = UpSudo(tmp_path, states, code)
    app = th_menu_app(get_ip=get_ip, run=lambda *a, **k: (_ for _ in ()).throw(AssertionError("power run")))
    app._follow = inf_functools.partial(up_release.follow_update, run=sudo, data_dir=tmp_path)
    app._sleep = app.clock.sleep  # the injected clock moves instead of waiting
    return app, sudo


def up_open(app):
    th_goto(app, "UPDATE")
    th_press(app, "select")
    assert app.controller.state == "update"


def up_status(app):
    return app.renderer.requests()[-1].status


def up_run(app):
    """Run the queued ui-menu work here, then deliver what it reported."""
    pw_drain(app)
    app.tick()


def test_update__no_network_for_10_seconds_says_no_network_and_never_runs_the_update(tmp_path):
    app, sudo = up_app(tmp_path, get_ip=lambda: "")
    slept = []
    real = app._sleep
    app._sleep = lambda s: (slept.append(s), real(s))[1]
    up_open(app)
    started = app.clock()
    up_run(app)
    assert up_status(app) == "No network" and sudo.calls == []
    assert 10 <= app.clock() - started <= 11 and len(slept) <= 11 and set(slept) == {1.0}


def test_update__an_address_that_appears_within_the_10_seconds_lets_the_update_run(tmp_path):
    answers = iter(["", "", "10.0.0.2"])
    app, sudo = up_app(tmp_path, ("done",), get_ip=lambda: next(answers))
    up_open(app)
    up_run(app)
    assert len(sudo.calls) == 1 and sudo.calls[0][0][:5] == ["sudo", "-n", "systemctl", "start", "--no-block"]


def test_update__the_unit_saying_offline_shows_no_network_and_a_refusal_shows_update_failed(tmp_path):
    app, sudo = up_app(tmp_path, ("offline",))
    up_open(app)
    up_run(app)
    assert up_status(app) == "No network" and len(sudo.calls) == 1
    (tmp_path / "x").mkdir()
    app, sudo = up_app(tmp_path / "x", (), code=1)
    up_open(app)
    up_run(app)
    assert up_status(app) == "Update failed"


def test_update__nothing_runs_on_ui_app(tmp_path):
    seen = []

    def ip():
        seen.append(threading.current_thread().name)
        return "10.0.0.2"

    app, sudo = up_app(tmp_path, ("up_to_date",), get_ip=ip)
    threads = th_workers(app)
    try:
        up_open(app)
        for _ in range(400):
            app.tick()
            if sudo.calls and up_status(app) == "Up to date":
                break
            time.sleep(0.005)
    finally:
        th_end(app, threads)
    assert [name for _, name in sudo.calls] == ["ui-menu"] and "ui-app" not in seen and seen


def test_update__the_controls_do_nothing_while_it_checks_and_any_control_closes_it_after_the_last_text(tmp_path):
    app, sudo = up_app(tmp_path, ("up_to_date",))
    up_open(app)
    assert up_status(app) == "Checking..."
    for control in ("select", "stop", "month", "play_pause"):
        th_press(app, control)
        assert app.controller.state == "update"
    app.handle(th_event(app, "turn", "month", direction=1, steps=1))
    assert app.controller.state == "update"
    app.clock.advance(300)  # neither the menu's 30 s nor Info's 60 s applies here
    app.tick()
    assert app.controller.state == "update"
    up_run(app)
    assert up_status(app) == "Up to date"
    th_press(app, "year")
    assert app.controller.state == "menu"


def test_update__a_final_text_stays_until_a_control_and_the_next_report_after_it_is_dropped(tmp_path):
    app, sudo = up_app(tmp_path, ("failed",))
    up_open(app)
    up_run(app)
    assert up_status(app) == "Update failed"
    app.clock.advance(120)
    app.tick()
    assert app.controller.state == "update" and up_status(app) == "Update failed"
    app.controller.on_update("Up to date", True)  # a second final one must not replace the first
    assert up_status(app) == "Update failed"
    app.handle(th_event(app, "turn", "day", direction=1, steps=1))
    assert app.controller.state == "menu"
    before = len(app.renderer.posts)
    app.controller.on_update("Rolled back", True)
    assert len(app.renderer.posts) == before


def test_update__a_follow_that_gives_up_returns_none_and_shows_update_failed_as_a_final_text(tmp_path):
    (tmp_path / "update.json").write_text(up_json.dumps({"state": "checking"}))  # one already going, never ending
    app, sudo = up_app(tmp_path, ())
    up_open(app)
    up_run(app)
    assert len(sudo.calls) == 1
    assert up_status(app) == "Update failed"
    th_press(app, "select")
    assert app.controller.state == "menu"


def test_update__a_follow_that_raises_shows_update_failed_and_logs_only_the_type(tmp_path, caplog):
    app, sudo = up_app(tmp_path, ())

    def broken(show, clock, sleep):
        raise OSError(13, "10.1.2.3 secret")

    app._follow = broken
    up_open(app)
    with caplog.at_level(inf_logging.DEBUG):
        up_run(app)
    assert up_status(app) == "Update failed" and "10.1.2.3" not in caplog.text and "PermissionError" in caplog.text


def test_update__the_statuses_in_between_keep_the_controls_dead_and_the_record_turning(tmp_path):
    app, sudo = up_app(tmp_path, ())
    up_open(app)
    app.controller.on_update("Updating...", False)
    assert up_status(app) == "Updating..." and app.renderer.requests()[-1].sub == "One moment"
    th_press(app, "select")
    assert app.controller.state == "update"
    app.controller.on_update("Up to date", True)
    assert app.renderer.requests()[-1].sub == "Press any button"


# --- power: Restart and Shut down, S13 -------------------------------------------------------------------------------

import queue as pw_queue  # noqa: E402
import subprocess as pw_subprocess  # noqa: E402

from .ui_fakes import FakeSudo as PwSudo  # noqa: E402

PW_SAVE_HALT = [("save",), ("halt",)]


def pw_confirm(rig, row):
    """From a rig on the Dial or a show: S10, the row, and its confirm level with CANCEL on top."""
    rig.press("month")
    nav_to(rig, row)
    rig.press("select")
    assert rig.ctl.state == "confirm" and rig.ctl.menus.at("confirm") == 0
    return rig


def pw_go(rig, row):
    pw_confirm(rig, row)
    rig.turn("month", 1)  # off CANCEL, onto the row that does it
    rig.press("select")
    assert rig.ctl.state == "power"


def pw_playing():
    rig = MenuRig().dial()
    rig.start_show()
    rig.commands()
    return rig


def test_power__cancel_is_the_default_and_selecting_it_does_nothing_but_go_back():
    for row in ("RESTART", "SHUT DOWN"):
        rig = pw_confirm(MenuRig().dial(), row)
        rig.commands()
        rig.press("select")  # the highlight is on CANCEL
        assert rig.ctl.state == "menu" and rig.commands() == []


@pytest.mark.parametrize("how", ["month", "stop", "idle"])
def test_power__month_stop_and_30_s_cancel_without_a_command(how):
    for row in ("RESTART", "SHUT DOWN"):
        rig = pw_confirm(pw_playing(), row)
        if how == "idle":
            rig.after(31)
        else:
            rig.press(how)
        assert rig.ctl.state in ("menu", "playing")
        assert nav_music(rig) == [] and not any(isinstance(r, rt_anim.ShutDown) for r in rig.renderer.requests())


def test_power__restart_saves_stops_the_player_and_asks_for_the_reboot_in_that_order():
    rig = pw_playing()
    pw_go(rig, "RESTART")
    assert rig.commands() == PW_SAVE_HALT  # the reboot waits until the screen is on the panel
    assert isinstance(rig.last, rt_anim.Boot)
    rig.ctl.on_shown(rig.last)
    rig.after(1.0)
    assert rig.commands() == [("power", "reboot")]


def test_power__shut_down_plays_the_animation_first_and_powers_off_only_when_it_is_over():
    rig = pw_playing()
    pw_go(rig, "SHUT DOWN")
    assert rig.commands() == PW_SAVE_HALT  # no power-off yet
    assert isinstance(rig.last, rt_anim.ShutDown)
    rig.after(2.0)
    assert rig.commands() == []  # the animation is still running
    rig.after(1.0)
    assert rig.commands() == [("power", "poweroff")]
    rig.after(5.0)
    assert nav_music(rig) == []  # once


def test_power__a_refusal_shows_a_notice_stops_the_music_and_leads_back_to_s10_paused():
    rig = pw_playing()
    pw_go(rig, "RESTART")
    rig.commands()
    before = len(rig.renderer.calls)
    rig.ctl.on_power(False, "reboot")
    assert rig.ctl.state == "notice"
    assert rig.ctl.play_state == "stop" and rig.ctl.track == 0
    assert rig.ctl.menus.origin == "paused"  # drawn Paused behind the menu, as Stop leaves it
    assert [name for name, _ in rig.renderer.calls[before:]] == ["wake"]  # the panel may be dark
    rig.after(5.0)
    assert rig.ctl.state == "menu" and isinstance(rig.last, rt_anim.Static) and rig.last.name == "Menu"


@pytest.mark.parametrize("row, what", [("RESTART", "reboot"), ("SHUT DOWN", "poweroff")])
def test_power__no_periodic_save_is_queued_after_the_halt_and_saving_goes_on_after_a_refusal(row, what):
    # The player is stopped at the halt: a save queued after it would write track 0 paused over the good save.
    rig = pw_playing()
    rig.run(3)
    pw_go(rig, row)
    assert rig.commands()[:2] == PW_SAVE_HALT
    rig.after(2.0)  # the periodic save is due (SAVE_EVERY is 5 s), the shutdown animation still runs
    rig.after(4.0)
    assert ("save",) not in rig.commands()
    rig.ctl.on_power(False, what)
    rig.after(6.0)
    assert ("save",) in rig.commands()  # the box is up and playing nothing new: the saving is back


def test_power__an_accepted_command_changes_nothing_on_screen():
    rig = pw_playing()
    pw_go(rig, "SHUT DOWN")
    before = len(rig.renderer.calls)
    rig.ctl.on_power(True, "poweroff")
    assert rig.ctl.state == "power" and len(rig.renderer.calls) == before


def pw_app(code=0, error=None, stop_error=None):
    """An App on the Dial with S10 open; `log` keeps the order of save, stop and the sudo call."""
    log = []
    sudo = PwSudo(code, error, log)
    app = th_menu_app(run=sudo)

    def stop():
        log.append(("stop",))
        if stop_error:
            raise stop_error

    app._adapter = types.SimpleNamespace(stop=stop)
    app._do_save = lambda: log.append(("save",))
    return app, sudo, log


def pw_app_go(app, row):
    th_goto(app, row)
    th_press(app, "select")
    assert app.controller.state == "confirm"
    app.handle(th_event(app, "turn", "month", direction=1, steps=1))
    th_press(app, "select")
    assert app.controller.state == "power"


def pw_drain(app):
    for work in (app.work, app.menu_work):
        for _ in range(20):  # bounded
            try:
                item = work.get_nowait()
            except pw_queue.Empty:
                break
            app.execute(item)


def pw_reboot_due(app):
    """The renderer reports the Restart screen on the panel and its 1 s passes."""
    app.controller.on_shown(app.renderer.requests()[-1])
    app.clock.advance(1.0)
    app.tick()


def test_power__restart_runs_the_exact_argv_after_the_save_and_the_stop():
    app, sudo, log = pw_app()
    pw_app_go(app, "RESTART")
    assert [item for item in app.work.queue if item[0] != "facts"] == PW_SAVE_HALT
    pw_reboot_due(app)
    assert [item for item in app.work.queue if item[0] != "facts"] == PW_SAVE_HALT + [("power", "reboot")]
    pw_drain(app)
    assert log == [("save",), ("stop",), ("run", ["sudo", "-n", "reboot"])]
    assert sudo.argvs == [["sudo", "-n", "reboot"]]


def test_power__shut_down_runs_its_argv_only_after_the_animation_has_ended():
    app, sudo, log = pw_app()
    pw_app_go(app, "SHUT DOWN")
    assert any(isinstance(r, rt_anim.ShutDown) for r in app.renderer.requests())
    pw_drain(app)
    assert log == [("save",), ("stop",)]  # the box is still up while ShutDown plays
    app.clock.advance(2.0)
    app.tick()
    pw_drain(app)
    assert sudo.argvs == []
    app.clock.advance(1.0)
    app.tick()
    pw_drain(app)
    assert log == [("save",), ("stop",), ("run", ["sudo", "-n", "poweroff"])]


def test_power__a_stop_that_raises_is_logged_and_the_argv_still_runs(caplog):
    app, sudo, log = pw_app(stop_error=RuntimeError("sonos at 10.9.8.7 would not stop"))
    pw_app_go(app, "RESTART")
    pw_reboot_due(app)
    with caplog.at_level(vi_logging.WARNING):
        pw_drain(app)
    assert sudo.argvs == [["sudo", "-n", "reboot"]]
    assert "RuntimeError" in caplog.text and "10.9.8.7" not in caplog.text


@pytest.mark.parametrize("failure", [{"code": 1}, {"error": FileNotFoundError("sudo")}])
def test_power__a_refusal_from_sudo_or_a_missing_sudo_reaches_the_screen_as_a_notice(failure, caplog):
    app, sudo, log = pw_app(**failure)
    pw_app_go(app, "RESTART")
    pw_reboot_due(app)
    with caplog.at_level(vi_logging.WARNING):
        pw_drain(app)
        app.tick()
    assert app.controller.state == "notice" and app.controller.play_state == "stop"
    assert ("wake", None) not in app.renderer.calls and any(name == "wake" for name, _ in app.renderer.calls)


def test_power__the_argv_is_a_list_run_without_a_shell_and_with_no_input_or_output(monkeypatch):
    seen = []
    monkeypatch.setattr(th_app.subprocess, "run", lambda argv, **kw: seen.append((argv, kw)) or
                        types.SimpleNamespace(returncode=0))
    for what, argv in th_app.POWER_ARGV.items():
        th_app.run_argv(list(argv))
    assert [a for a, _ in seen] == [["sudo", "-n", "reboot"], ["sudo", "-n", "poweroff"]]
    for _, kw in seen:
        assert not kw.get("shell") and kw["stdin"] == pw_subprocess.DEVNULL and kw["check"] is False


# --- skips: COALESCE, the 4 s window and the shown track ------------------------------------------------------------

from timemachine.ui import states as skip_states  # noqa: E402

from . import test_sonos as skip_ts  # noqa: E402
from .test_sonos import World as SkipWorld  # noqa: E402
from .test_sonos import track_files as skip_track_files  # noqa: E402
from .test_ui_app import FlowRig, LagSpeaker  # noqa: E402

SKIP_TRACKS = 12  # room for ten forward skips from the first track


@pytest.fixture
def lagging_room(make_tape, set_data, monkeypatch):
    """The speaker of a loaded twelve-track show that goes on reporting the old track 3 s after a track seek."""
    monkeypatch.setattr(skip_ts, "Speaker", LagSpeaker)
    world = SkipWorld(make_tape(sum([skip_track_files(f"t{n}", label=None) for n in range(SKIP_TRACKS)], [])))
    world.load()
    world.speaker.forget()
    return world.speaker


class SkipDrive:
    """A Controller on the made-up clock with a room that lags: a `jump_to` returns `jump_s` after it was sent, and
    the room is seeked as it returns, so it shows the new track only 3 s later. As the worker does, the room is read only
    while no call runs, and the track shown is written down after every tick.

    Sequence:  press -> Controller   tick: clock +0.1, step, call_done when due, jump_to -> speaker.seek,
               room read -> on_position(track=...)
    """

    TICK = 0.1

    def __init__(self, room, jump_s, start=0):
        self.rig = FlowRig().start_show(titles=tuple(f"T{n}" for n in range(SKIP_TRACKS)))
        self.ctl, self.room, self.jump_s = self.rig.ctl, room, jump_s
        self.ctl.track = start
        room.settle(start)
        self.done_at, self.sent, self.shown = None, [], [start]

    def tick(self):
        self.rig.after(self.TICK)
        now = self.rig.clock()
        self.room.clock.now = now
        if self.done_at is not None and now >= self.done_at:
            self.done_at = None
            self.room.seek(track=self.sent[-1])  # the room takes the seek as the call ends, then lags
            self.ctl.call_done("jump_to")
        for name, *args in self.ctl.take_commands():
            if name != "jump_to":  # the periodic save
                continue
            self.sent.append(args[0])
            self.done_at = now + self.jump_s
        if self.done_at is None:
            self.room.land()
            self.ctl.on_position(1.0, 200.0, now, track=self.room.track)
        self.shown.append(self.ctl.track)

    def run(self, seconds):
        for _ in range(round(seconds / self.TICK)):
            self.tick()

    def presses(self, control, count, gap):
        """`count` presses `gap` apart, then ten seconds for every jump and the 4 s window to end."""
        for _ in range(count):
            self.rig.press(control)
            self.run(gap)
        self.run(10.0)


def never_decreases(shown):
    return all(b >= a for a, b in zip(shown, shown[1:]))


@pytest.mark.parametrize("jump_s", [1.5, 3.5])
def test_skips__ten_ffwd_half_a_second_apart_never_decrease_and_end_ten_on(lagging_room, jump_s):
    drive = SkipDrive(lagging_room, jump_s)
    drive.presses("ffwd", 10, 0.5)
    assert never_decreases(drive.shown) and drive.ctl.track == 10
    assert lagging_room.track == 10 and drive.sent == [10]  # 0.5 s apart is one burst with a 0.6 s coalesce


def test_skips__failed_jump_shows_the_players_track_after_4_s(lagging_room):
    # Sequence: FFwd, jump_to(1) returns but the room never moves (the seek failed). Inside 4 s of the return the
    # press is shown; after it the room's track is, because the newest target is not where the room is.
    drive = SkipDrive(lagging_room, 1.5, start=3)
    drive.rig.press("ffwd")
    lagging_room.seek = lambda position=None, track=None: None  # the jump is sent and does nothing
    drive.run(0.8)
    assert drive.sent == [4] and drive.ctl.track == 4
    drive.run(4.8)  # 5.6 s in: the jump went at 0.6 s and returned at 2.1 s, so the window ends at 6.1 s
    assert drive.ctl.track == 4
    drive.run(1.0)
    assert drive.ctl.track == 3


def test_skips__presses_inside_0_6_s_are_one_burst_and_0_7_s_apart_are_two(lagging_room):
    near = SkipDrive(lagging_room, 0.5)
    near.presses("ffwd", 3, 0.5)
    assert near.sent == [3]
    lagging_room.settle(0)
    far = SkipDrive(lagging_room, 0.5)
    far.presses("ffwd", 3, 0.7)
    assert far.sent == [1, 2, 3]  # each press is its own jump


def test_skips__five_rew_go_back_five(lagging_room):
    drive = SkipDrive(lagging_room, 3.5, start=8)
    drive.presses("rewind", 5, 0.5)
    assert never_increases_from(drive.shown, 8) and drive.ctl.track == 3 and lagging_room.track == 3


def never_increases_from(shown, start):
    return shown[0] == start and all(b <= a for a, b in zip(shown, shown[1:]))


def test_skips__spaced_0_7s_jumps_3_5s(lagging_room):
    # Ten FFwd 0.7 s apart, each longer than the 0.6 s coalesce, and jumps of 3.5 s: a jump is still running
    # when the 3 s check of the one before it falls due, and the room is then on an in-between track.
    drive = SkipDrive(lagging_room, 3.5)
    drive.presses("ffwd", 10, 0.7)
    assert never_decreases(drive.shown), drive.shown
    assert drive.ctl.track == 10 and lagging_room.track == 10


def test_skips__jump_window_is_the_players_trust_window():
    from timemachine import sonos

    assert skip_states.JUMP_WINDOW == sonos.SKIP_TRUST_SECONDS == 4.0
    assert skip_states.COALESCE == 0.6


# --- transitions: pre-built frames, their keys and moments ---------------------------------------------------------

import dataclasses as tr_dc  # noqa: E402
import functools as tr_functools  # noqa: E402

import numpy as tr_np  # noqa: E402
from PIL import Image as TrImage  # noqa: E402

from timemachine.ui import anim as tr_anim  # noqa: E402
from timemachine.ui import display as tr_display  # noqa: E402
from timemachine.ui import prebuild as tr_prebuild  # noqa: E402
from timemachine.ui import screens as tr_screens  # noqa: E402

from . import ui_samples as tr_samples  # noqa: E402

TR_VIEW = tr_samples.GD  # frac 0.3: a view whose bar is not empty
TR_ROTATIONS = (90, 270)


@tr_functools.lru_cache(maxsize=None)
def tr_built(kind, rotation, align=None, view=TR_VIEW):
    """A holder with every frame of `kind` built for `view` by the builder's own steps (no thread); read only."""
    holder = tr_prebuild.Prebuilt(kind, view.collection, view.date, rotation, align)
    builder = tr_prebuild.Builder(rotation)
    builder.queue = None  # nothing here may start the thread
    holder.want_text(view)
    builder._jobs.put(holder)
    while builder.step():
        pass
    return holder


def tr_turns():
    total, turns = 0.0, []
    for k in range(tr_anim.OPENING_FRAMES):
        total += tr_anim.STEP * max(0.0, 1 - k / tr_anim.COAST_FRAMES)
        turns.append(total)
    return turns


def tr_live(kind, i, view, index=0, scene=None):
    """The live picture of frame `i`, from the screens' own functions and the scene the live Opening makes."""
    blank = TrImage.new("RGB", (tr_screens.W, tr_screens.H))
    if kind == "Landing":
        return tr_screens.landing(view, i, (i + 1) * tr_anim.STEP, blank)
    if kind == "Closing":
        return tr_screens.closing(view, i, i * tr_anim.STEP, blank)
    if scene is None:
        scene = tr_screens.scene_for(view)
        scene.frame(0.0)
    return tr_screens.opening(view, i, index * tr_anim.STEP + tr_turns()[i], 0.0, scene)


def tr_check_equal_live(kind, align=None):
    for rotation in TR_ROTATIONS:
        holder = tr_built(kind, rotation, align)
        assert holder.ready and sorted(holder.frames) == list(tr_prebuild.RANGES[kind])
        scene = None
        if kind == "Opening":
            scene = tr_screens.scene_for(TR_VIEW)
            scene.frame(0.0)
        for i in tr_prebuild.RANGES[kind]:
            want = tr_display.pack_panel(tr_live(kind, i, TR_VIEW, holder.angle_index, scene), rotation)
            assert holder.frame(i, TR_VIEW) == want, (kind, rotation, i)


def test_transitions__landing_frames_4_to_15_built_equal_the_live_frames_at_both_rotations():
    tr_check_equal_live("Landing")


def test_transitions__opening_frames_0_to_21_built_equal_the_live_frames_from_two_angles():
    tr_check_equal_live("Opening")
    tr_check_equal_live("Opening", align=7)


def test_transitions__closing_frames_3_to_11_built_equal_the_live_frames_at_both_rotations():
    tr_check_equal_live("Closing")


STALE_VIEWS = {
    "track": {"track": "Fire on the Mountain"},
    "venue": {"venue": "Winterland"},
    "n": {"n": 13},
    "N": {"N": 23},
    "sbd": {"sbd": False},
    "flac": {"flac": True},
    "room": {"room": "Kitchen"},
    "offline": {"offline": True},
}


@pytest.mark.parametrize("kind", ["Landing", "Opening", "Closing"])
def test_transitions__a_text_frame_built_for_other_text_is_drawn_live_and_the_rest_are_pushed(kind):
    holder = tr_built(kind, 90)
    text = list(tr_prebuild.TEXT[kind])
    plain = [i for i in tr_prebuild.RANGES[kind] if i not in text]
    assert text and plain
    for field, change in STALE_VIEWS.items():
        stale = tr_dc.replace(TR_VIEW, **change)
        assert stale != TR_VIEW
        assert all(holder.frame(i, stale) is None for i in text), field
        assert all(holder.frame(i, stale) is not None for i in plain), field
    # The progress is not text: a view that differs in `frac` alone gets every frame.
    assert all(holder.frame(i, tr_dc.replace(TR_VIEW, frac=0.9)) is not None for i in tr_prebuild.RANGES[kind])
    # Through a request: the renderer asks the run, and a stale frame comes without bytes
    request = {"Landing": tr_anim.Landing, "Opening": tr_anim.Opening, "Closing": tr_anim.Closing}[kind]
    stale = tr_dc.replace(TR_VIEW, track="Fire on the Mountain")
    run = request(stale, holder).start({})
    assert run.frame(text[0]).panel is None
    assert request(TR_VIEW, holder).start({}).frame(text[0]).panel == holder.frame(text[0], TR_VIEW)


def tr_unpatched_rows(data, rotation):
    """The landscape array (128, 160) of RGB565 behind a frame's panel bytes."""
    turns = tr_display._turns(rotation)
    return tr_np.rot90(tr_np.frombuffer(data, ">u2").reshape(tr_prebuild.viz.W, tr_prebuild.viz.H), -turns)


@pytest.mark.parametrize("rotation", TR_ROTATIONS)
@pytest.mark.parametrize("frac", [0.0, 0.001, 0.37, 0.999, 1.0, 2.5, -1.0, None])
def test_transitions__rows_125_to_127_are_patched_to_the_progress_and_the_rest_is_untouched(rotation, frac):
    view = tr_dc.replace(TR_VIEW, frac=frac)
    for kind, frames in (("Landing", (12, 15)), ("Opening", (0, 3, 14, 21)), ("Closing", (9, 11))):
        holder = tr_built(kind, rotation)
        scene = None
        if kind == "Opening":
            scene = tr_screens.scene_for(view)
            scene.frame(0.0)
        for i in frames:
            got = holder.frame(i, view)
            want = tr_display.pack_panel(tr_live(kind, i, view, 0, scene), rotation)
            assert got == want, (kind, i, frac)
            built = tr_unpatched_rows(holder.frames[i], rotation)
            assert tr_np.array_equal(tr_unpatched_rows(got, rotation)[:125], built[:125])  # above the bar: as built


def test_transitions__opening_scene_frames_14_to_21_equal_the_live_scene_through_the_request():
    holder = tr_built("Opening", 90)
    built = tr_anim.Opening(TR_VIEW, holder).start({})
    live = tr_anim.Opening(TR_VIEW).start({})  # no holder: the scene and record the renderer makes itself
    assert tr_anim.warmed_scene(TR_VIEW, 0).frame(0.0) is not None
    for i in range(14, 22):
        frame = built.frame(i)
        assert frame.panel is not None, i
        assert frame.panel == tr_display.pack_panel(live.frame(i).image, 90), i


def test_transitions__text_frames_wait_for_a_view_and_a_new_view_builds_only_the_text_frames(monkeypatch):
    holder = tr_prebuild.Prebuilt("Landing", TR_VIEW.collection, TR_VIEW.date, 90)
    builder = tr_prebuild.Builder(90)
    builder._jobs.put(holder)
    while builder.step():
        pass
    assert sorted(holder.frames) == list(tr_prebuild.RECORD["Landing"]) and holder.ready and holder.finished.is_set()
    assert holder.frame(12, TR_VIEW) is None  # no text built: live
    made = []
    real = tr_display.pack_panel
    monkeypatch.setattr(tr_display, "pack_panel", lambda im, rotation: made.append(1) or real(im, rotation))
    builder._jobs.put(holder)
    holder.want_text(TR_VIEW)
    while builder.step():
        pass
    assert len(made) == 4 and sorted(holder.frames) == list(tr_prebuild.RANGES["Landing"])
    assert holder.frame(12, TR_VIEW) is not None
    other = tr_dc.replace(TR_VIEW, track="Fire on the Mountain")
    assert holder.frame(12, other) is None
    del made[:]
    builder._jobs.put(holder)
    while builder.step():  # the same view: nothing to build
        pass
    assert made == []
    holder.want_text(other)
    builder._jobs.put(holder)
    while builder.step():
        pass
    assert len(made) == 4 and holder.frame(12, other) is not None and holder.frame(12, TR_VIEW) is None
    with pytest.raises(ValueError):
        holder.want_text(tr_dc.replace(TR_VIEW, date=(5, 9, 1977)))


def test_transitions__a_text_frame_rebuilt_for_a_new_view_never_shows_old_bytes_under_the_new_key():
    # Sequence: frame 12 stands built for view A; the builder remakes it for B; at the moment its bytes are
    # stored the renderer thread asks for B. The key still says A, so the answer is "draw live", not A's bytes.
    holder = tr_prebuild.Prebuilt("Landing", TR_VIEW.collection, TR_VIEW.date, 90)
    builder = tr_prebuild.Builder(90)
    holder.want_text(TR_VIEW)
    builder._jobs.put(holder)
    while builder.step():
        pass
    other = tr_dc.replace(TR_VIEW, track="Fire on the Mountain")
    asked = []

    class Spying(dict):
        def __setitem__(self, i, data):
            if i == 12:
                asked.append(holder.frame(12, other))  # what a read in between sees
            super().__setitem__(i, data)

    holder.frames = Spying(holder.frames)
    holder.want_text(other)
    builder._jobs.put(holder)
    while builder.step():
        pass
    assert asked == [None]
    assert holder.frame(12, other) is not None and holder.frame(12, TR_VIEW) is None


def test_transitions__a_text_frame_with_bytes_and_no_key_yet_is_drawn_live():
    holder = tr_built("Landing", 90)
    keyless = tr_prebuild.Prebuilt("Landing", TR_VIEW.collection, TR_VIEW.date, 90)
    keyless.frames, keyless._bars = dict(holder.frames), dict(holder._bars)  # the state between the two stores
    assert 12 in keyless.frames and 12 not in keyless.keys
    assert keyless.frame(12, TR_VIEW) is None


import datetime as tr_datetime  # noqa: E402

from timemachine.ui.input import InputEvent as TrEvent  # noqa: E402

from .test_ui_app import pre_app_tape as tr_tape  # noqa: E402
from .test_ui_app import pre_queue_rig as tr_rig  # noqa: E402
from .test_ui_app import pre_queued as tr_queued  # noqa: E402
from .test_ui_app import pre_text_views as tr_text_views  # noqa: E402
from .test_ui_app import select as tr_select  # noqa: E402


def tr_turn_and_settle(app, settle=True):
    """A day knob click on the Dial; with `settle` the venue delay passes, which is when the date has settled."""
    app.handle(TrEvent("turn", "day", app.clock(), app.controller.screen, direction=1, steps=1))
    if settle:
        app.clock.advance(0.3)
        app.tick()


def test_transitions__the_landing_is_queued_when_the_dial_settles_on_a_show_and_select_queues_no_other():
    app, builder = tr_rig()
    tr_turn_and_settle(app, settle=False)
    assert tr_queued(builder) == []  # the knob is still turning: nothing is built for a date that may not stay
    app.clock.advance(0.3)
    app.tick()
    assert tr_queued(builder) == ["Landing"] and builder.views == [None]  # the record frames; no track to draw yet
    iso = app.controller.model.fmtdate()
    day = tr_datetime.date.fromisoformat(iso)
    (holder,) = builder.queued
    assert holder.key == ("Landing", "Grateful Dead", (day.month, day.day, day.year))
    tr_select(app)  # at Select at the latest: the holder is the one the Dial already queued
    assert tr_queued(builder) == ["Landing", "Art pack"] and builder.queued[0] is holder and not holder.cancelled


def test_transitions__a_new_settled_date_drops_the_old_landing_and_leaves_one_landing_holder():
    app, builder = tr_rig()
    tr_turn_and_settle(app)
    (first,) = builder.queued
    app.controller.model.set_date(tr_datetime.date(1972, 5, 8))  # a day knob may find no other show in its month
    tr_turn_and_settle(app)
    second = builder.queued[-1]
    assert second is not first and second.date != first.date
    assert first.cancelled and first.frames == {} and not second.cancelled
    assert [k for k in app._holders if k[0] == "Landing"] == [second.key]


def test_transitions__the_opening_is_queued_at_playing_start_only_while_the_visuals_are_on():
    app, builder = tr_rig()
    tr_select(app)
    assert tr_queued(builder) == ["Landing", "Art pack"]
    app.controller.on_playing(tr_tape())
    assert tr_queued(builder) == ["Landing", "Art pack", "Opening"]  # record and scene frames: no text is asked for
    opening = next(p for p in builder.queued if p.kind == "Opening")
    assert opening.view is None and opening.key[1:] == ("Grateful Dead", (5, 8, 1977))
    off, off_builder = tr_rig(visuals=False)
    tr_select(off)
    off.controller.on_playing(tr_tape())
    assert tr_queued(off_builder) == ["Landing", "Art pack"]  # no Ambient will open, so nothing is built for it


def test_transitions__there_is_one_holder_per_kind_and_a_holder_of_another_show_replaces_it():
    app, builder = tr_rig(ambient_delay_s=10)
    tr_select(app)
    app.controller.on_playing(tr_tape())
    app.clock.advance(10.1)
    app.tick()
    assert app.controller.state == "ambient"
    assert sorted(k[0] for k in app._holders) == ["Closing", "Landing", "Opening"]
    old = dict(app._holders)
    for kind in ("Landing", "Opening", "Closing"):
        app._holder(kind, "Phish", (7, 4, 1999))
    assert sorted(k[0] for k in app._holders) == ["Closing", "Landing", "Opening"]
    assert all(k[1:] == ("Phish", (7, 4, 1999)) for k in app._holders)
    assert all(p.cancelled for p in old.values())


def test_transitions__the_closing_text_is_asked_again_on_a_track_change_in_ambient():
    app, builder = tr_rig(ambient_delay_s=10)
    tr_select(app)
    app.controller.on_playing(tr_tape())
    app.clock.advance(10.1)
    app.tick()
    closing = app._holders[("Closing", "Grateful Dead", (5, 8, 1977))]
    assert [v.track for v in tr_text_views(builder, "Closing")] == ["Scarlet Begonias"]
    app.controller.track = 1  # the player moved on
    app.clock.advance(0.2)
    app.tick()
    assert closing.view.track == "Fire" and app._holders[closing.key] is closing  # same holder, new text


from .test_ui_app import PRE_LIVE as tr_live_view  # noqa: E402
from .test_ui_app import pre_built as tr_pre_built  # noqa: E402
from .test_ui_render import play as tr_play  # noqa: E402
from .test_ui_render import rig as tr_render_rig  # noqa: E402


@pytest.mark.parametrize("tier", [1, 2])  # 15 and 10 frames a second: the spin skips frames
@pytest.mark.parametrize("align", [20, 21])  # one of them is an angle the slow spin never draws
def test_transitions__an_opening_over_a_spin_that_skips_frames_still_starts_on_the_built_angle(
        tier, align, make_panel, fake_clock, monkeypatch):
    # Sequence: Spin runs at a slow tier and skips frames; the Opening built for `align` is posted; the renderer
    # must plan the hand-over from the frame the clock is at, and the record must be at `align` when it starts.
    g = tr_render_rig(make_panel, fake_clock)
    pre = tr_pre_built("Opening", g.disp.rotation, align=align)
    g.r.post(tr_anim.Spin(tr_live_view))
    g.r.step()
    g.r._tiers.index = tier
    tr_play(g, fake_clock, 0.5)
    held, real = [], tr_anim.Opening.start
    monkeypatch.setattr(tr_anim.Opening, "start", lambda self, shared: held.append(shared[tr_anim.ANGLE]) or real(self, shared))
    pushed = []
    real_push = g.disp.push_rotated
    monkeypatch.setattr(g.disp, "push_rotated", lambda panel, *box: pushed.append(panel) or real_push(panel, *box))
    g.r.post(tr_anim.Opening(tr_live_view, pre, align))
    tr_play(g, fake_clock, 4.0)
    assert len(held) == 1
    assert held[0] == pytest.approx(align * tr_anim.STEP, abs=1e-6)
    # The built Opening is used: its frames went out as bytes (the slow tier skips some of them), not drawn again
    assert len([p for p in pushed if p in pre.frames.values()]) >= 5
    assert g.errors == []


# --- demo: the ui_demo numbers -----------------------------------------------------------------------------------------

import re  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402

from timemachine.ui import anim, display as display_mod  # noqa: E402

from .test_ui_render import DEMO, STAT_LINE, load_tool, rig, solid  # noqa: E402


class DemoHolder:
    """What a Prebuilt holder is to the renderer: `frames` it holds and `frame(i, view)`, which gives None (draw live)
    for a frame whose text no longer fits. Six frames held, one of them stale."""

    def __init__(self, stale):
        self.frames = {i: display_mod.pack_panel(solid((i * 20, 40, 90)), 90) for i in range(1, 7)}
        self.stale = stale

    def frame(self, i, view=None):
        return None if i in self.stale or i not in self.frames else self.frames[i]


class DemoScene:
    """An 8-frame request at 20 fps that takes its frames from a holder, as Landing does."""

    name, after = "Demo", None

    def __init__(self, holder):
        self.holder = holder

    def start(self, shared):
        return SimpleNamespace(rate=20.0, length=8, frame=self._frame)

    def _frame(self, i):
        return anim.Frame(lambda: solid((i * 20, 40, 90)), anim.WHOLE, panel=self.holder.frame(i))


def demo_numbers(make_panel, fake_clock):
    """Draw frames 0-3, 6 and 7 of a DemoScene (4 and 5 are late: the clock jumps 0.15 s) and return the renderer's
    numbers for it and the holder. Frame 0 is rows, frame 2 is stale, 7 is not in the holder: 3 of 6 are built."""
    g = rig(make_panel, fake_clock)
    holder = DemoHolder(stale={2})
    g.r.post(DemoScene(holder))
    g.r.step()
    for jump in (0.05, 0.05, 0.05, 0.15, 0.05):
        fake_clock.advance(jump)
        g.r.step()
    return g.r.stats()["animations"]["Demo"], holder


def test_demo__the_line_has_wait_skipped_and_built(make_panel, fake_clock, monkeypatch):
    # Steps: the renderer draws frames 0-3, 6 and 7 of an animation; the line is made from its numbers
    numbers, _ = demo_numbers(make_panel, fake_clock)
    assert numbers["frames"] == 6 and numbers["skipped"] == 2
    assert numbers["wait_worst_ms"] == pytest.approx(150, abs=1) and numbers["wait_avg_ms"] == pytest.approx(70, abs=1)
    demo = load_tool(DEMO, "ui_demo_numbers", monkeypatch)
    line = demo.stat_line("Demo", numbers)
    assert re.fullmatch(STAT_LINE, line), line
    assert "wait 70.0 ms (worst 150.0), skipped 2, built 3/6," in line, line


def test_demo__built_is_what_the_renderer_pushed_from_bytes(make_panel, fake_clock):
    # The holder keeps 6 frames; the renderer draws one stale frame live and the first frame as rows: it says 3
    numbers, holder = demo_numbers(make_panel, fake_clock)
    assert len(holder.frames) == 6 and numbers["built"] == 3
    # A holder with nothing stale and nothing held: not one frame is pushed from bytes
    g = rig(make_panel, fake_clock)
    g.r.post(DemoScene(SimpleNamespace(frames={}, frame=lambda i, view=None: None)))
    for _ in range(8):
        fake_clock.advance(0.05)
        g.r.step()
    assert g.r.stats()["animations"]["Demo"]["built"] == 0


# --- classic: run_month_menu with MenuRun -------------------------------------------------------------------------------

import types  # noqa: E402

from .test_sonos import FakeSpeaker, JackPlayer, MenuRun  # noqa: E402

CLASSIC_ROOM = "Annex"  # names that must never reach a log line of run_month_menu
CLASSIC_NEW_ROOM = "Pantry"
CLASSIC_ERROR_TEXT = f"{CLASSIC_NEW_ROOM} did not answer"


class CallsPlayer(JackPlayer):
    """The jack fake plus the two commands the old menu sent, so a call is recorded and not an AttributeError."""

    def pause(self):
        self.calls.append(("pause",))

    def play(self, wait=True):
        self.calls.append(("play", wait))


def classic_run(selections, player, **kwargs):
    run = MenuRun(selections, player, **kwargs)
    if isinstance(player, JackPlayer):
        player.calls = run.calls
    return run


def classic_stop_raises(run, monkeypatch):
    def stop():
        run.calls.append(("stop",))
        raise RuntimeError(CLASSIC_ERROR_TEXT)

    monkeypatch.setattr(run.player, "stop", stop)


def classic_info_globals(run):
    """What the Info branch reads and draws; MenuRun leaves them out because no old test opened Info."""
    scr = run.space["TMB"].scr
    scr.clear = lambda: None
    scr.smallfont = None
    run.space.update(get_ip=lambda: "0.0.0.0", get_mac_id=lambda: "mac", controls=types.SimpleNamespace(get_version=lambda: "v"))


@pytest.fixture(params=["jack", "sonos"])
def classic_player(request):
    """(player, saved SONOS_SPEAKER): the jack fake, or a real SonosPlayer on a fake room."""
    if request.param == "jack":
        return JackPlayer([]), ""
    return sonos.SonosPlayer(FakeSpeaker(CLASSIC_ROOM), start_poller=False), CLASSIC_ROOM


CLASSIC_EXITS = {
    "cancel": (["Cancel"], {}),
    "info": (["Info"], {}),
    "artist_cancelled": (["Artist", "Cancel"], {"new_collections": None}),
    "speaker_none": (["Speaker", "Cancel"], {"new_speaker": None}),
}


@pytest.mark.parametrize("play_state", [0, 1])
@pytest.mark.parametrize("exit_name", list(CLASSIC_EXITS))
def test_classic__no_pause_or_play_on_open_or_close(exit_name, play_state):
    selections, kwargs = CLASSIC_EXITS[exit_name]
    run = classic_run(selections, CallsPlayer([]), play_state=play_state, **kwargs)
    classic_info_globals(run)
    calls = run.run()
    assert [call for call in calls if call[0] in ("pause", "play", "stop")] == []
    assert not run.space["playstate_event"].is_set()
    assert calls[-2:] == [("restore",), ("refresh",)]


def test_classic__speaker_saves_and_restarts_when_stop_raises(classic_player, monkeypatch):
    player, saved = classic_player
    run = classic_run(["Speaker"], player, optd={"COLLECTIONS": ["Old"], "SONOS_SPEAKER": saved}, new_speaker="Kitchen")
    classic_stop_raises(run, monkeypatch)
    calls = run.run()
    assert [call[0] for call in calls] == ["stop", "save", "show_text", "flush", "execv"]
    assert calls[1] == ("save", {"COLLECTIONS": ["Old"], "SONOS_SPEAKER": "Kitchen"})
    assert calls[-1] == ("execv", "/py", ["/py", "livemusic.py", "-v"])


def test_classic__artist_saves_and_restarts_when_stop_raises(classic_player, monkeypatch):
    player, saved = classic_player
    run = classic_run(
        ["Artist"], player, optd={"COLLECTIONS": ["Old"], "SONOS_SPEAKER": saved}, new_collections=["GratefulDead"]
    )
    classic_stop_raises(run, monkeypatch)
    calls = run.run()
    assert [call[0] for call in calls] == ["stop", "save", "show_text", "flush", "execv"]
    assert calls[1] == ("save", {"COLLECTIONS": ["GratefulDead"], "SONOS_SPEAKER": saved})
    assert calls[2][1] == "Loading\nGrateful Dead"


@pytest.mark.parametrize("branch", ["Speaker", "Artist"])
def test_classic__lines_logged_inside_the_menu_name_no_room(branch, classic_player, monkeypatch, caplog):
    player, saved = classic_player
    run = classic_run(
        [branch], player, optd={"COLLECTIONS": ["Old"], "SONOS_SPEAKER": saved},
        new_speaker=CLASSIC_NEW_ROOM, new_collections=["GratefulDead"],
    )
    classic_stop_raises(run, monkeypatch)
    with caplog.at_level(logging.INFO, logger="livemusic-test"):
        run.run()
    ours = [record for record in caplog.records if record.funcName == "run_month_menu"]
    text = "\n".join(record.getMessage() for record in ours)
    assert any(record.levelno == logging.ERROR for record in ours) and "RuntimeError" in text
    assert len(ours) >= 3
    for secret in (CLASSIC_ROOM, CLASSIC_NEW_ROOM, CLASSIC_ERROR_TEXT, "GratefulDead", "Old"):
        assert secret not in text


@pytest.mark.parametrize("stop_raises", [False, True])
@pytest.mark.parametrize(
    "choice, command, text",
    [("Shutdown", "sudo poweroff", "Shutting down..."), ("Restart", "sudo reboot", "Restarting...")],
)
def test_classic__shutdown_and_restart_stop_after_the_sleep_just_before_the_command(
    choice, command, text, stop_raises, monkeypatch, caplog
):
    run = classic_run([choice], JackPlayer([]))
    free_event = run.space["free_event"]
    held = []  # whether free_event was still taken (clear) at each step: the event loop skips its save then

    def stop():
        run.calls.append(("stop",))
        held.append(not free_event.is_set())
        if stop_raises:
            raise RuntimeError(CLASSIC_ERROR_TEXT)

    def system(line):
        run.calls.append(("system", line))
        held.append(not free_event.is_set())

    monkeypatch.setattr(run.player, "stop", stop)
    run.space["sleep"] = lambda seconds: run.calls.append(("sleep", seconds))
    run.space["os"].system = system
    with caplog.at_level(logging.INFO, logger="livemusic-test"):
        calls = run.run()
    assert calls == [("show_text", text, {"force": True}), ("sleep", 0.5), ("stop",), ("system", command)]
    assert held == [True, True]
    assert free_event.is_set()
    logged = "\n".join(r.getMessage() for r in caplog.records if r.funcName == "run_month_menu")
    assert ("RuntimeError" in logged) == stop_raises
    assert CLASSIC_ERROR_TEXT not in logged


# --- Wi-Fi setup: the menu row, its confirm and the setup screens -------------------------------------

from . import ui_samples as wf_samples  # noqa: E402

WF_NET = "HomeNet"
WF_SSID, WF_MATRIX = wf_samples.SETUP_SSID, wf_samples.SETUP_MATRIX
WF_SAVE_HALT_MENU = [("save",), ("halt",), ("wifi", "menu")]


def wf_boot(status, sub):
    return rt_anim.Boot(("WI-FI", "SETUP"), status, sub)


def wf_same(rig, picture):
    """True when the last post draws exactly `picture`."""
    return isinstance(rig.last, rt_anim.Static) and rig.last.draw().tobytes() == picture.tobytes()


def wf_qr(hint="Press Stop to go back"):
    return nav_screens.setup_qr(WF_MATRIX, hint)


def wf_text(hint="Press Stop to go back"):
    return nav_screens.setup_text(WF_SSID, hint)


def wf_notice(message, hint):
    return nav_screens.notice("WI-FI", message, hint)


def wf_confirm():
    rig = nav_open()
    nav_to(rig, "WI-FI")
    rig.press("select")
    assert rig.ctl.state == "confirm"
    return rig


def wf_menu(with_code=True):
    """Setup started from the menu: the confirm answered, the worker's code on the screen."""
    rig = wf_confirm()
    rig.turn("month", 1)
    rig.press("select")
    assert rig.ctl.state == "setup"
    assert rig.commands() == WF_SAVE_HALT_MENU
    if with_code:
        rig.ctl.on_wifi("setup", WF_SSID, WF_MATRIX, "menu")
    return rig


def wf_boot_rig():
    """A box with no network at start-up whose setup began by itself."""
    rig = MenuRig()
    rig.ctl.on_wifi("setup", WF_SSID, WF_MATRIX, "boot")
    assert rig.ctl.state == "setup"
    return rig


def test_wifi__the_menu_has_the_wifi_row_between_info_and_update_and_a_confirm_for_it():
    rig = wf_confirm()
    assert wf_same(rig, nav_screens.confirm("Wi-Fi", "Set up Wi-Fi?", "Music stops while you set up Wi-Fi",
                                            "Set up", 0, nav_theme.band("GratefulDead")[1]))
    assert rig.commands() == []  # asking is not doing
    rig.press("select")  # CANCEL is on top
    assert rig.ctl.state == "menu" and rig.commands() == []


def test_wifi__yes_saves_halts_asks_the_worker_for_the_menu_setup_and_shows_starting_until_the_code_comes():
    rig = wf_menu(with_code=False)
    assert rig.last == wf_boot("Starting setup", "One moment")
    rig.ctl.on_wifi("setup", WF_SSID, WF_MATRIX, "menu")
    assert wf_same(rig, wf_qr())


def test_wifi__the_code_and_the_name_take_turns_every_six_seconds_until_the_phone_answers():
    rig = wf_menu()
    rig.after(5.9)
    assert wf_same(rig, wf_qr())
    rig.after(0.1)
    assert wf_same(rig, wf_text())
    rig.after(6.0)
    assert wf_same(rig, wf_qr())
    rig.ctl.on_wifi("phone")
    assert rig.last == wf_boot("Pick your Wi-Fi", "on the phone")
    rig.after(30.0)
    assert rig.last == wf_boot("Pick your Wi-Fi", "on the phone")


def test_wifi__the_code_is_drawn_from_the_matrix_it_was_sent_at_three_pixels_a_module():
    rig = wf_menu()
    n = len(WF_MATRIX)
    shown = rig.last.draw()
    side = (n + 8) * nav_screens.QR_SCALE
    left = (shown.width - side) // 2
    assert side == (n + 8) * 3
    for y in range(n):
        for x in range(n):
            px = shown.getpixel((left + (x + 4) * 3 + 1, (y + 4) * 3 + 1))
            assert (px == (0, 0, 0)) == bool(WF_MATRIX[y][x]), (x, y)


def test_wifi__a_matrix_of_another_size_sets_the_size_of_the_picture():
    bigger = tuple(tuple((x + y) % 2 == 0 for x in range(25)) for y in range(25))
    small = tuple(tuple((x * y) % 3 == 0 for x in range(21)) for y in range(21))
    assert nav_screens.setup_qr(bigger).getpixel((80, 0)) == (255, 255, 255)
    left_of = lambda m: (160 - (len(m) + 8) * 3) // 2  # noqa: E731
    assert nav_screens.setup_qr(small).getpixel((left_of(small) - 1, 5)) == (0, 0, 0)
    assert nav_screens.setup_qr(small).getpixel((left_of(small), 5)) == (255, 255, 255)


def test_wifi__stop_on_the_menu_code_leaves_setup_and_the_dial_comes_when_the_worker_says_left():
    rig = wf_menu()
    rig.press("stop")
    assert rig.commands() == [("wifi", "stop")]
    assert rig.last == wf_boot("Reconnecting", "About 30 seconds")
    rig.press("stop")  # a second press does not ask again
    assert rig.commands() == []
    rig.ctl.on_wifi("left")
    assert rig.ctl.state == "dial"


def test_wifi__stop_on_the_code_of_a_box_that_started_by_itself_does_nothing():
    rig = wf_boot_rig()
    assert wf_same(rig, wf_qr(None))
    rig.press("stop")
    assert rig.commands() == [] and wf_same(rig, wf_qr(None))
    rig.ctl.on_wifi("left")  # not a menu setup: ignored
    assert rig.ctl.state == "setup"


def test_wifi__joined_from_the_menu_shows_the_name_for_three_seconds_then_the_dial():
    rig = wf_menu()
    rig.ctl.on_wifi("joining", WF_NET)
    assert rig.last == wf_boot("Joining HomeNet", "About 30 seconds")
    rig.ctl.on_wifi("joined", WF_NET)
    assert rig.last == wf_boot("Joined HomeNet", "")
    rig.after(2.9)
    assert rig.ctl.state == "setup"
    rig.after(0.1)
    assert rig.ctl.state == "dial"


def test_wifi__joined_at_start_up_goes_to_loading_after_three_seconds_even_when_the_address_came_first():
    rig = wf_boot_rig()
    rig.ctl.on_wifi("joining", WF_NET)
    rig.ctl.on_wifi("joined", WF_NET)
    rig.ctl.on_ip("192.168.1.9")
    rig.after(2.9)
    assert rig.ctl.state == "setup"
    rig.after(0.1)
    assert rig.ctl.state == "loading"


def test_wifi__joined_at_start_up_with_the_address_after_the_three_seconds_goes_to_loading_at_once():
    rig = wf_boot_rig()
    rig.ctl.on_wifi("joined", WF_NET)
    rig.after(3.0)
    assert rig.ctl.state == "setup"  # nothing to load yet
    rig.ctl.on_ip("192.168.1.9")
    assert rig.ctl.state == "loading"


def test_wifi__a_cable_at_start_up_leaves_setup_for_loading():
    rig = wf_boot_rig()
    rig.ctl.on_ip("192.168.1.9")
    assert rig.ctl.state == "loading"


def test_wifi__a_failed_join_shows_its_notice_for_four_seconds_then_the_code_again():
    rig = wf_menu()
    rig.ctl.on_wifi("joining", WF_NET)
    rig.ctl.on_wifi("failed", WF_NET)
    notice = wf_notice("Couldn't join HomeNet", "Check the password on your phone")
    assert wf_same(rig, notice)
    rig.after(3.9)
    assert wf_same(rig, notice)
    rig.after(0.1)
    assert rig.ctl.state == "setup" and wf_same(rig, wf_qr())


def test_wifi__trying_and_leaving_have_their_own_words():
    rig = wf_menu()
    rig.ctl.on_wifi("trying")
    assert rig.last == wf_boot("Trying saved Wi-Fi", "About 30 seconds")


def test_wifi__refused_at_start_up_shows_the_install_notice_then_the_slow_boot_screen():
    rig = MenuRig()
    rig.ctl.on_wifi("refused", "boot", "install")
    notice = wf_notice("Couldn't start Wi-Fi setup", "Run install_service.sh once")
    assert wf_same(rig, notice)
    rig.after(3.9)
    assert wf_same(rig, notice)
    rig.after(0.1)
    assert rig.ctl.state == "boot" and rig.ctl._slow
    assert rig.last == rt_anim.Boot(status="Still looking for Wi-Fi", sub="Check that the router is on")


def test_wifi__refused_for_a_cable_from_the_menu_shows_the_cable_notice_then_the_dial_and_a_late_left_is_ignored():
    rig = wf_menu(with_code=False)
    rig.ctl.on_wifi("refused", "menu", "cable")
    notice = wf_notice("Couldn't start Wi-Fi setup", "Unplug the network cable first")
    assert wf_same(rig, notice)
    rig.after(4.0)
    assert rig.ctl.state == "dial"
    rig.ctl.on_wifi("left")
    assert rig.ctl.state == "dial"


def test_wifi__a_left_during_a_refusal_notice_does_not_cut_it_short_and_is_acted_on_when_it_ends():
    rig = wf_menu(with_code=False)
    rig.ctl.on_wifi("refused", "menu", "cable")
    notice = wf_notice("Couldn't start Wi-Fi setup", "Unplug the network cable first")
    rig.after(0.1)
    rig.ctl.on_wifi("left")
    rig.after(3.8)  # 3.9 s in
    assert rig.ctl.state == "notice" and wf_same(rig, notice)
    rig.after(0.1)  # 4.0 s
    assert rig.ctl.state == "dial"


def test_wifi__a_left_during_a_failed_join_notice_ends_at_the_dial_not_at_the_code():
    rig = wf_menu()
    rig.ctl.on_wifi("joining", WF_NET)
    rig.ctl.on_wifi("failed", WF_NET)
    rig.ctl.on_wifi("left")
    rig.after(3.9)
    assert rig.ctl.state == "notice"
    rig.after(0.1)
    assert rig.ctl.state == "dial"


def test_wifi__a_message_that_does_not_fit_the_screen_is_dropped():
    rig = MenuRig().dial()
    for message in (("phone",), ("joining", WF_NET), ("joined", WF_NET), ("failed", WF_NET), ("trying",), ("left",),
                    ("unknown",)):
        rig.ctl.on_wifi(*message)
        assert rig.ctl.state == "dial", message
    assert rig.commands() == []


def test_wifi__a_confirm_for_something_unknown_does_nothing():
    rig = wf_confirm()
    rig.turn("month", 1)  # onto "Set up"
    rig.ctl._confirm = "bogus"
    rig.press("select")
    assert rig.ctl.state == "confirm" and rig.commands() == []


def test_wifi__the_controller_modules_do_not_import_the_wifi_package():
    for name in ("states.py", "menus.py", "screens.py"):
        tree = ast.parse((UI_DIR / name).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("timemachine.wifi"), name
                assert not (node.module == "timemachine" and any(a.name == "wifi" for a in node.names)), name
            elif isinstance(node, ast.Import):
                assert not any(a.name.startswith("timemachine.wifi") for a in node.names), name
