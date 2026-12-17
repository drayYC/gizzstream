"""ui-polish: a clean Restart screen, the whole pre-built Opening, and a track title on Sonos.

Keys (the part of a test name before the first double underscore): restart, refusal, opening, sonos.
Helpers and fixtures are imported from the files that own them, so their tests are not collected twice.
"""
import dataclasses
import logging

import pytest
from soco.data_structures import to_didl_string

from timemachine import config  # noqa: F401  (config before utils, as everywhere)
from timemachine import sonos
from timemachine.ui import anim, screens
from timemachine.ui import app as app_mod
from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod

from . import test_sonos as ts
from .test_sonos import make_tape, set_data  # noqa: F401  (fixtures used below)
from .test_ui_app import PRE_LIVE, make_app, pre_app_rig, pre_app_tape, pre_built, pre_frames
from .test_ui_app import pre_play, pre_rig
from .test_ui_menus import PW_SAVE_HALT, nav_to, pw_go, pw_playing
from .test_ui_render import DEMO, cable, load_tool, panel_matches, play, rig, solid
from .ui_fakes import RecordingRenderer

BOOT = ("BE RIGHT", "BACK"), "Restarting", "Back in about a minute"


# --- restart: the controller ---------------------------------------------------------------------------------

def confirmed_restart():
    rig = pw_playing()
    pw_go(rig, "RESTART")
    return rig


def test_restart__confirm_posts_the_boot_with_knob_true_and_asks_for_no_reboot_yet():
    rig = confirmed_restart()
    request, knob = rig.renderer.posts[-1]
    assert isinstance(request, anim.Boot) and (request.title, request.status, request.sub) == BOOT
    assert knob is True
    assert rig.commands() == PW_SAVE_HALT


def test_restart__no_reboot_while_the_screen_is_not_reported_and_none_for_a_request_that_only_looks_like_it():
    rig = confirmed_restart()
    rig.commands()
    rig.ctl.on_shown(dataclasses.replace(rig.last))  # equal to the screen, but not the request that was posted
    rig.after(1.0)
    rig.after(2.0)
    assert rig.commands() == []
    rig.ctl.on_shown(rig.last)
    rig.after(0.1)
    assert rig.commands() == [("power", "reboot")]


def test_restart__no_reboot_before_1_s_although_the_screen_was_reported_and_then_exactly_one():
    rig = confirmed_restart()
    rig.commands()
    rig.ctl.on_shown(rig.last)
    rig.after(0.5)
    assert rig.commands() == []
    rig.after(0.5)
    assert rig.commands() == [("power", "reboot")]
    for _ in range(4):
        rig.after(2.0)
    assert rig.commands() == []  # once


def test_restart__the_reboot_goes_at_5_s_with_a_warning_when_the_screen_is_never_reported(caplog):
    rig = confirmed_restart()
    rig.commands()
    with caplog.at_level(logging.WARNING, logger="timemachine.ui.states"):
        rig.after(2.5)
        rig.after(2.0)
        assert rig.commands() == [] and caplog.records == []
        rig.after(0.5)
        assert rig.commands() == [("power", "reboot")]
        rig.after(5.0)
        assert rig.commands() == []
    assert [r.levelno for r in caplog.records] == [logging.WARNING]


def test_restart__a_shut_down_after_a_refused_restart_is_still_a_power_off():
    rig = confirmed_restart()
    rig.commands()
    rig.ctl.on_power(False, "reboot")  # refused before the reboot went out
    rig.after(5.0)  # the notice leads back to S10
    assert rig.ctl.state == "menu"
    nav_to(rig, "SHUT DOWN")
    rig.press("select")
    rig.turn("month", 1)  # off CANCEL
    rig.press("select")
    rig.after(10.0)
    assert [c for c in rig.commands() if c[0] == "power"] == [("power", "poweroff")]


def test_restart__an_on_shown_for_another_request_or_before_any_restart_never_brings_the_reboot_forward():
    rig = pw_playing()
    rig.ctl.on_shown(anim.Boot(*BOOT))  # nothing was confirmed yet
    pw_go(rig, "RESTART")
    rig.commands()
    rig.ctl.on_shown(anim.Boot("A", "B", "C"))  # another screen
    rig.ctl.on_shown(rig.renderer.posts[0][0])  # an earlier request
    rig.after(1.0)
    rig.after(2.0)
    assert rig.commands() == []
    rig.after(2.0)
    assert rig.commands() == [("power", "reboot")]


