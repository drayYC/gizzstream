"""Tests of the fix-pack: one section per requirement, each test named `test_r<n>_<detail>`.

A test drives the app's own message path where one exists (`App.execute`, `App._receive`, Controller `on_*`). Fakes
are the shared ones in `test/ui_fakes.py` and `test/test_ui_app.py`; nothing here waits, reads the network or starts mpv.
"""
import datetime
import functools
import inspect
import logging
import re
import types

import numpy as np
import pytest
from PIL import Image, ImageDraw

from timemachine import GD, sonos
from timemachine.ui import adapters as fp_adapters
from timemachine.ui import artpack, scenes, states, viz
from timemachine.ui.input import InputEvent

from . import test_sonos as ts
from .test_sonos import World, make_tape, set_data, track_files  # noqa: F401  (make_tape, set_data: fixtures)
from .test_ui_app import FakeJack, LagSpeaker, jack_with_real_seek_to, make_app
from .test_viz_scenes import DATE, Reference, band_colors, pk_put
from .ui_fakes import AppClock, MenuRig, RecordingRenderer, menu_snapshot, menu_tapes_of


def fp_app(adapter):
    """An App on fakes with `adapter` as its player: `execute` runs the work item as ui-player would."""
    app = make_app(RecordingRenderer(), AppClock())
    app._adapter = adapter
    return app


def fp_jack_app(monkeypatch, **kwargs):
    """(app, jack, sleeps) on a jack whose own `jump_to` is GDPlayer's, so a call that reaches it shows the old
    behaviour (track change, 5 s sleep, seek, play) in `moves` and `sleeps`."""
    jack, sleeps = jack_with_real_seek_to(monkeypatch, **kwargs)
    jack.jump_to = functools.partial(GD.GDPlayer.jump_to, jack)
    return fp_app(fp_adapters.PlayerAdapter(jack)), jack, sleeps


# --- r1: jack skip -----------------------------------------------------------------------------------------

def test_r1_another_track_sets_playlist_pos_and_nothing_else(monkeypatch):
    app, jack, sleeps = fp_jack_app(monkeypatch, current=2)
    app.execute(("jump_to", 4))
    assert jack.moves == [("playlist-pos", 4)]
    assert sleeps == []


def test_r1_the_current_track_seeks_to_0_and_nothing_else(monkeypatch):
    app, jack, sleeps = fp_jack_app(monkeypatch, current=2)
    app.execute(("jump_to", 2))
    assert jack.moves == [("seek", 0.0, "absolute")]
    assert sleeps == []


def test_r1_a_paused_jack_stays_paused(monkeypatch):
    app, jack, sleeps = fp_jack_app(monkeypatch, current=2)
    jack.props["pause"] = True
    app.execute(("jump_to", 4))
    app.execute(("jump_to", 4))  # now the current track
    assert jack.moves == [("playlist-pos", 4), ("seek", 0.0, "absolute")]
    assert ("play",) not in jack.moves and jack.props["pause"] is True
    assert sleeps == []


@pytest.mark.parametrize("index, target", [(99, 4), (-3, 0)])
def test_r1_the_index_is_clamped_to_the_playlist(monkeypatch, index, target):
    app, jack, sleeps = fp_jack_app(monkeypatch, count=5, current=2)
    app.execute(("jump_to", index))
    assert jack.moves == [("playlist-pos", target)]
    assert sleeps == []


def test_r1_a_clamped_index_equal_to_the_current_track_seeks_to_0(monkeypatch):
    app, jack, sleeps = fp_jack_app(monkeypatch, count=5, current=4)
    app.execute(("jump_to", 99))
    assert jack.moves == [("seek", 0.0, "absolute")]
    assert sleeps == []


def test_r1_an_empty_playlist_calls_nothing(monkeypatch):
    app, jack, sleeps = fp_jack_app(monkeypatch, count=0, current=0)
    app.execute(("jump_to", 3))
    assert jack.moves == [] and sleeps == []


def test_r1_after_the_end_calls_nothing(monkeypatch):
    app, jack, sleeps = fp_jack_app(monkeypatch, current=-1)  # mpv idle after the last track
    app.execute(("jump_to", 3))
    assert jack.moves == [] and sleeps == []


def test_r1_sonos_still_delegates_to_the_player(monkeypatch):
    class Room:
        def __init__(self):
            self.jumps = []

        def jump_to(self, index):
            self.jumps.append(index)

    room = Room()
    monkeypatch.setattr(fp_adapters.PlayerAdapter, "is_sonos", property(lambda self: True))
    fp_app(fp_adapters.PlayerAdapter(room)).execute(("jump_to", 4))
    assert room.jumps == [4]


# --- r7: wallpaper dots at the tile's edges ----------------------------------------------------------------

R7_BANDS = {"roses": "GratefulDead", "flash": "BillyStrings"}
R7_GEOMS = {"full": viz.Geom, "square": lambda: viz.Geom.square(200)}


@pytest.fixture
def fp_art(tmp_path, monkeypatch):
    """An empty HOME with an art folder, and a fresh pack cache before and after."""
    home = tmp_path / "home"
    root = home / ".gizzstream" / "art"
    root.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    artpack.clear()
    yield root
    artpack.clear()


@pytest.fixture(scope="module")
def fp_ref():
    return Reference()


def fp_dots_only(art, band):
    """The band's art is one broken sprite that replaces the built-in ones: the sheet is ground and dots."""
    pk_put(art, band, {"pack": 1, "replace": True, "sprites": [{"file": "broken.png"}]}, {"broken.png": b"nothing"})


def fp_wallpaper(name, geom):
    band = R7_BANDS[name]
    return scenes.SCENES[name](viz.seed(band, *DATE, name, 0), band_colors("GratefulDead"), R7_GEOMS[geom](), band)


def fp_tile_of(scene):
    """The tile (palette indices, then True where the pixel is the dot colour)."""
    tile = scene.big[:scene.th, :scene.tw]
    rgb = scene.pal.rgb[tile].round().astype(int)
    return tile, (rgb == np.array(scene.dots)).all(axis=2)


def fp_whole_dot():
    """Pixels of one whole dot as the scene draws it."""
    lone = Image.new("L", (20, 20), 0)
    ImageDraw.Draw(lone).ellipse((8, 8, 12, 12), fill=255)
    return int((np.asarray(lone) > 0).sum())


@pytest.mark.parametrize("geom", sorted(R7_GEOMS))
@pytest.mark.parametrize("name", sorted(R7_BANDS))
def test_r7_a_dot_on_the_tiles_edge_continues_on_the_far_side(name, geom, fp_art):
    fp_dots_only(fp_art, R7_BANDS[name])
    tile, _ = fp_tile_of(fp_wallpaper(name, geom))
    h, w = tile.shape
    for k in (1, 2):
        assert np.array_equal(tile[:, k], tile[:, w - k]), f"column {k} differs from column {w - k}"
        assert np.array_equal(tile[k, :], tile[h - k, :]), f"row {k} differs from row {h - k}"


@pytest.mark.parametrize("geom", sorted(R7_GEOMS))
@pytest.mark.parametrize("name", sorted(R7_BANDS))
def test_r7_every_dot_has_all_its_pixels(name, geom, fp_art):
    fp_dots_only(fp_art, R7_BANDS[name])
    scene = fp_wallpaper(name, geom)
    _, is_dot = fp_tile_of(scene)
    assert is_dot.sum() == 4 * fp_whole_dot()  # two columns by two rows of dots on a 2 x 2 cell tile


def test_r7_the_edge_dots_are_where_the_cell_puts_them(fp_art):
    """The dots on the tile's edges are the three cut ones: (0, 56) on the left, (93, 0) and (31, 0) on top."""
    fp_dots_only(fp_art, R7_BANDS["roses"])
    _, is_dot = fp_tile_of(fp_wallpaper("roses", "full"))
    centres = {(0, 56), (93, 0), (31, 0), (62, 56)}
    for cx, cy in centres:
        assert is_dot[cy, cx], f"no dot at {(cx, cy)}"
    assert len(centres) == 4 and is_dot.sum() == 4 * fp_whole_dot()
    assert is_dot[:, 120:].any() and is_dot[110:, :].any()  # the cut dots' far halves are on the far edges


@pytest.mark.parametrize("name", ["roses", "flash"])
def test_r7_the_design_setup_is_back_after_a_patched_case(fp_ref, name):
    """Runs the body of test_r1's own case for a patched scene in a scope of its own, as pytest would for it."""
    from .test_viz_scenes import GEOMS, test_r1_parity_with_reference

    original = fp_ref.v2._Wallpaper.setup
    with pytest.MonkeyPatch.context() as case:
        test_r1_parity_with_reference(name, sorted(GEOMS)[0], "GratefulDead", fp_ref, case)
        assert fp_ref.v2._Wallpaper.setup is not original  # the case did patch the design class
    assert fp_ref.v2._Wallpaper.setup is original
    assert "for ox, oy in ((cw // 2, ch // 2),)" in inspect.getsource(original)  # the design is as it was written


def test_r7_the_shim_draws_the_design_dots_whole_and_the_design_alone_cuts_them(fp_ref, monkeypatch):
    from .test_viz_scenes import _design_wallpaper_setup_wrapped

    monkeypatch.setattr(fp_ref.art, "pack_for", lambda *args, **kwargs: None)  # no sprites: ground and dots

    def dots(shimmed):
        with pytest.MonkeyPatch.context() as case:
            if shimmed:
                case.setattr(fp_ref.v2._Wallpaper, "setup", _design_wallpaper_setup_wrapped)
            scene = fp_ref.scene("roses", band_colors("GratefulDead"), viz.Geom(), "GratefulDead")
        rgb = scene.pal.rgb[scene.big[:scene.th, :scene.tw]].round().astype(int)
        return int((rgb == np.array(scene.dots)).all(axis=2).sum())

    assert dots(False) < 4 * fp_whole_dot() == dots(True)


# --- r9: Sonos hold FFwd -----------------------------------------------------------------------------------
# The room is `lagged` (LagSpeaker: it keeps reporting the old track for `lag` s after a track seek) on a FakeClock
# that only moves when a test moves it. A hold sends one fseek every 0.5 s, the first 0.7 s after the press.

HOLD_FIRST, HOLD_REPEAT = 0.7, 0.5


def fp_timed_world(make_tape, monkeypatch, length=None, lag=3.0):
    """A playing six-track show on a lagging room; with `length` every file carries that length (the queue knows it)."""
    monkeypatch.setattr(ts, "Speaker", LagSpeaker)
    monkeypatch.setattr(LagSpeaker, "lag", lag)
    files = sum([track_files(f"t{n}", label=None) for n in range(1, 7)], [])
    if length is not None:
        files = [dict(f, length=str(length)) for f in files]
    world = World(make_tape(files))
    world.load()
    world.press(world.player.play)
    world.speaker.forget()
    world.positions.clear()
    return world


def fp_position_seeks(world):
    """[(position text, track or None)] of every seek that moved the room by position."""
    return [(kw["position"], kw["track"]) for name, _, kw in world.speaker.calls if name == "seek" and kw["position"]]


def fp_hold(world, until, start=HOLD_FIRST):
    """Presses the hold at `start` s after now: one fseek at start, start+0.5, ... up to `until` s. Returns the
    clock time of each step."""
    begun, times, at = world.clock.now, [], start
    while at <= until + 1e-9:
        world.clock.now = begun + at
        world.player.fseek(30, sleeptime=0)
        times.append(world.clock.now)
        at += HOLD_REPEAT
    return times


def fp_skip(world):
    """A skip a while after the last command (so the group cache is stale, as for a real press)."""
    world.clock.now += 5.0
    world.player.next()
    world.speaker.forget()


def fp_fseek_lines(caplog):
    return [r for r in caplog.records if r.getMessage().startswith("sonos fseek:")]


