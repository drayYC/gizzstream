"""Tests of the app build: the switch, the controller, the players' skip window, settings, pre-built
transitions, tiers and the import bound.

One section per key of the spec's test table. A test is named `test_<key>__<detail>`, and each test sits
under the header of its own key. The shared fakes are in `test/ui_fakes.py`.
"""
import ast
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "timemachine" / "ui"

# --- switch: pick_ui and tools/ui_switch.py ----------------------------------------------------------------

import importlib.util
import json
import os
import types

SWITCH_TOOL = ROOT / "tools" / "ui_switch.py"
RESTART_ARGV = ["sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]
# What an options file looks like on a box: secrets in it, which the tool must keep and never print
OPTIONS = {"MODULE": "livemusic", "COLLECTIONS": "GratefulDead,Phish",
           "PLEX_SERVERS": "[{'login': 'user-x', 'password': 'secret-x'}]", "SONOS_SPEAKER": "Kitchen"}


def pick_ui(optd):
    from timemachine import config  # imported here and first, as config must come before utils

    return config.pick_ui(optd)


def load_switch(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("ui_switch_under_test", SWITCH_TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RunRecorder:
    """Stands in for subprocess.run: records the call, never starts sudo."""

    def __init__(self, code=0):
        self.code, self.calls = code, []

    def __call__(self, argv, **kwargs):
        self.calls.append((argv, kwargs))
        return types.SimpleNamespace(returncode=self.code)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """HOME in tmp_path with an options file in it: the real file is never read."""
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".timemachine_options.txt"
    path.write_text(json.dumps(OPTIONS, indent=1))
    return path


def test_switch__pick_ui_missing_runs_gizz_and_classic_runs_classic_with_no_warning():
    assert pick_ui({"MODULE": "livemusic"}) == ("ui", None)
    assert pick_ui({"MODULE": "livemusic", "UI": "classic"}) == ("livemusic", None)


def test_switch__pick_ui_gizz_starts_the_new_app():
    assert pick_ui({"MODULE": "livemusic", "UI": "gizz"}) == ("ui", None)


@pytest.mark.parametrize("value", ["Gizz", "GIZZ", "gizzstream", "", None, 3])
def test_switch__pick_ui_anything_else_runs_classic_and_warns(value):
    module, warning = pick_ui({"MODULE": "livemusic", "UI": value})
    assert module == "livemusic" and warning


def test_switch__pick_ui_only_the_livemusic_app_reads_ui():
    assert pick_ui({"MODULE": "78rpm", "UI": "gizz"}) == ("78rpm", None)
    assert pick_ui({"MODULE": "other"}) == ("other", None)  # no UI key to read
    assert pick_ui({"MODULE": "78rpm", "UI": "junk"}) == ("78rpm", None)  # and no warning


def test_switch__default_options_say_gizz(monkeypatch):
    from timemachine import config

    monkeypatch.setattr(config, "os_version", 11)  # None off the Pi, as test_sonos sets it
    assert config.default_options()["UI"] == "gizz"


def test_switch__main_imports_the_new_app_only_inside_main():
    tree = ast.parse((ROOT / "timemachine" / "main.py").read_text())
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any("ui" in ast.dump(n) for n in top)  # a classic box never loads the new screen
    main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
    assert "app" in ast.dump(main) and "pick_ui" in ast.dump(main)


def test_switch__ui_switch_keeps_every_other_key_and_writes_json(home, monkeypatch, capsys):
    tool, run = load_switch(monkeypatch), RunRecorder()
    assert tool.main(["gizz"], run=run) == 0
    written = json.loads(home.read_text())
    assert written == {**OPTIONS, "UI": "gizz"}
    assert home.read_text() == json.dumps({**OPTIONS, "UI": "gizz"}, indent=1)  # the file's own form
    assert list(written)[:-1] == list(OPTIONS)  # order kept
    out = capsys.readouterr()
    assert "classic" not in out.out and "(not set) -> gizz" in out.out
    assert "secret-x" not in out.out + out.err and "user-x" not in out.out + out.err  # only UI is printed
    assert list(home.parent.glob(".options-*")) == []  # no temp file left


def test_switch__ui_switch_changes_an_existing_value_and_prints_both(home, monkeypatch, capsys):
    tool = load_switch(monkeypatch)
    home.write_text(json.dumps({**OPTIONS, "UI": "gizz"}, indent=1))
    assert tool.main(["--no-restart", "classic"], run=RunRecorder()) == 0
    assert json.loads(home.read_text())["UI"] == "classic"
    assert "gizz -> classic" in capsys.readouterr().out


def test_switch__ui_switch_missing_file_becomes_just_the_key(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    tool = load_switch(monkeypatch)
    assert tool.main(["--no-restart", "gizz"], run=RunRecorder()) == 0
    assert json.loads((tmp_path / ".timemachine_options.txt").read_text()) == {"UI": "gizz"}


def test_switch__ui_switch_restart_is_exactly_the_allowed_command_with_no_shell(home, monkeypatch, capsys):
    tool, run = load_switch(monkeypatch), RunRecorder()
    assert tool.main(["gizz"], run=run) == 0
    [(argv, kwargs)] = run.calls
    assert argv == RESTART_ARGV
    assert not kwargs.get("shell") and "shell" not in kwargs
    out = capsys.readouterr().out
    assert "restarted" in out and "not restarted" not in out


def test_switch__ui_switch_no_restart_writes_and_runs_nothing(home, monkeypatch, capsys):
    tool, run = load_switch(monkeypatch), RunRecorder()
    assert tool.main(["--no-restart", "gizz"], run=run) == 0
    assert run.calls == [] and json.loads(home.read_text())["UI"] == "gizz"
    assert "not restarted" in capsys.readouterr().out


def test_switch__ui_switch_refused_restart_exits_1_names_the_installer_and_keeps_the_key(home, monkeypatch, capsys):
    tool = load_switch(monkeypatch)
    assert tool.main(["gizz"], run=RunRecorder(code=1)) == 1
    assert json.loads(home.read_text())["UI"] == "gizz"
    assert "timemachine/bin/trixie/install_service.sh" in capsys.readouterr().err

    def no_sudo(argv, **kwargs):
        raise FileNotFoundError("sudo")

    assert tool.main(["classic"], run=no_sudo) == 1  # no sudo on the box at all
    assert json.loads(home.read_text())["UI"] == "classic"


@pytest.mark.parametrize("argv", [[], ["menu"], ["gizz", "classic"], ["--force", "gizz"]])
def test_switch__ui_switch_bad_argument_exits_2_and_writes_nothing(home, monkeypatch, argv):
    tool, run, before = load_switch(monkeypatch), RunRecorder(), home.read_bytes()
    assert tool.main(argv, run=run) == 2
    assert home.read_bytes() == before and run.calls == []


@pytest.mark.parametrize("text", ["[1, 2]", '"gizz"', "not json {", ""])
def test_switch__ui_switch_file_that_is_not_an_object_exits_2_and_writes_nothing(home, monkeypatch, text, capsys):
    tool, run = load_switch(monkeypatch), RunRecorder()
    home.write_text(text)
    assert tool.main(["gizz"], run=run) == 2
    assert home.read_text() == text and run.calls == []
    assert "gizz" not in capsys.readouterr().out  # said nothing as if it had worked


def test_switch__ui_switch_keeps_the_file_mode_and_a_symlink(home, monkeypatch):
    tool = load_switch(monkeypatch)
    real = home.parent / "real-options.txt"
    home.rename(real)
    home.symlink_to(real)
    real.chmod(0o640)
    assert tool.main(["--no-restart", "gizz"], run=RunRecorder()) == 0
    assert home.is_symlink() and json.loads(real.read_text())["UI"] == "gizz"
    assert os.stat(real).st_mode & 0o777 == 0o640


def test_switch__ui_switch_does_not_import_config():
    tree = ast.parse(SWITCH_TOOL.read_text())
    names = [n for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for n in import_names(node)]
    assert not any(n.split(".")[0] == "timemachine" for n in names)

# --- no_clash: the board without the classic screen, no when_held or when_rotated ---------------------------

SCREEN_DESC = {"upside_down": False, "psychedelic_row": False, "bgr": False}  # complete: no ~/.screen_desc read


@pytest.fixture
def board_parts(tmp_path, monkeypatch):
    """The classic screen and the backlight LED of controls, each recording what is built."""
    from timemachine import controls

    monkeypatch.setenv("HOME", str(tmp_path))
    made = types.SimpleNamespace(screens=[], leds=[])
    real_screen, real_led = controls.screen, controls.LED

    def screen(*args, **kwargs):
        made.screens.append(args)
        return real_screen(*args, **kwargs)

    def led(*args, **kwargs):
        made.leds.append(args)
        return real_led(*args, **kwargs)

    monkeypatch.setattr(controls, "screen", screen)
    monkeypatch.setattr(controls, "LED", led)
    return made


def test_no_clash__without_a_screen_the_board_builds_no_classic_screen_and_no_led(board_parts):
    from timemachine import controls

    tmb = controls.Time_Machine_Board(mdy_bounds=None, screen_desc=SCREEN_DESC, with_screen=False)
    assert board_parts.screens == [] and board_parts.leds == [], "a classic screen or the LED was built"
    assert tmb.scr is None
    # the rest of the board is there for the new input to find
    for name in ("m_button", "d_button", "y_button", "rewind", "ffwd", "play_pause", "select", "stop"):
        assert hasattr(tmb, name)
    assert not hasattr(tmb, "m")  # mdy_bounds=None: the knobs wait for setup_knobs, as in classic


def test_no_clash__the_default_still_builds_the_classic_screen_and_the_led(board_parts):
    from timemachine import controls

    for kwargs in ({}, {"with_screen": True}):
        board_parts.screens.clear(), board_parts.leds.clear()
        tmb = controls.Time_Machine_Board(mdy_bounds=None, screen_desc=SCREEN_DESC, **kwargs)
        assert len(board_parts.screens) == 1 and len(board_parts.leds) == 1
        assert tmb.scr is not None

def test_no_clash__the_app_sets_no_when_held_and_no_when_rotated_on_any_device(tmp_path, monkeypatch):
    from timemachine.ui.input import GpioInput

    from .ui_fakes import FakeClock, make_board

    board = make_board()
    app = make_app(RecordingRenderer(), AppClock())
    gpio = GpioInput(board, app.controller.label_for, lambda: app.controller.screen, clock=FakeClock())
    try:
        devices = [getattr(board, a) for a in ("select", "play_pause", "stop", "ffwd", "rewind", "m_button",
                                                "d_button", "y_button", "m", "d", "y")]
        for device in devices:
            assert getattr(device, "when_held", None) is None and getattr(device, "when_rotated", None) is None
        assert all(callable(d.when_pressed) for d in devices[:8])  # only the input's own handlers are set
    finally:
        gpio.close()


def test_no_clash__one_knob_step_moves_the_dial_one_detent_and_no_more(monkeypatch):
    from timemachine.ui.input import GpioInput

    from .ui_fakes import FakeClock, make_board

    board = make_board()
    app = make_app(RecordingRenderer(), AppClock())
    open_dial(app)
    gpio = GpioInput(board, app.controller.label_for, lambda: app.controller.screen, clock=FakeClock())
    try:
        reference = fl_adapters.DateModel(app._snap)
        reference.set_date(app.controller.model.date)
        reference.turn("m", 1)
        board.m.when_rotated_clockwise()  # one detent of the month knob
        events = []
        while not gpio.events.empty():
            events.append(gpio.events.get_nowait())
        assert [(e.kind, e.control, e.steps) for e in events] == [("turn", "month", 1)]
        app.handle(events[0])
        assert app.controller.model.date == reference.date
    finally:
        gpio.close()


# --- flow: boot, dial, travel, landing, playing, notices of the timers --------------------------------------

import datetime as fl_dt  # noqa: E402

from timemachine import config as fl_config  # noqa: E402,F401  (config before utils)
from timemachine.ui import adapters as fl_adapters  # noqa: E402
from timemachine.ui import anim as fl_anim  # noqa: E402
from timemachine.ui import states as fl_states  # noqa: E402
from timemachine.ui.input import InputEvent  # noqa: E402

from .ui_fakes import AppClock, RecordingRenderer  # noqa: E402

FLOW_DATES = ("1969-03-05", "1969-03-12", "1969-05-20", "1971-06-01", "1972-05-08", "1977-05-08")
FLOW_TITLES = ("One", "Two", "Three", "Four", "Five", "Six")


def flow_snapshot():
    return fl_adapters.Snapshot(
        FLOW_DATES, {d: ("Grateful Dead",) for d in FLOW_DATES}, {d: 1 for d in FLOW_DATES},
        tuple(sorted({int(d[:4]) for d in FLOW_DATES})))


def flow_lookup(iso, shownum):
    return "GratefulDead", f"Venue of {iso}"


class FlowRig:
    """A Controller on the made-up clock and the recording renderer, driven by hand: no thread, no sleep."""

    def __init__(self, settings=None):
        self.clock, self.renderer = AppClock(), RecordingRenderer()
        self.ctl = fl_states.Controller(self.renderer, self.clock, flow_lookup, settings,
                                        today=lambda: fl_dt.date(2026, 5, 8))

    @property
    def last(self):
        return self.renderer.requests()[-1]

    def event(self, kind, control, **kw):
        return InputEvent(kind, control, self.clock(), self.ctl.screen, **kw)

    def press(self, control):
        self.ctl.handle(self.event("press", control))

    def turn(self, control, direction=1, steps=1):
        self.ctl.handle(self.event("turn", control, direction=direction, steps=steps))

    def hold(self, control, kind="hold"):
        self.ctl.handle(self.event(kind, control, label="HOLD"))

    def after(self, seconds):
        self.clock.advance(seconds)
        self.ctl.step()

    def dial(self, saved=None):
        self.ctl.on_ip("192.168.1.9")
        self.ctl.on_loaded(fl_adapters.DateModel(flow_snapshot()), saved)
        return self

    def go_to(self, iso):
        self.ctl.model.set_date(fl_dt.date.fromisoformat(iso))

    def start_show(self, iso="1969-03-05", titles=FLOW_TITLES):
        """Dial the date, press Select, and let the player start: the Playing screen with no call in flight."""
        self.dial() if self.ctl.state == "boot" else None
        self.go_to(iso)
        self.press("select")
        self.ctl.on_playing(fl_states.Tape("GratefulDead", fl_dt.date.fromisoformat(iso), venue="The Hall",
                                           titles=titles, sbd=True))
        self.ctl.call_done("play")
        self.ctl.take_commands()
        self.ctl.on_position(0.0, 200.0, self.clock())
        return self


def test_flow__boot_goes_to_loading_and_then_the_dial_with_nothing_playing():
    rig = FlowRig()
    assert isinstance(rig.last, fl_anim.Boot) and rig.last.status == "Connecting to Wi-Fi"
    rig.ctl.on_ip("192.168.1.9")
    assert rig.last.status == "Loading shows" and rig.last.sub == "Almost there" and rig.ctl.state == "loading"
    rig.ctl.on_loaded(fl_adapters.DateModel(flow_snapshot()))
    assert isinstance(rig.last, fl_anim.Dial) and rig.ctl.state == "dial"
    assert rig.ctl.take_commands() == []  # a Dial that opens never starts a show


def test_flow__the_wifi_text_changes_after_60_s_and_only_once():
    rig = FlowRig()
    rig.after(59)
    assert len(rig.renderer.posts) == 1
    rig.after(1.5)
    assert rig.last.status == "Still looking for Wi-Fi" and rig.last.sub == "Check that the router is on"
    rig.after(10)
    assert len(rig.renderer.posts) == 2


def test_flow__collecting_follows_the_loader_progress_and_the_controls_are_not_wired():
    rig = FlowRig()
    rig.ctl.on_ip("192.168.1.9")
    rig.ctl.on_collecting(("GratefulDead", "Phish"), 1, 40)
    assert rig.last == fl_anim.Collecting(("GratefulDead", "Phish"), 1, 40) and rig.ctl.state == "collecting"
    screen, posts = rig.ctl.screen, len(rig.renderer.posts)
    rig.press("select")
    rig.turn("year")
    rig.ctl.on_collecting(("GratefulDead", "Phish"), 1, 55)
    assert rig.ctl.screen == screen and len(rig.renderer.posts) == posts + 1  # only the progress post
    assert rig.ctl.take_commands() == []


def test_flow__the_dial_opens_on_the_saved_date():
    rig = FlowRig().dial(saved=fl_dt.date(1971, 6, 1))
    assert rig.last.show.date == (6, 1, 1971) and rig.ctl.take_commands() == []


def test_flow__a_detent_is_posted_with_knob_true_and_the_venue_waits_250_ms():
    rig = FlowRig().dial()
    rig.go_to("1969-03-05")
    rig.turn("day")
    request, knob = rig.renderer.posts[-1]
    assert knob is True and request.options["settled"] is False and request.hot == 1
    assert request.show.date == (3, 12, 1969) and request.show.venue == ""
    posts = len(rig.renderer.posts)
    rig.after(0.2)
    assert len(rig.renderer.posts) == posts
    rig.after(0.06)
    request, knob = rig.renderer.posts[-1]
    assert knob is False and request.options["settled"] is True and request.show.venue == "Venue of 1969-03-12"


def test_flow__the_first_run_hint_shows_until_the_first_detent_and_is_then_remembered():
    rig = FlowRig(settings=types.SimpleNamespace(seen_dial_hint=False)).dial()
    assert rig.last.options["hint"] is True
    rig.turn("year")
    assert rig.last.options["hint"] is False and rig.ctl.take_commands() == [("seen_dial_hint",)]
    rig.turn("year")
    assert rig.ctl.take_commands() == []


def test_flow__select_on_a_date_without_a_show_blinks_twice_and_plays_nothing():
    rig = FlowRig().dial()
    assert not rig.ctl.model.tape_available()
    rig.press("select")
    seen = [rig.last.options["flash_off"]]
    for _ in range(3):
        rig.after(0.15)
        seen.append(rig.last.options["flash_off"])
    assert seen == [True, False, True, False] and rig.ctl.state == "dial" and rig.ctl.take_commands() == []


def test_flow__year_press_shows_today_in_history_for_3_s_and_a_second_press_goes_to_the_next_year():
    rig = FlowRig().dial()
    rig.press("year")
    assert rig.last.show.date == (5, 8, 1972) and rig.last.options["top_left"] == "TODAY IN HISTORY"
    rig.press("year")
    assert rig.last.show.date == (5, 8, 1977)
    rig.press("year")
    assert rig.last.show.date == (5, 8, 1972)  # past the last year it wraps
    rig.after(3.1)
    assert rig.last.options["top_left"] is None and rig.last.show.date == (5, 8, 1972)


def test_flow__day_press_only_stages_the_next_show():
    rig = FlowRig().dial()
    rig.go_to("1969-03-05")
    rig.press("day")
    assert rig.last.show.date == (3, 12, 1969) and rig.ctl.state == "dial" and rig.ctl.take_commands() == []


def test_flow__select_travels_lands_on_track_1_and_spins():
    rig = FlowRig().dial()
    rig.go_to("1977-05-08")
    rig.press("select")
    assert isinstance(rig.last, fl_anim.Travel) and rig.last.show.date == (5, 8, 1977)
    assert rig.last.from_year == 1969 and rig.ctl.take_commands() == [("play", "1977-05-08", 0)]
    rig.ctl.on_playing(fl_states.Tape("GratefulDead", fl_dt.date(1977, 5, 8), titles=FLOW_TITLES))
    landing = rig.last
    assert isinstance(landing, fl_anim.Landing) and landing.show.n == 1 and landing.show.track == "One"
    assert rig.ctl.state == "playing"
    rig.ctl.on_position(2.0, 200.0, rig.clock())
    rig.after(1.5)
    assert isinstance(rig.last, fl_anim.Spin) and rig.last.state == "play"


def test_flow__stop_in_travel_cancels_the_load_and_returns_to_the_dial():
    rig = FlowRig().dial()
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.take_commands()
    rig.press("stop")
    assert rig.ctl.state == "dial" and rig.ctl.take_commands() == [("cancel_play",), ("stop",)]
    posts = len(rig.renderer.posts)
    rig.ctl.on_playing(fl_states.Tape("GratefulDead", fl_dt.date(1977, 5, 8), titles=FLOW_TITLES))
    assert len(rig.renderer.posts) == posts and rig.ctl.state == "dial"  # the cancelled show does not come back


def test_flow__60_s_with_no_audio_shows_couldnt_play_and_select_tries_again():
    rig = FlowRig().dial()
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.take_commands()
    rig.after(59)
    assert rig.ctl.state == "travel"
    rig.after(1.5)
    assert rig.ctl.state == "cantplay" and rig.last.name == "CantPlay" and rig.last.draw() is not None
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.ctl.take_commands() == [("play", "1977-05-08", 0)]


def test_flow__a_player_error_in_travel_shows_couldnt_play_at_once():
    rig = FlowRig().dial()
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.on_player_error()
    assert rig.ctl.state == "cantplay"


def test_flow__a_date_knob_in_travel_opens_the_dial_and_the_load_goes_on():
    rig = FlowRig().dial()
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.take_commands()
    rig.turn("year", direction=-1)
    assert rig.ctl.state == "dial" and rig.ctl.take_commands() == []
    rig.ctl.on_playing(fl_states.Tape("GratefulDead", fl_dt.date(1977, 5, 8), titles=FLOW_TITLES))
    assert rig.ctl.state == "dial" and rig.last.options["now_playing"].date == (5, 8, 1977)


def test_flow__30_s_idle_on_the_dial_goes_back_to_the_playing_show_and_nothing_playing_never_times_out():
    rig = FlowRig().start_show("1969-03-05")
    rig.turn("day")
    assert rig.ctl.state == "dial" and rig.last.show.date == (3, 12, 1969)
    rig.after(29)
    assert rig.ctl.state == "dial"
    rig.after(1.5)
    assert rig.ctl.state == "playing" and rig.ctl.model.fmtdate() == "1969-03-05"
    assert isinstance(rig.last, fl_anim.Spin) and rig.last.show.date == (3, 5, 1969)
    idle = FlowRig().dial()
    idle.after(300)
    assert idle.ctl.state == "dial"


def test_flow__select_on_the_playing_date_and_tape_returns_to_playing_without_loading():
    rig = FlowRig().start_show("1969-03-05")
    rig.turn("day")
    rig.turn("day", direction=-1)
    assert rig.ctl.state == "dial" and rig.ctl.model.fmtdate() == "1969-03-05"
    rig.press("select")
    assert rig.ctl.state == "playing" and isinstance(rig.last, fl_anim.Spin) and rig.ctl.take_commands() == []


def test_flow__stop_on_the_dial_stops_the_player_and_stays_on_the_dial():
    rig = FlowRig().start_show("1969-03-05")
    rig.turn("day")
    rig.press("stop")
    assert rig.ctl.state == "dial" and rig.ctl.take_commands() == [("stop",)]
    assert rig.last.options["now_playing"] is None


def test_flow__an_event_of_an_old_screen_is_dropped():
    rig = FlowRig().dial()
    rig.go_to("1977-05-08")
    old = rig.event("press", "select")
    rig.turn("day")  # a detent changes nothing of the token, so make a real change of screen
    rig.press("select")
    rig.ctl.take_commands()
    posts = len(rig.renderer.posts)
    rig.ctl.handle(old)  # made on the Dial, handled in Travel
    assert len(rig.renderer.posts) == posts and rig.ctl.take_commands() == []


def test_flow__offline_after_3_s_without_movement_and_gone_when_it_moves():
    rig = FlowRig().start_show("1969-03-05")
    rig.ctl.on_position(10.0, 200.0, rig.clock())
    for _ in range(3):
        rig.after(1.0)
        rig.ctl.on_position(10.0, 200.0, rig.clock())
    assert not rig.last.show.offline
    rig.after(1.0)
    assert rig.last.show.offline is True
    rig.ctl.on_position(11.0, 200.0, rig.clock())
    rig.after(1.0)
    assert rig.last.show.offline is False


def test_flow__no_offline_while_a_5_s_call_is_in_flight_and_the_count_restarts_when_it_returns():
    rig = FlowRig().start_show("1969-03-05")
    rig.ctl.on_position(10.0, 200.0, rig.clock())
    rig.press("ffwd")
    rig.after(0.7)
    assert rig.ctl.take_commands() == [("jump_to", 1)]
    for _ in range(5):  # the jump takes 5 s and the worker reads nothing meanwhile
        rig.after(1.0)
    assert not rig.last.show.offline
    rig.ctl.call_done("jump_to")
    rig.after(2.5)
    assert not rig.last.show.offline
    rig.after(1.0)
    assert rig.last.show.offline is True


def test_flow__no_offline_while_the_position_cannot_be_read():
    rig = FlowRig().start_show("1969-03-05")
    for _ in range(6):
        rig.after(1.0)
        rig.ctl.on_position(None, None, None)
    assert not rig.last.show.offline

from timemachine.ui import app as app_mod  # noqa: E402
from timemachine.ui import settings as flow_settings  # noqa: E402


class NoBuilder:
    """A Builder that builds nothing: the holders are made, never filled."""

    rotation = 90

    def __init__(self):
        self.queued = []
        self.views = []  # the view each queue call came with, None for a record-only ask

    def queue(self, prebuilt, view=None):
        if view is not None:  # as the real Builder: the view is the one the text frames are built for
            prebuilt.want_text(view)
        self.queued.append(prebuilt)
        self.views.append(view)

    def stop(self, timeout=None):
        pass


def make_app(renderer, clock, builder=None, settings=None, **over):
    """An App on fakes, never started: a test drives `handle` and `tick` by hand."""
    args = dict(board=None, builder=builder or NoBuilder(), get_ip=lambda: "10.0.0.2", load_archive=None,
                make_player=None, record_health=lambda: None, rollback_notice=lambda: False)
    args.update(over)
    app = app_mod.App(renderer, clock, settings or flow_settings.Settings(), **args)
    app._snap = flow_snapshot()
    return app


def open_dial(app):
    app.controller.on_ip("10.0.0.2")
    app.controller.on_loaded(fl_adapters.DateModel(app._snap))


def select(app):
    app.handle(InputEvent("press", "select", app.clock(), app.controller.screen))


def test_flow__a_real_renderer_runs_select_travel_landing_and_then_the_spin(make_panel, fake_clock):
    from .test_ui_render import play as render_play
    from .test_ui_render import rig as render_rig

    g = render_rig(make_panel, fake_clock)
    app = make_app(g.r, fake_clock)
    open_dial(app)
    app.controller.model.set_date(fl_dt.date(1977, 5, 8))
    render_play(g, fake_clock, 0.5)
    select(app)
    render_play(g, fake_clock, 2.0)
    frames = g.r.stats()["animations"]
    assert frames["Dial"]["frames"] > 0 and frames["Travel"]["frames"] >= 24
    app.controller.on_playing(fl_states.Tape("Grateful Dead", fl_dt.date(1977, 5, 8), 0, "The Hall", FLOW_TITLES,
                                             True, False, "", 1))
    render_play(g, fake_clock, 3.0)
    frames = g.r.stats()["animations"]
    assert frames["Landing"]["frames"] > 0 and frames["Spin"]["frames"] > 0
    assert app.controller.state == "playing" and g.errors == []


def test_flow__the_health_mark_is_written_once_and_only_after_the_first_drawn_frame():
    renderer, written = RecordingRenderer(), []
    app = make_app(renderer, AppClock(), record_health=lambda: written.append(1))
    app.inbox.put(("ip", "10.0.0.2"))
    app.inbox.put(("loaded", fl_adapters.DateModel(app._snap), None, app._snap, None))
    app.tick()
    assert app.controller.state == "dial" and ("health",) not in list(app.work.queue)  # up, but nothing drawn yet
    renderer.frames = 3
    for _ in range(3):
        app.tick()
    items = []
    while not app.work.empty():
        items.append(app.work.get_nowait())
    assert items.count(("health",)) == 1
    app.execute(("health",))
    app.tick()
    assert written == [1] and ("health",) not in list(app.work.queue)


def flow_tape(iso, **kw):
    return fl_states.Tape("GratefulDead", fl_dt.date.fromisoformat(iso), titles=FLOW_TITLES, **kw)


def test_flow__the_playing_report_of_a_replaced_load_is_ignored_and_that_load_is_cancelled():
    # Select A; a knob opens the Dial while A's play is queued; Select B. Then A's "playing" arrives first.
    rig = FlowRig().dial()
    rig.go_to("1969-03-05")
    rig.press("select")
    assert rig.ctl.take_commands() == [("play", "1969-03-05", 0)]
    rig.turn("month")
    rig.go_to("1977-05-08")
    rig.press("select")
    assert rig.ctl.take_commands() == [("cancel_play",), ("play", "1977-05-08", 0)]  # A must not start behind B
    rig.ctl.on_playing(flow_tape("1969-03-05"))
    assert rig.ctl.state == "travel" and rig.ctl.tape is None and rig.ctl.loading.iso == "1977-05-08"
    rig.ctl.on_playing(flow_tape("1977-05-08"))
    assert rig.ctl.state == "playing" and rig.ctl.tape.date == fl_dt.date(1977, 5, 8) and rig.ctl.loading is None


def test_flow__a_cancelled_load_stops_the_player_only_if_it_was_in_flight_and_keeps_an_earlier_show_playing():
    rig = FlowRig().start_show("1969-03-05")
    rig.turn("month")  # the Dial, over the show that plays
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.take_commands()
    rig.press("stop")  # the play of B is still with ui-player: it may have reached the player
    assert rig.ctl.state == "dial" and rig.ctl.play_state == "stop" and rig.last.options["now_playing"] is None
    assert rig.ctl.take_commands() == [("cancel_play",), ("stop",)]
    # A play that came back with an error never reached the player: a knob on S18 stops nothing.
    rig = FlowRig().start_show("1969-03-05")
    rig.turn("month")
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.on_player_error()
    rig.ctl.call_done("play")
    rig.ctl.take_commands()
    rig.after(65)
    rig.turn("year")
    rig.after(0.1)
    # Earlier show A still plays: its play state and now-playing info stand.
    assert rig.ctl.state == "dial" and rig.ctl.play_state == "play" and rig.ctl.loading is None
    assert [c for c in rig.ctl.take_commands() if c != ("save",)] == [("cancel_play",)] and rig.last.options["now_playing"] is not None
    # Nothing played before: the failed load leaves the play state at stop.
    rig = FlowRig()
    rig.dial()
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.on_player_error()
    rig.ctl.call_done("play")
    rig.after(65)
    rig.turn("year")
    rig.after(0.1)
    assert rig.ctl.state == "dial" and rig.ctl.play_state == "stop" and rig.ctl.loading is None


def test_flow__a_rebuilt_snapshot_moves_the_year_range_and_counts_and_keeps_the_date():
    app = make_app(RecordingRenderer(), AppClock())
    open_dial(app)
    app.controller.model.set_date(fl_dt.date(1977, 5, 8))
    more = fl_adapters.Snapshot(("1966-01-02", *FLOW_DATES), {d: ("Grateful Dead",) for d in ("1966-01-02", *FLOW_DATES)},
                                {d: 1 for d in ("1966-01-02", *FLOW_DATES)}, (1966, 1969, 1971, 1972, 1977))
    app.inbox.put(("snapshot", more))
    app.tick()
    model = app.controller.model
    assert (model.first_year, model.last_year, model.fmtdate()) == (1966, 1977, "1977-05-08")
    assert app.controller._year_counts == more.year_counts() and app.controller._year_counts[1966] == 1
    assert app.controller.state == "dial" and app.controller.take_commands() == []


def test_flow__a_failed_load_that_never_reached_the_player_keeps_a_paused_earlier_show_paused():
    rig = FlowRig().start_show("1969-03-05")
    rig.press("play_pause")
    assert rig.ctl.play_state == "pause"
    rig.ctl.take_commands()
    rig.turn("month")  # the Dial, over the paused show
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.on_player_error()  # the play came back with an error: it never started anything
    rig.ctl.call_done("play")
    rig.ctl.take_commands()
    rig.after(65)  # S18 times out into the Dial
    rig.turn("year")
    rig.after(0.1)
    assert rig.ctl.state == "dial" and rig.ctl.loading is None and rig.ctl.tape is not None
    assert rig.ctl.play_state == "pause" and rig.last.options["now_playing"] is not None  # not "stop"
    assert [c for c in rig.ctl.take_commands() if c != ("save",)] == [("cancel_play",)]  # and no stop for the player
    rig.press("play_pause")  # Play/Pause still acts on the earlier show
    assert rig.ctl.play_state == "play" and rig.ctl.take_commands() == [("resume",)]


def test_flow__cancelling_a_load_that_is_in_flight_over_a_paused_show_stops_the_player():
    rig = FlowRig().start_show("1969-03-05")
    rig.press("play_pause")
    rig.turn("month")
    rig.go_to("1977-05-08")
    rig.press("select")
    rig.ctl.take_commands()
    rig.press("stop")  # the play of the new show may already be in the player
    assert rig.ctl.play_state == "stop" and rig.ctl.take_commands() == [("cancel_play",), ("stop",)]


# The saved state (etree_state.json) and the first date the Dial opens on

import dataclasses as saved_dataclasses  # noqa: E402
import logging as saved_logging  # noqa: E402
import queue as saved_queue  # noqa: E402

from timemachine import sonos as saved_sonos  # noqa: E402

SAVED_CURRENT = {
    "PLAY_STATE": 4, "DATE": "1977-05-08", "DATE_READER": "1977-05-08", "STAGED_DATE": "1977-05-08",
    "VENUE": "Barton Hall", "TAPE_ID": "gd77-05-08.sbd", "TRACK_NUM": 3, "VOLUME": 55.5,
}
SAVED_BAD_FILES = {
    "truncated": '{"DATE": "1971-06-01", "VOLUME": 5',
    "garbage": b"\x00\xff\xfe this is not json",
    "empty": "",
    "a list": "[1, 2, 3]",
}


class SavedTape:
    """The parts of a tape the app reads: the artist, the identifier and the venue. Once its archive is bound to a
    lock, each read is noted in the archive's `reads` with whether that lock was held."""

    def __init__(self, artist="Grateful Dead", identifier="gd1977-05-08", place="Barton Hall", venue_error=None):
        self._artist, self._identifier, self.place, self.venue_error = artist, identifier, place, venue_error
        self.owner = None  # the SavedArchive that holds this tape

    @property
    def artist(self):
        self.owner and self.owner.note("artist")
        return self._artist

    @property
    def identifier(self):
        self.owner and self.owner.note("identifier")
        return self._identifier

    def venue(self, tracknum=0):
        self.owner and self.owner.note("venue")
        if self.venue_error:
            raise self.venue_error
        return self.place


class SavedArchive:
    """An archive with `tape_dates`, `dates`, `year_list` and `best_tape` only; anything else raises.

    `bind(lock)` makes it note every read, its own and its tapes', in `reads` as (what, lock held)."""

    collection_list = ["GratefulDead"]

    def __init__(self, tapes_by_date):
        self._tape_dates = {d: list(tapes) for d, tapes in tapes_by_date.items()}
        self._dates = sorted(self._tape_dates)
        self.best_calls, self.reads, self.lock = [], [], None
        for tapes in self._tape_dates.values():
            for tape in tapes:
                tape.owner = self

    def bind(self, lock):
        self.lock = lock
        return self

    def note(self, what):
        if self.lock is not None:
            self.reads.append((what, self.lock.locked()))

    @property
    def tape_dates(self):
        self.note("tape_dates")
        return self._tape_dates

    @property
    def dates(self):
        self.note("dates")
        return self._dates

    def year_list(self):
        self.note("year_list")
        return sorted({int(d[:4]) for d in self._dates})

    def best_tape(self, date, resort=False):
        self.note("best_tape")
        self.best_calls.append((date, resort))
        tapes = self._tape_dates.get(date)
        return tapes[0] if tapes else None


def saved_archive(dates=FLOW_DATES):
    return SavedArchive({d: [SavedTape(identifier=f"gd{d}")] for d in dates})


def saved_snapshot(dates):
    return fl_adapters.Snapshot(tuple(sorted(dates)), {d: ("Grateful Dead",) for d in dates}, {d: 1 for d in dates},
                                tuple(sorted({int(d[:4]) for d in dates})))


class SavedBoard:
    def __init__(self):
        self.knobs = []

    def setup_knobs(self, bounds):
        self.knobs.append(bounds)


def load_with_state(tmp_path, content=None):
    """Run ui-loader's `_load` by hand on a fake archive, with a state file that holds `content` (None: no file)."""
    path = tmp_path / "etree_state.json"
    if content is not None:
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    app = make_app(RecordingRenderer(), AppClock(), board=SavedBoard(), state_path=str(path),
                   load_archive=lambda progress: saved_archive(),
                   make_input=lambda board, label, screen: types.SimpleNamespace(events=saved_queue.Queue(),
                                                                               close=lambda: None))
    app._load()
    app.tick()
    app.clock.advance(fl_states.DIAL_WAIT)  # the Dial waits for the saved date's facts, and none are read here
    app.tick()
    return app


def played(app):
    return [item for item in list(app.work.queue) if item and item[0] in ("play", "resume")]


def test_flow__saved_state_round_trips_through_save_state_and_load_saved_state(tmp_path):
    path = tmp_path / "etree_state.json"
    assert not path.exists()  # save_state needs no file to start from
    fl_adapters.save_state(dict(SAVED_CURRENT), object(), 100.0, str(path))
    assert json.loads(path.read_text()) == SAVED_CURRENT  # the classic format, the jack's own volume
    assert fl_adapters.load_saved_state(str(path)) == fl_adapters.SavedState(
        date=fl_dt.date(1977, 5, 8), volume=55.5, jack_volume=55.5, track_num=3, tape_id="gd77-05-08.sbd")


def test_flow__on_sonos_the_saved_volume_is_the_jacks_and_the_room_volume_is_not_written(tmp_path):
    class Room(saved_sonos.SonosPlayer):
        def __init__(self):
            pass

    current = dict(SAVED_CURRENT, VOLUME=30)  # the room's volume
    path = tmp_path / "etree_state.json"
    fl_adapters.save_state(current, Room(), 80.0, str(path))
    assert json.loads(path.read_text())["VOLUME"] == 80.0 and current["VOLUME"] == 30  # the caller's dict stands
    saved = fl_adapters.load_saved_state(str(path))
    assert saved.volume == 80.0 and saved.jack_volume == 80.0 and saved.date == fl_dt.date(1977, 5, 8)


def test_flow__the_default_path_is_etree_state_json_in_the_metadata_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(fl_config, "DB_PATH", str(tmp_path))
    fl_adapters.save_state(dict(SAVED_CURRENT), object(), 100.0)
    assert (tmp_path / "etree_state.json").exists()
    assert fl_adapters.load_saved_state().tape_id == "gd77-05-08.sbd"


def test_flow__the_date_comes_from_date_reader_when_date_is_missing_and_a_wrong_type_is_an_empty_field(tmp_path):
    path = tmp_path / "etree_state.json"
    path.write_text(json.dumps({"DATE_READER": "1971-06-01T10:00", "VOLUME": True, "TRACK_NUM": True, "TAPE_ID": None}))
    saved = fl_adapters.load_saved_state(str(path))
    assert saved == fl_adapters.SavedState(date=fl_dt.date(1971, 6, 1))  # a bool is not a volume or a track
    path.write_text(json.dumps({"DATE": "not a date", "VOLUME": "loud", "TRACK_NUM": "3"}))
    assert fl_adapters.load_saved_state(str(path)) == fl_adapters.SavedState()


@pytest.mark.parametrize("kind", list(SAVED_BAD_FILES))
def test_flow__a_bad_state_file_gives_an_empty_state_and_nothing_plays(tmp_path, kind, caplog):
    path = tmp_path / "etree_state.json"
    path.write_bytes(SAVED_BAD_FILES[kind] if isinstance(SAVED_BAD_FILES[kind], bytes) else SAVED_BAD_FILES[kind].encode())
    with caplog.at_level(saved_logging.WARNING):
        assert fl_adapters.load_saved_state(str(path)) == fl_adapters.SavedState()
    assert "saved state not read" in caplog.text  # the type only: no key, no value of the file, no path
    assert "DATE" not in caplog.text and "1971-06-01" not in caplog.text and str(path) not in caplog.text
    app = load_with_state(tmp_path, SAVED_BAD_FILES[kind])
    assert app._saved == fl_adapters.SavedState()
    assert app.controller.state == "dial" and app.controller.tape is None and app.controller.loading is None
    assert app.controller.model.fmtdate() == "1977-05-08" and played(app) == []  # the Grateful Dead default, shown only


def test_flow__a_missing_state_file_gives_an_empty_state_and_nothing_plays(tmp_path):
    assert fl_adapters.load_saved_state(str(tmp_path / "nothing_here.json")) == fl_adapters.SavedState()
    app = load_with_state(tmp_path)
    assert app._saved == fl_adapters.SavedState() and not (tmp_path / "etree_state.json").exists()  # reading makes none
    assert app.controller.state == "dial" and app.controller.tape is None and played(app) == []


def test_flow__a_good_state_file_opens_the_dial_on_its_date_and_still_plays_nothing(tmp_path):
    app = load_with_state(tmp_path, json.dumps(dict(SAVED_CURRENT, DATE="1971-06-01")))
    assert app._saved.date == fl_dt.date(1971, 6, 1) and app._saved.track_num == 3
    assert app.controller.state == "dial" and app.controller.model.fmtdate() == "1971-06-01"
    assert app.controller.tape is None and app.controller.play_state == "stop" and played(app) == []
    assert app.board.knobs == [[(1, 12), (1, 31), (0, 8)]]  # the knobs span 1969 to 1977


@pytest.mark.parametrize("saved, collections, dates, expected", [
    (fl_dt.date(1971, 6, 1), ["GratefulDead"], FLOW_DATES, "1971-06-01"),  # the saved show wins over the default
    (fl_dt.date(1970, 1, 1), [], FLOW_DATES, "1971-06-01"),  # no show that day: the next one
    (fl_dt.date(1980, 1, 1), [], FLOW_DATES, "1969-03-05"),  # past the last show it comes round to the first
    (None, ["GratefulDead"], FLOW_DATES, "1977-05-08"),  # 8/13/1975 has no show: the next one
    (None, ["GratefulDead"], (*FLOW_DATES, "1975-08-13"), "1975-08-13"),  # 8/13/1975 has a show
    (None, ["Phish"], (*FLOW_DATES, "1975-08-13"), "1969-03-05"),  # not the Dead: the first show
    (None, [], FLOW_DATES, "1969-03-05"),
])
def test_flow__the_first_date_is_the_saved_show_else_the_dead_default_else_the_first_show(
        saved, collections, dates, expected):
    app = make_app(RecordingRenderer(), AppClock())
    app._saved, app.collections = fl_adapters.SavedState(date=saved), collections
    model = fl_adapters.DateModel(saved_snapshot(dates))
    date = app._first_date(model)
    assert isinstance(date, fl_dt.date) and date.isoformat() == expected and model.fmtdate() == expected
    assert model.shownum == 0 and model.tape_available()


def facts_app(archive, **over):
    app = make_app(RecordingRenderer(), AppClock(), **over)
    app._archive = archive
    return app


def test_flow__facts_hold_the_venue_and_the_tape_names_of_a_date_and_release_the_archive_lock():
    archive = SavedArchive({"1977-05-08": [SavedTape(identifier="gd77.sbd", place="Barton Hall"),
                                           SavedTape(identifier="gd77.aud", place="Elsewhere")]})
    app = facts_app(archive)
    app._snap = fl_adapters.Snapshot.of(archive)
    assert app.tapes_of("1977-05-08") == ("tape1", "tape2")  # numbered until ui-player has read them
    assert list(app.work.queue) == [("facts", "1977-05-08")]
    archive.bind(app.archive_lock)  # from here every read of the archive and its tapes notes the lock
    app._do_facts("1977-05-08")
    assert app._facts == {"1977-05-08": ("Barton Hall", ("gd77.sbd", "gd77.aud"))}  # the best tape's venue
    assert archive.best_calls == [("1977-05-08", False)] and not app.archive_lock.locked()
    assert {what for what, _ in archive.reads} >= {"tape_dates", "best_tape", "venue", "identifier"}
    assert all(held for _, held in archive.reads)  # every read was under archive_lock
    assert app.tapes_of("1977-05-08") == ("gd77.sbd", "gd77.aud") and app.lookup("1977-05-08", 0)[1] == "Barton Hall"


def test_flow__facts_of_a_date_with_no_tape_are_empty_and_a_venue_that_cannot_be_read_is_blank(caplog):
    broken = SavedTape(identifier="gd.broken", venue_error=RuntimeError("http://secret-host/key=abc"))
    app = facts_app(SavedArchive({"1977-05-08": [broken]}))
    with caplog.at_level(saved_logging.DEBUG):
        app._do_facts("1977-05-08")
        app._do_facts("1990-01-01")
    assert app._facts == {"1977-05-08": ("", ("gd.broken",)), "1990-01-01": ("", ())}
    assert "RuntimeError" in caplog.text and "secret-host" not in caplog.text and not app.archive_lock.locked()


def test_flow__facts_are_cleared_when_the_kept_dates_are_full_and_not_before(monkeypatch):
    monkeypatch.setattr(app_mod, "FACTS_KEPT", 3)
    app = facts_app(saved_archive())
    for iso in FLOW_DATES[:2]:
        app._do_facts(iso)
    app._do_facts(FLOW_DATES[2])  # the third fits: nothing is dropped
    assert list(app._facts) == list(FLOW_DATES[:3])
    app._do_facts(FLOW_DATES[3])  # the fourth finds it full: the old ones go, the new one stays
    assert list(app._facts) == [FLOW_DATES[3]]


class SavedPlayer:
    """A jack player that answers `get_prop` from a dict; a value that is an exception is raised."""

    def __init__(self, props=None, progress=None):
        self.props = {"playlist-pos": 3, "volume": 55.5, "time-pos": 12.0, "duration": 200.0, **(props or {})}
        if progress is not None:
            self.progress = progress

    def get_prop(self, name):
        value = self.props[name]
        if isinstance(value, Exception):
            raise value
        return value


def playing_app(tmp_path, player=None, **over):
    path = tmp_path / "etree_state.json"
    app = facts_app(saved_archive(), **{"state_path": str(path), **over})
    app._adapter = fl_adapters.PlayerAdapter(player or SavedPlayer())
    app._playing = ("gd77-05-08.sbd", "Barton Hall", "1977-05-08")
    return app, path


def test_flow__save_writes_nothing_while_no_show_is_loaded(tmp_path):
    app, path = playing_app(tmp_path)
    app._playing = None
    app.execute(("save",))
    assert not path.exists()


@pytest.mark.parametrize("play_state, number", [("play", fl_config.PLAYING), ("pause", fl_config.PAUSED),
                                                ("stop", fl_config.PAUSED)])
def test_flow__save_writes_the_classic_state_of_the_loaded_show(tmp_path, play_state, number):
    app, path = playing_app(tmp_path)
    app.controller.play_state = play_state
    app.execute(("save",))
    assert json.loads(path.read_text()) == dict(SAVED_CURRENT, PLAY_STATE=number)
    assert fl_adapters.load_saved_state(str(path)).tape_id == "gd77-05-08.sbd"


def test_flow__save_with_a_track_and_volume_that_cannot_be_read_saves_them_as_none(tmp_path):
    error = OSError("socket closed")
    app, path = playing_app(tmp_path, SavedPlayer({"playlist-pos": error, "volume": error}))
    app.execute(("save",))
    written = json.loads(path.read_text())
    assert written["TRACK_NUM"] is None and written["VOLUME"] is None and written["TAPE_ID"] == "gd77-05-08.sbd"
    saved = fl_adapters.load_saved_state(str(path))
    assert saved.track_num is None and saved.volume is None and saved.jack_volume == 100.0


def test_flow__save_on_sonos_keeps_the_jack_volume_that_was_read_at_start(tmp_path):
    class Room(saved_sonos.SonosPlayer, SavedPlayer):
        def __init__(self):
            SavedPlayer.__init__(self, {"volume": 30})

        get_prop = SavedPlayer.get_prop

    app, path = playing_app(tmp_path, Room())
    app._saved = fl_adapters.SavedState(jack_volume=80.0)
    app.execute(("save",))
    assert json.loads(path.read_text())["VOLUME"] == 80.0


def test_flow__a_save_that_cannot_be_written_is_logged_by_type_and_goes_on(tmp_path, caplog):
    app, path = playing_app(tmp_path, state_path=str(tmp_path / "no_such_folder" / "etree_state.json"))
    with caplog.at_level(saved_logging.WARNING):
        app.execute(("save",))  # raises when the failure is not caught: ui-player would end the program
    assert "save failed: FileNotFoundError" in caplog.text and str(tmp_path) not in caplog.text
    assert list(tmp_path.iterdir()) == []


def drain(app):
    items = []
    while not app.inbox.empty():
        items.append(app.inbox.get_nowait())
    return items


def test_flow__idle_with_nothing_loaded_and_no_updater_posts_nothing():
    app = facts_app(saved_archive())
    app._adapter = fl_adapters.PlayerAdapter(SavedPlayer())
    app._idle()
    assert drain(app) == []


def test_flow__idle_posts_the_position_of_the_loaded_show_with_the_track(tmp_path):
    app, _ = playing_app(tmp_path, SavedPlayer(progress=lambda: (7.5, 180.0, 123.0)))
    app._idle()
    assert drain(app) == [("position", 7.5, 180.0, 123.0, 3)]
    app, _ = playing_app(tmp_path, SavedPlayer({"time-pos": None, "duration": None}))  # nothing read yet
    app._idle()
    [(kind, position, duration, read_at, track)] = drain(app)
    assert (kind, position, duration, track) == ("position", None, None, 3) and read_at > 0


def test_flow__idle_survives_a_progress_read_that_fails_and_logs_the_type_only(tmp_path, caplog):
    def broken():
        raise ConnectionError("http://secret-host/key=abc")

    app, _ = playing_app(tmp_path, SavedPlayer(progress=broken))
    with caplog.at_level(saved_logging.WARNING):
        app._idle()
    assert drain(app) == [] and "idle read failed: ConnectionError" in caplog.text and "secret-host" not in caplog.text


def test_flow__idle_posts_a_rebuilt_snapshot_once_per_update_and_not_while_the_updater_is_unchanged(tmp_path):
    app, _ = playing_app(tmp_path)
    app._updater, app._seen_update = types.SimpleNamespace(last_update_time=100), 100
    app._archive = saved_archive(FLOW_DATES[:2])
    app._idle()
    assert [m for m in drain(app) if m[0] == "snapshot"] == []  # unchanged: only the position
    app._archive = saved_archive(FLOW_DATES).bind(app.archive_lock)  # the update added shows
    app._updater.last_update_time = 200
    app._idle()
    [snapshot] = [m for m in drain(app) if m[0] == "snapshot"]
    assert snapshot[1].dates == FLOW_DATES and app._seen_update == 200 and not app.archive_lock.locked()
    assert {what for what, _ in app._archive.reads} >= {"dates", "tape_dates", "artist", "year_list"}
    assert all(held for _, held in app._archive.reads)  # every read of the rebuild was under archive_lock
    app._idle()
    assert [m for m in drain(app) if m[0] == "snapshot"] == []  # taken once


def test_flow__idle_rebuilds_the_snapshot_when_no_show_is_loaded():
    app = facts_app(saved_archive())
    app._adapter = fl_adapters.PlayerAdapter(SavedPlayer())
    app._updater, app._seen_update = types.SimpleNamespace(last_update_time="new"), "old"
    app._idle()
    assert [m[0] for m in drain(app)] == ["snapshot"]  # no position without a show


# Snapshot.of and ArchiveAdapter, against the fake archive above (SavedArchive)


def test_flow__snapshot_of_copies_dates_artists_tapes_and_years():
    other, dead = SavedTape("Other Band", "b"), SavedTape("Grateful Dead", "c")
    archive = SavedArchive({"1969-03-05": [SavedTape()], "1969-03-12": [SavedTape(), other, dead],
                            "1971-06-01": [SavedTape("Phish")]})
    snap = fl_adapters.Snapshot.of(archive)
    assert snap.dates == ("1969-03-05", "1969-03-12", "1971-06-01") and snap.years == (1969, 1971)
    assert snap.artists["1969-03-12"] == ("Grateful Dead", "Other Band")  # one name per artist, in tape order
    assert snap.tapes == {"1969-03-05": 1, "1969-03-12": 3, "1971-06-01": 1}
    assert snap.show_days(1969, 3) == {5, 12} and snap.show_days(1969, 4) == set()
    assert snap.year_counts() == {1969: 2, 1971: 1}
    archive.tape_dates["1969-03-12"].clear()  # a later change of the archive does not reach the snapshot
    archive.dates.append("1980-01-01")
    assert snap.tapes["1969-03-12"] == 3 and "1980-01-01" not in snap.dates
    with pytest.raises(saved_dataclasses.FrozenInstanceError):
        snap.dates = ()


def test_flow__snapshot_of_an_empty_archive_is_empty_and_the_model_still_opens():
    snap = fl_adapters.Snapshot.of(SavedArchive({}))
    assert snap == fl_adapters.Snapshot() and snap.year_counts() == {}
    model = fl_adapters.DateModel(snap)
    assert model.fmtdate() == "1965-01-01" and not model.tape_available()
    assert model.next_date() == model.date and model.next_show() == (model.date, 0)  # nowhere to go


def test_flow__the_archive_adapter_lists_tapes_best_first_as_a_copy():
    best, second = SavedTape(identifier="best"), SavedTape(identifier="second")
    archive = SavedArchive({"1977-05-08": [best, second]})
    adapter = fl_adapters.ArchiveAdapter(archive)
    tapes = adapter.tapes("1977-05-08")
    assert tapes == [best, second] and adapter.tapes("1990-01-01") == []
    tapes.clear()
    assert archive.tape_dates["1977-05-08"] == [best, second]  # the caller's list is its own


def test_flow__the_archive_adapter_reads_the_venue_of_the_best_tape_without_a_resort():
    archive = SavedArchive({"1977-05-08": [SavedTape(place="Barton Hall"), SavedTape(place="Elsewhere")]})
    adapter = fl_adapters.ArchiveAdapter(archive)
    assert adapter.venue("1977-05-08") == "Barton Hall" and archive.best_calls == [("1977-05-08", False)]
    assert adapter.venue("1990-01-01") == ""  # no tape: blank, not an error


def test_flow__a_venue_that_cannot_be_read_is_blank_and_logged_by_type_only(caplog):
    secret = RuntimeError("http://secret-host/key=abc")
    archive = SavedArchive({"1977-05-08": [SavedTape(venue_error=secret)]})
    with caplog.at_level(saved_logging.DEBUG):
        assert fl_adapters.ArchiveAdapter(archive).venue("1977-05-08") == ""

        def broken(date, resort=False):
            raise secret

        archive.best_tape = broken
        assert fl_adapters.ArchiveAdapter(archive).venue("1977-05-08") == ""
    assert caplog.text.count("RuntimeError") == 2 and "secret-host" not in caplog.text


# --- r1: the app thread never waits on the player, the network or archive_lock ------------------------------

import logging as r1_logging  # noqa: E402
import queue as r1_queue  # noqa: E402
import threading as r1_threading  # noqa: E402
import time as r1_time  # noqa: E402

from .ui_fakes import BlockingPlayer  # noqa: E402

R1_LIMIT = 0.005  # seconds a call of the app thread may take
R1_DATES = ("1977-05-08", "1977-05-09")


class R1Tape:
    """A tape that notes whether the archive lock was held when the app read it."""

    artist, identifier, format = "Grateful Dead", "gd1977-05-08", ["Flac"]

    def __init__(self, reads):
        self.reads, self.lock = reads, None

    def _read(self, what):
        self.reads.append((what, self.lock.locked()))

    def tracks(self):
        self._read("tracks")
        return [types.SimpleNamespace(title="Scarlet"), types.SimpleNamespace(title="Fire")]

    def venue(self, tracknum=0):
        self._read("venue")
        return "Barton Hall"

    def stream_only(self):
        return False


class R1Archive:
    collection_list = ["GratefulDead"]

    def __init__(self):
        self.reads, self.tape = [], None
        self.dates = list(R1_DATES)

    def bind(self, lock):
        self.tape = R1Tape(self.reads)
        self.tape.lock = lock
        self.tape_dates = {d: [self.tape] for d in R1_DATES}

    def year_list(self):
        return [1977]

    def best_tape(self, date, resort=False):
        return self.tape


class R1Player(BlockingPlayer):
    """The blocking jack player with the calls the adapter makes besides `play`."""

    def insert_tape(self, tape):
        self.calls.append(("insert_tape", tape.identifier))

    def progress(self):
        return 1.0, 100.0, r1_time.monotonic()

    def get_prop(self, name):
        return 0

    def _set_property(self, name, value):
        self.calls.append(("_set_property", name, value))


class R1Input:
    def __init__(self):
        self.events, self.closed = r1_queue.Queue(), False

    def close(self):
        self.closed = True


class R1Board:
    def __init__(self):
        self.knobs = []

    def setup_knobs(self, bounds):
        self.knobs.append(bounds)


@pytest.fixture
def r1(tmp_path, monkeypatch):
    """A started App on fakes: three real threads, the player blocking in `play`, nothing read from the box."""
    monkeypatch.setenv("HOME", str(tmp_path))
    made = types.SimpleNamespace(player=R1Player(), archive=R1Archive(), input=R1Input(), updates=[], apps=[])

    def make_updater(state, lock):
        made.updates.append((state, lock))

    def load(progress):
        progress(1, 1, 2)
        made.archive.bind(made.app.archive_lock)
        return made.archive

    made.app = make_app(RecordingRenderer(), r1_time.monotonic, board=R1Board(), load_archive=load,
                        make_player=lambda post: (made.player, ""), make_updater=make_updater,
                        make_input=lambda *args: made.input, state_path=str(tmp_path / "state.json"),
                        settings_path=str(tmp_path / "ui.json"))
    made.app._snap = fl_adapters.Snapshot()
    made.app._facts.update({d: ("Barton Hall", ()) for d in R1_DATES})  # read already: the Dial opens as the archive loads
    yield made
    made.player.release.set()
    made.app.stop(timeout=2.0)


def r1_press(app, control="select"):
    app.handle(InputEvent("press", control, app.clock(), app.controller.screen))


def r1_timed(call, *args):
    start = r1_time.perf_counter()
    call(*args)
    return r1_time.perf_counter() - start


def test_r1__the_app_thread_answers_within_5_ms_while_play_blocks_on_the_player(r1):
    r1.app.start()
    assert r1.app.ready.wait(10)
    assert r1_timed(r1_press, r1.app) < R1_LIMIT
    assert r1.player.entered.wait(10)  # the jack's play is in flight and holds ui-player
    turn = InputEvent("turn", "day", r1.app.clock(), r1.app.controller.screen, direction=1, steps=1)
    assert r1_timed(r1.app.handle, turn) < R1_LIMIT
    assert r1_timed(r1.app.tick) < R1_LIMIT
    assert r1.player.calls[-1][0] == "play"


def test_r1__the_app_thread_answers_within_5_ms_while_the_archive_lock_is_held(r1):
    r1.app.start()
    assert r1.app.ready.wait(10)
    with r1.app.archive_lock:  # the updater is in a long update
        assert r1_timed(r1_press, r1.app) < R1_LIMIT
        assert r1_timed(r1.app.tick) < R1_LIMIT
        assert not r1.player.calls or r1.player.calls[-1][0] != "play"  # ui-player waits for the lock, not ui-app
    assert r1.player.entered.wait(10)  # and goes on when the lock is let go


def test_r1__the_threads_are_named_daemons_and_the_slow_scene_callback_only_queues(r1):
    r1.app.start()
    assert r1.app.ready.wait(10)
    assert sorted(t.name for t in r1.app._threads) == ["ui-app", "ui-loader", "ui-menu", "ui-player"]
    assert all(t.daemon for t in r1.app._threads)
    r1.app.on_slow_scene("Ambient", 3.0)  # as the renderer's thread calls it: nothing more than a message
    assert r1.app.controller._ambient_off is False
    r1.app.tick()
    assert r1.app.controller._ambient_off is True


def test_r1__archive_reads_hold_the_lock_and_the_updater_gets_an_owned_lock_without_a_screen(r1):
    r1.app.start()
    assert r1.app.ready.wait(10)
    r1_press(r1.app)
    assert r1.player.entered.wait(10)
    assert r1.archive.reads and all(held for _, held in r1.archive.reads)  # tracks and venue, under the lock
    deadline = r1_time.monotonic() + 10
    while not r1.updates and r1_time.monotonic() < deadline:
        r1_time.sleep(0.001)
    (state, lock), = r1.updates
    assert isinstance(lock, fl_adapters.OwnedLock) and lock._lock is r1.app.archive_lock
    assert state.date_reader.archive is r1.archive and state.get_current()["PLAY_STATE"] in (fl_config.PLAYING,
                                                                                            fl_config.PAUSED)


def test_r1__an_owned_lock_that_timed_out_does_not_release_another_threads_hold(r1):
    lock = fl_adapters.OwnedLock(r1.app.archive_lock)
    with r1.app.archive_lock:  # the app's own hold, as in a long read
        assert lock.acquire(timeout=0.001) is False
        lock.release()  # the updater's finally, after its acquire timed out
        assert r1.app.archive_lock.locked()
    assert lock.acquire(timeout=0.001) is True
    lock.release()
    assert not r1.app.archive_lock.locked()


def test_r1__the_default_updater_is_a_daemon_on_an_owned_lock_with_no_screen(monkeypatch):
    from timemachine import Archivary

    made = {}

    class Recorder:
        def __init__(self, *args, **kwargs):
            made["args"], made["kwargs"] = args, kwargs

    monkeypatch.setattr(Archivary, "Archivary_Updater", Recorder)
    monkeypatch.setitem(fl_config.optd, "AUTO_UPDATE_ARCHIVE", True)
    lock = fl_adapters.OwnedLock(r1_threading.Lock())
    found = app_mod.default_updater("state", lock)
    assert found.daemon is True and made["kwargs"]["scr"] is None and made["kwargs"]["lock"] is lock


def test_r1__an_error_in_the_loop_logs_one_line_and_ends_the_process(monkeypatch, caplog):
    exits, flushed = [], []
    monkeypatch.setattr(app_mod.os, "_exit", exits.append)
    monkeypatch.setattr(app_mod.logging, "shutdown", lambda: flushed.append(1))
    app = make_app(RecordingRenderer(), AppClock())

    def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(app.controller, "step", broken)
    app._wake.set()  # the loop does not wait for an input that is not wired
    with caplog.at_level(r1_logging.ERROR, logger=app_mod.__name__):
        app._app_loop()
    assert exits == [1] and flushed == [1]
    assert len([r for r in caplog.records if r.name == app_mod.__name__]) == 1


class UrlError(Exception):
    """A network error as `requests` makes it: the text holds an address and a key, and it carries a response."""

    def __init__(self, status=503):
        super().__init__("GET http://plex.local:32400/library?X-Plex-Token=SECRETKEY failed")
        self.response = types.SimpleNamespace(status_code=status)


def r1_log_has_only_type_and_code(caplog, code="503"):
    records = [r for r in caplog.records if r.name == app_mod.__name__]
    assert records and all(r.exc_info is None for r in records)  # no traceback: it would carry the text
    assert "SECRETKEY" not in caplog.text and "plex.local" not in caplog.text
    assert "UrlError" in caplog.text and code in caplog.text


@pytest.mark.parametrize("thread", ["ui-app", "ui-loader", "ui-player"])
def test_r1__an_error_that_ends_a_thread_logs_its_type_and_status_code_once_and_never_its_text(
        thread, monkeypatch, caplog):
    exits = []
    monkeypatch.setattr(app_mod.os, "_exit", exits.append)
    monkeypatch.setattr(app_mod.logging, "shutdown", lambda: None)

    def broken(*args):
        raise UrlError()

    app = make_app(RecordingRenderer(), AppClock(), load_archive=broken, make_player=broken)
    with caplog.at_level(r1_logging.INFO, logger=app_mod.__name__):
        if thread == "ui-app":
            monkeypatch.setattr(app.controller, "step", broken)
            app._wake.set()
            app._app_loop()
        elif thread == "ui-loader":
            app._load()
        else:
            app._player_loop()
    assert exits == [1]
    r1_log_has_only_type_and_code(caplog)
    assert len([r for r in caplog.records if r.levelno >= r1_logging.ERROR]) == 1


def test_r1__a_failed_play_logs_its_type_and_status_code_and_not_its_text(caplog):
    app = make_app(RecordingRenderer(), AppClock())
    app._adapter = types.SimpleNamespace(player=None)
    app._do_play = lambda *args: (_ for _ in ()).throw(UrlError(404))
    with caplog.at_level(r1_logging.WARNING, logger=app_mod.__name__):
        app.execute(("play", HR_TWO, 0, 0))
    r1_log_has_only_type_and_code(caplog, "404")
    assert app.inbox.get_nowait() == ("player_error",)


class R1Updater:
    """What `make_updater` gives: `update()` fails as an offline box does."""

    last_update_time = None

    def __init__(self):
        self.calls = []

    def start(self):
        self.calls.append("start")

    def update(self):
        self.calls.append("update")
        raise UrlError(502)


def test_r1__an_update_that_fails_at_start_is_logged_by_type_and_the_box_goes_on(monkeypatch, caplog):
    exits = []
    monkeypatch.setattr(app_mod.os, "_exit", exits.append)
    found = R1Updater()
    app = make_app(RecordingRenderer(), AppClock(), make_updater=lambda state, lock: found, update_now=True)
    with caplog.at_level(r1_logging.WARNING, logger=app_mod.__name__):
        app._start_updater(R1Archive())  # raises when the failure is not caught here: _load would end the process
    assert found.calls == ["start", "update"] and exits == []
    assert not app.archive_lock.locked()
    r1_log_has_only_type_and_code(caplog, "502")


# --- r9: optimistic screen, coalesced skips and jump_to on both players ------------------------------------

import functools  # noqa: E402

from timemachine import GD  # noqa: E402


class FakeJack:
    """The members of GDPlayer that jump_to and seek_to touch, and nothing else: any other call is an AttributeError."""

    def __init__(self, count=5, current=2):
        self.playlist = [{"filename": f"t{n}"} for n in range(count)]
        self.props = {"pause": False, "playlist-pos": current, "duration": 200.0, "time-pos": 0.0}
        self.moves = []

    def get_prop(self, name):
        return self.props[name]

    def _set_property(self, name, value):
        self.props[name] = value
        self.moves.append((name, value))

    def status(self):
        pass

    def seek(self, destination, reference):
        self.moves.append(("seek", destination, reference))

    def play(self, wait=True):
        self.moves.append(("play",))


def jack_with_real_seek_to(monkeypatch, **kwargs):
    """A FakeJack whose seek_to is GDPlayer's own, with its 5 s sleep recorded and not taken."""
    jack, sleeps = FakeJack(**kwargs), []
    jack.seek_to = functools.partial(GD.GDPlayer.seek_to, jack)
    monkeypatch.setattr(GD, "time", types.SimpleNamespace(sleep=sleeps.append))
    return jack, sleeps


def test_r9__gd_jump_to_clamps_to_the_playlist_and_goes_through_seek_to():
    jack, calls = FakeJack(count=5), []
    jack.seek_to = lambda *args: calls.append(args)
    for index in (-3, 0, 3, 4, 99):
        GD.GDPlayer.jump_to(jack, index)
    assert calls == [(0, 0.0), (0, 0.0), (3, 0.0), (4, 0.0), (4, 0.0)]
    calls.clear()
    jack.playlist = []
    GD.GDPlayer.jump_to(jack, 0)  # nothing loaded: nothing to seek
    assert calls == []


def test_r9__gd_jump_to_the_current_track_seeks_to_0_with_no_5_s_wait(monkeypatch):
    jack, sleeps = jack_with_real_seek_to(monkeypatch, current=2)
    GD.GDPlayer.jump_to(jack, 2)
    assert jack.moves == [("seek", 0.0, "absolute"), ("play",)]
    assert sleeps == []


def test_r9__gd_jump_to_another_track_changes_track_waits_and_starts_at_0(monkeypatch):
    jack, sleeps = jack_with_real_seek_to(monkeypatch, current=2)
    GD.GDPlayer.jump_to(jack, 4)
    assert jack.moves == [("playlist-pos", 4), ("seek", 0.0, "absolute"), ("play",)]
    assert sleeps == [5]


def test_r9__sonos_jump_to_sends_one_0_based_seek_and_moves_the_slot(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.jump_to(4)
    assert world.speaker.sent() == ["seek"] and seeked_tracks(world) == [4]
    assert world.player.get_prop("playlist-pos") == 4 and world.positions == [4]


def test_r9__sonos_jump_to_the_current_track_restarts_it(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.jump_to(0)
    assert world.speaker.sent() == ["seek"] and seeked_tracks(world) == [0]
    assert world.player.get_prop("playlist-pos") == 0


def test_r9__sonos_jump_to_clamps_to_the_show(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.jump_to(99)
    world.clock.now += 0.5
    world.player.jump_to(-4)
    assert seeked_tracks(world) == [SHOW_TRACKS - 1, 0]


def r9_taps(rig, control, count, gap=0.05):
    for _ in range(count):
        rig.press(control)
        rig.after(gap)


def test_r9__play_pause_flips_the_screen_at_once_and_sends_one_call():
    rig = FlowRig().start_show()
    rig.press("play_pause")
    assert rig.last.state == "pause" and rig.ctl.state == "paused" and rig.ctl.take_commands() == [("pause",)]
    rig.press("play_pause")
    assert rig.last.state == "play" and rig.ctl.take_commands() == [("resume",)]


def test_r9__five_ffwd_taps_move_the_screen_each_time_and_send_one_jump_to_600_ms_after_the_last():
    rig = FlowRig().start_show()
    shown = []
    for _ in range(5):
        rig.press("ffwd")
        shown.append(rig.last.show.n)
        rig.after(0.05)
    assert shown == [2, 3, 4, 5, 6] and rig.last.show.track == "Six"
    assert rig.ctl.take_commands() == []
    rig.after(0.5)
    assert rig.ctl.take_commands() == []
    rig.after(0.1)
    assert rig.ctl.take_commands() == [("jump_to", 5)]


def test_r9__a_busy_worker_gets_the_next_jump_as_soon_as_it_is_free():
    rig = FlowRig().start_show()
    rig.press("ffwd")
    rig.after(0.7)
    assert rig.ctl.take_commands() == [("jump_to", 1)]
    rig.press("ffwd")
    rig.after(1.0)
    assert rig.ctl.take_commands() == [] and rig.last.show.n == 3  # shown at once, held back by the call
    rig.ctl.call_done("jump_to")
    rig.after(0.0)
    assert rig.ctl.take_commands() == [("jump_to", 2)]


def test_r9__the_players_track_is_shown_when_it_still_differs_4_s_after_the_jump_returns():
    rig = FlowRig().start_show()
    rig.press("ffwd")
    rig.after(0.7)
    rig.ctl.take_commands()
    rig.ctl.call_done("jump_to")
    assert rig.last.show.n == 2
    rig.after(3.0)
    rig.ctl.on_position(1.0, 200.0, rig.clock(), track=0)
    assert rig.last.show.n == 2  # a late reading of the old track is not believed yet
    rig.after(1.2)
    rig.ctl.on_position(1.0, 200.0, rig.clock(), track=0)
    rig.after(0.1)
    assert rig.last.show.n == 1 and rig.last.show.track == "One"


def test_r9__rew_on_track_1_sends_jump_to_0_to_restart_it():
    rig = FlowRig().start_show()
    rig.press("rewind")
    rig.after(0.7)
    assert rig.ctl.take_commands() == [("jump_to", 0)] and rig.last.show.n == 1


def test_r9__net_zero_taps_send_jump_to_the_same_track_to_restart_it():
    rig = FlowRig().start_show()
    r9_taps(rig, "ffwd", 1)
    r9_taps(rig, "rewind", 1)
    rig.after(0.7)
    assert rig.ctl.take_commands() == [("jump_to", 0)] and rig.last.show.n == 1


@pytest.mark.parametrize("taps", [1, 3])
def test_r9__ffwd_on_the_last_track_sends_nothing_and_changes_nothing_on_screen(taps):
    rig = FlowRig().start_show(titles=("One", "Two"))
    rig.press("ffwd")
    rig.after(0.7)
    assert rig.ctl.take_commands() == [("jump_to", 1)]
    rig.ctl.call_done("jump_to")
    rig.ctl.on_position(0.0, 200.0, rig.clock(), track=1)
    rig.after(0.1)
    posts, screen = len(rig.renderer.posts), rig.ctl.screen
    r9_taps(rig, "ffwd", taps)
    assert len(rig.renderer.posts) == posts  # not one picture for a tap that moves nothing
    rig.after(0.5)
    assert rig.ctl.take_commands() == [] and rig.ctl.screen == screen
    assert rig.last.show.n == 2 and rig.last.show.track == "Two"


def test_r9__a_repeat_is_dropped_while_the_seek_before_it_is_still_running():
    rig = FlowRig().start_show()
    rig.hold("ffwd")
    assert rig.ctl.take_commands() == [("seek", 30.0)] and rig.last.seek is not None
    rig.hold("ffwd", kind="repeat")
    assert rig.ctl.take_commands() == []
    rig.ctl.call_done("seek")
    rig.hold("rewind", kind="repeat")
    assert rig.ctl.take_commands() == [("seek", -15.0)]
    rig.after(1.6)
    assert rig.last.seek is None  # the chip clears 1.5 s after the last seek


# --- sonos_window: the skip trust window of SonosPlayer ----------------------------------------------------

from timemachine import sonos  # noqa: E402

from . import test_sonos as ts  # noqa: E402
from .test_sonos import World, make_tape, set_data, track_files  # noqa: E402,F401  (make_tape, set_data: fixtures)

SHOW_TRACKS = 6


class LagSpeaker(ts.Speaker):
    """A speaker that goes on reporting the old track for `lag` seconds after a track seek, as a real room does."""

    lag = 3.0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pending = None  # (track the room is moving to, time it is reported)

    def seek(self, position=None, track=None):
        before = self.track
        super().seek(position=position, track=track)
        if track is not None:
            self.pending = (track, self.clock.now + self.lag)
            self.track = before

    def land(self):
        if self.pending and self.clock.now >= self.pending[1]:
            self.track, self.pending = self.pending[0], None

    def settle(self, track):
        """The room is on `track` now, with nothing left to land."""
        self.track, self.pending = track, None

    def get_current_track_info(self):
        self.land()
        return super().get_current_track_info()

    def get_current_transport_info(self):
        self.land()
        return super().get_current_transport_info()


@pytest.fixture
def lagged(make_tape, monkeypatch):
    """A playing six-track show on a room that lags 3 s behind each skip. Nothing is recorded yet."""
    monkeypatch.setattr(ts, "Speaker", LagSpeaker)
    world = World(make_tape(sum([track_files(f"t{n}", label=None) for n in range(1, SHOW_TRACKS + 1)], [])))
    world.load()
    world.press(world.player.play)
    world.speaker.forget()
    world.positions.clear()
    return world


def seeked_tracks(world):
    return [kwargs["track"] for name, _, kwargs in world.speaker.calls if name == "seek" and kwargs["track"] is not None]


def room_reads(world):
    return [name for name, _, _ in world.speaker.calls if name == "get_current_track_info"]


def test_sonos_window__three_next_half_a_second_apart_reach_1_2_3(lagged):
    world = lagged
    for _ in range(3):
        world.player.next()
        world.clock.now += 0.5
    assert seeked_tracks(world) == [1, 2, 3]
    assert world.player.get_prop("playlist-pos") == 3 and world.positions == [1, 2, 3]
    assert world.speaker.track == 0  # the room is still on the first track


def test_sonos_window__no_room_read_inside_the_window_even_a_second_and_a_bit_apart(lagged):
    # Sequence: next (reads, outside any window), then two more nexts 1.2 s apart: the room has not caught
    # up, and without the window the second would read track 0 and send track 1 again.
    #   Test -> Player: next, next, next    Player -> Speaker: seek(1), then seek(2), seek(3) with no read
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.speaker.forget()
    for _ in range(2):
        world.clock.now += 1.2
        world.player.next()
    assert seeked_tracks(world) == [2, 3]
    assert room_reads(world) == []
    assert world.player.get_prop("playlist-pos") == 3


@pytest.mark.parametrize("gap, reads", [(3.99, False), (4.0, True)])
def test_sonos_window__it_is_strict_so_a_skip_exactly_4_s_later_reads_the_room(lagged, gap, reads):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.speaker.forget()
    world.clock.now += gap
    world.player.next()
    assert bool(room_reads(world)) is reads
    assert seeked_tracks(world) == [2]


def test_sonos_window__a_lagging_poll_at_2_s_is_ignored_and_the_same_read_at_5_s_is_taken(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.positions.clear()
    world.clock.now += 2.0
    world.player.poll_once()  # the room still says track 0
    assert world.player.get_prop("playlist-pos") == 1 and world.positions == []
    world.speaker.settle(0)  # and later it really is on track 0
    world.clock.now += 3.0
    world.player.poll_once()
    assert world.player.get_prop("playlist-pos") == 0 and world.positions == [0]


def test_sonos_window__a_read_on_the_far_side_of_the_sent_slot_is_taken(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.speaker.settle(3)  # someone moved the show on from another app
    world.clock.now += 2.0
    world.player.poll_once()
    assert world.player.get_prop("playlist-pos") == 3


def test_sonos_window__after_a_reversal_a_lagging_origin_and_the_slot_passed_are_ignored(lagged):
    # Sequence: next, next, prev gives slots 1, 2, 1. A poll reporting 0 (where the run began) or 2 (passed) is
    # the room catching up, not a person moving the show.
    world = lagged
    world.clock.now += 2.0
    for step in (world.player.next, world.player.next, world.player.prev):
        step()
        world.clock.now += 0.5
    assert seeked_tracks(world) == [1, 2, 1] and world.positions == [1, 2, 1]
    for lagging in (0, 2):
        world.speaker.settle(lagging)
        world.clock.now += 1.0
        world.player.poll_once()
        assert world.player.get_prop("playlist-pos") == 1
    assert world.positions == [1, 2, 1]


def test_sonos_window__a_takeover_seen_by_a_poll_ends_the_window_so_the_next_skip_reads_and_sends_nothing(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.clock.now += 1.5
    world.speaker.takeover()
    world.player.poll_once()
    world.speaker.forget()
    world.clock.now += 0.5
    world.player.next()
    assert room_reads(world) and world.speaker.sent() == []


def test_sonos_window__a_read_of_the_sent_slot_closes_the_window_early(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.clock.now += 1.5
    world.speaker.settle(1)
    world.player.poll_once()  # the room has caught up
    world.positions.clear()
    world.speaker.settle(0)  # an old-track read now is the room's word again
    world.clock.now += 1.0
    world.player.poll_once()
    assert world.player.get_prop("playlist-pos") == 0 and world.positions == [0]


def test_sonos_window__fseek_in_the_window_seeks_once_the_room_reports_the_sent_slot(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.clock.now += 3.0  # the room has landed on track 1, still inside 4 s
    world.speaker.position = 10
    world.speaker.forget()
    world.player.fseek(30, sleeptime=0)
    assert world.speaker.sent() == ["seek"]
    assert world.speaker.calls[-1][2] == {"position": "0:00:40", "track": None}
    world.clock.now += 1.5
    world.player.next()  # the read closed the window, so this one reads the room again
    assert len(room_reads(world)) == 2


def test_sonos_window__fseek_in_the_window_seeks_ahead_of_the_room_from_2_s_while_it_reports_the_old_track(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.clock.now += 1.9
    world.speaker.forget()
    world.player.fseek(30, sleeptime=0)  # inside 2 s: the step waits
    assert room_reads(world) == ["get_current_track_info"] and world.speaker.sent() == []
    world.clock.now += 0.1
    world.player.fseek(30, sleeptime=0)  # 2 s on: the sent track, 2 s in and the 30 s deferred, plus this step
    assert world.speaker.sent() == ["seek"]
    assert world.speaker.calls[-1][2] == {"position": "0:01:02", "track": 1}


def test_sonos_window__fseek_past_the_end_of_a_track_skips_on_and_opens_a_window(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.clock.now += 3.0
    world.speaker.position = 235
    world.player.fseek(30, sleeptime=0)
    assert seeked_tracks(world) == [1, 2]
    world.speaker.forget()
    world.clock.now += 0.5
    world.player.next()
    assert seeked_tracks(world) == [3] and room_reads(world) == []


def test_sonos_window__jump_to_in_the_window_does_not_read_the_room(lagged):
    world = lagged
    world.clock.now += 2.0
    world.player.next()
    world.speaker.forget()
    world.clock.now += 0.5
    world.player.jump_to(4)
    assert world.speaker.sent() == ["seek"] and seeked_tracks(world) == [4] and room_reads(world) == []
    assert world.player.get_prop("playlist-pos") == 4


def test_sonos_window__jump_to_when_armed_moves_the_slot_and_calls_nothing(lagged):
    world = lagged
    world.player.stop()
    world.speaker.forget()
    world.positions.clear()
    world.player.jump_to(4)
    assert world.speaker.calls == [] and world.positions == [4]
    assert world.player.get_prop("playlist-pos") == 4


def test_sonos_window__jump_to_when_the_show_has_ended_does_nothing(lagged):
    world = lagged
    ts.poll(world, "PLAYING", track=SHOW_TRACKS - 1)
    ts.poll(world, "STOPPED", times=2)
    assert world.player.get_prop("playlist-pos") is None
    world.speaker.forget()
    world.positions.clear()
    world.player.jump_to(1)
    assert world.speaker.calls == [] and world.positions == []
    assert world.player.get_prop("playlist-pos") is None


def test_sonos_window__jump_to_after_a_takeover_reads_the_room_and_sends_no_seek(lagged):
    world = lagged
    world.clock.now += 5.0
    world.speaker.takeover()
    world.player.jump_to(3)
    assert room_reads(world) and world.speaker.sent() == []


def test_sonos_window__progress_reads_no_room_and_is_none_inside_the_window(lagged):
    world = lagged
    world.speaker.position = 42
    ts.poll(world)
    position, duration, read_at = world.player.progress()
    assert (position, duration) == (42, 240) and read_at == world.clock.now
    world.clock.now += 2.0
    world.player.next()
    world.speaker.forget()
    world.clock.now += 1.0
    assert world.player.progress() == (None, None, read_at)
    assert world.speaker.calls == []
    world.clock.now += 4.0  # after the window the numbers are still unknown until a poll reads them
    assert world.player.progress() == (None, None, read_at)

# --- d106: nothing is posted while a hold bar is up --------------------------------------------------------

import random as hr_random  # noqa: E402

from timemachine.ui import screens as hr_screens  # noqa: E402
from timemachine.ui import theme as hr_theme  # noqa: E402

HR_TWO = "1969-03-05"  # the one date of the rig with two tapes
HR_CONTROLS = ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year")


def hr_snapshot():
    return fl_adapters.Snapshot(
        FLOW_DATES, {d: ("Grateful Dead",) for d in FLOW_DATES}, {d: 2 if d == HR_TWO else 1 for d in FLOW_DATES},
        tuple(sorted({int(d[:4]) for d in FLOW_DATES})))


def hr_tapes_of(iso):
    return tuple(f"gd{iso[:4]}.{iso}.sbd.src{i}.shnf" for i in range(2 if iso == HR_TWO else 1))


class HoldRig(FlowRig):
    """The flow rig with a date that has two tapes, the settings the controller reads, and a moving position."""

    def __init__(self, rng=None, pre_for=None, **settings):
        values = {"seen_dial_hint": True, "visuals": True, "ambient_delay_s": 45, "bands": {}, **settings}
        self.clock, self.renderer, self.pos = AppClock(), RecordingRenderer(), 0.0
        self.ctl = fl_states.Controller(self.renderer, self.clock, flow_lookup, types.SimpleNamespace(**values),
                                        today=lambda: fl_dt.date(2026, 5, 8), tapes_of=hr_tapes_of, rng=rng,
                                        pre_for=pre_for)

    def dial(self, saved=None):
        self.ctl.on_ip("192.168.1.9")
        self.ctl.on_loaded(fl_adapters.DateModel(hr_snapshot()), saved)
        return self

    def bar(self, control, label="HOLD: X"):
        self.ctl.handle(self.event("hold_progress", control, label=label, progress=0.5))

    def run(self, seconds, track=None):
        """One second at a time, with the player reporting a position that moves."""
        for _ in range(int(seconds)):
            self.clock.advance(1.0)
            self.pos += 1.0
            self.ctl.on_position(self.pos, 200.0, self.clock(), track)
            self.ctl.step()

    def calls(self, name):
        return [arg for call, arg in self.renderer.calls if call == name]


def test_d106__nothing_is_posted_from_the_first_progress_of_a_hold_until_it_ends():
    rig = HoldRig().start_show()
    rig.run(2)
    before = len(rig.renderer.posts)
    rig.run(2)
    assert len(rig.renderer.posts) > before  # without a bar the screen goes on posting its progress
    rig.bar("ffwd")
    rig.bar("ffwd")
    posted = len(rig.renderer.posts)
    rig.run(5)
    assert len(rig.renderer.posts) == posted
    assert rig.calls("hold") == ["HOLD: X"]  # the label goes up once


def test_d106__the_newest_request_goes_out_when_the_bar_ends_without_a_release():
    rig = HoldRig().start_show()
    rig.run(1)
    rig.bar("ffwd")
    posted = len(rig.renderer.posts)
    rig.run(3)
    rig.hold("ffwd", kind="hold_cancel")
    assert len(rig.renderer.posts) == posted + 1
    assert isinstance(rig.last, fl_anim.Spin)
    assert rig.calls("release") == []


def test_d106__a_bar_that_ends_with_nothing_newer_is_taken_down_by_a_release():
    rig = HoldRig().dial()
    posted = len(rig.renderer.posts)
    rig.bar("day")
    rig.hold("day", kind="hold_cancel")
    assert len(rig.renderer.posts) == posted
    assert rig.renderer.calls[-2:] == [("hold", "HOLD: X"), ("release", None)]


def test_d106__a_cancel_posts_the_kept_request_and_the_tap_after_it_posts_its_own():
    rig = HoldRig().start_show()
    rig.run(1)
    rig.bar("ffwd")
    rig.run(2)
    posted = len(rig.renderer.posts)
    rig.hold("ffwd", kind="hold_cancel")
    rig.press("ffwd")  # the tap that follows a cancel
    assert len(rig.renderer.posts) == posted + 2  # the request kept for the bar, then the skip's own
    posted = len(rig.renderer.posts)
    rig.run(2)
    assert len(rig.renderer.posts) > posted  # the screen posts again: the bar is down
    assert rig.calls("release") == []


def test_d106__a_second_controls_bar_is_not_drawn_and_does_not_end_the_first():
    rig = HoldRig().start_show()
    rig.bar("ffwd")
    rig.bar("rewind", label="HOLD: Y")
    rig.hold("rewind", kind="hold_cancel")
    posted = len(rig.renderer.posts)
    rig.run(3)
    assert len(rig.renderer.posts) == posted  # still quiet: the ffwd bar is up
    assert rig.calls("hold") == ["HOLD: X"] and rig.calls("release") == []
    rig.hold("ffwd", kind="hold_cancel")
    assert len(rig.renderer.posts) == posted + 1


def test_d106__the_end_of_a_bar_counts_from_a_screen_that_has_gone_by():
    rig = HoldRig().start_show()
    rig.run(1)
    old = rig.ctl.screen
    rig.bar("ffwd")
    rig.ctl.on_ended()  # the track list ends: a new screen, drawn only when the bar is down
    assert not (isinstance(rig.last, fl_anim.Spin) and rig.last.state == "ended")
    rig.ctl.handle(InputEvent("hold_cancel", "ffwd", rig.clock(), old))
    assert isinstance(rig.last, fl_anim.Spin) and rig.last.state == "ended"
    posted = len(rig.renderer.posts)
    rig.press("play_pause")
    assert len(rig.renderer.posts) > posted  # no bar is stuck up

# --- holds: Select, Play and Day holds, and sleep ----------------------------------------------------------


def hr_tape_picture(sel, playing=None, iso=HR_TWO):
    return hr_screens.tape_list(hr_tapes_of(iso), sel, hr_theme.band("GratefulDead")[1], playing).tobytes()


def test_holds__select_goes_to_the_tape_list_when_the_date_has_two_tapes_and_a_tap_does_not():
    rig = HoldRig().dial(fl_dt.date(1969, 3, 5))
    assert rig.ctl.label_for("select") == "HOLD: PICK A TAPE"
    rig.hold("select")
    assert rig.ctl.state == "tapes" and isinstance(rig.last, fl_anim.Static) and rig.last.name == "Tapes"
    assert rig.last.draw().tobytes() == hr_tape_picture(0)
    assert rig.ctl.take_commands() == []  # looking at tapes plays nothing
    one = HoldRig().dial(fl_dt.date(1969, 3, 12))
    assert one.ctl.label_for("select") is None  # one tape: no label, so the press is a tap
    one.press("select")
    assert one.ctl.state == "travel" and one.ctl.take_commands() == [("play", "1969-03-12", 0)]


def test_holds__the_tape_list_scrolls_with_any_knob_and_select_plays_the_chosen_tape():
    rig = HoldRig().dial(fl_dt.date(1969, 3, 5))
    rig.hold("select")
    rig.turn("month", 1)
    assert rig.last.draw().tobytes() == hr_tape_picture(1) and rig.renderer.posts[-1][1] is True
    rig.turn("day", -1)
    assert rig.last.draw().tobytes() == hr_tape_picture(0)
    rig.turn("year", 1)
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.ctl.take_commands() == [("play", HR_TWO, 0, 1)]  # tape row 1, named
    assert isinstance(rig.last, fl_anim.Travel)


def test_holds__a_chosen_tape_row_is_the_key_to_play_and_to_come_back_to_the_playing_show():
    rig = HoldRig().dial(fl_dt.date(1969, 3, 5))
    rig.hold("select")
    rig.turn("month", 1)
    rig.press("select")
    assert rig.ctl.take_commands() == [("play", HR_TWO, 0, 1)] and rig.ctl.loading.tape == 1
    rig.ctl.on_playing(flow_tape(HR_TWO, index=0))  # the other tape of the date is not the one waited for
    assert rig.ctl.state == "travel" and rig.ctl.tape is None
    rig.ctl.on_playing(flow_tape(HR_TWO, index=1))
    assert rig.ctl.state == "playing" and rig.ctl.tape.index == 1
    rig.ctl.call_done("play")
    rig.hold("select")
    assert rig.last.draw().tobytes() == hr_tape_picture(1, playing=1)  # the marked row is the tape that plays
    rig.press("select")
    assert rig.ctl.state == "playing" and rig.ctl.take_commands() == []
    rig.turn("day", 1)  # the Dial, off the show
    rig.ctl.model.set_date(fl_dt.date(1969, 3, 5))
    rig.press("select")  # the same date and artist is the playing show: no second load
    assert rig.ctl.state == "playing" and rig.ctl.take_commands() == []


class PickTape:
    def __init__(self, artist, identifier):
        self.artist, self.identifier, self.format = artist, identifier, []

    def tracks(self):
        return [types.SimpleNamespace(title=self.identifier)]

    def venue(self, tracknum=0):
        return "Hall"

    def stream_only(self):
        return False


class PickAdapter:
    is_sonos = False

    def __init__(self):
        self.inserted = []

    def insert_tape(self, tape):
        self.inserted.append(tape.identifier)

    def play(self, wait=True):
        pass


def test_holds__the_app_plays_the_row_the_list_named_and_reports_its_artist_and_row():
    app = make_app(RecordingRenderer(), AppClock())
    tapes = [PickTape("A", "a1"), PickTape("B", "b1"), PickTape("A", "a2")]
    app._archive, app._adapter = types.SimpleNamespace(tape_dates={HR_TWO: tapes}), PickAdapter()
    app.execute(("play", HR_TWO, 0, 0, 2))  # made=0, row 2: the second tape of the first artist
    app.execute(("play", HR_TWO, 1, 0))  # the Dial's Select names the second artist only
    messages = [app.inbox.get_nowait() for _ in range(4)]  # each play is followed by its "done"
    first, second = messages[0][1], messages[2][1]
    assert app._adapter.inserted == ["a2", "b1"]
    assert (first.shownum, first.index, second.shownum, second.index) == (0, 2, 1, 1)


def test_holds__back_stop_month_and_30_s_of_idle_close_the_list_to_the_screen_it_left():
    rig = HoldRig().dial(fl_dt.date(1969, 3, 5))
    rig.hold("select")
    rig.turn("day", 1)
    rig.turn("day", 1)  # BACK, the row after the tapes
    rig.press("select")
    assert rig.ctl.state == "dial" and isinstance(rig.last, fl_anim.Dial)
    for closer in ("stop", "month"):
        rig.hold("select")
        rig.press(closer)
        assert rig.ctl.state == "dial", closer
    rig.hold("select")
    rig.after(29)
    assert rig.ctl.state == "tapes"
    rig.after(1.5)
    assert rig.ctl.state == "dial"
    assert rig.ctl.take_commands() == []


def test_holds__from_playing_the_list_marks_the_playing_tape_and_choosing_it_goes_back_to_playing():
    rig = HoldRig().start_show(HR_TWO)
    assert rig.ctl.label_for("select") == "HOLD: PICK A TAPE"
    rig.hold("select")
    assert rig.ctl.state == "tapes" and rig.last.draw().tobytes() == hr_tape_picture(0, playing=0)
    rig.press("select")
    assert rig.ctl.state == "playing" and isinstance(rig.last, fl_anim.Spin)
    assert rig.ctl.take_commands() == []  # the tape that plays is not loaded again


def test_holds__play_goes_to_a_random_show_and_20_years_of_the_band_then_travel():
    rig = HoldRig(rng=hr_random.Random(3)).dial()
    assert rig.ctl.label_for("play_pause") == "HOLD: RANDOM SHOW"
    iso = hr_random.Random(3).choice(FLOW_DATES)
    rig.hold("play_pause")
    trip = rig.last
    first, last = hr_theme.year_range("GratefulDead")
    assert isinstance(trip, fl_anim.RandomTrip) and len(trip.years) == 20
    assert all(first <= y <= last for y in trip.years)
    assert trip.show.date == (int(iso[5:7]), int(iso[8:]), int(iso[:4]))
    assert rig.ctl.state == "travel" and rig.ctl.take_commands() == [("play", iso, 0)]
    rig.ctl.on_playing(fl_states.Tape("GratefulDead", fl_dt.date.fromisoformat(iso), titles=FLOW_TITLES))
    assert isinstance(rig.last, fl_anim.Landing) and rig.ctl.state == "playing"


def test_holds__day_turns_the_screen_off_and_any_control_wakes_the_screen_it_left_and_nothing_else():
    rig = HoldRig().dial()
    assert rig.ctl.label_for("day") == "HOLD: SCREEN OFF"
    rig.hold("day")
    assert rig.ctl.state == "sleep" and rig.calls("sleep") == [None]
    assert all(rig.ctl.label_for(c) is None for c in HR_CONTROLS)
    rig.press("select")  # on a Dial this would start a show
    assert rig.ctl.state == "dial" and isinstance(rig.calls("wake")[0], fl_anim.Dial)
    assert rig.ctl.take_commands() == []
    show = HoldRig().start_show()
    show.run(1)
    show.hold("day")
    assert show.ctl.take_commands() == []  # the audio goes on
    show.press("play_pause")  # would pause
    assert show.ctl.state == "playing" and isinstance(show.calls("wake")[0], fl_anim.Spin)
    assert show.ctl.take_commands() == []
    show.hold("day")
    show.turn("year", 1)  # a knob wakes too, and does not open the Dial
    assert show.ctl.state == "playing" and len(show.calls("wake")) == 2


def test_holds__an_hour_with_nothing_playing_turns_the_screen_off_and_mutes_the_jack():
    rig = HoldRig().dial()
    rig.after(3599)
    assert rig.ctl.state == "dial" and rig.calls("sleep") == []
    rig.after(2)
    assert rig.ctl.state == "sleep" and rig.calls("sleep") == [None]
    assert rig.ctl.take_commands() == [("audio_device", "null")]
    rig.press("stop")
    assert rig.ctl.state == "dial"
    playing = HoldRig(visuals=False).start_show()
    playing.after(4000)
    assert playing.ctl.state == "playing" and playing.calls("sleep") == []  # a show is playing: the screen stays


class MuteJack:
    """A jack player that knows only the two calls of the mute."""

    def __init__(self, device):
        self.device, self.sets = device, []

    def get_prop(self, name):
        assert name == "audio-device"
        return self.device

    def _set_property(self, name, value):
        self.sets.append((name, value))


@pytest.mark.parametrize("device, muted", [("alsa/plughw:0", True), (None, True), ("null", False), ("pulse", False)])
def test_holds__the_mute_is_skipped_when_the_jack_is_already_null_or_pulse(device, muted):
    app = make_app(RecordingRenderer(), AppClock())
    jack = MuteJack(device)
    app._adapter = fl_adapters.PlayerAdapter(jack)
    app.execute(("audio_device", "null"))
    assert jack.sets == ([("audio-device", "null")] if muted else [])


def test_holds__the_mute_does_nothing_on_sonos(monkeypatch):
    app = make_app(RecordingRenderer(), AppClock())
    jack = MuteJack("alsa")
    app._adapter = fl_adapters.PlayerAdapter(jack)
    monkeypatch.setattr(fl_adapters.PlayerAdapter, "is_sonos", property(lambda self: True))
    app.execute(("audio_device", "null"))
    assert jack.sets == []


def test_holds__the_select_label_follows_the_dialled_date_and_stop_year_and_month_holds_do_nothing():
    rig = HoldRig().dial(fl_dt.date(1969, 3, 5))
    assert rig.ctl.label_for("select") == "HOLD: PICK A TAPE"
    posted = len(rig.renderer.posts)
    for control in ("stop", "year", "month"):
        rig.hold(control)
    assert rig.ctl.state == "dial" and len(rig.renderer.posts) == posted and rig.ctl.take_commands() == []
    rig.press("day")  # the next show has one tape
    assert rig.ctl.label_for("select") is None

# --- ambient: S20 -----------------------------------------------------------------------------------------


def am_kinds(rig, start=0):
    return [type(r).__name__ for r in rig.renderer.requests()[start:]]


def am_commands(rig):
    """The player commands but the save the controller sends every 5 s."""
    return [c for c in rig.ctl.take_commands() if c != ("save",)]


def test_ambient__opens_after_the_delay_with_opening_then_ambient():
    rig = HoldRig(ambient_delay_s=30, pre_for=lambda kind, view: ("built", kind)).start_show()
    rig.run(29)
    assert rig.ctl.state == "playing"
    rig.run(1)
    posted = am_kinds(rig).index("Opening")
    assert rig.ctl.state == "ambient" and am_kinds(rig, posted) == ["Opening", "Ambient"]
    opening, ambient = rig.renderer.requests()[posted:]
    assert opening.show == ambient.show and opening.pre == ("built", "opening")
    assert (ambient.step, ambient.caption) == (0, False)
    assert all(rig.ctl.label_for(c) is None for c in HR_CONTROLS)


def test_ambient__any_input_restarts_the_timer_and_a_screen_change_does_too():
    rig = HoldRig(ambient_delay_s=30).start_show()
    rig.run(25)
    rig.ctl.handle(rig.event("hold_progress", "day", label="HOLD: X"))  # an input of any kind
    rig.hold("day", kind="hold_cancel")
    rig.run(29)
    assert rig.ctl.state == "playing"
    rig.run(1)
    assert rig.ctl.state == "ambient"


def test_ambient__only_opens_on_playing_with_visuals_on():
    off = HoldRig(visuals=False, ambient_delay_s=10).start_show()
    off.run(60)
    assert off.ctl.state == "playing"
    dial = HoldRig(ambient_delay_s=10).dial()
    dial.after(60)
    assert dial.ctl.state == "dial"
    paused = HoldRig(ambient_delay_s=10).start_show()
    paused.press("play_pause")
    paused.run(60)
    assert paused.ctl.state == "paused"


def test_ambient__a_track_change_steps_the_scene_with_a_caption_and_180_s_without_one_steps_it_again():
    rig = HoldRig(ambient_delay_s=10).start_show()
    rig.run(10)
    assert rig.ctl.state == "ambient"
    posted = len(rig.renderer.posts)
    rig.run(1, track=1)
    changed = rig.renderer.requests()[posted:]
    assert [(r.step, r.caption) for r in changed if isinstance(r, fl_anim.Ambient)][0] == (1, True)
    posted = len(rig.renderer.posts)
    rig.run(150, track=1)
    steps = {r.step for r in rig.renderer.requests()[posted:] if isinstance(r, fl_anim.Ambient)}
    assert steps == {1}  # progress posts keep the step
    posted = len(rig.renderer.posts)
    rig.run(40, track=1)
    later = [r for r in rig.renderer.requests()[posted:] if isinstance(r, fl_anim.Ambient)]
    assert (later[0].step, later[0].caption) == (1, False) and (2, False) in {(r.step, r.caption) for r in later}


def test_ambient__ffwd_closes_it_and_skips_once_with_no_seek():
    rig = HoldRig(ambient_delay_s=10).start_show()
    rig.run(10)
    old, posted = rig.ctl.screen, len(rig.renderer.posts)
    rig.press("ffwd")
    assert rig.ctl.state == "playing" and am_kinds(rig, posted)[0] == "Closing"
    rig.after(0.7)
    rig.ctl.handle(InputEvent("repeat", "ffwd", rig.clock(), old))  # the held key goes on: not this screen
    rig.ctl.handle(InputEvent("hold", "ffwd", rig.clock(), old))
    assert am_commands(rig) == [("jump_to", 1)]


def test_ambient__pause_posts_closing_and_the_paused_spin_0_6_s_later():
    rig = HoldRig(ambient_delay_s=10).start_show()
    rig.run(10)
    posted = len(rig.renderer.posts)
    rig.press("play_pause")
    assert am_kinds(rig, posted) == ["Closing"] and am_commands(rig) == [("pause",)]
    rig.after(0.5)
    assert am_kinds(rig, posted) == ["Closing"]
    rig.after(0.2)
    assert am_kinds(rig, posted) == ["Closing", "Spin"] and rig.last.state == "pause"


def test_ambient__stop_and_the_end_of_the_show_do_the_same():
    stop = HoldRig(ambient_delay_s=10).start_show()
    stop.run(10)
    posted = len(stop.renderer.posts)
    stop.press("stop")
    stop.after(0.7)
    assert am_kinds(stop, posted) == ["Closing", "Spin"] and stop.last.state == "stop"
    ended = HoldRig(ambient_delay_s=10).start_show()
    ended.run(10)
    posted = len(ended.renderer.posts)
    ended.ctl.on_ended()
    assert am_kinds(ended, posted) == ["Closing"]
    ended.after(0.7)
    assert am_kinds(ended, posted) == ["Closing", "Spin"] and ended.last.state == "ended"


def test_ambient__a_date_knob_goes_straight_to_the_dial_with_no_closing():
    rig = HoldRig(ambient_delay_s=10).start_show()
    rig.run(10)
    posted = len(rig.renderer.posts)
    rig.turn("day", 1)
    assert rig.ctl.state == "dial" and am_kinds(rig, posted) == ["Dial"]


def test_ambient__a_slow_ambient_scene_turns_it_off_until_restart_and_other_names_are_ignored():
    other = HoldRig(ambient_delay_s=10).start_show()
    other.ctl.on_slow_scene("Travel", 5.0)
    other.run(10)
    assert other.ctl.state == "ambient"
    rig = HoldRig(ambient_delay_s=10).start_show()
    rig.ctl.on_slow_scene("Ambient", 5.0)
    rig.run(120)
    assert rig.ctl.state == "playing" and "Opening" not in am_kinds(rig)

# --- notices: S17, S18, S19, Rolled back and Month ---------------------------------------------------------

NT_SONOS = ("SONOS", "Can't find Kitchen", "Playing on this box instead.")
NT_ROLLED = ("UPDATE", "Rolled back", "The last update was undone.")
NT_NOWIFI = ("NO WI-FI", "Can't reach the archive", "Music resumes on its own")


def nt_shows(rig, texts):
    """True when the last request is the notice screen with these texts, drawn."""
    return isinstance(rig.last, fl_anim.Static) and rig.last.draw().tobytes() == hr_screens.notice(*texts).tobytes()


def nt_raise(rig, kind):
    """Bring up the notice `kind` on a rig that has a Dial or Playing screen."""
    if kind == "sonos":
        rig.ctl.on_sonos_missing("Kitchen")
        rig.after(0.1)
    else:
        rig.ctl.on_rolled_back()
        rig.after(0.1)


def test_notices__sonos_missing_shows_4_s_on_the_first_screen_that_can_take_it():
    rig = HoldRig()
    rig.ctl.on_sonos_missing("Kitchen")  # the box is still starting
    rig.after(1)
    assert rig.ctl.state == "boot"
    rig.dial()
    rig.after(0.1)
    assert rig.ctl.state == "notice" and nt_shows(rig, NT_SONOS)
    rig.after(3.8)
    assert rig.ctl.state == "notice"
    rig.after(0.2)
    assert rig.ctl.state == "dial" and isinstance(rig.last, fl_anim.Dial)
    rig.after(10)
    assert rig.ctl.state == "dial"  # shown once


def test_notices__rolled_back_shows_5_s_and_month_has_no_notice():
    rig = HoldRig().dial()
    rig.ctl.on_rolled_back()
    rig.after(0.1)
    assert nt_shows(rig, NT_ROLLED)
    rig.after(4.7)
    assert rig.ctl.state == "notice"
    rig.after(0.4)
    assert rig.ctl.state == "dial"
    rig.press("month")
    assert rig.ctl.state == "menu"  # the Month notice is gone: Month opens the menu
    rig.press("month")
    assert rig.ctl.state == "dial"


def test_notices__month_opens_the_menu_on_the_dial_and_on_both_playing_screens_and_a_notice_ignores_it():
    for rig in (HoldRig().dial(), HoldRig().start_show()):
        rig.press("month")
        assert rig.ctl.state == "menu" and not any(nt_shows(rig, t) for t in (NT_SONOS, NT_ROLLED, NT_NOWIFI))
    paused = HoldRig().start_show()
    paused.press("play_pause")
    assert paused.ctl.state == "paused"
    paused.press("month")
    assert paused.ctl.state == "menu"
    paused.press("month")
    assert paused.ctl.state == "paused"  # back on the screen it came from
    noticed = HoldRig().dial()
    noticed.ctl.on_rolled_back()
    noticed.after(0.1)
    noticed.press("month")  # a notice takes any control as a close, and Month opens nothing
    assert noticed.ctl.state == "dial"


@pytest.mark.parametrize("kind", ["sonos", "rollback"])
@pytest.mark.parametrize("control", HR_CONTROLS)
def test_notices__any_control_closes_a_timed_notice_and_does_nothing_else(kind, control):
    rig = HoldRig().start_show()
    nt_raise(rig, kind)
    assert rig.ctl.state == "notice"
    rig.ctl.take_commands()
    rig.press(control)
    assert rig.ctl.state == "playing" and isinstance(rig.last, fl_anim.Spin) and rig.last.state == "play"
    assert rig.ctl.take_commands() == []  # no pause, no stop, no skip
    nt_raise(rig, kind)
    rig.turn("day", 1)  # a knob closes it too and does not open the Dial
    assert rig.ctl.state == "playing"


def test_notices__couldnt_play_is_never_timed_select_retries_stop_and_month_leave_a_knob_opens_the_dial_others_do_nothing():
    rig = HoldRig().dial()
    rig.go_to("1971-06-01")
    rig.press("select")
    rig.ctl.take_commands()
    rig.after(60.5)
    assert rig.ctl.state == "cantplay"
    assert nt_shows(rig, ("COULDN'T PLAY", "JUN 1, 1971", "SELECT tries again \u00b7 STOP goes back"))
    rig.after(600)
    assert rig.ctl.state == "cantplay"
    posted = len(rig.renderer.posts)
    for control in ("play_pause", "ffwd", "rewind", "day", "year"):
        rig.press(control)
    assert rig.ctl.state == "cantplay" and len(rig.renderer.posts) == posted and rig.ctl.take_commands() == []
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.ctl.take_commands() == [("play", "1971-06-01", 0)]
    rig.ctl.on_player_error()
    assert rig.ctl.state == "cantplay"
    rig.turn("month", 1)
    assert rig.ctl.state == "dial" and isinstance(rig.last, fl_anim.Dial)


def test_notices__no_wifi_retries_every_10_s_plays_on_its_own_and_any_control_closes_it():
    rig = HoldRig().dial()
    rig.go_to("1971-06-01")
    rig.press("select")
    rig.ctl.take_commands()
    rig.ctl.call_done("play")  # the first try came back with no network
    rig.ctl.on_no_wifi()
    assert rig.ctl.state == "notice" and nt_shows(rig, NT_NOWIFI)
    rig.after(9.5)
    assert rig.ctl.take_commands() == []
    rig.after(0.6)
    assert rig.ctl.take_commands() == [("play", "1971-06-01", 0)]
    rig.after(10)  # that try has not returned: no second one on top of it
    assert rig.ctl.take_commands() == []
    rig.ctl.call_done("play")
    rig.after(10)
    assert rig.ctl.take_commands() == [("play", "1971-06-01", 0)]
    assert rig.ctl.state == "notice"  # nothing ends it but a retry that works
    rig.ctl.on_playing(fl_states.Tape("GratefulDead", fl_dt.date(1971, 6, 1), titles=FLOW_TITLES))
    assert rig.ctl.state == "playing" and isinstance(rig.last, fl_anim.Landing)
    closed = HoldRig().dial()
    closed.go_to("1971-06-01")
    closed.press("select")
    closed.ctl.on_no_wifi()
    closed.ctl.take_commands()
    closed.press("year")
    assert closed.ctl.state == "dial" and ("stop",) in closed.ctl.take_commands()
    closed.after(30)
    assert closed.ctl.take_commands() == []  # closed: no more tries

# --- settings: ui.json, brightness and band overrides ------------------------------------------------------

import logging as settings_logging
import threading as settings_threading

from timemachine.ui import scenes as settings_scenes
from timemachine.ui import settings as ui_settings
from timemachine.ui import theme as settings_theme
from timemachine.ui import viz as settings_viz

GOOD_BAND = {"name": "Osees", "accent": [10, 20, 30], "palette": [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]],
             "scenes": ["ripple", "tunnel"], "years": [2000, 2020],
             "eras": [[1990, [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]],
                      [2010, [[11, 12, 13], [14, 15, 16], [17, 18, 19], [20, 21, 22]]]],
             "cues": [[["wharf rat", "dark star"], "ripple"], [["drums"], "tunnel"]]}


@pytest.fixture
def overrides_reset():
    """The theme's overrides are module state: start and end every test that sets them with none."""
    settings_theme.set_overrides(None)
    yield
    settings_theme.set_overrides(None)


def write_settings(tmp_path, text):
    path = tmp_path / ".gizzstream" / "ui.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    return path


def test_settings__defaults_for_a_missing_file(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("HOME", str(tmp_path))
    with caplog.at_level(settings_logging.INFO):
        got = ui_settings.load()
    assert got == ui_settings.Settings(visuals=True, ambient_delay_s=45, fps_cap=20, seen_dial_hint=False,
                                       brightness=0.65, bands={}, look="paper")
    assert ui_settings.default_path() == str(tmp_path / ".gizzstream" / "ui.json")
    assert len(caplog.records) == 1


@pytest.mark.parametrize("text", ["{not json", "[1, 2]", "", "null", '"visuals"'])
def test_settings__a_broken_file_gives_the_defaults_and_one_log_line(tmp_path, caplog, text):
    path = write_settings(tmp_path, text)
    with caplog.at_level(settings_logging.INFO):
        got = ui_settings.load(path)
    assert got == ui_settings.Settings(look="paper")
    assert len(caplog.records) == 1


def test_settings__a_wrong_typed_key_gets_its_default_and_the_rest_is_kept(tmp_path, caplog):
    path = write_settings(tmp_path, json.dumps({
        "visuals": "yes", "ambient_delay_s": True, "fps_cap": 12.5, "seen_dial_hint": True, "brightness": 0.5,
        "bands": [1]}))
    with caplog.at_level(settings_logging.INFO):
        got = ui_settings.load(path)
    assert got == ui_settings.Settings(seen_dial_hint=True, brightness=0.5, look="paper")
    assert len(caplog.records) == 4  # the three wrong keys and the bands


def test_settings__the_write_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / ".gizzstream" / "ui.json"
    replaced = []
    real_replace = os.replace

    def spy(source, target):
        # At this moment the target must not hold the new text yet, and the temp file is beside it
        replaced.append((os.path.dirname(source), str(target), path.exists()))
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", spy)
    assert ui_settings.save(ui_settings.Settings(brightness=0.4), path) is True
    assert replaced == [(str(path.parent), str(path), False)]
    assert ui_settings.load(path).brightness == 0.4
    assert [p.name for p in path.parent.iterdir()] == ["ui.json"]

    # A write that fails leaves the old file whole and no temp file behind
    def boom(source, target):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)
    assert ui_settings.save(ui_settings.Settings(brightness=0.9), path) is False
    assert ui_settings.load(path).brightness == 0.4
    assert [p.name for p in path.parent.iterdir()] == ["ui.json"]


def test_settings__seen_dial_hint_is_kept_after_a_save(tmp_path):
    path = tmp_path / ".gizzstream" / "ui.json"
    first = ui_settings.load(path)
    assert first.seen_dial_hint is False
    first.seen_dial_hint = True
    assert ui_settings.save(first, path)
    assert ui_settings.load(path).seen_dial_hint is True
    assert json.loads(path.read_text())["brightness"] == 0.65


def test_settings__a_save_keeps_what_the_owner_wrote_and_changes_only_the_key_the_app_sets(tmp_path, caplog):
    path = tmp_path / ".gizzstream" / "ui.json"
    path.parent.mkdir()
    written = {
        "visuals": False, "brightness": "bright", "colour_note": {"mine": [1, 2]},  # a wrong type and an unknown key
        "bands": {"GratefulDead": {"accent": [1, 2, 3], "scenes": ["nope"]}, "Phish": {"name": ""}, "x": 5},
    }
    path.write_text(json.dumps(written))
    loaded = ui_settings.load(path, known=["GratefulDead", "Phish"])
    assert loaded.bands == {"GratefulDead": {"accent": [1, 2, 3]}}  # the checked copy drops the bad parts
    loaded.seen_dial_hint = True
    assert ui_settings.save(loaded, path) is True
    assert json.loads(path.read_text()) == {**written, "seen_dial_hint": True}
    again = ui_settings.load(path, known=["GratefulDead", "Phish"])
    assert again.seen_dial_hint is True and again.visuals is False and again.bands == loaded.bands


def test_settings__a_save_writes_a_band_change_and_a_file_that_was_broken_becomes_the_settings(tmp_path):
    path = tmp_path / ".gizzstream" / "ui.json"
    path.parent.mkdir()
    path.write_text("{ not json")
    loaded = ui_settings.load(path)
    loaded.fps_cap = 12
    assert ui_settings.save(loaded, path) is True
    assert json.loads(path.read_text())["fps_cap"] == 12
    again = ui_settings.load(path)
    again.bands = {"Phish": {"name": "Phish"}}
    assert ui_settings.save(again, path) is True
    assert json.loads(path.read_text())["bands"] == {"Phish": {"name": "Phish"}}
    assert (path.parent / "ui.json.broken").read_text() == "{ not json"


@pytest.mark.parametrize("text", [b"{ not json", b"[1, 2]", b"", b"\xff\xfe\x00"])
def test_settings__a_broken_file_is_kept_as_ui_json_broken_and_a_second_save_leaves_it(tmp_path, text):
    path = tmp_path / ".gizzstream" / "ui.json"
    path.parent.mkdir()
    path.write_bytes(text)
    loaded = ui_settings.load(path)
    assert ui_settings.save(loaded, path) is True
    kept = path.parent / "ui.json.broken"
    assert kept.read_bytes() == text
    assert json.loads(path.read_text())["brightness"] == 0.65
    kept.write_bytes(b"marker")
    loaded.fps_cap = 10
    assert ui_settings.save(loaded, path) is True
    assert kept.read_bytes() == b"marker"
    assert json.loads(path.read_text())["fps_cap"] == 10


def test_settings__a_newer_broken_file_replaces_an_older_broken_copy(tmp_path):
    path = write_settings(tmp_path, "{ new")
    (path.parent / "ui.json.broken").write_text("old")
    assert ui_settings.save(ui_settings.load(path), path) is True
    assert (path.parent / "ui.json.broken").read_text() == "{ new"


def test_settings__a_missing_file_makes_no_broken_copy(tmp_path):
    path = tmp_path / ".gizzstream" / "ui.json"
    assert ui_settings.save(ui_settings.Settings(), path) is True
    assert sorted(p.name for p in path.parent.iterdir()) == ["ui.json"]


def test_settings__a_readable_file_makes_no_broken_copy(tmp_path):
    path = write_settings(tmp_path, "{}")
    assert ui_settings.save(ui_settings.load(path), path) is True
    assert sorted(p.name for p in path.parent.iterdir()) == ["ui.json"]


def test_settings__a_failed_rename_logs_the_type_and_the_save_still_goes(tmp_path, monkeypatch, caplog):
    path = write_settings(tmp_path, "{ not json")
    real_replace = os.replace

    def refuse_broken(source, target):
        if str(target).endswith(".broken"):
            raise PermissionError(13, "secret detail")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", refuse_broken)
    with caplog.at_level(settings_logging.WARNING):
        assert ui_settings.save(ui_settings.Settings(), path) is True
    assert [r.getMessage() for r in caplog.records] == [
        "ui.json could not be kept as ui.json.broken (PermissionError, code 13)"]
    assert json.loads(path.read_text())["fps_cap"] == 20


def test_settings__a_file_that_cannot_be_read_is_not_replaced_and_the_save_returns_false(tmp_path, monkeypatch, caplog):
    path = write_settings(tmp_path, '{"fps_cap": 7, "mine": 1}')
    real_open = open

    def deny_read(file, *args, **kwargs):
        if str(file) == str(path):
            raise PermissionError(13, "secret detail")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr("builtins.open", deny_read)
    with caplog.at_level(settings_logging.WARNING):
        assert ui_settings.save(ui_settings.Settings(), path) is False
    monkeypatch.undo()
    assert [r.getMessage() for r in caplog.records] == [
        "ui.json could not be read, so it is not replaced (PermissionError, code 13)"]
    assert json.loads(path.read_text()) == {"fps_cap": 7, "mine": 1}
    assert sorted(p.name for p in path.parent.iterdir()) == ["ui.json"]


def test_settings__a_file_that_cannot_be_read_gives_the_defaults_and_one_log_line_by_type(tmp_path, monkeypatch, caplog):
    path = write_settings(tmp_path, '{"fps_cap": 7, "mine": 1}')
    real_open = open

    def deny_read(file, *args, **kwargs):
        if str(file) == str(path):
            raise PermissionError(13, "secret detail")
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr("builtins.open", deny_read)
    with caplog.at_level(settings_logging.INFO):
        loaded = ui_settings.load(path)
    monkeypatch.undo()
    assert loaded == ui_settings.Settings(look="paper")  # the defaults, not the 7 that is in the file
    assert [r.getMessage() for r in caplog.records] == [
        "ui.json could not be read (PermissionError); using the defaults"]
    assert "secret detail" not in caplog.text and str(path) not in caplog.text


def test_settings__overrides_reach_theme_band_and_the_scenes(tmp_path, overrides_reset):
    before = (settings_theme.band("Phish"), settings_theme.year_range("Phish"), settings_scenes.band_scenes("Phish"),
              settings_viz.show_scenes("Phish", (1999, 12, 31)))
    path = write_settings(tmp_path, json.dumps({"bands": {"Phish": GOOD_BAND}}))
    loaded = ui_settings.load(path)
    assert loaded.bands == {"Phish": GOOD_BAND}
    ui_settings.apply(loaded)
    assert settings_theme.band("Phish") == ("Osees", (10, 20, 30), [(1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)])
    assert settings_theme.year_range("Phish") == (2000, 2020)
    assert settings_scenes.band_scenes("Phish") == ["ripple", "tunnel"]
    assert sorted(settings_viz.show_scenes("Phish", (1999, 12, 31))) == ["ripple", "tunnel"]
    assert settings_theme.band("GratefulDead") == settings_theme.band("GratefulDead", {})  # other bands unchanged
    # An argument still wins over the set overrides
    assert settings_theme.band("Phish", {}) == before[0]
    # None puts today's values back
    settings_theme.set_overrides(None)
    assert settings_theme.overrides() is None
    assert (settings_theme.band("Phish"), settings_theme.year_range("Phish"), settings_scenes.band_scenes("Phish"),
            settings_viz.show_scenes("Phish", (1999, 12, 31))) == before


def test_settings__a_bad_override_is_dropped_with_a_log_line_and_the_rest_kept(caplog):
    bands = {
        "Phish": {**GOOD_BAND, "scenes": ["ripple", "no_such_scene"], "accent": [1, 2, 256],
                  "palette": [[1, 2, 3]] * 3, "years": [1999], "colour": [1, 2, 3],
                  "eras": [[1990, GOOD_BAND["palette"]], [1990, GOOD_BAND["palette"]]], "cues": [[["drums"], "nope"]]},
        "Osees": {"accent": [True, 0, 0]},
        "Gizz": "red",
        "": GOOD_BAND,
        "GratefulDead": GOOD_BAND,
    }
    with caplog.at_level(settings_logging.INFO):
        got = ui_settings.validate_bands(bands)
    assert got == {"Phish": {"name": "Osees"}, "GratefulDead": GOOD_BAND}
    # one line per bad field, and one per bad entry
    assert len(caplog.records) == 7 + 1 + 1 + 1
    assert ui_settings.validate_bands(bands, known={"Phish"}) == {"Phish": {"name": "Osees"}}
    assert ui_settings.validate_bands("Phish") == {}
    # a bad scene is dropped before it can reach make_scene, so a screen is drawn from the table
    ui_settings.apply(ui_settings.Settings(bands=got))
    try:
        assert settings_scenes.band_scenes("Phish") == settings_scenes.BAND_SCENES["Phish"]
    finally:
        settings_theme.set_overrides(None)


def test_settings__every_scene_of_the_table_is_accepted_and_nothing_else():
    names = list(settings_scenes.SCENES)
    assert len(names) == 28
    assert ui_settings.validate_bands({"Phish": {"scenes": names}}) == {"Phish": {"scenes": names}}
    for bad in ("Swirl", "swirl ", "", None, 3):
        assert ui_settings.validate_bands({"Phish": {"scenes": ["swirl", bad]}}) == {}


def test_settings__each_thread_has_its_own_font_objects():
    mine = settings_theme.TEXT(12)
    assert settings_theme.TEXT(12) is mine
    seen = []
    worker = settings_threading.Thread(target=lambda: seen.extend([settings_theme.TEXT(12), settings_theme.TEXT(12)]))
    worker.start()
    worker.join(5)
    assert seen[0] is seen[1]
    assert seen[0] is not mine

# --- prebuilt: Landing, Opening and Closing built ahead as panel bytes -------------------------------------

import threading as pre_threading  # noqa: E402

from PIL import Image as PreImage  # noqa: E402

from timemachine.ui import anim as pre_anim  # noqa: E402
from timemachine.ui import display as pre_display  # noqa: E402
from timemachine.ui import prebuild as pre_build  # noqa: E402
from timemachine.ui import screens as pre_screens  # noqa: E402

PRE_SHOW = ("GratefulDead", (5, 8, 1977))
# The show as the renderer holds it at draw time: another track, position and room than at build time
PRE_LIVE = pre_screens.ShowView(PRE_SHOW[0], PRE_SHOW[1], venue="Barton Hall", track="Scarlet Begonias", n=3, N=12,
                                frac=0.42, sbd=True, flac=True, room="Kitchen", offline=True)


def pre_turns():
    """The record's turn at each Opening frame, worked out as the live run does."""
    total, turns = 0.0, []
    for k in range(pre_anim.OPENING_FRAMES):
        total += pre_anim.STEP * max(0.0, 1 - k / pre_anim.COAST_FRAMES)
        turns.append(total)
    return turns


def pre_live(kind, i, align=0):
    """The live picture of frame `i`, from the screens' own landing, opening and closing."""
    blank = PreImage.new("RGB", (pre_screens.W, pre_screens.H))
    if kind == "Landing":
        return pre_screens.landing(PRE_LIVE, i, (i + 1) * pre_anim.STEP, blank)
    if kind == "Opening":
        return pre_screens.opening(PRE_LIVE, i, align * pre_anim.STEP + pre_turns()[i], 0.0, None)
    return pre_screens.closing(PRE_LIVE, i, i * pre_anim.STEP, blank)


def pre_built(kind, rotation=90, align=None):
    p = pre_build.Prebuilt(kind, *PRE_SHOW, rotation, align)
    b = pre_build.Builder(rotation)
    b._jobs.put(p)
    while b.step():  # no thread: one call, one frame
        pass
    return p


def pre_frames(kind):
    """The frames built without a view: the record frames and Opening's scene frames, not the text frames."""
    return list(pre_build.RECORD[kind]) + list(pre_build.SCENE[kind])


def check_bytes_equal_live(kind, align=None):
    for rotation in (90, 270):
        p = pre_built(kind, rotation, align)
        assert p.ready and p.finished.is_set()
        assert sorted(p.frames) == pre_frames(kind)
        for i in pre_build.RECORD[kind]:  # the text and scene frames are compared in test_ui_menus
            got = p.frames[i]
            assert got == pre_display.pack_panel(pre_live(kind, i, p.angle_index), rotation), (kind, i, rotation)


def test_prebuilt__landing_bytes_equal_the_live_frames_4_to_11_at_both_rotations():
    check_bytes_equal_live("Landing")


def test_prebuilt__opening_bytes_equal_the_live_frames_4_to_13_from_angle_0_and_from_another():
    check_bytes_equal_live("Opening")
    check_bytes_equal_live("Opening", align=7)


def test_prebuilt__closing_bytes_equal_the_live_frames_3_to_8_at_both_rotations():
    check_bytes_equal_live("Closing")


def test_prebuilt__frames_are_built_on_the_builder_thread_and_not_the_renderer_thread(monkeypatch):
    names = []
    real = pre_display.pack_panel
    monkeypatch.setattr(pre_display, "pack_panel", lambda im, rotation: names.append(pre_threading.current_thread().name)
                        or real(im, rotation))
    b = pre_build.Builder(90)
    p = pre_build.Prebuilt("Closing", *PRE_SHOW, 90)
    try:
        b.queue(p)
        assert p.finished.wait(10)
    finally:
        b.stop()
    assert names == ["ui-prebuild"] * len(pre_frames("Closing"))
    assert p.ready and not b._thread.is_alive()


def test_prebuilt__a_show_change_cancels_what_is_building_and_what_is_queued(monkeypatch):
    calls = []
    real = pre_display.pack_panel
    monkeypatch.setattr(pre_display, "pack_panel", lambda im, rotation: calls.append(1) or real(im, rotation))
    b = pre_build.Builder(90)
    first = pre_build.Prebuilt("Landing", *PRE_SHOW, 90)
    queued = pre_build.Prebuilt("Closing", *PRE_SHOW, 90)
    b._jobs.put(first)
    b._jobs.put(queued)
    assert b.step() and b.step()
    assert len(first.frames) == 2 and first.frame(4) is not None
    first.cancel()
    queued.cancel()  # the show changed: both holders go
    while b.step():
        pass
    assert len(calls) == 2  # no frame was made after the cancel, and none for the queued one
    assert first.cancelled and first.frames == {} and first.frame(4) is None and not first.ready
    assert first.finished.is_set() and queued.finished.is_set() and queued.frames == {}


from .test_ui_render import panel_matches as pre_panel_matches  # noqa: E402
from .test_ui_render import play as pre_play  # noqa: E402
from .test_ui_render import rig as pre_rig  # noqa: E402
from .test_ui_render import tick as pre_tick  # noqa: E402


def pre_spy(g, monkeypatch, kind):
    """The bytes the renderer pushes with push_rotated; each is checked against the live frame it stands for."""
    calls = []
    real = g.disp.push_rotated

    def spy(panel, *box):
        ok = real(panel, *box)
        calls.append(panel)
        if len(calls) <= len(pre_build.RECORD[kind]):  # the scene frames are compared in test_ui_menus
            pre_panel_matches(g, pre_live(kind, pre_build.RECORD[kind][len(calls) - 1], 20))
        return ok

    monkeypatch.setattr(g.disp, "push_rotated", spy)
    return calls


def test_prebuilt__a_frame_that_is_missing_or_a_holder_that_was_cancelled_is_drawn_live():
    p = pre_built("Landing")
    del p.frames[6]
    run = pre_anim.Landing(PRE_LIVE, p).start({})
    assert run.frame(4).panel == p.frames[4] and callable(run.frame(4).image)  # kept as bytes, the picture is lazy
    miss = run.frame(6)
    assert miss.panel is None and not callable(miss.image)  # no bytes: the picture itself
    assert run.frame(2).panel is None  # outside the built range
    p.cancel()
    assert run.frame(4).panel is None and not callable(run.frame(4).image)


def test_prebuilt__an_opening_off_its_angle_is_drawn_live_and_on_it_snaps_to_it():
    p = pre_built("Opening", align=7)
    step, bytes_ = pre_anim.STEP, p.frames[4]
    off = pre_anim.Opening(PRE_LIVE, p, 7).start({pre_anim.ANGLE: 3 * step})
    assert off.frame(4).panel is None  # the record is somewhere else: the bytes would jump
    other = pre_anim.Opening(PRE_LIVE, p, 2).start({pre_anim.ANGLE: 7 * step})
    assert other.frame(4).panel is None  # the request waited for another angle than the one built
    shared = {pre_anim.ANGLE: 7 * step + 1e-9}  # the held angle is the last drawn one, to a rounding error
    on = pre_anim.Opening(PRE_LIVE, p, 7).start(shared)
    assert on.frame(4).panel == bytes_ and on.frame(2).panel is None
    assert shared[pre_anim.ANGLE] == pytest.approx((7 * step + pre_turns()[2]) % (2 * 3.141592653589793))  # frame 2 was the last drawn


@pytest.mark.parametrize("kind, request_type", [("Landing", pre_anim.Landing), ("Closing", pre_anim.Closing)])
def test_prebuilt__landing_and_closing_push_their_built_frames_with_the_live_text_of_the_moment(
        kind, request_type, make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    p = pre_built(kind, g.disp.rotation)  # built for the show as it was then; PRE_LIVE has another track and place
    calls = pre_spy(g, monkeypatch, kind)
    g.r.post(request_type(PRE_LIVE, p))
    for _ in range(40):
        pre_tick(g, fake_clock)
    assert calls == [p.frames[i] for i in pre_build.RECORD[kind]]  # those frames and no others, in order
    assert g.errors == []


def test_prebuilt__the_hold_bar_hides_nothing_the_frames_under_it_are_drawn_live(make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    p = pre_built("Landing", g.disp.rotation)
    calls = pre_spy(g, monkeypatch, "Landing")
    g.r.post(pre_anim.Landing(PRE_LIVE, p))
    for _ in range(4):
        pre_tick(g, fake_clock)
    g.r.hold("HOLD: RANDOM SHOW")
    for _ in range(30):
        pre_tick(g, fake_clock)
    assert calls == [] and g.errors == []  # the bar is on the picture: only a picture can carry it
    assert g.r._bar is not None


def test_prebuilt__a_resend_after_a_pushed_frame_sends_the_live_picture_of_that_frame(make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    p = pre_built("Landing", g.disp.rotation)
    calls = pre_spy(g, monkeypatch, "Landing")
    g.r.post(pre_anim.Landing(PRE_LIVE, p))
    while len(calls) < 3:
        pre_tick(g, fake_clock)
    assert callable(g.r._image)  # the frame left its picture to be made, and nothing made it
    g.r._resend_whole()
    pre_panel_matches(g, pre_live("Landing", 6))
    assert not callable(g.r._image)


def test_prebuilt__an_opening_over_a_playing_spin_waits_for_its_angle_and_then_pushes_the_bytes(
        make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    k = 20
    p = pre_built("Opening", g.disp.rotation, align=k)
    g.r.post(pre_anim.Spin(PRE_LIVE))
    pre_play(g, fake_clock, 0.5)
    here = round(g.r._shared[pre_anim.ANGLE] / pre_anim.STEP) % 36
    assert here != k  # there is something to wait for
    held, real = [], pre_anim.Opening.start
    monkeypatch.setattr(pre_anim.Opening, "start", lambda self, shared: held.append(shared[pre_anim.ANGLE]) or real(self, shared))
    calls = pre_spy(g, monkeypatch, "Opening")
    g.r.post(pre_anim.Opening(PRE_LIVE, p, k))
    pre_play(g, fake_clock, 4.0)
    assert len(held) == 1
    assert held[0] == pytest.approx(k * pre_anim.STEP % (2 * 3.141592653589793), abs=1e-6)  # started at the angle built for
    assert calls == [p.frame(i, PRE_LIVE) for i in pre_frames("Opening")]  # the scene frames carry the bar of the view
    assert g.errors == []

PRE_APP_DATE = (5, 8, 1977)
PRE_APP_TAPE = ("Grateful Dead", fl_dt.date(1977, 5, 8), 0, "Barton Hall", ("Scarlet Begonias", "Fire"), True, False, "", 1)


def pre_app_rig(g, fake_clock, **settings):
    """A real renderer and a real Builder behind an App, on the Dial of 8 May 1977 with Select pressed."""
    builder = pre_build.Builder(g.disp.rotation)
    app = make_app(g.r, fake_clock, builder=builder, settings=flow_settings.Settings(**settings))
    open_dial(app)
    app.controller.model.set_date(fl_dt.date(1977, 5, 8))
    select(app)
    holders = {"Landing": app._holders[("Landing", "Grateful Dead", PRE_APP_DATE)]}  # Opening and Closing are built later, near their own screens
    return app, builder, holders


def pre_app_pushes(g, monkeypatch):
    calls, real = [], g.disp.push_rotated
    monkeypatch.setattr(g.disp, "push_rotated", lambda panel, *box: calls.append(panel) or real(panel, *box))
    return calls


def test_prebuilt__the_app_flow_pushes_the_landing_bytes_the_holder_built_with_the_live_track_title(
        make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    app, builder, holders = pre_app_rig(g, fake_clock)
    try:
        assert holders["Landing"].finished.wait(60)  # built on ui-prebuild while the Travel runs
        pre_play(g, fake_clock, 0.3)
        calls = pre_app_pushes(g, monkeypatch)
        posted = []
        real_post = g.r.post
        monkeypatch.setattr(g.r, "post", lambda request, knob=False: posted.append(request) or real_post(request, knob))
        app.controller.on_playing(pre_app_tape())
        pre_play(g, fake_clock, 3.0)
        landing = next(r for r in posted if isinstance(r, pre_anim.Landing))
        assert landing.pre is holders["Landing"] and landing.show.track == "Scarlet Begonias"
        built = [holders["Landing"].frames[i] for i in pre_build.RECORD["Landing"]]
        assert calls[:len(built)] == built and g.errors == []
    finally:
        builder.stop(2.0)


def test_prebuilt__the_app_flow_opens_on_the_built_angle_and_then_pushes_the_opening_bytes(
        make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    app, builder, holders = pre_app_rig(g, fake_clock, ambient_delay_s=3)  # long enough for Landing to give way to Spin
    try:
        pre_play(g, fake_clock, 0.3)
        app.controller.on_playing(pre_app_tape())
        app.tick()  # delay 3 s less 3 s: the controller asks for the Opening, which starts building
        holders["Opening"] = app._holders[("Opening", "Grateful Dead", PRE_APP_DATE)]
        assert holders["Opening"].finished.wait(60)
        posted, held, real = [], [], pre_anim.Opening.start
        real_post = g.r.post
        monkeypatch.setattr(g.r, "post", lambda request, knob=False: posted.append(request) or real_post(request, knob))
        monkeypatch.setattr(pre_anim.Opening, "start",
                            lambda self, shared: held.append(shared.get(pre_anim.ANGLE)) or real(self, shared))
        calls = pre_app_pushes(g, monkeypatch)
        for _ in range(400):
            pre_play(g, fake_clock, 0.05)
            app.tick()
            if held:
                break
        assert held, "the ambient Opening never started"
        pre_play(g, fake_clock, 4.0)
        opening = next(r for r in posted if isinstance(r, pre_anim.Opening))
        assert opening.pre is holders["Opening"] and opening.align == holders["Opening"].angle_index
        assert held[0] == pytest.approx(opening.align * pre_anim.STEP % (2 * 3.141592653589793), abs=1e-6)
        built = [holders["Opening"].frames[i] for i in pre_build.RECORD["Opening"]]
        assert [c for c in calls if c in built] == built and g.errors == []
    finally:
        builder.stop(2.0)


def pre_app_tape():
    return fl_states.Tape(*PRE_APP_TAPE)


def pre_queue_rig(**settings):
    """An App on fakes whose builder only notes what is queued, with the Playing screen of 8 May 1977 reached."""
    builder = NoBuilder()
    app = make_app(RecordingRenderer(), AppClock(), builder=builder,
                   settings=flow_settings.Settings(seen_dial_hint=True, **settings))
    open_dial(app)
    app.controller.model.set_date(fl_dt.date(1977, 5, 8))
    return app, builder


def pre_queued(builder):
    """The kinds queued, each once, in the order they were first queued (a holder is queued again for new text)."""
    return list(dict.fromkeys(p.kind for p in builder.queued))


def pre_text_views(builder, kind):
    """The text views of the holder of `kind`, in order: the holder's `view` is what its text frames build for."""
    return [p.view for p in dict.fromkeys(builder.queued) if p.kind == kind and p.view is not None]


def test_prebuilt__the_landing_is_queued_at_the_play_dispatch_and_its_text_when_the_track_is_known():
    app, builder = pre_queue_rig()
    assert pre_queued(builder) == []
    select(app)
    assert pre_queued(builder) == ["Landing", "Art pack"] and pre_text_views(builder, "Landing") == []  # no track yet: record frames
    app.controller.on_playing(pre_app_tape())
    app.tick()
    assert pre_queued(builder) == ["Landing", "Art pack", "Opening"]  # the Opening's record and scene start with the show
    (view,) = pre_text_views(builder, "Landing")
    assert view.track == "Scarlet Begonias" and pre_text_views(builder, "Opening") == []
    assert len({id(p) for p in builder.queued if p.kind == "Landing"}) == 1  # the same holder, asked again


def test_prebuilt__the_opening_text_is_queued_3_s_before_the_ambient_delay_and_the_closing_when_it_opens():
    app, builder = pre_queue_rig(ambient_delay_s=10)
    select(app)
    app.controller.on_playing(pre_app_tape())
    app.clock.advance(6.9)
    app.tick()
    assert pre_queued(builder) == ["Landing", "Art pack", "Opening"] and pre_text_views(builder, "Opening") == []
    app.clock.advance(0.2)  # 7.1 s idle: delay less 3 s
    app.tick()
    assert pre_queued(builder) == ["Landing", "Art pack", "Opening"]
    assert [v.track for v in pre_text_views(builder, "Opening")] == ["Scarlet Begonias"]
    queued = len(builder.queued)
    app.clock.advance(2.0)
    app.tick()
    assert len(builder.queued) == queued and app.controller.state == "playing"  # not asked twice
    app.clock.advance(1.0)  # 10.1 s: Ambient opens
    app.tick()
    assert app.controller.state == "ambient" and pre_queued(builder) == ["Landing", "Art pack", "Opening", "Closing"]
    opening = next(r for r in app.renderer.requests() if isinstance(r, fl_anim.Opening))
    assert opening.pre is next(p for p in builder.queued if p.kind == "Opening")  # the one it was built ahead as


def test_prebuilt__input_in_the_idle_spell_moves_the_opening_ask_to_the_new_spell_without_a_second_holder():
    app, builder = pre_queue_rig(ambient_delay_s=10)
    select(app)
    app.controller.on_playing(pre_app_tape())
    app.clock.advance(7.5)
    app.tick()
    app.handle(InputEvent("press", "play_pause", app.clock(), app.controller.screen))  # a pause, then play again
    app.handle(InputEvent("press", "play_pause", app.clock(), app.controller.screen))
    app.clock.advance(7.5)
    app.tick()
    assert pre_queued(builder) == ["Landing", "Art pack", "Opening"]  # the holder of that show is the same one


def test_prebuilt__an_ambient_that_only_repeats_the_openings_hand_over_is_not_posted_and_the_opening_stays():
    app, builder = pre_queue_rig(ambient_delay_s=5)
    select(app)
    app.controller.on_playing(pre_app_tape())
    app.clock.advance(5.1)
    app.tick()
    assert app.controller.state == "ambient"
    for _ in range(3):  # a few rounds later there is still no Ambient: the renderer's Opening hands over by itself
        app.tick()
    names = [type(r).__name__ for r in app.renderer.requests()]
    assert names[-1] == "Opening" and "Ambient" not in names
    opening = app.renderer.requests()[-1]
    assert opening.after.show == opening.show  # what it hands over to is the Ambient the controller meant


def test_prebuilt__an_ambient_of_another_step_after_the_opening_is_posted_as_it_is():
    poster = app_mod._Poster(RecordingRenderer())
    show = fl_states.ShowView("GratefulDead", (5, 8, 1977), "Hall", "One", 1, 2, 0.0, False, False, "", False, 1)
    poster.post(fl_anim.Opening(show))
    poster.post(fl_anim.Ambient(show, 0))
    poster.post(fl_anim.Ambient(show, 1, True))
    assert [type(r).__name__ for r in poster._renderer.requests()] == ["Opening", "Ambient"]
    assert poster._renderer.requests()[1].step == 1

# --- tiers: the frame-rate tier belongs to the running animation ---------------------------------------------

from .test_ui_render import Scene, play, rig, running, slow_panel  # noqa: E402  (the renderer rig of the render tests)


class Other(Scene):
    """A request of another type than Scene, so that a post of it is crossfaded."""


def transition(name, after, length=4):
    """A short transition as Landing is: a few frames, then `after`, and it does not move the tier."""
    scene = Scene(name, running().draw, length=length, after=after)
    scene.moves_tier = False
    return scene


def test_tiers__a_new_animation_starts_at_20_with_an_empty_window(make_panel, fake_clock):
    # Sequence: a slow animation fills 1.9 s of the 2 s window; another, fast one follows at once.
    #   post(Travel)  -> 40 ms frames, window almost full
    #   post(Spin)    -> must not inherit that window: 20 fps from its first frame, and it stays there
    g = rig(make_panel, fake_clock)
    g.r.post(running("Travel"))
    slow_panel(g, 0.040)
    play(g, fake_clock, 1.9)
    assert g.r.stats()["tier"] == 20
    spin = running("Spin")
    g.r.post(spin)
    slow_panel(g, 0.010)
    play(g, fake_clock, 0.5)
    assert g.r.stats()["tier"] == 20
    assert 9 <= len(spin.drawn) <= 11  # 20 a second from the first frame
    play(g, fake_clock, 3.0)
    assert g.r.stats()["tier"] == 20


def test_tiers__short_transitions_add_no_samples_and_keep_the_tier_in_force(make_panel, fake_clock):
    # Sequence: Spin runs slow and settles at 10; Landing (slow frames, no tier of its own) takes over and
    # hands back to Spin; a crossfade into another type of request adds blends but no samples either.
    g = rig(make_panel, fake_clock)
    g.r.post(running("Spin"))
    slow_panel(g, 0.060)
    play(g, fake_clock, 3.0)
    assert g.r.stats()["tier"] == 10
    tiers = g.r._tiers
    assert len(tiers._samples) > 0
    landing = transition("Landing", running("Spin"))
    g.r.post(landing)
    before = len(tiers._samples)
    play(g, fake_clock, 0.15)  # a short transition at the tier in force: 10 a second
    assert g.r.stats()["tier"] == 10 and landing.drawn == [0, 2]  # every other frame of 20 a second
    assert len(tiers._samples) == before  # its frames were not counted
    slow_panel(g, 0.0)
    play(g, fake_clock, 0.5)
    assert g.r.stats()["tier"] == 10  # the slow scene's tier carried through the transition

    other = Other("Travel", running().draw, length=None)  # another type: it crossfades in
    g.r.post(other)
    play(g, fake_clock, 0.2)
    assert len(tiers._samples) == len(other.drawn)  # the blends before its first frame added none


def test_tiers__a_kind_gets_back_its_own_tier(make_panel, fake_clock):
    # Sequence: Travel settles at 15, Spin runs fast at 20, Travel is posted again and is at 15 at once.
    g = rig(make_panel, fake_clock)
    g.r.post(running("Travel"))
    slow_panel(g, 0.040)
    play(g, fake_clock, 3.0)
    assert g.r.stats()["tier"] == 15
    g.r.post(running("Spin"))
    slow_panel(g, 0.010)
    play(g, fake_clock, 0.5)
    assert g.r.stats()["tier"] == 20
    again = running("Travel")
    g.r.post(again)
    play(g, fake_clock, 1.0)
    assert g.r.stats()["tier"] == 15
    assert 14 <= len(again.drawn) <= 16  # 15 a second from its first frame


def test_tiers__the_four_short_transitions_say_they_do_not_move_the_tier():
    from timemachine.ui import anim

    for cls in (anim.Landing, anim.Opening, anim.Closing, anim.ShutDown):
        assert cls.moves_tier is False
    for cls in (anim.Spin, anim.Travel, anim.Dial, anim.Ambient):
        assert getattr(cls, "moves_tier", True) is True

# --- push_cost: to_panel, pack_panel and push_rotated -----------------------------------------------------

import inspect as cost_inspect  # noqa: E402

import numpy as cost_np  # noqa: E402
from PIL import Image as CostImage  # noqa: E402

from timemachine.ui import display as cost_display  # noqa: E402
from timemachine.ui import viz as cost_viz  # noqa: E402

_COST_UNIT = cost_np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.5


def reference_to_panel(im, x0=0, y0=0):
    """to_panel as it was before the cache: a fresh tiled map and a loop over the three channels."""
    a = cost_np.asarray(im.convert("RGB")).astype(cost_np.float32)
    h, w = a.shape[:2]
    b = cost_np.tile(_COST_UNIT, (h // 4 + 2, w // 4 + 2))[y0 % 4:y0 % 4 + h, x0 % 4:x0 % 4 + w][..., None]
    out = cost_np.empty_like(a)
    for c, bits in enumerate((5, 6, 5)):
        st = 255 / ((1 << bits) - 1)
        out[..., c] = cost_np.clip(cost_np.round((a[..., c] + b[..., 0] * st) / st), 0, (1 << bits) - 1) * st
    return CostImage.fromarray(out.astype(cost_np.uint8))


def cost_picture(kind, w, h, seed=5):
    rng = cost_np.random.default_rng(seed)
    if kind == "noise":
        a = rng.integers(0, 256, (h, w, 3))
    elif kind == "gradient":
        a = cost_np.stack([cost_np.linspace(0, 255, w)[None, :] + 0 * cost_np.arange(h)[:, None],
                           cost_np.linspace(0, 255, h)[:, None] + 0 * cost_np.arange(w)[None, :],
                           cost_np.full((h, w), 100.5)], axis=2)
    else:  # values at and next to every level edge
        a = rng.choice([0, 1, 4, 5, 127, 128, 250, 251, 254, 255], (h, w, 3))
    return CostImage.fromarray(cost_np.clip(a, 0, 255).astype(cost_np.uint8))


def same_picture(got, want):
    return got.size == want.size and got.mode == want.mode and got.tobytes() == want.tobytes()


def test_push_cost__to_panel_is_byte_identical_for_every_image_offset_and_size():
    cost_viz._bayer_steps.cache_clear()
    sizes = [(160, 128), (160, 12), (37, 19), (4, 4), (1, 1), (3, 130)]
    offsets = [(0, 0), (1, 0), (0, 1), (3, 2), (4, 4), (5, 7), (33, 130), (159, 127), (-1, -2)]
    for kind in ("noise", "gradient", "edges"):
        for w, h in sizes:
            im = cost_picture(kind, w, h)
            for x0, y0 in offsets:
                assert same_picture(cost_viz.to_panel(im, x0, y0), reference_to_panel(im, x0, y0)), (kind, w, h, x0, y0)
    # Inputs that are not RGB are converted first, as before
    for mode in ("P", "RGBA", "L"):
        im = cost_picture("noise", 40, 30).convert(mode)
        assert same_picture(cost_viz.to_panel(im, 2, 3), reference_to_panel(im, 2, 3)), mode


def test_push_cost__display_defaults_to_a_brightness_of_0_65(make_panel, fake_clock):
    assert cost_inspect.signature(cost_display.Display).parameters["brightness"].default == 0.65
    disp = cost_display.Display(psychedelic_row=False, bgr=False, panel=make_panel(), clock=fake_clock,
                                light=types.SimpleNamespace(value=0.0))
    assert disp.brightness == 0.65


@pytest.mark.parametrize("rotation, offset", [(90, 0), (90, 1), (270, 0), (270, 1)])
def test_push_cost__pack_panel_pushed_rotated_equals_push_image(rotation, offset, make_panel, fake_clock):
    # Both displays show black first, so each full-frame push goes down the block path. The wire bytes and `shown`
    # of the panel-order push must be those of the dither-then-rotate push, at both rotations and with the offset.
    def shown_after(push):
        panel = make_panel(rotation=rotation, offset=offset)
        disp = cost_display.Display(upside_down=rotation == 270, psychedelic_row=bool(offset), bgr=False, panel=panel,
                                    clock=fake_clock, light=types.SimpleNamespace(value=0.0))
        assert disp.push(bytes(2 * 160 * 128), 0, 0, 160, 128)
        assert push(disp)
        return disp, panel.blocks[-1]

    im = cost_picture("noise", 160, 128, seed=rotation + offset)
    packed = cost_display.pack_panel(im, rotation)
    assert isinstance(packed, bytes) and len(packed) == 2 * 160 * 128
    want_disp, want_block = shown_after(lambda d: d.push_image(im))
    got_disp, got_block = shown_after(lambda d: d.push_rotated(packed, 0, 0, 160, 128))
    assert got_block == want_block
    assert got_disp.shown.tobytes() == want_disp.shown.tobytes()
    assert got_disp.shown.any()  # a picture really went down: not two equal blanks


def test_push_cost__the_bayer_tables_are_cached_by_phase_and_size():
    # Sequence: the map repeats every 4 pixels, so x0 and y0 count only modulo 4.
    #   (0,0) builds; (4,8) is the same phase and hits; (1,0), (0,1), (1,1) are other phases and build;
    #   another size builds. Every picture still equals the uncached result, so a phase can never be mixed up.
    cost_viz._bayer_steps.cache_clear()
    im = cost_picture("noise", 50, 30)
    for x0, y0, hits, misses in [(0, 0, 0, 1), (4, 8, 1, 1), (1, 0, 1, 2), (0, 1, 1, 3), (1, 1, 1, 4), (5, 9, 2, 4)]:
        assert same_picture(cost_viz.to_panel(im, x0, y0), reference_to_panel(im, x0, y0)), (x0, y0)
        info = cost_viz._bayer_steps.cache_info()
        assert (info.hits, info.misses) == (hits, misses), (x0, y0, info)
    cost_viz.to_panel(cost_picture("noise", 51, 30), 0, 0)
    assert cost_viz._bayer_steps.cache_info().misses == 5
    # Going back over the phases in another order changes nothing
    for x0, y0 in [(3, 3), (1, 1), (2, 0), (1, 0), (0, 0), (2, 3)]:
        assert same_picture(cost_viz.to_panel(im, x0, y0), reference_to_panel(im, x0, y0)), (x0, y0)


def test_push_cost__the_cached_tables_cannot_be_changed_by_a_caller():
    # They are shared by the renderer and the builder thread, so a write must fail instead of spreading.
    tables = cost_viz._bayer_steps(8, 8, 0, 0)
    assert len(tables) == 3
    for table in tables:
        assert table.shape == (8, 8, 3) and not table.flags.writeable
        with pytest.raises(ValueError):
            table[0, 0, 0] = 1.0

# --- date_parity: DateModel against controls.date_knob_reader ------------------------------------------------

import datetime as parity_dt


def parity_pair(archive, encoders, start):
    """The real reader on fake encoders, and a DateModel, both at `start`."""
    from timemachine import controls
    from timemachine.ui import adapters

    y, m, d = encoders
    first = min(archive.year_list())
    y.steps, m.steps, d.steps = start.year - first, start.month, start.day
    real = controls.date_knob_reader(y, m, d, archive)
    model = adapters.DateModel(adapters.Snapshot.of(archive))
    model.set_date(start)
    return real, model


def parity_turn(real, model, encoders, part, sign):
    """One detent, as TMB.twist_knob does it: clamp to the knob's bounds, then update().

    The model's Year knob steps over show-years and the reader's does not, so the reader's year knob is set to the
    year the model lands on; the rest of the landing (month, day, show) is still the reader's own rule."""
    y, m, d = encoders
    model.turn(part, sign)
    if part == "y":
        y.steps = model.date.year - real.year_baseline
    else:
        knob, low, high = {"m": (m, 1, 12), "d": (d, 1, 31)}[part]
        knob.steps = min(max(knob.steps + sign, low), high)
    real.update()


def run_parity(archive, encoders, start, turns):
    real, model = parity_pair(archive, encoders, start)
    for part, sign in turns:
        parity_turn(real, model, encoders, part, sign)
        assert (model.date, model.shownum) == (real.date, real.shownum), (part, sign)
    return real, model


def test_date_parity__day_month_and_year_sequences(archive, encoders):
    start = parity_dt.date(1969, 3, 5)
    turns = ([("d", 1)] * 12 + [("d", -1)] * 14 + [("m", 1)] * 5 + [("m", -1)] * 5
             + [("y", 1)] * 3 + [("y", -1)] * 3 + [("d", 1), ("m", 1), ("y", 1), ("d", -1), ("m", -1), ("y", -1)] * 3)
    run_parity(archive, encoders, start, turns)


def test_date_parity__empty_year_is_passed_through(archive, encoders):
    real, model = run_parity(archive, encoders, parity_dt.date(1969, 3, 5), [("y", 1)])
    assert model.date == parity_dt.date(1971, 6, 1) and model.tape_available()  # this test now pins the skip over an empty year
    real, model = run_parity(archive, encoders, parity_dt.date(1969, 3, 5), [("y", 1), ("y", 1)])
    assert model.date == parity_dt.date(1971, 6, 1)  # past the last show-year nothing moves


def test_r1_a_backward_multi_detent_from_an_empty_year_counts_the_first_show_year_as_one_step():
    from timemachine.ui import adapters

    dates = ("2009-03-05", "2010-06-10", "2013-04-12", "2022-01-15")
    snap = adapters.Snapshot(dates, {d: ("Osees",) for d in dates}, {d: 1 for d in dates}, (2009, 2010, 2013, 2022))
    model = adapters.DateModel(snap)
    model.set_date(parity_dt.date(2015, 4, 1))  # no show in 2015
    model.turn("y", -2)  # 2013 is the first step, 2010 the second
    assert model.date == parity_dt.date(2010, 6, 10)
    model.set_date(parity_dt.date(2015, 4, 1))
    model.turn("y", -9)  # fewer than nine are left: the target is the earliest show-year
    assert model.date == parity_dt.date(2009, 3, 5)


def test_date_parity__next_show_and_next_date(archive, encoders):
    tape_class = type(archive.tape_dates["1969-03-12"][0])
    archive.tape_dates["1969-03-12"].append(tape_class("Other Band"))  # two artists on one date
    real, model = parity_pair(archive, encoders, parity_dt.date(1969, 3, 12))
    seen = []
    for _ in range(6):  # steps through both artists, on to the next dates, and round the end
        assert model.next_show() == real.next_show()
        assert model.next_date() == real.next_date()
        date, shownum = real.next_show()
        real.set_date(date, shownum)
        model.set_date(date, shownum)
        assert (model.date, model.shownum) == (real.date, real.shownum)
        assert model.shows_available() == real.shows_available()
        seen.append((date, shownum))
    assert seen[0] == (parity_dt.date(1969, 3, 12), 1) and seen[-1][0] == parity_dt.date(1969, 3, 12)


def test_date_parity__clamp_no_wrap(archive, encoders):
    archive = type(archive)(["1969-01-10", "1969-12-20", "1971-06-01"])
    start = parity_dt.date(1969, 12, 20)
    real, model = run_parity(archive, encoders, start, [("m", 1)] * 3)
    assert model.date == start  # December forward stays on December, it does not come round to January
    real, model = run_parity(archive, encoders, parity_dt.date(1969, 1, 10), [("m", -1)] * 3 + [("d", -1)] * 3)
    assert model.date == parity_dt.date(1969, 1, 10)
    real, model = run_parity(archive, encoders, start, [("d", 1)] * 15)
    assert model.date == start and model.d <= 31


def test_date_parity__leap_day_follows_the_reader(archive, encoders):
    archive = type(archive)(["1969-02-28", "1969-03-03", "1972-02-29", "1972-03-03"])
    run_parity(archive, encoders, parity_dt.date(1969, 2, 28), [("d", 1)] * 3 + [("d", -1)] * 3 + [("y", 1)] * 3)
    run_parity(archive, encoders, parity_dt.date(1972, 2, 29), [("y", -1)] * 3 + [("y", 1)] * 3 + [("m", 1)])


# The progress hook at GDArchive.load_tapes (the archive side of the loader's progress)

def progress_archive(monkeypatch, tmp_path, n):
    from timemachine import Archivary

    monkeypatch.chdir(tmp_path)  # load_tapes clears leftovers beside each id folder, and these names are relative
    monkeypatch.setattr(Archivary, "GDTape", lambda dbpath, raw, set_data, collections: raw)
    archive = object.__new__(Archivary.GDArchive)
    archive.idpath = [f"collection_{i}_ids" for i in range(n)]
    archive.tapes, archive.dbpath, archive.set_data, archive.collection_list = [], "", None, []
    archive.load_current_tapes = lambda reload_ids=False, meta_path=None, **kw: (
        ([{"identifier": meta_path}] * 2, "2020-01-01T00:00:00Z") if meta_path != "collection_1_ids" else ([], None))
    return archive


def test_date_parity__progress_is_called_after_each_collection(monkeypatch, tmp_path):
    archive = progress_archive(monkeypatch, tmp_path, 3)
    calls = []
    archive.load_tapes(progress=lambda done, total, count: calls.append((done, total, count)))
    assert calls == [(1, 3, 2), (2, 3, 2), (3, 3, 4)]  # the empty middle collection still counts as done


def test_date_parity__classic_passes_no_progress(monkeypatch, tmp_path):
    archive = progress_archive(monkeypatch, tmp_path, 2)
    assert len(archive.load_tapes()) == 2  # the second collection is empty, so only the first one's two tapes


# --- import_bound: what each file of timemachine/ui may import -------------------------------------------------

# Only these two files may import outside timemachine.ui, the standard library, numpy and PIL.
WIRING_FILES = {"app.py", "adapters.py"}
THIRD_PARTY = {"numpy", "PIL"}
PAIRS_ALLOWED = {"text.py": {"timemachine.showdata"}}  # the one module outside ui/ that a screen file may load
DISPLAY_HARDWARE = {"adafruit_rgb_display", "board", "digitalio", "gpiozero"}  # display.py, inside functions


def import_names(node):
    """The dotted module names an import statement brings in, with `from timemachine import x` as timemachine.x
    and a relative import as a name inside timemachine.ui."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if node.level:
        return ["timemachine.ui." + (node.module or "")]
    if node.module == "timemachine":
        return ["timemachine." + alias.name for alias in node.names]
    return [node.module]


def allowed_anywhere(name):
    root = name.split(".")[0]
    return (root in sys.stdlib_module_names or root in THIRD_PARTY
            or name == "timemachine.ui" or name.startswith("timemachine.ui."))


def module_level_outside(folder):
    """{file name: [module names]} of the module-level imports that the bound does not allow."""
    found = {}
    for path in sorted(Path(folder).glob("*.py")):
        if path.name in WIRING_FILES:
            continue
        tree = ast.parse(path.read_text())
        names = [n for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom)) for n in import_names(node)]
        bad = [n for n in names if not allowed_anywhere(n) and n not in PAIRS_ALLOWED.get(path.name, ())]
        if bad:
            found[path.name] = bad
    return found


def livemusic_importers(folder):
    """The files that import livemusic at any level, function bodies included."""
    found = []
    for path in sorted(Path(folder).glob("*.py")):
        tree = ast.parse(path.read_text())
        imports = [n for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))
                   for n in import_names(node)]
        if any(n.split(".")[-1] == "livemusic" or "livemusic" in n.split(".") for n in imports):
            found.append(path.name)
    return found


def display_function_level_outside():
    """Imports inside display.py's functions that are not standard library, numpy, PIL, the hardware set or ui."""
    tree = ast.parse((UI_DIR / "display.py").read_text())
    names = [n for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
             for node in ast.walk(fn) if isinstance(node, (ast.Import, ast.ImportFrom)) for n in import_names(node)]
    return [n for n in names if not allowed_anywhere(n) and n.split(".")[0] not in DISPLAY_HARDWARE]


def copy_of_ui(tmp_path):
    """A copy of timemachine/ui under tmp_path, which a test may plant an import in."""
    target = tmp_path / "ui"
    shutil.copytree(UI_DIR, target, ignore=shutil.ignore_patterns("__pycache__"))
    return target


def test_import_bound__module_level_imports_stay_inside_ui_the_standard_library_numpy_and_pil():
    assert module_level_outside(UI_DIR) == {}
    assert display_function_level_outside() == []  # its hardware and viz imports are inside functions


def test_import_bound__a_planted_import_is_refused_except_in_the_two_wiring_files(tmp_path):
    folder = copy_of_ui(tmp_path)
    states = folder / "states.py"
    states.write_text("from timemachine import config\n")
    assert module_level_outside(folder) == {"states.py": ["timemachine.config"]}
    for name in sorted(WIRING_FILES):  # the same line is allowed in app.py and adapters.py
        states.unlink()
        (folder / name).write_text("from timemachine import config\n")
        assert module_level_outside(folder) == {}
        (folder / name).unlink()
        states.write_text("from timemachine import config\n")
    states.write_text("def late():\n    import requests\n")  # inside a function: not module level
    assert module_level_outside(folder) == {}


def test_import_bound__showdata_is_allowed_in_text_py_and_nowhere_else(tmp_path):
    folder = copy_of_ui(tmp_path)
    (folder / "text.py").write_text("from timemachine import showdata\n")
    assert module_level_outside(folder) == {}
    (folder / "text.py").write_text("from timemachine import showdata, sonos\n")
    assert module_level_outside(folder) == {"text.py": ["timemachine.sonos"]}
    (folder / "text.py").unlink()
    (folder / "states.py").write_text("from timemachine import showdata\n")
    assert module_level_outside(folder) == {"states.py": ["timemachine.showdata"]}


@pytest.mark.parametrize("line", ["import timemachine.livemusic", "from timemachine import livemusic",
                                  "from timemachine.livemusic import x"])
def test_import_bound__livemusic_is_refused_at_any_level(tmp_path, line):
    folder = copy_of_ui(tmp_path)
    assert livemusic_importers(folder) == []
    (folder / "states.py").write_text("def late():\n    " + line + "\n")
    assert livemusic_importers(folder) == ["states.py"]
    assert livemusic_importers(UI_DIR) == []


def test_import_bound__init_is_one_docstring_and_never_names_the_input_module_path():
    source = (UI_DIR / "__init__.py").read_text()
    tree = ast.parse(source)
    assert len(tree.body) == 1 and isinstance(tree.body[0], ast.Expr)
    doc = ast.get_docstring(tree)
    assert doc and "ui.input" not in source  # test_ui_input.py pins that text out of this file
    for word in ("app.py", "states.py", "adapters.py", "settings.py", "prebuild.py", "input.py", "display.py"):
        assert word in doc


# ---------------------------------------------------------------------- the Wi-Fi setup seam


class FakeWifi:
    """What `make_wifi` builds in these tests: the calls it gets, and the address `boot` and `address` answer."""

    def __init__(self, post, clock, boot_ip="10.0.0.9", address=""):
        self.post, self.clock = post, clock
        self.boot_ip, self.now = boot_ip, address
        self.calls = []

    def boot(self, stop):
        self.calls.append(("boot", stop))
        return self.boot_ip

    def address(self):
        self.calls.append(("address",))
        return self.now

    def start_from_menu(self):
        self.calls.append(("menu",))

    def leave(self):
        self.calls.append(("leave",))

    def close(self):
        self.calls.append(("close",))


def wifi_app(fake=None, **over):
    made = []

    def factory(post, clock):
        made.append(FakeWifi(post, clock, **(fake or {})))
        return made[0]

    app = make_app(RecordingRenderer(), AppClock(), make_wifi=factory, **over)
    return app, made[0]


def test_wifi__the_factory_gets_the_post_and_the_clock_and_none_keeps_the_plain_app():
    app, wifi = wifi_app()
    assert wifi.post == app._post and wifi.clock is app.clock
    assert make_app(RecordingRenderer(), AppClock())._wifi is None


def test_wifi__load_posts_the_address_boot_returns_and_never_asks_get_ip(tmp_path):
    asked = []
    app, wifi = wifi_app(fake={"boot_ip": "10.1.2.3"}, board=SavedBoard(), state_path=str(tmp_path / "s.json"),
                         get_ip=lambda: asked.append(1) or "9.9.9.9", load_archive=lambda progress: saved_archive(),
                         make_input=lambda board, label, screen: types.SimpleNamespace(events=saved_queue.Queue(),
                                                                                     close=lambda: None))
    app._load()
    assert wifi.calls == [("boot", app._stop)] and asked == []
    assert app.inbox.get_nowait() == ("ip", "10.1.2.3")


def test_wifi__a_boot_that_gives_no_address_ends_the_loader_before_the_archive():
    loaded = []
    app, wifi = wifi_app(fake={"boot_ip": ""}, load_archive=lambda progress: loaded.append(1))
    app._load()
    assert loaded == [] and app.inbox.empty()


def test_wifi__update_waits_on_the_setups_address_and_says_no_network_after_10_s():
    app, wifi = wifi_app(fake={"address": ""}, get_ip=lambda: "10.0.0.2")  # get_ip is not the source
    app._sleep = app.clock.sleep
    started = app.clock()
    assert app._wait_ip() == "" and ("address",) in wifi.calls
    assert 10 <= app.clock() - started <= 11
    wifi.now = "192.168.1.5"
    assert app._wait_ip() == "192.168.1.5"


def test_wifi__a_wifi_message_reaches_the_controller():
    app, _ = wifi_app()
    seen = []
    app.controller.on_wifi = lambda *a: seen.append(a)
    app._post(("wifi", "joined", "HomeNet"))
    app.tick()
    assert seen == [("joined", "HomeNet")]


@pytest.mark.parametrize("action, call", [("menu", ("menu",)), ("stop", ("leave",))])
def test_wifi__the_menu_commands_run_on_ui_menu_and_reach_the_setup(action, call):
    app, wifi = wifi_app()
    assert "wifi" in app_mod.MENU_COMMANDS
    app.controller._emit("wifi", action, counted=False)
    app._dispatch()
    assert app.work.empty() and app.menu_work.get_nowait() == ("wifi", action)
    app.execute(("wifi", action))
    assert wifi.calls == [call]


def test_wifi__with_no_setup_the_menu_command_posts_a_refusal():
    app = make_app(RecordingRenderer(), AppClock())
    app.execute(("wifi", "menu"))
    assert app.inbox.get_nowait() == ("wifi", "refused", "menu", "install")


def test_wifi__stop_closes_the_setup_before_the_threads_are_joined():
    app, wifi = wifi_app()
    order = []
    wifi.close = lambda: order.append("close")
    app._threads.append(types.SimpleNamespace(join=lambda timeout: order.append("join")))
    app.stop()
    assert order == ["close", "join"]
    assert app._stop.is_set()


def test_wifi__main_builds_the_real_setup_factory():
    assert app_mod.wifi_setup.make.__name__ == "make"
    main = next(n for n in ast.parse(Path(app_mod.__file__).read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name == "main")
    passed = [kw.value for call in ast.walk(main) if isinstance(call, ast.Call)
              and getattr(call.func, "id", "") == "App" for kw in call.keywords if kw.arg == "make_wifi"]
    assert [ast.unparse(value) for value in passed] == ["wifi_setup.make"]