def test_restart__a_report_from_a_restart_that_already_went_does_not_count_for_a_new_one():
    rig = confirmed_restart()
    rig.commands()
    old = rig.last
    rig.ctl.on_shown(old)
    rig.after(1.0)
    assert rig.commands() == [("power", "reboot")]
    rig.ctl.on_power(False, "reboot")
    rig.after(5.0)
    nav_to(rig, "RESTART")
    rig.press("select")
    rig.turn("month", 1)
    rig.press("select")
    rig.commands()
    rig.ctl.on_shown(old)  # the old Boot is not the one on show now
    rig.after(1.0)
    rig.after(2.0)
    assert rig.commands() == []


# --- restart: the renderer -----------------------------------------------------------------------------------

def first_image(request):
    frame = request.start({}).frame(0)
    return frame.image() if callable(frame.image) else frame.image


def test_restart__the_renderer_draws_the_screen_at_once_with_knob_true_and_crossfades_without_it(make_panel, fake_clock):
    boot = anim.Boot(*BOOT)
    for knob in (True, False):
        g = rig(make_panel, fake_clock)
        g.r.post(anim.Static("Menu", lambda: solid((200, 60, 30))))
        play(g, fake_clock, 0.3)
        g.r.post(boot, knob=knob)
        g.r.step()  # one round after the post
        if knob:
            panel_matches(g, first_image(boot))
        else:
            with pytest.raises(AssertionError):  # a blend of the menu and the screen, not the screen
                panel_matches(g, first_image(boot))


def shown_rig(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    shown = []
    g.r = render_mod.Renderer(g.disp, clock=fake_clock, on_error=lambda name, error: g.errors.append(name),
                              on_shown=shown.append)
    return g, shown


def test_restart__on_shown_fires_once_per_request_after_its_first_pushed_frame(make_panel, fake_clock):
    g, shown = shown_rig(make_panel, fake_clock)
    boot = anim.Boot(*BOOT)
    g.r.post(boot, knob=True)
    g.r.step()
    assert shown == [boot]
    play(g, fake_clock, 1.0)  # the record turns on: more frames of the same request
    assert shown == [boot]
    menu = anim.Static("Menu", lambda: solid((200, 60, 30)))
    g.r.post(menu, knob=True)
    play(g, fake_clock, 0.3)
    assert shown == [boot, menu] and g.errors == []


def test_restart__on_shown_waits_for_the_crossfade_to_end_and_for_a_push_that_got_through(make_panel, fake_clock):
    g, shown = shown_rig(make_panel, fake_clock)
    menu = anim.Static("Menu", lambda: solid((200, 60, 30)))
    g.r.post(menu, knob=True)
    play(g, fake_clock, 0.3)
    boot = anim.Boot(*BOOT)
    g.r.post(boot)  # crossfaded from the menu
    g.r.step()
    assert shown == [menu]  # a blend is not the request's own frame
    play(g, fake_clock, 1.0)
    assert shown == [menu, boot]
    other = anim.Boot("A", "B", "C")
    cable(g, True)
    g.r.post(other, knob=True)
    play(g, fake_clock, 0.3)
    assert shown == [menu, boot]  # the push failed
    cable(g, False)
    play(g, fake_clock, 2.0)
    assert shown == [menu, boot, other]


def test_restart__the_app_queues_a_shown_boot_for_the_controller_and_nothing_else(fake_clock, monkeypatch):
    app = make_app(RecordingRenderer(), fake_clock)
    seen = []
    monkeypatch.setattr(app.controller, "on_shown", seen.append)
    app.on_shown(anim.Spin(PRE_LIVE))  # a Dial turn posts many a second: not waited on
    assert app.inbox.empty()
    boot = anim.Boot(*BOOT)
    app.on_shown(boot)
    app.tick()
    assert seen == [boot]


def test_restart__main_hands_the_renderer_a_callback_that_reaches_the_apps_inbox(fake_clock, monkeypatch):
    import sys
    import timemachine
    from timemachine.ui import settings as ui_settings

    class Handle:  # stands in for the renderer, the display and the board: only what `main` reads from them
        rotation = 90
        kwargs = None

        def __init__(self, *args, **kwargs):
            if "on_shown" in kwargs or Handle.kwargs is None:
                Handle.kwargs = kwargs  # the renderer's: the display and the builder take none

        start = stop = lambda self: None

    board = type("Controls", (), {"Time_Machine_Board": lambda **kw: None})
    monkeypatch.setitem(sys.modules, "timemachine.controls", board)
    monkeypatch.setattr(timemachine, "controls", board, raising=False)
    monkeypatch.setattr("timemachine.ui.display.Display", Handle)
    monkeypatch.setattr("timemachine.ui.render.Renderer", Handle)
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["GratefulDead"])
    monkeypatch.setattr(config, "UPDATE_COLLECTIONS", False, raising=False)
    monkeypatch.setattr(ui_settings, "apply", lambda settings: None)
    monkeypatch.setattr(ui_settings, "load", lambda known: ui_settings.Settings())
    monkeypatch.setattr(app_mod, "Builder", lambda rotation: Handle())
    made, real_app = [], app_mod.App

    def build(*args, **kwargs):
        monkeypatch.setattr(app_mod, "App", real_app)  # make_app builds the real one
        app = make_app(RecordingRenderer(), fake_clock)
        app.start = app.join = app.stop = lambda: None
        made.append(app)
        return app

    monkeypatch.setattr(app_mod, "App", build)
    app_mod.main(type("Parms", (), {})())
    callback = Handle.kwargs["on_shown"]
    callback(anim.Spin(PRE_LIVE))  # nothing waits on a Dial turn
    assert made[0].inbox.empty()
    boot = anim.Boot(*BOOT)
    callback(boot)
    assert made[0].inbox.get_nowait() == ("shown", boot)