@pytest.mark.parametrize("lag", [1.0, 2.0, 3.0])
def test_r9_after_a_skip_the_room_moves_by_2_seconds_at_the_latest(make_tape, monkeypatch, lag):
    world = fp_timed_world(make_tape, monkeypatch, lag=lag)
    fp_skip(world)
    skipped = world.clock.now
    fp_hold(world, until=2.2)
    seeks = [c for c in world.speaker.calls if c[0] == "seek" and c[2]["position"]]
    assert seeks, "no seek by position within 2.2 s of the skip"
    assert world.speaker.position > 0 and world.clock.now - skipped <= 2.2 + 1e-9


def test_r9_a_room_3_s_behind_gets_the_deferred_steps_in_one_seek_to_the_estimate(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    fp_hold(world, until=2.2)  # 0.7, 1.2, 1.7 deferred (90 s); 2.2 s: 2 s played + 90 + 30
    assert fp_position_seeks(world) == [("0:02:02", 1)]


def test_r9_in_one_window_only_the_first_lagging_seek_names_the_track(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    fp_hold(world, until=2.7)
    assert fp_position_seeks(world) == [("0:02:02", 1), ("0:02:32", None)]
    assert world.speaker.sent() == ["seek", "seek"]


def test_r9_the_hold_goes_on_moving_once_the_room_lands(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    fp_hold(world, until=2.7)  # the room is at 152 s of the old read
    world.speaker.settle(1)  # and then lands on track 1, inside the 4 s window
    seen = []
    for _ in range(2):
        world.clock.now += HOLD_REPEAT
        world.player.fseek(30, sleeptime=0)
        seen.append((world.speaker.track, world.speaker.position))
    assert seen == [(1, 182), (1, 212)]
    world.clock.now += HOLD_REPEAT
    world.player.fseek(30, sleeptime=0)  # 242 s is past the 240 s track
    assert world.speaker.calls[-1][2] == {"position": None, "track": 2}


def test_r9_a_hold_across_a_track_end_lands_in_the_next_track_and_keeps_moving(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    world.speaker.position = 235
    world.clock.now += 5.0
    world.player.fseek(30, sleeptime=0)  # past the end of track 0: on to track 1
    assert world.speaker.sent() == ["seek"] and world.speaker.calls[-1][2] == {"position": None, "track": 1}
    world.speaker.forget()
    fp_hold(world, until=2.0, start=HOLD_REPEAT)  # 0.5, 1.0, 1.5 deferred; 2.0 s seeks into track 1
    assert fp_position_seeks(world) == [("0:02:02", 1)]
    world.speaker.settle(1)  # the room lands on track 1
    world.clock.now += 1.2
    world.player.fseek(30, sleeptime=0)
    assert world.speaker.track == 1 and world.speaker.position == 152


def test_r9_a_lagging_target_past_the_queued_length_goes_on_to_the_next_track(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, length=100, lag=3.0)
    fp_skip(world)
    fp_hold(world, until=2.2)  # the estimate is far past 100 s: track 1's end
    assert world.speaker.calls[-1][2] == {"position": None, "track": 2}
    assert fp_position_seeks(world) == []


def test_r9_a_lagging_target_inside_the_queued_length_seeks_the_sent_track(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, length=1000, lag=3.0)
    fp_skip(world)
    fp_hold(world, until=2.2)
    assert fp_position_seeks(world) == [("0:02:02", 1)]


def test_r9_with_no_queued_length_the_lagging_seek_is_sent_unchecked(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    assert sonos._lengths_of(world.player._show) == {}
    fp_skip(world)
    fp_hold(world, until=2.2)
    assert fp_position_seeks(world) == [("0:02:02", 1)]


def test_r9_the_queued_length_is_read_once_per_window(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, length=1000, lag=3.0)
    reads = []
    real = sonos._lengths_of
    monkeypatch.setattr(sonos, "_lengths_of", lambda show: reads.append(1) or real(show))
    fp_skip(world)
    fp_hold(world, until=2.7)
    assert len(reads) == 1


def test_r9_the_last_track_ends_the_lagging_hold_with_one_info_line(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch, length=20, lag=3.0)
    world.player.jump_to(4)
    world.speaker.settle(4)
    fp_skip(world)  # on to the last track, 5; the room still reports 4
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    fp_hold(world, until=2.2, start=2.0)
    assert world.speaker.sent() == []
    assert fp_fseek_lines(caplog)[-1].getMessage() == "sonos fseek: skipped, last track"


def test_r9_a_room_that_rejects_the_lagging_seek_logs_failed_and_the_error(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch, length=None, lag=3.0)
    fp_skip(world)
    world.speaker.fail["seek"] = ts.upnp_error("711")
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    fp_hold(world, until=2.2)
    assert [r.getMessage() for r in fp_fseek_lines(caplog)][-1] == "sonos fseek: failed"
    assert "Sonos fseek failed: SoCoUPnPException 711" in caplog.text


@pytest.mark.parametrize("code", ["701", "711"])
def test_r9_a_seek_that_raises_logs_info_failed_then_error_and_no_address(make_tape, monkeypatch, caplog, code):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    world.speaker.fail["seek"] = ts.upnp_error(code)
    caplog.set_level(logging.DEBUG, logger="timemachine.sonos")
    world.clock.now += 5.0
    world.player.fseek(30, sleeptime=0)
    lines = [(r.levelno, r.getMessage()) for r in caplog.records if r.name == "timemachine.sonos"]
    assert lines == [(logging.INFO, "sonos fseek: failed"), (logging.ERROR, f"Sonos fseek failed: SoCoUPnPException {code}")]
    assert not re.search(r"\d+\.\d+\.\d+\.\d+", caplog.text)


def test_r9_every_step_is_a_seek_or_exactly_one_info_line(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    begun = world.clock.now
    for at in (0.7, 1.2, 1.7, 2.2, 2.7, 3.2, 3.7):
        world.clock.now = begun + at
        world.speaker.forget()
        caplog.clear()
        world.player.fseek(30, sleeptime=0)
        moved = "seek" in world.speaker.sent()
        lines = fp_fseek_lines(caplog)
        assert moved != bool(lines), (at, world.speaker.sent(), [r.getMessage() for r in lines])
        assert len(lines) <= 1 and all("192." not in r.getMessage() for r in lines)


def test_r9_successful_hold_seeks_log_at_debug_only(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    caplog.set_level(logging.DEBUG, logger="timemachine.sonos")
    fp_hold(world, until=2.2)
    levels = {r.getMessage(): r.levelno for r in fp_fseek_lines(caplog)}
    assert levels == {"sonos fseek: deferred, room behind": logging.INFO, "sonos fseek: ahead of room": logging.DEBUG}
    world.speaker.settle(1)
    caplog.clear()
    world.clock.now += 5.0
    world.player.fseek(30, sleeptime=0)
    assert [(r.levelno, r.getMessage()) for r in fp_fseek_lines(caplog)] == [(logging.DEBUG, "sonos fseek: moved")]


@pytest.mark.parametrize("how", ["no show", "armed", "ended", "must reload"])
def test_r9_a_hold_with_nothing_to_move_logs_skipped_no_show(make_tape, monkeypatch, caplog, how):
    world = fp_timed_world(make_tape, monkeypatch)
    player = world.player
    if how == "no show":
        player._show = None
    elif how == "armed":
        player._armed = True
    elif how == "ended":
        player._ended = True
    else:
        player._must_reload = True
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    world.speaker.forget()
    player.fseek(30, sleeptime=0)
    assert world.speaker.calls == []
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: skipped, no show"]


def test_r9_a_takeover_logs_skipped_taken_in_and_out_of_the_window(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch)
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    world.speaker.takeover()
    world.clock.now += 5.0
    world.player.fseek(30, sleeptime=0)
    fp_skip(world)
    world.clock.now += 1.0
    world.player.fseek(30, sleeptime=0)
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: skipped, taken"] * 2
    assert world.speaker.sent() == []


def test_r9_an_unreadable_position_logs_skipped_position_unknown(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch)
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    monkeypatch.setattr(world.speaker, "get_current_track_info", lambda: {
        "uri": world.speaker.queue[0]["uri"], "playlist_position": "1", "position": "NOT_IMPLEMENTED", "duration": "0:04:00"})
    world.clock.now += 5.0
    world.player.fseek(30, sleeptime=0)
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: skipped, position unknown"]


def test_r9_an_unknown_slot_inside_the_window_logs_skipped_position_unknown(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch)
    fp_skip(world)
    world.speaker.no_uri = True  # the room names no track: it is not shown to be behind
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    world.clock.now += 3.0
    world.player.fseek(30, sleeptime=0)
    assert world.speaker.sent() == []
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: skipped, position unknown"]


def test_r9_the_end_of_the_last_track_logs_skipped_last_track(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch)
    world.player.jump_to(5)
    world.speaker.settle(5)
    world.clock.now += 5.0
    world.speaker.position = 235
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    world.speaker.forget()
    world.player.fseek(30, sleeptime=0)
    assert world.speaker.sent() == []
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: skipped, last track"]


def fp_paused_hold(world, resume_at):
    """A skip, a pause 0.2 s later, a resume at `resume_at` s (None: never), and a hold step at 0.7 and 2.2 s."""
    fp_skip(world)
    begun = world.clock.now
    world.clock.now = begun + 0.2
    world.player.pause()
    world.clock.now = begun + 0.7
    world.player.fseek(30, sleeptime=0)  # deferred
    if resume_at is not None:
        world.clock.now = begun + resume_at
        world.player.play()
    world.clock.now = begun + 2.2
    world.speaker.forget()
    world.player.fseek(30, sleeptime=0)


def test_r9_a_hold_while_paused_adds_no_played_time_to_the_estimate(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_paused_hold(world, resume_at=None)  # 30 deferred + 0 played + 30
    assert fp_position_seeks(world) == [("0:01:00", 1)]


def test_r9_the_estimate_leaves_out_the_time_the_show_was_paused(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_paused_hold(world, resume_at=1.7)  # paused 0.2 to 1.7 s: 0.7 s played, so 0 whole seconds
    assert fp_position_seeks(world) == [("0:01:00", 1)]


def test_r9_without_a_pause_the_same_hold_counts_the_played_seconds(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    begun = world.clock.now
    world.clock.now = begun + 0.7
    world.player.fseek(30, sleeptime=0)
    world.clock.now = begun + 2.2
    world.player.fseek(30, sleeptime=0)
    assert fp_position_seeks(world) == [("0:01:02", 1)]


def test_r9_a_hold_through_app_execute_defers_then_seeks(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    monkeypatch.setattr(fp_adapters.PlayerAdapter, "is_sonos", property(lambda self: True))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    fp_skip(world)
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    begun = world.clock.now
    world.clock.now = begun + 0.7
    app.execute(("seek", 30.0))
    assert world.speaker.sent() == []
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: deferred, room behind"]
    world.clock.now = begun + 2.2
    app.execute(("seek", 30.0))
    assert fp_position_seeks(world) == [("0:01:02", 1)]


def test_r9_a_hold_through_app_execute_moves_a_settled_room_by_whole_seconds(make_tape, monkeypatch, caplog):
    """The screen's delta is a float (30.0); the room's time text takes whole seconds only."""
    world = fp_timed_world(make_tape, monkeypatch)
    monkeypatch.setattr(fp_adapters.PlayerAdapter, "is_sonos", property(lambda self: True))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    world.speaker.position = 10
    world.clock.now += 5.0
    app.execute(("seek", 30.0))
    app.execute(("seek", -15.0))
    assert fp_position_seeks(world) == [("0:00:40", None), ("0:00:25", None)]
    assert "failed" not in caplog.text


# --- r8: the screen's titles are the player's own list --------------------------------------------------------

import dataclasses  # noqa: E402
import datetime as fp_dt  # noqa: E402
import types as fp_types  # noqa: E402

from timemachine.ui import screens as fp_screens  # noqa: E402
from timemachine.ui import states as fp_states  # noqa: E402

from . import test_ui_menus as fp_menus  # noqa: E402
from .test_sonos import three_tracks  # noqa: E402,F401
from .test_ui_app import R1Archive, R1Player, open_dial, select  # noqa: E402
from .test_ui_menus import (SpSource, sp_calls, sp_choose, sp_go, sp_open, sp_run,  # noqa: E402
                            sp_start, sp_world, world)  # noqa: E402,F401  (world: fixture)

FP_ISO = "1972-05-08"  # a date with a later show in the flow snapshot, for the tour
FP_FULL = ("Alpha", "Bravo", "Set Break", "Charlie", "Delta", "Echo")  # the archive's list
FP_ROOM = ("Alpha", "Bravo", "Charlie", "Delta", "Echo")  # what a room is given: no break


def fp_break_tape(make_tape):
    """A real tape of five songs with a set break after the second: the archive lists six, a room queues five."""
    tape = make_tape(sum([ts.track_files(stem, label=None) for stem in ("Alpha", "Bravo", "Charlie", "Delta", "Echo")], []))
    tape.insert_breaks({"long": [2]}, force=True)
    assert tuple(t.title for t in tape.tracks()) == FP_FULL
    return tape


class FpDropsBreak(SpSource):
    """What a room keeps of a tape: every title but the set break, and the source it unwraps to."""

    def __init__(self, source):
        super().__init__([t for t in source.titles if t != "Set Break"])
        self.source = source


def fp_play(app, tape):
    """`_do_play` of FP_ISO as ui-player runs it, on an archive holding `tape`; returns the `Tape` it reports."""
    app._archive = fp_types.SimpleNamespace(tape_dates={FP_ISO: [tape]})
    app._do_play(FP_ISO, 0, 0, 0)
    kind, shown, track = app.inbox.get_nowait()
    assert kind == "playing" and track == 0
    return shown


def fp_shown(app, shown, track=0, pos=10.0):
    """The controller playing `shown` on `track`, reached as a Select on the Dial then the player's report."""
    c = app.controller
    open_dial(app)
    c.model.set_date(fp_dt.date.fromisoformat(FP_ISO))
    select(app)
    c.on_playing(shown, 0)
    c.call_done("play")
    c.on_position(pos, 200.0, app.clock(), track)
    assert c.state == "playing" and c.tape.titles == shown.titles
    return c


def test_r8_play_on_a_room_lists_the_queued_tracks_only(make_tape):
    world = World(fp_break_tape(make_tape))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    shown = fp_play(app, world.tape)
    assert shown.titles == FP_ROOM
    assert shown.titles == tuple(t.title for t in world.player.tape.tracks())


def test_r8_the_rooms_fifth_track_shows_its_own_title_and_number(make_tape):
    world = World(fp_break_tape(make_tape))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    c = fp_shown(app, fp_play(app, world.tape), track=3)
    view = c._view(app.clock())
    assert (view.track, view.n, view.N) == ("Delta", 4, 5)


def test_r8_the_skip_clamp_stops_at_the_rooms_last_track(make_tape):
    world = World(fp_break_tape(make_tape))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    c = fp_shown(app, fp_play(app, world.tape), track=3)
    assert c._target(fp_states._Burst(start=3, net=5)) == 4
    assert c._target(fp_states._Burst(start=3, net=-9)) == 0


def test_r8_the_song_cue_title_is_the_rooms_title(make_tape, monkeypatch):
    world = World(fp_break_tape(make_tape))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    c = fp_shown(app, fp_play(app, world.tape), track=3)
    seen = []
    monkeypatch.setattr(fp_states.scenes, "next_scene", lambda *a, **k: seen.append(a[4]) or None)
    c._pick_scene(app.clock(), False)
    assert seen == [fp_screens.clean_track("Delta", 4)]


def test_r8_the_end_and_the_tour_fire_on_the_rooms_last_track(make_tape):
    world = World(fp_break_tape(make_tape))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    shown = dataclasses.replace(fp_play(app, world.tape), collection="Grateful Dead")
    c = fp_shown(app, shown, track=4)
    assert c._view(app.clock()).n == c._view(app.clock()).N == 5  # the last track is the 5th of 5
    c.tour = True
    app._receive(("track", None))  # a room's end
    assert c.play_state == "ended" and c.model.date == fp_dt.date(1977, 5, 8)  # the tour went on to the next show


def test_r8_the_jack_end_check_uses_the_players_list(make_tape):
    """The jack judges the end by the last track of the screen's list: a list longer than the player's never ends."""
    world = World(fp_break_tape(make_tape))
    app = fp_app(fp_adapters.PlayerAdapter(world.player))
    c = fp_shown(app, fp_play(app, world.tape), track=4)
    c.on_track(4)
    c.on_player_idle()
    assert c.play_state == "ended"


def test_r8_without_a_tape_on_the_player_the_archive_titles_stay():
    app = fp_app(fp_adapters.PlayerAdapter(R1Player(block_on="never")))
    archive = R1Archive()
    archive.bind(app.archive_lock)
    app._archive = archive
    app._do_play("1977-05-08", 0, 0, 0)
    assert app.inbox.get_nowait()[1].titles == ("Scarlet", "Fire")


def test_r8_a_player_whose_list_cannot_be_read_gives_the_archive_titles(make_tape):
    class Broken(R1Player):
        @property
        def tape(self):
            raise RuntimeError("no list")

    app = fp_app(fp_adapters.PlayerAdapter(Broken(block_on="never")))
    archive = R1Archive()
    archive.bind(app.archive_lock)
    app._archive = archive
    app._do_play("1977-05-08", 0, 0, 0)
    assert app.inbox.get_nowait()[1].titles == ("Scarlet", "Fire")


def fp_switch_world(tmp_path, monkeypatch, start, titles, track, **kw):
    """A show on `start` (the jack "" or the room "Kitchen") whose screen lists `titles` at `track`; the archive's
    tape lists FP_FULL and a room keeps all but the set break."""

    class FullSource(SpSource):
        def __init__(self):
            super().__init__(FP_FULL)

    monkeypatch.setattr(fp_menus, "SpSource", FullSource)
    monkeypatch.setattr(fp_menus, "SpView", FpDropsBreak)
    monkeypatch.setitem(fp_menus.TH_HOME, "path", tmp_path)  # test_ui_menus sets it per test with an autouse fixture
    w = sp_world(tmp_path, monkeypatch, start=start, play=("play", track, 42.0), **kw)
    c = w.app.controller
    c.tape = dataclasses.replace(c.tape, titles=titles)
    return w


def test_r8_a_switch_from_the_jack_to_a_room_swaps_the_list_and_keeps_the_song(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4)  # "Delta" on the jack's list
    c = w.app.controller
    assert c._view(w.app.clock()).track == "Delta"
    sp_open(w)
    sp_go(w, "Kitchen")
    assert c.tape.titles == FP_ROOM and c.track == 3
    assert c._view(w.app.clock()).track == "Delta"
    assert sp_calls(w, "Kitchen")[:2] == [("insert", w.source), ("jump_to", 3)]
    w.app.clock.advance(1.0)
    c.on_position(43.0, 200.0, w.app.clock(), 3)  # the room reports its own index
    assert c._view(w.app.clock()).track == "Delta"


def test_r8_a_switch_from_a_room_to_the_jack_keeps_the_song(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "Kitchen", FP_ROOM, 3)
    c = w.app.controller
    assert c._view(w.app.clock()).track == "Delta"
    sp_open(w)
    sp_go(w, "THIS BOX")
    assert c.tape.titles == FP_FULL and c.track == 4
    assert c._view(w.app.clock()).track == "Delta"
    assert sp_calls(w, "jack")[-3:] == [("track", 4), ("seek", 42.0), ("play",)]


def test_r8_the_switched_message_carries_the_new_list_and_the_mapped_track(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4)
    sp_open(w)
    sp_choose(w.app, "Kitchen")
    w.app.execute(w.app.menu_work.get_nowait() if not w.app.work.qsize() else w.app.work.get_nowait())
    messages = [w.app.inbox.get_nowait() for _ in range(w.app.inbox.qsize())]
    assert ("switched", True, "Kitchen", "", FP_ROOM, 3) in messages


def test_r8_a_failed_switch_reports_no_titles_and_changes_none(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4, insert_error=RuntimeError("no queue"))
    c = w.app.controller
    sp_open(w)
    sp_choose(w.app, "Kitchen")
    w.app.execute(w.app.menu_work.get_nowait() if not w.app.work.qsize() else w.app.work.get_nowait())
    messages = [w.app.inbox.get_nowait() for _ in range(w.app.inbox.qsize())]
    assert ("switched", False, "", "", (), None) in messages
    for m in messages:
        w.app._receive(m)
    assert c.tape.titles == FP_FULL and c.track == 4


def test_r8_a_switched_report_that_finds_the_state_changed_still_replaces_titles_and_track(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4)
    c = w.app.controller
    assert c.state != "switching" and c._switch is None
    before, room = c.state, c.tape.room
    c.on_switched(True, "Kitchen", "", FP_ROOM, 3)
    assert c.tape.titles == FP_ROOM and c.track == 3
    assert c.state == before and c.tape.room == room and c.speaker != "Kitchen"  # no notice, no room replace


def test_r8_an_empty_list_or_a_failed_report_keeps_the_old_titles(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4)
    c = w.app.controller
    c.on_switched(True, "Kitchen", "", (), 3)
    c.on_switched(False, "", "", FP_ROOM, 3)
    assert c.tape.titles == FP_FULL and c.track == 4


def test_r8_a_four_element_switched_message_still_works(tmp_path, monkeypatch):
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4)
    w.app._receive(("switched", True, "Kitchen", ""))
    assert w.app.controller.tape.titles == FP_FULL


# --- r2, r3: the startup hold and the late facts ---------------------------------------------------------------

FP_SAVED = datetime.date(1972, 5, 8)  # a date of `menu_snapshot`
FP_NO_SHOW = datetime.date(1972, 5, 9)  # a date that snapshot has no show on


class FpFacts:
    """What `App.lookup` and its `facts_known` answer: the venue of a date once its facts are read, "" before."""

    def __init__(self):
        self.read, self.calls = {}, []

    def lookup(self, iso, shownum):
        self.calls.append(iso)
        return "GratefulDead", self.read.get(iso, "")

    def known(self, iso):
        return iso in self.read


def fp_hold_rig(known=True, **extra):
    """(controller, renderer, clock, facts): a Controller at the Loading screen, `facts_known` given unless `known`
    is None (then the seam is left out, as every older rig does)."""
    facts, renderer, clock = FpFacts(), RecordingRenderer(), AppClock()
    settings = types.SimpleNamespace(seen_dial_hint=True, visuals=True, ambient_delay_s=45, bands={})
    if known is not None:
        extra["facts_known"] = facts.known
    ctl = states.Controller(renderer, clock, facts.lookup, settings, today=lambda: datetime.date(2026, 5, 8),
                            tapes_of=menu_tapes_of, **extra)
    ctl.on_ip("192.168.1.9")
    return ctl, renderer, clock, facts


def fp_load(ctl, saved=FP_SAVED, snapshot=None):
    ctl.on_loaded(fp_adapters.DateModel(snapshot or menu_snapshot()), saved)


def fp_dials(renderer):
    return [r for r in renderer.requests() if r.name == "Dial"]


def fp_step(ctl, clock, seconds):
    clock.advance(seconds)
    ctl.step()


def test_r2_the_loading_screen_stays_until_the_facts_are_read_then_the_dial_shows_the_venue():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    assert ctl.state == "loading" and fp_dials(renderer) == []
    assert facts.calls == ["1972-05-08"]  # the hold itself asks: nothing else would while no Dial is drawn
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1
    assert fp_dials(renderer)[0].show.venue == "The Hall"


def test_r2_the_collecting_screen_holds_too():
    ctl, renderer, clock, facts = fp_hold_rig()
    ctl.on_collecting(("GratefulDead",), 1, 3)
    fp_load(ctl)
    assert ctl.state == "collecting" and fp_dials(renderer) == []
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    assert ctl.state == "dial" and fp_dials(renderer)[0].show.venue == "The Hall"


def test_r2_the_dial_opens_at_three_seconds_and_not_before_with_venue_unknown():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    fp_step(ctl, clock, 2.9)
    assert ctl.state == "loading" and fp_dials(renderer) == []
    fp_step(ctl, clock, 0.1)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1
    assert fp_dials(renderer)[0].show.venue == ""  # screens.dial draws "Venue unknown" for it
    assert states.DIAL_WAIT == 3.0


def test_r2_known_facts_open_the_dial_at_once_with_no_new_read():
    ctl, renderer, clock, facts = fp_hold_rig()
    facts.read["1972-05-08"] = "The Hall"
    fp_load(ctl)
    assert ctl.state == "dial" and fp_dials(renderer)[0].show.venue == "The Hall"


def test_r2_without_a_facts_known_the_dial_opens_at_once():
    ctl, renderer, clock, facts = fp_hold_rig(known=None)
    fp_load(ctl)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1


def test_r2_no_saved_date_opens_the_dial_at_once():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl, saved=None)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1


def test_r2_a_saved_date_with_no_show_opens_at_once_and_reads_nothing():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl, saved=FP_NO_SHOW)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1
    assert facts.calls == ["1972-05-09"]  # the Dial's own look-up only: the hold asked for nothing
    fp_step(ctl, clock, 3.0)
    assert len(fp_dials(renderer)) == 1


def test_r2_input_during_the_hold_is_ignored():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    for control in ("select", "month", "day", "year", "play_pause", "stop"):
        ctl.handle(InputEvent("press", control, clock(), ctl.screen))
    ctl.handle(InputEvent("turn", "year", clock(), ctl.screen, direction=1, steps=1))
    assert ctl.state == "loading" and fp_dials(renderer) == [] and ctl.take_commands() == []


def test_r2_facts_in_the_tick_of_the_deadline_open_the_dial_once():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    clock.advance(3.0)
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    ctl.step()
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1
    assert fp_dials(renderer)[0].show.venue == "The Hall"
    clock.advance(1.0)
    ctl.step()
    assert len(fp_dials(renderer)) == 1


def test_r2_the_deadline_then_the_same_facts_post_the_venue_once():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    fp_step(ctl, clock, 3.0)
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")  # r3: the late facts redraw
    assert [d.show.venue for d in fp_dials(renderer)] == ["", "The Hall"]


def test_r2_facts_twice_open_the_dial_once_and_a_repeat_only_reposts_the_same_picture():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    screen = ctl.screen
    ctl.on_facts("1972-05-08")
    fp_step(ctl, clock, 5.0)
    first, *repeats = fp_dials(renderer)
    assert ctl.screen == screen and len(repeats) <= 1  # no second _enter
    assert all((d.show.venue, d.hot, d.direction) == (first.show.venue, first.hot, first.direction) for d in repeats)


def test_r2_facts_of_another_date_do_not_end_the_hold():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    facts.read["1971-06-01"] = "Elsewhere"
    ctl.on_facts("1971-06-01")
    assert ctl.state == "loading" and fp_dials(renderer) == []


def test_r2_a_facts_known_that_raises_counts_as_known_and_is_logged_once(caplog):
    def broken(iso):
        raise RuntimeError("no facts table")

    ctl, renderer, clock, facts = fp_hold_rig(known=None, facts_known=broken)
    with caplog.at_level(logging.WARNING, logger="timemachine.ui.states"):
        fp_load(ctl)
        fp_load(ctl)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 2
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


def test_r2_a_notice_that_replaces_the_loading_screen_is_not_overwritten_by_the_deadline():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    ctl.show_notice("NOTE", "text", "hint", None, left="loading")
    fp_step(ctl, clock, 3.5)
    assert ctl.state == "notice" and fp_dials(renderer) == []


def test_r2_wifi_setup_that_replaces_the_loading_screen_is_not_overwritten_by_the_deadline():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    ctl._enter("setup")
    fp_step(ctl, clock, 3.5)
    ctl.on_facts("1972-05-08")
    assert ctl.state == "setup" and fp_dials(renderer) == []


def test_r2_a_new_load_screen_drops_the_old_hold():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    ctl._start_loading()  # the box lost and found the network again
    fp_step(ctl, clock, 3.5)
    assert ctl.state == "loading" and fp_dials(renderer) == []


def test_r2_sleep_that_replaces_the_loading_screen_is_not_overwritten_by_the_deadline():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    ctl._sleep()
    fp_step(ctl, clock, 3.5)
    assert ctl.state == "sleep" and fp_dials(renderer) == []


def test_r2_a_snapshot_during_the_hold_keeps_holding_and_the_dial_follows_it():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl)
    ctl.on_snapshot(menu_snapshot())
    assert ctl.state == "loading" and fp_dials(renderer) == []
    fp_step(ctl, clock, 3.0)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1


def test_r2_a_real_app_holds_until_do_facts_is_received(monkeypatch):
    from .test_best_tape_app import RowTape

    app = make_app(RecordingRenderer(), AppClock())
    iso = "1977-05-08"
    app._snap = fp_adapters.Snapshot((iso,), {iso: ("Grateful Dead",)}, {iso: 1}, (1977,))
    app._archive = types.SimpleNamespace(tape_dates={iso: [RowTape("a1")]}, best_tape=lambda date, resort=False: None)
    c = app.controller
    c.on_ip("10.0.0.2")
    app._receive(("loaded", fp_adapters.DateModel(app._snap), datetime.date(1977, 5, 8), app._snap, None))
    assert c.state == "loading" and not app._facts and ("facts", iso) in list(app.work.queue)
    app._do_facts(iso)
    assert c.state == "loading"  # the report is on the inbox, not yet received
    app._receive(app.inbox.get_nowait())
    assert c.state == "dial" and iso in app._facts
    assert [r.show.venue for r in fp_dials(app.renderer)] == [app._facts[iso][0]]


def test_r2_a_real_app_opens_at_three_seconds_when_no_facts_come():
    clock = AppClock()
    app = make_app(RecordingRenderer(), clock)
    iso = "1977-05-08"
    app._snap = fp_adapters.Snapshot((iso,), {iso: ("Grateful Dead",)}, {iso: 1}, (1977,))
    app.controller.on_ip("10.0.0.2")
    app._receive(("loaded", fp_adapters.DateModel(app._snap), datetime.date(1977, 5, 8), app._snap, None))
    clock.advance(2.9)
    app.controller.step()
    assert app.controller.state == "loading"
    clock.advance(0.1)
    app.controller.step()
    assert app.controller.state == "dial"


# r3

def fp_open_dial(known_at_open=False):
    ctl, renderer, clock, facts = fp_hold_rig()
    if known_at_open:
        facts.read["1972-05-08"] = "The Hall"
    fp_load(ctl)
    fp_step(ctl, clock, 3.0)
    assert ctl.state == "dial"
    return ctl, renderer, clock, facts


def test_r3_late_facts_redraw_a_settled_dial_with_the_venue_and_no_roll():
    ctl, renderer, clock, facts = fp_open_dial()
    before = fp_dials(renderer)[-1]
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    dials = fp_dials(renderer)
    assert len(dials) == 2 and dials[-1].show.venue == "The Hall"
    assert (dials[-1].hot, dials[-1].direction) == (before.hot, before.direction)
    assert dials[-1].options["settled"] is True


def test_r3_the_redraw_keeps_the_hot_part_and_direction_of_the_turn():
    ctl, renderer, clock, facts = fp_open_dial()
    ctl.handle(InputEvent("turn", "day", clock(), ctl.screen, direction=-1, steps=1))
    fp_step(ctl, clock, 0.3)  # the date rests: the venue shows
    ctl.model.set_date(FP_SAVED)
    ctl._hot, ctl._direction = 1, -1
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    last = fp_dials(renderer)[-1]
    assert (last.hot, last.direction) == (1, -1) and last.show.venue == "The Hall"


def test_r3_an_unsettled_dial_posts_nothing():
    ctl, renderer, clock, facts = fp_open_dial()
    ctl.handle(InputEvent("turn", "year", clock(), ctl.screen, direction=1, steps=1))
    assert ctl._settled is False
    posted = len(renderer.posts)
    facts.read[ctl.model.fmtdate()] = "The Hall"
    ctl.on_facts(ctl.model.fmtdate())
    assert len(renderer.posts) == posted


def test_r3_facts_of_another_date_post_nothing():
    ctl, renderer, clock, facts = fp_open_dial()
    posted = len(renderer.posts)
    ctl.on_facts("1971-06-01")
    assert len(renderer.posts) == posted


def test_r3_another_state_posts_no_dial():
    ctl, renderer, clock, facts = fp_open_dial()
    ctl._enter("menu")
    posted = len(fp_dials(renderer))
    ctl.on_facts("1972-05-08")
    assert len(fp_dials(renderer)) == posted


def test_r3_this_day_still_redraws_its_list_only():
    from .test_this_day import open_row

    rig = open_row(MenuRig().dial(), "THIS DAY")
    assert rig.ctl.state == "thisday"
    dials, posted = len(fp_dials(rig.renderer)), len(rig.renderer.posts)
    rig.ctl.on_facts("1972-05-08")
    assert len(rig.renderer.posts) == posted + 1 and len(fp_dials(rig.renderer)) == dials


def test_r3_a_date_with_no_venue_still_draws_venue_unknown(fp_text_calls):
    ctl, renderer, clock, facts = fp_open_dial()
    facts.read["1972-05-08"] = ""  # read, and the archive has no venue
    ctl.on_facts("1972-05-08")
    dials = fp_dials(renderer)
    assert len(dials) == 2  # the redraw happened
    del fp_text_calls[:]
    fp_picture(dials[-1])
    assert "Venue unknown" in fp_label_texts(fp_text_calls)


def test_r3_the_same_facts_twice_repost_the_same_picture_with_no_second_enter():
    ctl, renderer, clock, facts = fp_open_dial()
    facts.read["1972-05-08"] = "The Hall"
    ctl.on_facts("1972-05-08")
    screen = ctl.screen
    ctl.on_facts("1972-05-08")
    first, second = fp_dials(renderer)[-2:]
    assert ctl.screen == screen
    assert (first.show.venue, first.hot, first.direction) == (second.show.venue, second.hot, second.direction)


# --- r2, r3: an archive refresh clears the facts ---------------------------------------------------------------

def fp_real_app():
    from .test_best_tape_app import RowTape

    app = make_app(RecordingRenderer(), AppClock())
    iso = "1977-05-08"
    app._snap = fp_adapters.Snapshot((iso,), {iso: ("Grateful Dead",)}, {iso: 1}, (1977,))
    tape = RowTape("a1")
    app._archive = types.SimpleNamespace(tape_dates={iso: [tape]}, best_tape=lambda date, resort=False: tape)
    app.controller.on_ip("10.0.0.2")
    app._receive(("loaded", fp_adapters.DateModel(app._snap), datetime.date(1977, 5, 8), app._snap, None))
    return app, iso


def fp_read(app, iso):
    """ui-player reads the facts and the app receives the report."""
    app._do_facts(iso)
    app._receive(app.inbox.get_nowait())


def fp_snapshot(app, iso):
    snap = fp_adapters.Snapshot((iso,), {iso: ("Grateful Dead",)}, {iso: 1}, (1977,))
    app._receive(("snapshot", snap))


def test_r3_a_refresh_after_the_hold_ended_on_facts_still_draws_the_venue():
    app, iso = fp_real_app()
    fp_read(app, iso)
    assert app.controller.state == "dial" and fp_dials(app.renderer)[-1].show.venue == "Hall"
    fp_snapshot(app, iso)
    assert fp_dials(app.renderer)[-1].show.venue == ""  # the refresh cleared the facts
    fp_read(app, iso)
    assert fp_dials(app.renderer)[-1].show.venue == "Hall"


def test_r3_a_refresh_after_a_late_redraw_still_draws_the_venue():
    app, iso = fp_real_app()
    app.clock.advance(3.0)
    app.controller.step()
    assert app.controller.state == "dial" and fp_dials(app.renderer)[-1].show.venue == ""
    fp_read(app, iso)
    assert fp_dials(app.renderer)[-1].show.venue == "Hall"
    fp_snapshot(app, iso)
    fp_read(app, iso)
    assert fp_dials(app.renderer)[-1].show.venue == "Hall"


def test_r2_a_snapshot_during_the_hold_still_ends_it_on_the_facts_already_queued():
    app, iso = fp_real_app()
    app._do_facts(iso)  # the read ran before the refresh; its report waits on the inbox
    app._receive(("snapshot", app._snap))
    assert app.controller.state == "loading"
    app._receive(app.inbox.get_nowait())  # the report: facts were cleared, so the date is read again
    assert app.controller.state == "dial"
    fp_read(app, iso)
    assert fp_dials(app.renderer)[-1].show.venue == "Hall"


def test_r2_a_snapshot_during_the_hold_still_opens_at_three_seconds_and_a_read_draws_the_venue():
    app, iso = fp_real_app()
    app._receive(("snapshot", app._snap))
    app.clock.advance(3.0)
    app.controller.step()
    assert app.controller.state == "dial" and fp_dials(app.renderer)[-1].show.venue == ""
    fp_read(app, iso)
    assert fp_dials(app.renderer)[-1].show.venue == "Hall"


# ---------------------------------------------------------------- the combined year footer and `N BANDS`

FP_TWO = ("1970-04-01", ("GratefulDead", "Phish"))  # the one date with two bands
FP_BAND_DATES = {
    "1969-03-05": ("GratefulDead",), "1970-04-01": ("GratefulDead", "Phish"), "1970-06-01": ("Phish",),
    "1977-05-08": ("GratefulDead",),
}


def fp_band_snapshot(dates=None):
    dates = dates or FP_BAND_DATES
    return fp_adapters.Snapshot(
        tuple(dates), dict(dates), {d: len(a) for d, a in dates.items()},
        tuple(sorted({int(d[:4]) for d in dates})), {d: {a: 1 for a in names} for d, names in dates.items()})


def fp_picture(request):
    return request.start({}).frame(0).image


def fp_footer(image):
    return image.crop((0, 100, 160, 128)).tobytes()


FP_NEUTRAL = (109, 109, 106)  # the neutral bar colour at 45%
FP_MAY = fp_screens.ShowView("GratefulDead", (5, 8, 1977), "The Hall")


def fp_bands_rig(snapshot=None, saved=datetime.date(1970, 4, 1)):
    rig = MenuRig()
    rig.dial(saved=saved, snapshot=snapshot or fp_band_snapshot())
    return rig


def test_r4_the_snapshot_counts_shows_and_bands_and_keeps_the_date_counts():
    snap = fp_band_snapshot()
    assert snap.show_counts() == {1969: 1, 1970: 3, 1977: 1}  # the two-band date counts 2
    assert snap.year_counts() == {1969: 1, 1970: 2, 1977: 1}
    assert snap.bands() == 2
    assert fp_adapters.Snapshot(("1969-03-05",), {"1969-03-05": ("GratefulDead",)}, {"1969-03-05": 1}, (1969,)).bands() == 1


def test_r4_snapshot_of_fills_the_tapes_of_each_band_of_a_date():
    tape = lambda artist: types.SimpleNamespace(artist=artist)  # noqa: E731
    archive = types.SimpleNamespace(
        dates=("1970-04-01",), year_list=lambda: [1970],
        tape_dates={"1970-04-01": [tape("Phish"), tape("GratefulDead"), tape("Phish")]})
    snap = fp_adapters.Snapshot.of(archive)
    assert snap.band_tapes == {"1970-04-01": {"Phish": 2, "GratefulDead": 1}}
    assert snap.artists["1970-04-01"] == ("Phish", "GratefulDead") and snap.tapes["1970-04-01"] == 3


def test_r4_a_snapshot_built_without_band_tapes_still_works():
    assert fp_adapters.Snapshot(("1969-03-05",), {}, {}, (1969,)).band_tapes == {}


def test_r4_with_two_bands_every_dial_carries_the_shows_per_year():
    rig = fp_bands_rig()
    assert rig.last.name == "Dial" and rig.last.options["combined"] == {1969: 1, 1970: 3, 1977: 1}
    rig.ctl.model.set_date(datetime.date(1977, 5, 8))
    rig.ctl._post_dial(hot=2)
    assert rig.last.options["combined"] == {1969: 1, 1970: 3, 1977: 1}


def test_r4_with_one_band_the_dial_carries_no_combined_footer():
    one = {d: ("GratefulDead",) for d in FP_BAND_DATES}
    rig = fp_bands_rig(fp_band_snapshot(one))
    assert rig.last.options["combined"] is None
    assert rig.last.options["combined"] is None and rig.ctl._combined is None


def test_r4_the_combined_counts_are_made_once_per_snapshot_not_per_post(monkeypatch):
    calls = []
    real = fp_adapters.Snapshot.show_counts
    monkeypatch.setattr(fp_adapters.Snapshot, "show_counts", lambda self: calls.append(1) or real(self))
    rig = fp_bands_rig()
    for hot in (0, 1, 2, 1):
        rig.ctl._post_dial(hot=hot)
    assert len(calls) == 1
    rig.ctl.on_snapshot(fp_band_snapshot())
    assert len(calls) == 2


def test_r4_on_snapshot_recomputes_the_footer_and_posts_it():
    rig = fp_bands_rig()
    one = {d: ("GratefulDead",) for d in FP_BAND_DATES}
    rig.ctl.on_snapshot(fp_band_snapshot(one))
    assert rig.last.options["combined"] is None
    more = {**FP_BAND_DATES, "1980-01-01": ("Phish",)}
    rig.ctl.on_snapshot(fp_band_snapshot(more))
    assert rig.last.options["combined"] == {1969: 1, 1970: 3, 1977: 1, 1980: 1}


def test_r4_the_dial_the_startup_hold_opens_carries_the_combined_footer():
    ctl, renderer, clock, facts = fp_hold_rig()
    fp_load(ctl, saved=datetime.date(1970, 4, 1), snapshot=fp_band_snapshot())
    assert ctl.state == "loading" and ctl._combined == {1969: 1, 1970: 3, 1977: 1}
    fp_step(ctl, clock, 3.0)
    assert fp_dials(renderer)[-1].options["combined"] == {1969: 1, 1970: 3, 1977: 1}
    ctl2, renderer2, clock2, facts2 = fp_hold_rig()
    fp_load(ctl2, saved=datetime.date(1970, 4, 1), snapshot=fp_band_snapshot())
    facts2.read["1970-04-01"] = "The Hall"
    ctl2.on_facts("1970-04-01")
    assert fp_dials(renderer2)[-1].options["combined"] == {1969: 1, 1970: 3, 1977: 1}


FP_YEARS = {1969: 1, 1970: 4, 1972: 2}  # 1971 has no show; 1970 is the tallest


def fp_bar(image, i, n=4, y0=1969):
    """The x of the first column of bar `i` of `n` in the footer."""
    return 5 + int(i * 150 / n)


def test_r4_the_span_is_the_first_to_the_last_year_of_all_bands_for_every_date():
    shots = [fp_screens.dial(show, {8}, {1970: 1}, combined=FP_YEARS) for show in (
        fp_screens.ShowView("GratefulDead", (5, 8, 1960), "x"), fp_screens.ShowView("Phish", (5, 8, 2030), "x"),
        fp_screens.ShowView("KingGizzardAndTheLizardWizard", (5, 8, 1960), "x"))]
    assert fp_footer(shots[0]) == fp_footer(shots[1]) == fp_footer(shots[2])  # no amber year, no band colour


def test_r4_the_footer_does_not_move_when_the_dial_turns_to_a_date_of_another_band():
    rig = fp_bands_rig()
    rig.ctl.model.set_date(datetime.date(1969, 3, 5))
    rig.ctl._post_dial(hot=2)
    first = fp_picture(rig.last)
    rig.ctl.model.set_date(datetime.date(1970, 6, 1))
    rig.ctl._post_dial(hot=2)
    second = fp_picture(rig.last)
    colours = {fp_screens.AMBER, FP_NEUTRAL, fp_screens.OFF}
    for image in (first, second):  # the amber year moves with the date; span, heights and the other colours do not
        footer = [image.getpixel((x, y)) for x in range(160) for y in range(100, 128)]
        assert set(footer) <= colours | {fp_screens.BLACK}
    # the triangle above rows 110-124 moves with the year; the bars below it do not
    shape = lambda image: [image.getpixel((x, y)) != fp_screens.BLACK for x in range(160) for y in range(110, 125)]  # noqa: E731
    assert shape(first) == shape(second)


def test_r4_the_bars_are_neutral_off_or_amber_and_their_heights_follow_the_shows():
    show = fp_screens.ShowView("Phish", (5, 8, 1970), "x")
    image = fp_screens.dial(show, {8}, {1970: 1}, combined=FP_YEARS)
    x = [fp_bar(image, i) + 1 for i in range(4)]  # 1969, 1970, 1971, 1972
    assert image.getpixel((x[0], 124)) == FP_NEUTRAL  # 1 of 4 shows
    assert image.getpixel((x[1], 124)) == fp_screens.AMBER  # the shown year, the tallest
    assert image.getpixel((x[2], 124)) == fp_screens.OFF  # no show: an empty bar
    assert image.getpixel((x[3], 124)) == FP_NEUTRAL
    assert tuple(int(c * 0.45) for c in fp_screens.NEUTRAL[1]) == FP_NEUTRAL
    tall = [y for y in range(110, 125) if image.getpixel((x[1], y)) == fp_screens.AMBER]
    assert len(tall) == 15  # the tallest bar is the full height
    assert len([y for y in range(110, 125) if image.getpixel((x[0], y)) == FP_NEUTRAL]) == round(15 * 1 / 4)
    assert len([y for y in range(110, 125) if image.getpixel((x[3], y)) == FP_NEUTRAL]) == round(15 * 2 / 4)


def test_r4_the_bar_colour_is_the_neutral_one_whatever_the_shown_band():
    for collection in ("GratefulDead", "Phish", "KingGizzardAndTheLizardWizard"):
        image = fp_screens.dial(fp_screens.ShowView(collection, (5, 8, 1960), "x"), {8}, {}, combined=FP_YEARS)
        assert image.getpixel((fp_bar(image, 0) + 1, 124)) == FP_NEUTRAL


def test_r4_with_one_band_the_footer_is_the_one_of_today():
    plain = fp_screens.dial(FP_MAY, {8}, {1969: 3, 1977: 5})
    assert plain.tobytes() == fp_screens.dial(FP_MAY, {8}, {1969: 3, 1977: 5}, combined=None).tobytes()
    assert plain.tobytes() == fp_screens.dial(FP_MAY, {8}, {1969: 3, 1977: 5}, combined={}).tobytes()
    # the band's own span (1965-1995) and its accent at 45%: 1969 is the fifth of 31 bars
    assert plain.getpixel((5 + int(4 * 150 / 31) + 1, 124)) == (114, 28, 37)
    rig = fp_bands_rig(fp_band_snapshot({d: ("GratefulDead",) for d in FP_BAND_DATES}))
    assert fp_picture(rig.last).tobytes() == fp_screens.dial(
        rig.last.show, rig.last.show_days, rig.last.year_counts, hot=None, settled=True, now_playing=None,
        top_left=None, hint=rig.last.options["hint"], flash_off=rig.last.options["flash_off"]).tobytes()


def test_r4_the_now_playing_footer_is_not_replaced():
    playing = fp_screens.ShowView("Phish", (5, 8, 1970), "x", track="Foo", n=1, N=2, frac=.5)
    with_combined = fp_screens.dial(FP_MAY, {8}, {1977: 1}, now_playing=playing, combined=FP_YEARS)
    assert with_combined.tobytes() == fp_screens.dial(FP_MAY, {8}, {1977: 1}, now_playing=playing).tobytes()


@pytest.fixture
def fp_text_calls(monkeypatch):
    """(text, xy, anchor, fill) of every ImageDraw.text call."""
    calls = []
    real = fp_screens.ImageDraw.ImageDraw.text

    def spy(self, xy, t, *args, **kw):
        calls.append((t, xy, kw.get("anchor"), kw.get("fill")))
        return real(self, xy, t, *args, **kw)

    monkeypatch.setattr(fp_screens.ImageDraw.ImageDraw, "text", spy)
    return calls


def fp_label_texts(calls):
    return [t for t, *_ in calls]


def test_r5_two_bands_read_2_bands_top_right_in_mute_in_place_of_the_tapes(fp_text_calls):
    fp_screens.dial(dataclasses.replace(FP_MAY, tapes=5, bands=2), {8}, {})
    assert ("2 BANDS", (155, 1), "ra", fp_screens.MUTE) in fp_text_calls
    assert not [t for t in fp_label_texts(fp_text_calls) if "TAPES" in t]


def test_r5_the_label_counts_the_bands(fp_text_calls):
    fp_screens.dial(dataclasses.replace(FP_MAY, tapes=5, bands=3), {8}, {})
    assert "3 BANDS" in fp_label_texts(fp_text_calls)


def test_r5_one_band_keeps_the_tape_count(fp_text_calls):
    fp_screens.dial(dataclasses.replace(FP_MAY, tapes=3, bands=1), {8}, {})
    assert ("3 TAPES", (155, 1), "ra", fp_screens.MUTE) in fp_text_calls
    assert not [t for t in fp_label_texts(fp_text_calls) if "BANDS" in t]


def test_r5_one_band_and_one_tape_draws_neither(fp_text_calls):
    fp_screens.dial(FP_MAY, {8}, {})
    assert not [t for t in fp_label_texts(fp_text_calls) if "BANDS" in t or "TAPES" in t]


def test_r5_the_view_has_one_band_by_default():
    assert fp_screens.ShowView("GratefulDead", (5, 8, 1977)).bands == 1


@pytest.mark.parametrize("kw", [{"settled": False}, {"top_left": "FETCHING"}])
def test_r5_an_unsettled_dial_or_one_with_a_top_left_text_shows_neither(fp_text_calls, kw):
    fp_screens.dial(dataclasses.replace(FP_MAY, tapes=5, bands=2), {8}, {}, **kw)
    assert not [t for t in fp_label_texts(fp_text_calls) if "BANDS" in t or "TAPES" in t]


def test_r5_a_date_without_a_show_shows_neither(fp_text_calls):
    fp_screens.dial(dataclasses.replace(FP_MAY, tapes=5, bands=2), {9}, {})
    assert not [t for t in fp_label_texts(fp_text_calls) if "BANDS" in t or "TAPES" in t]


def test_r5_the_controller_fills_the_band_count_of_the_date(fp_text_calls):
    rig = fp_bands_rig()
    assert rig.last.show.bands == 2
    fp_picture(rig.last)
    assert "2 BANDS" in fp_label_texts(fp_text_calls)
    rig.ctl.model.set_date(datetime.date(1969, 3, 5))
    rig.ctl._post_dial(hot=2)
    assert rig.last.show.bands == 1


# ---------------------------------------------------------------- the band pick list (S24)

FP_PICK = "1970-04-01"  # two bands: GratefulDead (2 tapes) and Phish (1 tape)
FP_PICK_DAY = datetime.date(1970, 4, 1)
FP_PICK_DATES = {**FP_BAND_DATES, FP_PICK: ("GratefulDead", "Phish")}


def fp_pick_snapshot(counts=(2, 1), bands=("GratefulDead", "Phish"), with_tapes=True):
    dates = {**FP_BAND_DATES, FP_PICK: bands}
    band_tapes = {d: {a: 1 for a in names} for d, names in dates.items()}
    band_tapes[FP_PICK] = dict(zip(bands, counts))
    return fp_adapters.Snapshot(tuple(dates), dict(dates), {d: len(a) for d, a in dates.items()},
                                tuple(sorted({int(d[:4]) for d in dates})), band_tapes if with_tapes else {})


@pytest.fixture
def fp_menu_calls(monkeypatch):
    """(rows, sel, acc, title) of every `screens.main_menu` call."""
    calls = []
    real = fp_screens.main_menu

    def spy(rows, sel, acc, title="Menu", current=None):
        calls.append((rows, sel, acc, title))
        return real(rows, sel, acc, title, current)

    monkeypatch.setattr(fp_screens, "main_menu", spy)
    return calls


def fp_drawn(rig, calls):
    """The S24 arguments of the newest request, drawn now."""
    before = len(calls)
    fp_picture(rig.last)
    assert len(calls) == before + 1
    return calls[-1]


def fp_pick_rig(snapshot=None, shownum=0, **kw):
    """A Dial on the two-band date, then Select: the band list is open."""
    rig = MenuRig(**kw).dial(saved=FP_PICK_DAY, snapshot=snapshot or fp_pick_snapshot())
    rig.ctl.model.set_date(FP_PICK_DAY, shownum)
    rig.press("select")
    return rig


def fp_dial_of(rig):
    """The date and band number the Dial of the newest request shows."""
    assert rig.ctl.state == "dial" and rig.last.name == "Dial"
    return rig.last.show.date, rig.ctl.model.shownum


def fp_playing(shownum=0):
    """Play the band `shownum` of the two-band date from its list, then show the Dial of that show again."""
    rig = MenuRig().dial(saved=FP_PICK_DAY, snapshot=fp_pick_snapshot())
    rig.ctl.model.set_date(FP_PICK_DAY, shownum)
    rig.press("select")  # the highlight starts on that band
    rig.press("select")
    rig.commands()
    tape = states.Tape("GratefulDead", FP_PICK_DAY, shownum=shownum, venue="The Hall", titles=("a", "b"))
    rig.ctl.on_playing(tape)
    rig.ctl.call_done("play")
    assert rig.ctl.state == "playing"
    rig.ctl._enter("dial")  # the Dial the owner left a show for, at the playing date
    rig.ctl._post_dial(settled=True)
    return rig


def test_r6_select_on_a_two_band_date_opens_the_list_with_a_row_per_band_and_back(fp_menu_calls):
    rig = fp_pick_rig()
    assert rig.ctl.state == "bandpick" and rig.last.name == "Bands"
    rows, sel, acc, title = fp_drawn(rig, fp_menu_calls)
    assert title == "Bands" and sel == 0
    assert [r.text for r in rows] == [fp_states.theme.band("GratefulDead", {})[0], fp_states.theme.band("Phish", {})[0],
                                      "BACK"]
    assert [r.value for r in rows] == ["2 TAPES", "1 TAPE", ""]
    assert rows[-1].kind == "back"
    assert rig.commands() == []


def test_r6_the_highlight_starts_on_the_band_the_dial_shows(fp_menu_calls):
    rig = fp_pick_rig(shownum=1)
    assert fp_drawn(rig, fp_menu_calls)[1] == 1


def test_r6_the_accent_is_the_highlighted_bands_and_follows_the_turn(fp_menu_calls):
    rig = fp_pick_rig()
    assert fp_drawn(rig, fp_menu_calls)[2] == fp_states.theme.band("GratefulDead", {})[1]
    rig.turn("year", 1)
    assert fp_drawn(rig, fp_menu_calls)[2] == fp_states.theme.band("Phish", {})[1]


def test_r6_the_turn_moves_the_highlight_and_stops_at_both_ends(fp_menu_calls):
    rig = fp_pick_rig()
    seen = []
    for direction, steps in ((-1, 1), (1, 1), (1, 1), (1, 5), (-1, 2)):
        rig.turn("year", direction, steps=steps)
        seen.append(fp_drawn(rig, fp_menu_calls)[1] if rig.last.name == "Bands" else None)
    assert seen == [0, 1, 2, 2, 0]


@pytest.mark.parametrize("control", ["select", "day", "year"])
def test_r6_choosing_the_second_band_travels_to_that_bands_best_tape(control):
    rig = fp_pick_rig()
    rig.turn("year", 1)
    rig.press(control)
    assert rig.ctl.state == "travel"
    assert rig.commands() == [("play", FP_PICK, 1)]
    assert (rig.ctl.model.date, rig.ctl.model.shownum) == (FP_PICK_DAY, 1)


def test_r6_choosing_the_first_band_plays_it():
    rig = fp_pick_rig(shownum=1)
    rig.turn("year", -1)
    rig.press("select")
    assert rig.commands() == [("play", FP_PICK, 0)]


@pytest.mark.parametrize("how", ["back", "stop", "month", "idle"])
def test_r6_back_stop_month_and_idle_return_to_the_dial_unchanged(how):
    rig = fp_pick_rig(shownum=1)
    before = (FP_PICK_DAY, 1)
    if how == "back":
        rig.turn("year", 1)
        rig.press("select")
    elif how == "idle":
        rig.after(29.9)
        assert rig.ctl.state == "bandpick"
        rig.after(0.2)
    else:
        rig.press(how)
    assert rig.ctl.state == "dial" and rig.last.name == "Dial"
    assert (rig.ctl.model.date, rig.ctl.model.shownum) == before
    assert rig.last.show.date == (4, 1, 1970)
    assert rig.commands() == []


def test_r6_turning_resets_the_idle_wait():
    rig = fp_pick_rig()
    rig.after(20.0)
    rig.turn("year", 1)
    rig.after(20.0)
    assert rig.ctl.state == "bandpick"
    rig.after(10.0)
    assert rig.ctl.state == "dial"


def test_r6_the_playing_band_row_goes_back_to_playing_and_the_other_band_travels():
    rig = fp_playing()
    rig.press("select")  # the Dial's Select on the playing date still opens the list
    assert rig.ctl.state == "bandpick"
    rig.press("select")  # row 0 is the band that plays
    assert rig.ctl.state == "playing" and rig.commands() == []
    rig = fp_playing()
    rig.press("select")
    rig.turn("year", 1)
    rig.press("select")  # the same date, the other band
    assert rig.ctl.state == "travel" and rig.commands() == [("play", FP_PICK, 1)]


def test_r6_the_playing_band_is_told_by_date_and_number_not_by_the_date_alone():
    rig = fp_playing(shownum=1)
    rig.press("select")
    assert rig.ctl.state == "bandpick"
    rig.turn("year", -1)
    rig.press("select")  # row 0 plays on the date of the show that plays row 1
    assert rig.ctl.state == "travel" and rig.commands() == [("play", FP_PICK, 0)]


def test_r6_a_paused_show_of_the_band_does_not_count_as_playing_for_the_stopped_box():
    rig = fp_playing()
    rig.ctl.play_state = "stop"  # the show was stopped
    rig.press("select")
    rig.press("select")
    assert rig.ctl.state == "travel"


def test_r6_a_one_band_date_still_travels_on_select():
    rig = MenuRig().dial(saved=datetime.date(1969, 3, 5), snapshot=fp_pick_snapshot())
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.commands() == [("play", "1969-03-05", 0)]


def test_r6_a_date_with_no_show_still_flashes_and_opens_no_list():
    rig = MenuRig().dial(saved=datetime.date(1970, 4, 1), snapshot=fp_pick_snapshot())
    rig.ctl.model.date = datetime.date(1970, 4, 2)  # a day nothing played
    rig.press("select")
    assert rig.ctl.state == "dial"


def test_r6_the_day_press_on_a_two_band_date_still_moves_to_the_next_show():
    rig = MenuRig().dial(saved=FP_PICK_DAY, snapshot=fp_pick_snapshot())
    rig.press("day")
    assert rig.ctl.state == "dial" and (rig.ctl.model.date, rig.ctl.model.shownum) == (FP_PICK_DAY, 1)


def test_r6_hold_select_still_opens_the_tape_list_of_a_date_with_tapes():
    rig = MenuRig().dial(saved=FP_PICK_DAY, snapshot=fp_pick_snapshot())
    rig.ctl.tapes_of = lambda iso: ("tape1", "tape2")
    rig.ctl._labels = rig.ctl._labels_for("dial")
    rig.hold("select")
    assert rig.ctl.state == "tapes" and rig.last.name == "Tapes"


def test_r6_play_pause_hold_and_month_do_not_leave_the_list_by_other_ways():
    rig = fp_pick_rig()
    rig.press("play_pause")
    rig.hold("select")
    rig.hold("day")
    assert rig.ctl.state == "bandpick" and rig.commands() == []


def test_r6_a_snapshot_without_tape_counts_draws_one_tape_a_band_and_does_not_raise(fp_menu_calls):
    rig = fp_pick_rig(fp_pick_snapshot(with_tapes=False))
    rows = fp_drawn(rig, fp_menu_calls)[0]
    assert [r.value for r in rows] == ["1 TAPE", "1 TAPE", ""]


def test_r6_a_snapshot_with_tape_counts_for_other_dates_only_does_not_raise(fp_menu_calls):
    snap = fp_pick_snapshot()
    del snap.band_tapes[FP_PICK]
    rig = fp_pick_rig(snap)
    assert [r.value for r in fp_drawn(rig, fp_menu_calls)[0]] == ["1 TAPE", "1 TAPE", ""]


def test_r6_the_list_is_home_to_the_dial_so_a_quiet_load_does_not_move_the_date():
    rig = fp_pick_rig(shownum=1)
    assert rig.ctl._dial_home()
    other = datetime.date(1977, 5, 8)
    rig.ctl.loading = states.Loading("1977-05-08", 0, rig.clock(), None, True)
    rig.ctl.on_playing(states.Tape("GratefulDead", other, shownum=0, venue="The Hall", titles=("a", "b")))
    assert rig.ctl.state == "bandpick"
    assert (rig.ctl.model.date, rig.ctl.model.shownum) == (FP_PICK_DAY, 1)
    rig.turn("year", 1)
    rig.press("select")  # BACK
    assert rig.ctl.state == "dial" and fp_dial_of(rig) == ((4, 1, 1970), 1)


def test_r6_a_quiet_load_that_lands_under_a_notice_over_the_list_does_not_move_the_date():
    rig = fp_pick_rig(shownum=1)
    rig.ctl.show_notice("SONOS", "Can't find x", "", None)
    assert rig.ctl.state == "notice" and rig.ctl._dial_home()
    rig.ctl.loading = states.Loading("1977-05-08", 0, rig.clock(), None, True)
    rig.ctl.on_playing(states.Tape("GratefulDead", datetime.date(1977, 5, 8), shownum=0, titles=("a", "b")))
    assert (rig.ctl.model.date, rig.ctl.model.shownum) == (FP_PICK_DAY, 1)


def test_r6_the_end_of_a_show_with_tour_mode_loads_the_next_one_quietly_under_the_list():
    rig = fp_playing()
    rig.press("select")
    assert rig.ctl.state == "bandpick"
    rig.ctl.tour = True
    rig.ctl.on_ended()
    assert rig.ctl.state == "bandpick" and rig.ctl.loading is not None and rig.ctl.loading.quiet
    assert rig.ctl._dial_home()


def test_r6_a_notice_over_the_list_returns_to_the_dial_and_not_to_stale_rows():
    rig = fp_pick_rig(shownum=1)
    rig.ctl.show_notice("SONOS", "Can't find x", "", 4.0)
    rig.after(4.1)
    assert fp_dial_of(rig) == ((4, 1, 1970), 1)


def test_r6_a_snapshot_that_arrives_under_a_notice_leaves_no_stale_rows(fp_menu_calls):
    rig = fp_pick_rig()
    rig.ctl.show_notice("SONOS", "Can't find x", "", 4.0)
    rig.ctl.on_snapshot(fp_pick_snapshot(counts=(5, 4)))
    rig.after(4.1)
    assert rig.ctl.state == "dial" and rig.last.name == "Dial"
    rig.press("select")
    assert [r.value for r in fp_drawn(rig, fp_menu_calls)[0]] == ["5 TAPES", "4 TAPES", ""]


def test_r6_a_snapshot_that_drops_a_band_under_a_notice_returns_to_the_dial_without_error():
    rig = fp_pick_rig()
    rig.ctl.show_notice("SONOS", "Can't find x", "", 4.0)
    rig.ctl.on_snapshot(fp_pick_snapshot(bands=("GratefulDead",), counts=(1,)))
    rig.after(4.1)
    assert fp_dial_of(rig) == ((4, 1, 1970), 0)


def test_r6_a_snapshot_in_the_list_rebuilds_the_rows_and_keeps_the_highlight(fp_menu_calls):
    rig = fp_pick_rig()
    rig.turn("year", 1)
    n = len(rig.renderer.requests())
    rig.ctl.on_snapshot(fp_pick_snapshot(counts=(7, 3)))
    assert len(rig.renderer.requests()) == n + 1 and rig.last.name == "Bands"
    rows, sel, *_ = fp_drawn(rig, fp_menu_calls)
    assert [r.value for r in rows] == ["7 TAPES", "3 TAPES", ""] and sel == 1
    rig.press("select")
    assert rig.commands() == [("play", FP_PICK, 1)]


def test_r6_a_snapshot_with_a_third_band_adds_its_row(fp_menu_calls):
    rig = fp_pick_rig()
    rig.ctl.on_snapshot(fp_pick_snapshot(bands=("GratefulDead", "Phish", "Pearl"), counts=(2, 1, 4)))
    rows = fp_drawn(rig, fp_menu_calls)[0]
    assert [r.value for r in rows] == ["2 TAPES", "1 TAPE", "4 TAPES", ""]


def test_r6_a_snapshot_with_fewer_bands_clamps_the_highlight(fp_menu_calls):
    rig = fp_pick_rig(fp_pick_snapshot(bands=("GratefulDead", "Phish", "Pearl"), counts=(2, 1, 4)))
    rig.turn("year", 1, steps=3)  # BACK, row 3
    rig.ctl.on_snapshot(fp_pick_snapshot())
    rows, sel, *_ = fp_drawn(rig, fp_menu_calls)
    assert len(rows) == 3 and sel == 2


def test_r6_a_snapshot_that_drops_the_date_to_one_band_returns_to_the_dial(fp_menu_calls):
    rig = fp_pick_rig(shownum=1)
    rig.ctl.on_snapshot(fp_pick_snapshot(bands=("GratefulDead",), counts=(2,)))
    assert rig.ctl.state == "dial" and rig.last.name == "Dial"
    assert rig.last.show.date == (4, 1, 1970) and rig.ctl.model.date == FP_PICK_DAY
    assert rig.ctl.model.shownum == 0  # the model's own clamp to the bands that are left


def test_r6_a_snapshot_in_the_list_does_not_travel_or_emit():
    rig = fp_pick_rig()
    rig.ctl.on_snapshot(fp_pick_snapshot(counts=(3, 3)))
    assert rig.commands() == [] and rig.ctl.state == "bandpick"


def test_r6_late_facts_in_the_list_post_no_dial():
    rig = fp_pick_rig()
    n = len(rig.renderer.requests())
    rig.ctl.on_facts(FP_PICK)
    rig.ctl.on_facts("1969-03-05")
    assert len(rig.renderer.requests()) == n and rig.ctl.state == "bandpick"


def test_r6_tables_route_the_list_like_the_tape_list():
    c = states.Controller
    assert "bandpick" in states.TOUR_QUIET
    assert c.PRESS["bandpick"] == {"select": "_bandpick_choose", "day": "_bandpick_choose",
                                   "year": "_bandpick_choose", "stop": "_bandpick_close",
                                   "month": "_bandpick_close"}
    assert c.TURN["bandpick"] == "_bandpick_turn" and "bandpick" not in c.HOLD


# ---------------------------------------------------------------- the three new reference pictures

from . import ui_samples as fp_samples  # noqa: E402

FP_NEW_REFERENCES = ("S04g-dial-all-bands", "S04h-dial-two-bands", "S24a-band-pick")


def fp_reference(name):
    return Image.open(fp_samples.REFERENCES / "screens" / f"{name}.png").convert("RGB")


@pytest.mark.parametrize("name", FP_NEW_REFERENCES)
def test_r10_each_new_picture_has_a_sample_and_a_reference_within_the_limits(name):
    assert name in fp_samples.SCREENS
    assert (fp_samples.REFERENCES / "screens" / f"{name}.png").is_file()
    assert fp_samples.raqm_problem() is None, fp_samples.RAQM_MESSAGE
    found = fp_samples.compare(fp_reference(name), fp_samples.render_screen(name))
    assert found.ok, f"{name}: {found!r}"


def test_r10_the_dial_samples_share_the_combined_footer_and_differ_only_in_the_top_right_label():
    all_bands = fp_samples.SCREENS["S04g-dial-all-bands"]()
    two = fp_samples.SCREENS["S04h-dial-two-bands"]()
    plain = fp_screens.dial(fp_samples.GD, fp_samples.MAY77, fp_samples.GD_YEARS)
    assert fp_footer(all_bands) == fp_footer(two) != fp_footer(plain)
    diff = np.argwhere(np.any(np.asarray(all_bands) != np.asarray(two), axis=2))
    assert len(diff) and diff[:, 0].max() < 16 and diff[:, 1].min() >= 100  # rows y, columns x: the label only


def test_r10_a_two_band_snapshot_posts_a_dial_with_both_bands_and_the_combined_footer():
    rig = fp_bands_rig()
    assert rig.last.name == "Dial" and rig.last.show.bands == 2
    assert rig.last.options["combined"]


def test_r10_the_all_bands_footer_has_bars_of_mixed_height_and_the_current_year_amber():
    image = fp_samples.SCREENS["S04g-dial-all-bands"]()
    years = fp_samples.ALL_BANDS_YEARS
    y0, y1 = min(years), max(years)
    n = y1 - y0 + 1
    heights, amber = {}, []
    for i in range(n):
        x = 5 + int(i * 150 / n)
        column = [image.getpixel((x, y)) for y in range(110, 125)]  # below the triangle, which covers neighbours
        heights[y0 + i] = sum(1 for c in column if c not in (fp_screens.BLACK,))
        if fp_screens.AMBER in column:
            amber.append(y0 + i)
    assert amber == [1977]  # GD's show date is May 8 1977
    assert len({h for h in heights.values()}) > 5
    bars = {image.getpixel((5 + int(i * 150 / n), 124)) for i in range(n)}
    assert bars <= {FP_NEUTRAL, fp_screens.AMBER, fp_screens.OFF}


def test_r10_the_band_pick_sample_has_the_rows_the_controller_builds(fp_menu_calls):
    rig = fp_pick_rig(snapshot=fp_pick_snapshot(counts=(3, 1)))
    rows, sel, acc, title = fp_drawn(rig, fp_menu_calls)
    assert (tuple(rows), sel, acc, title) == (
        tuple(fp_samples.BAND_PICK_ROWS), 0, fp_samples.band("GratefulDead")[1], "Bands")
    assert fp_samples.SCREENS["S24a-band-pick"]().tobytes() == fp_screens.main_menu(rows, sel, acc, title).tobytes()


def test_r10_the_screen_names_and_docstrings_list_the_new_pictures():
    from .test_ui_screens import SCREEN_NAMES
    assert len(SCREEN_NAMES) == 78 and set(FP_NEW_REFERENCES) <= set(SCREEN_NAMES) == set(fp_samples.SCREENS)
    assert "S04g-dial-all-bands, S04h-dial-two-bands" in fp_screens.dial.__doc__
    assert "S22a-this-day, S22b-this-day-scrolled" in fp_screens.main_menu.__doc__
    assert "S24a-band-pick" in fp_screens.main_menu.__doc__


# --- r2: a load that finishes while Wi-Fi setup still holds the screen ------------------------------------------

def fp_setup_rig():
    """A box with no network at start-up whose setup began by itself, with `facts_known` given."""
    facts, renderer, clock = FpFacts(), RecordingRenderer(), AppClock()
    settings = types.SimpleNamespace(seen_dial_hint=True, visuals=True, ambient_delay_s=45, bands={})
    ctl = states.Controller(renderer, clock, facts.lookup, settings, today=lambda: datetime.date(2026, 5, 8),
                            tapes_of=menu_tapes_of, facts_known=facts.known)
    ctl.on_wifi("setup", "Box", ((1, 0), (0, 1)), "boot")
    return ctl, renderer, clock, facts


@pytest.mark.parametrize("facts_come", [True, False])
def test_r2_a_load_that_ends_during_joined_opens_the_dial_and_it_stays(facts_come):
    ctl, renderer, clock, facts = fp_setup_rig()
    ctl.on_wifi("joined", "HomeNet")
    ctl.on_ip("192.168.1.9")
    fp_load(ctl)
    assert ctl.state == "dial"
    if facts_come:
        facts.read["1972-05-08"] = "The Hall"
        ctl.on_facts("1972-05-08")
    fp_step(ctl, clock, 3.5)  # past "Joined ...", past the wait
    assert ctl.state == "dial"
    fp_step(ctl, clock, 60.0)
    assert ctl.state == "dial"


@pytest.mark.parametrize("facts_come", [True, False])
def test_r2_a_load_that_ends_during_the_setup_notice_opens_the_dial_and_it_stays(facts_come):
    ctl, renderer, clock, facts = fp_setup_rig()
    ctl.on_wifi("refused", "boot", "install")
    assert ctl.state == "notice"
    ctl.on_ip("192.168.1.9")
    fp_load(ctl)
    assert ctl.state == "dial"
    if facts_come:
        facts.read["1972-05-08"] = "The Hall"
        ctl.on_facts("1972-05-08")
    fp_step(ctl, clock, 5.0)  # past the notice and the wait
    assert ctl.state == "dial"
    fp_step(ctl, clock, 60.0)
    assert ctl.state == "dial"


# --- gaps found after the first pass -------------------------------------------------------------------------

@pytest.mark.parametrize("index", [0, 3])
def test_r1_a_jack_with_no_current_track_yet_sets_playlist_pos(monkeypatch, index):
    """mpv answers None for `playlist-pos` before its first entry plays: that is never "the current track", so
    even track 0 is a move, not a seek to 0:00."""
    app, jack, sleeps = fp_jack_app(monkeypatch)
    jack.props["playlist-pos"] = None
    app.execute(("jump_to", index))
    assert jack.moves == [("playlist-pos", index)] and sleeps == []


def fp_steps(world, steps):
    """Hold steps `[(seconds after now, jump)]`, each one fseek; returns nothing, the room's calls tell."""
    begun = world.clock.now
    for at, jump in steps:
        world.clock.now = begun + at
        world.player.fseek(jump, sleeptime=0)


def test_r9_a_rewind_held_right_after_a_skip_never_asks_the_room_for_a_negative_time(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    fp_steps(world, [(0.7, -30), (1.2, -30), (1.7, -30), (2.2, -30), (2.7, -30)])
    assert fp_position_seeks(world) == [("0:00:00", 1), ("0:00:00", None)]


def test_r9_a_rewind_then_a_ffwd_in_one_window_goes_on_from_the_floor(make_tape, monkeypatch):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    # three rewinds are deferred (the box's estimate is -90), then a FFwd at 2.2 s: 2 s played floor the estimate at 0
    fp_steps(world, [(0.7, -30), (1.2, -30), (1.7, -30), (2.2, 30)])
    assert fp_position_seeks(world) == [("0:00:30", 1)]


def fp_seconds(text):
    h, m, sec = text.split(":")
    return int(h) * 3600 + int(m) * 60 + int(sec)


def fp_long_hold(world, last=7.2, jump=30):
    """A step every 0.5 s from 0.7 s after the skip to `last`: past the 4 s window and the room's landing. Returns
    [(room still on the old track before the step, [(position text, track) of the seeks the step sent])]."""
    begun, seen, at = world.clock.now, [], 0.7
    while at <= last + 1e-9:
        world.clock.now = begun + at
        world.speaker.land()
        before, lagging = len(world.speaker.calls), world.speaker.track == 0
        world.player.fseek(jump, sleeptime=0)
        seen.append((lagging, [(kw["position"], kw["track"]) for name, _, kw in world.speaker.calls[before:] if name == "seek"]))
        at += HOLD_REPEAT
    return seen


# The hold stops where the fake room's own 240 s track end would send it on legitimately: lag 1 lands at 3.2 s and
# is followed by its position from then; the others are still behind when the hold stops.
FP_HOLD_UNTIL = {1.0: 4.2, 3.0: 4.7, 4.0: 5.7, 4.5: 5.7}


@pytest.mark.parametrize("lag", sorted(FP_HOLD_UNTIL))
def test_r9_a_hold_past_the_window_of_a_lagging_room_stays_on_the_sent_track(make_tape, monkeypatch, lag):
    """The room that was told the track by name reports the old one again for `lag` s from that seek: when the 4 s
    window closes in that time, the old track's position (near its end) must not send the hold on to the track after
    the sent one, which has 1000 s left. Lag 1 lands before the window closes and only guards the normal path. The
    trust ends 4 s after the naming seek (6.2 s): a room 4.5 s behind is followed by its old position from then, and
    this hold stops before it."""
    world = fp_timed_world(make_tape, monkeypatch, length=1000, lag=lag)
    fp_skip(world)
    seen = fp_long_hold(world, last=FP_HOLD_UNTIL[lag])
    seeks = [s for _, step in seen for s in step]
    assert [t for _, t in seeks if t is not None] in ([], [1])  # a lagging room is named once, with the sent track
    places = [fp_seconds(p) for p, _ in seeks if p]
    assert places == sorted(places)  # never back
    if lag >= 3.0:
        assert all(step for _, step in seen[3:])  # a seek every step from 2.2 s on
        assert world.speaker.track == 0  # still behind when the hold stops, past the window's end
    world.clock.now += lag
    world.speaker.land()
    assert world.speaker.track == 1  # the room ends on exactly the sent track


def fp_hold_lines(world, caplog, steps):
    """The `sonos fseek` line each hold step wrote (DEBUG and up), by the seconds after the skip."""
    begun, said = world.clock.now, {}
    for at, jump in steps:
        caplog.clear()
        world.clock.now = begun + at
        world.player.fseek(jump, sleeptime=0)
        said[at] = [r.getMessage() for r in fp_fseek_lines(caplog)]
    return said


def test_r9_the_trust_in_the_sent_track_ends_4_s_after_the_naming_seek(make_tape, monkeypatch, caplog):
    """A room that really stays on the old track is followed again once SKIP_TRUST_SECONDS have passed since the
    hold named the sent track (at 2.2 s), so a room that never leaves it is not held in the lagging rule for good."""
    world = fp_timed_world(make_tape, monkeypatch, lag=60.0)
    fp_skip(world)
    caplog.set_level(logging.DEBUG, logger="timemachine.sonos")
    said = fp_hold_lines(world, caplog, [(at, 10) for at in (0.7, 2.2, 4.2, 5.7, 6.2, 6.7)])
    assert said[2.2] == ["sonos fseek: ahead of room"] and said[5.7] == ["sonos fseek: ahead of room"]
    assert said[6.2] == ["sonos fseek: moved"] and said[6.7] == ["sonos fseek: moved"]
    assert sonos.SKIP_TRUST_SECONDS == 4.0


def test_r9_a_rewind_skip_after_the_hold_opens_a_new_window_the_old_hold_does_not_catch(make_tape, monkeypatch, caplog):
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    fp_steps(world, [(0.7, 10), (1.2, 10), (1.7, 10), (2.2, 10)])  # the hold names track 1 at 2.2 s
    world.speaker.settle(1)
    world.clock.now += 1.0
    world.player.prev()  # on to track 0: a new window, and the room lands on 0 after its 3 s
    world.speaker.forget()
    caplog.set_level(logging.DEBUG, logger="timemachine.sonos")
    world.clock.now += 4.2  # the new window is over and the room reports track 0, the track the old hold left
    world.player.fseek(10, sleeptime=0)
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: moved"]
    assert fp_position_seeks(world) == [("0:00:10", None)]


def fp_named_hold(make_tape, monkeypatch):
    """A lag-3 room, a skip and hold steps every 0.5 s up to 3.7 s: named at 2.2 s, the 4 s window about to close."""
    world = fp_timed_world(make_tape, monkeypatch, lag=3.0)
    fp_skip(world)
    begun = world.clock.now
    fp_steps(world, [(at, 10) for at in (0.7, 1.2, 1.7, 2.2, 2.7, 3.2, 3.7)])
    world.clock.now = begun + 3.7
    return world, begun


def test_r9_a_takeover_after_the_window_closed_on_a_named_hold_logs_skipped_taken(make_tape, monkeypatch, caplog):
    world, begun = fp_named_hold(make_tape, monkeypatch)
    world.speaker.takeover()
    world.speaker.forget()
    caplog.set_level(logging.INFO, logger="timemachine.sonos")
    world.clock.now = begun + 4.2  # window closed, the room read only 0.5 s ago (the repeat of a hold)
    world.player.fseek(10, sleeptime=0)
    assert "seek" not in world.speaker.sent()
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: skipped, taken"]


def test_r9_a_room_on_another_track_than_the_old_or_the_sent_one_is_followed_normally(make_tape, monkeypatch, caplog):
    world, begun = fp_named_hold(make_tape, monkeypatch)
    world.speaker.settle(3)  # the listener moved the room in the Sonos app
    world.speaker.forget()
    caplog.set_level(logging.DEBUG, logger="timemachine.sonos")
    world.clock.now = begun + 4.2
    world.player.fseek(10, sleeptime=0)
    assert [r.getMessage() for r in fp_fseek_lines(caplog)] == ["sonos fseek: moved"]
    assert fp_position_seeks(world)[-1][1] is None


def test_r8_a_switch_report_with_titles_and_no_mapped_track_keeps_the_place(tmp_path, monkeypatch):
    """A player that gives no place (track None) still hands over its list; the screen keeps the track it had."""
    w = fp_switch_world(tmp_path, monkeypatch, "", FP_FULL, 4)
    c = w.app.controller
    c.on_switched(True, "Kitchen", "", FP_ROOM)
    assert c.tape.titles == FP_ROOM and c.track == 4 and c._player_track == 4


def test_r2_the_collecting_screen_with_no_saved_date_opens_the_dial_at_once():
    ctl, renderer, clock, facts = fp_hold_rig()
    ctl.on_collecting(("GratefulDead",), 1, 3)  # the archive has collections, the box has no date saved
    fp_load(ctl, saved=None)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1 and facts.calls[-1:] != ["1972-05-08"]
    fp_step(ctl, clock, 10.0)
    assert ctl.state == "dial" and len(fp_dials(renderer)) == 1


def test_r4_a_footer_whose_shows_are_all_in_one_year_is_one_bar():
    other = fp_screens.dial(fp_screens.ShowView("Phish", (5, 8, 1990), "x"), {8}, {}, combined={1977: 3})
    own = fp_screens.dial(fp_screens.ShowView("Phish", (5, 8, 1977), "x"), {8}, {}, combined={1977: 3})
    for image, colour in ((other, FP_NEUTRAL), (own, fp_screens.AMBER)):
        assert image.getpixel((6, 124)) == colour and image.getpixel((153, 124)) == colour  # the bar spans 5..153
        assert image.getpixel((6, 110)) == colour and image.getpixel((6, 109)) == fp_screens.BLACK


def test_r6_a_band_of_another_date_than_the_playing_show_travels_even_with_the_same_number():
    rig = MenuRig().dial(saved=datetime.date(1969, 3, 5), snapshot=fp_pick_snapshot())
    rig.press("select")
    rig.commands()
    rig.ctl.on_playing(states.Tape("GratefulDead", datetime.date(1969, 3, 5), shownum=0, venue="The Hall", titles=("a", "b")))
    rig.ctl.call_done("play")
    assert rig.ctl.state == "playing"
    rig.ctl._enter("dial")
    rig.ctl.model.set_date(FP_PICK_DAY, 0)  # band number 0 of another date
    rig.ctl._post_dial(settled=True)
    rig.press("select")
    assert rig.ctl.state == "bandpick"
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.commands() == [("play", FP_PICK, 0)]