# --- refusal ------------------------------------------------------------------------------------------------

def test_refusal__a_refused_reboot_shows_the_restart_notice_and_leads_back_to_the_menu():
    rig = confirmed_restart()
    rig.commands()
    rig.ctl.on_shown(rig.last)
    rig.after(1.0)
    assert rig.commands() == [("power", "reboot")]
    before = len(rig.renderer.calls)
    rig.ctl.on_power(False, "reboot")
    assert rig.ctl.state == "notice"
    name, request = rig.renderer.calls[before:][-1]
    assert name == "wake"
    want = screens.notice("RESTART", "Couldn't restart", "Run install_service.sh once")
    assert first_image(request).tobytes() == want.tobytes()
    rig.after(5.0)
    assert rig.ctl.state == "menu"


# --- opening ------------------------------------------------------------------------------------------------

def opening_frames(g, monkeypatch):
    """The frames the renderer pushes while an Opening is the request on show."""
    frames, real = [], g.r._push

    def spy(frame, first):
        if isinstance(g.r._request, anim.Opening):
            frames.append(frame)
        return real(frame, first)

    monkeypatch.setattr(g.r, "_push", spy)
    return frames


def check_all_22_and_equal_to_live(frames, rotation):
    assert len(frames) == anim.OPENING_FRAMES
    from_bytes = [f for f in frames if f.panel is not None]
    assert from_bytes  # the built frames went out as bytes
    # The others have no bytes to compare: the animation draws them live (its pre-built set starts after the first
    # few frames), so their picture is the live frame itself, already rendered, never a lazy stand-in for bytes.
    unbuilt = anim.Opening(PRE_LIVE).start({})  # the same run with no pre-built data, from the record at angle 0
    for i, frame in enumerate(frames):
        if frame.panel is None:
            assert not callable(frame.image)
            assert frame.image.tobytes() == unbuilt.frame(i).image.tobytes()
    for frame in from_bytes:
        live = frame.image() if callable(frame.image) else frame.image
        assert frame.panel == display_mod.pack_panel(live, rotation)


def test_opening__the_demos_start_pushes_all_22_frames_each_equal_to_the_live_frame(make_panel, fake_clock, monkeypatch):
    # Spin plays for 0.5 s, then the Opening built for angle 0 is posted: it waits for the record to come round
    g = pre_rig(make_panel, fake_clock)
    p = pre_built("Opening", g.disp.rotation, align=0)
    g.r.post(anim.Spin(PRE_LIVE))
    pre_play(g, fake_clock, 0.5)
    frames = opening_frames(g, monkeypatch)
    g.r.post(anim.Opening(PRE_LIVE, p, 0))
    pre_play(g, fake_clock, 0.5)
    assert len(frames) < anim.OPENING_FRAMES  # the demo's own window: the run is not over yet
    pre_play(g, fake_clock, 6.4)
    check_all_22_and_equal_to_live(frames, g.disp.rotation)
    assert g.errors == []


def test_opening__the_apps_start_pushes_all_22_frames_each_equal_to_the_live_frame(make_panel, fake_clock, monkeypatch):
    g = pre_rig(make_panel, fake_clock)
    app, builder, holders = pre_app_rig(g, fake_clock, ambient_delay_s=3)
    try:
        pre_play(g, fake_clock, 0.3)
        app.controller.on_playing(pre_app_tape())
        app.tick()  # the controller asks for the Opening, which starts building
        opening = app._holders[("Opening", "Grateful Dead", (5, 8, 1977))]
        assert opening.finished.wait(60)
        frames = opening_frames(g, monkeypatch)
        for _ in range(400):
            pre_play(g, fake_clock, 0.05)
            app.tick()
            if frames:
                break
        assert frames, "the ambient Opening never started"
        pre_play(g, fake_clock, 6.4)
        check_all_22_and_equal_to_live(frames, g.disp.rotation)
        assert g.errors == []
    finally:
        builder.stop(2.0)


def test_opening__the_demo_tour_reads_the_openings_numbers_after_its_longest_run_and_reports_22_frames(
        make_panel, fake_clock, monkeypatch):
    demo = load_tool(DEMO, "ui_demo_polish", monkeypatch)
    g = pre_rig(make_panel, fake_clock)
    eng = demo.load_engine()
    eng.ahead = demo.Ahead(eng, g.disp.rotation)
    try:
        tour = demo.build_tour(eng)
        texts = [beat.text for beat in tour]
        posted = next(i for i, text in enumerate(texts) if text.startswith("opening into"))
        read = next(i for i, beat in enumerate(tour) if "Opening" in beat.names)
        # 36 frames of waiting for the angle and the 22 of the run, at the 10 fps tier of a slow box
        assert read > posted and sum(beat.seconds for beat in tour[posted:read + 1]) >= 6.4
        assert eng.ahead.made["Opening"].finished.wait(60)  # queued by build_tour, built on ui-prebuild
        out = []
        demo.play(g.r, tour[posted - 1:read + 1], 1.0, lambda seconds: play(g, fake_clock, seconds), {}, out)
    finally:
        eng.ahead.builder.stop()
    numbers = dict(out)
    assert numbers["Opening"]["frames"] == anim.OPENING_FRAMES
    assert g.errors == []


# --- sonos --------------------------------------------------------------------------------------------------

def flac_show(make_tape):
    return make_tape(sum([ts.track_files(f"t{n}") for n in (1, 2, 3)], []))


def queued_items(world):
    return [args[0] for name, args, _ in world.speaker.calls if name == "add_to_queue"]


SONGS = ("Rattlesnake", "Robot Stop", "Hot Water")


def with_songs(tape):
    """Gives the tape's three tracks real song titles, so a title that passes through is told from a numbered one."""
    for track, song in zip(tape.tracks(), SONGS):
        track.title = song
    return tape


def check_music_tracks(world, mime, extension):
    items = queued_items(world)
    assert [item.title for item in items] == list(SONGS)
    assert [item.resources[0].uri for item in items] == [f"{ts.BASE}t{n}.{extension}" for n in (1, 2, 3)]
    for item in items:
        assert item.item_class == "object.item.audioItem.musicTrack"
        assert item.resources[0].protocol_info == f"http-get:*:{mime}:*"
        xml = to_didl_string(item)
        assert "<upnp:class>object.item.audioItem.musicTrack</upnp:class>" in xml
        assert f'protocolInfo="http-get:*:{mime}:*"' in xml and f"<dc:title>{item.title}</dc:title>" in xml
        assert f"<dc:creator>{world.tape.artist}</dc:creator>" in xml
        assert f"<upnp:artist>{world.tape.artist}</upnp:artist>" in xml
    return items


def test_sonos__a_flac_show_queues_music_tracks_with_the_flac_mime_type_and_each_title(make_tape):
    world = ts.World(with_songs(flac_show(make_tape)))
    world.load()
    check_music_tracks(world, "audio/flac", "flac")
    assert world.speaker.sent().count("add_uri_to_queue") == 0
    assert all(kw == {"timeout": sonos.ADD_TIMEOUT} for name, _, kw in world.speaker.calls if name == "add_to_queue")


def test_sonos__an_mp3_show_queues_music_tracks_with_the_mpeg_mime_type_and_each_title(make_tape):
    world = ts.World(with_songs(ts.three_tracks(make_tape)))
    world.load()
    check_music_tracks(world, "audio/mpeg", "mp3")


def test_sonos__the_album_is_the_date_alone_when_the_venue_is_unknown(make_tape):
    tape = ts.three_tracks(make_tape)
    tape.venue = lambda tracknum=0: tape.identifier  # what a tape with no venue name reports
    world = ts.World(tape)
    world.load()
    albums = {to_didl_string(item).split("<upnp:album>")[1].split("</upnp:album>")[0] for item in queued_items(world)}
    assert albums == {"2001-02-03"}


def test_sonos__the_album_is_the_date_and_the_venue_when_the_venue_is_known(make_tape):
    tape = ts.three_tracks(make_tape)
    tape.venue = lambda tracknum=0: "Barton Hall, Ithaca NY"
    world = ts.World(tape)
    world.load()
    albums = {to_didl_string(item).split("<upnp:album>")[1].split("</upnp:album>")[0] for item in queued_items(world)}
    assert albums == {"2001-02-03 Barton Hall, Ithaca NY"}


def test_sonos__a_venue_that_raises_leaves_the_date_alone_and_a_missing_band_is_left_out(make_tape):
    tape = ts.three_tracks(make_tape)

    def broken(tracknum=0):
        raise OSError("no metadata")

    tape.venue, tape.artist = broken, ""
    world = ts.World(tape)
    world.load()
    for item in queued_items(world):
        xml = to_didl_string(item)
        assert "<upnp:album>2001-02-03</upnp:album>" in xml
        assert "dc:creator" not in xml and "upnp:artist" not in xml


@pytest.mark.parametrize("url, mime", [
    ("https://archive.org/download/id/t1.flac", "audio/flac"),
    ("https://archive.org/download/id/t1.mp3", "audio/mpeg"),
    ("https://archive.org/download/id/t1.ogg", "audio/ogg"),
    ("https://archive.org/download/id/T1%20x.FLAC?x=1", "audio/flac"),
    ("https://archive.org/download/id/t1.wav", None),
    ("https://archive.org/download/id/t1", None),
])
def test_sonos__the_mime_type_comes_from_the_file_name_and_other_names_have_none(url, mime):
    assert sonos._mime_type(url) == mime


def test_sonos__an_address_with_another_extension_is_queued_as_before(make_tape):
    world = ts.World(ts.three_tracks(make_tape))
    show = ts.types.SimpleNamespace(source=world.tape, tracks=world.tape.tracks()[:1],
                                    urls=[f"{ts.BASE}t1.wav"])
    world.speaker.forget()
    world.player._send_load(show)
    assert world.speaker.sent().count("add_uri_to_queue") == 1 and queued_items(world) == []


def test_sonos__an_ogg_show_queues_music_tracks_with_the_ogg_mime_type(make_tape):
    world = ts.World(with_songs(make_tape(sum([ts.track_files(f"t{n}", label=None, lossy=("Ogg Vorbis",)) for n in (1, 2, 3)], []))))
    world.load()
    check_music_tracks(world, "audio/ogg", "ogg")


def test_sonos__an_empty_venue_leaves_the_date_alone(make_tape):
    tape = ts.three_tracks(make_tape)
    tape.venue = lambda tracknum=0: "  "
    world = ts.World(tape)
    world.load()
    assert all("<upnp:album>2001-02-03</upnp:album>" in to_didl_string(item) for item in queued_items(world))
