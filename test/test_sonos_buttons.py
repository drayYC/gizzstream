"""R18: the Rewind, FFwd and Play/Pause button handlers of livemusic.py, unchanged, on a SonosPlayer.

livemusic.py runs the program when imported, so the handlers are lifted from its source with
`ast` (the `lift` helper of test_sonos.py) and run against a real SonosPlayer on the fake
speaker of test_sonos.py and the real `controls.state`. Only the screen, the events, the
button and `sleep` are fakes. `button_handler` (which runs a handler in a thread) is replaced
by an identity function so each press runs to its end inside the test.

Scenario of the end-of-show tests (sequence):

    Test -> Handler: ffwd_button(button, state)      (playing on the last track)
    Handler -> Player: stop()                        Player -> Speaker: stop
    Handler -> config: PLAY_STATE = ENDED            (the box shows the show as ended)
    Test -> Handler: play_pause_button(button, state)
    Handler -> Player: insert_tape(tape), play()     Player -> Speaker: load, play_from_queue(0)
"""
import datetime
import threading
import types

import pytest

from timemachine import config, controls

from . import test_sonos as ts
from .test_sonos import make_tape, set_data, world  # noqa: F401  (fixtures used below)

HANDLERS = ["play_pause_button", "rewind_button", "ffwd_button"]


class FakeScr:
    def __init__(self):
        self.calls = []

    def wake_up(self):
        self.calls.append("wake_up")

    def show_playstate(self, **kwargs):
        self.calls.append(("show_playstate", kwargs))


class Box:
    """The lifted handlers, a real state on the world's player, and the presses made on them."""

    def __init__(self, world, state):
        self.world = world
        self.state = state
        self.scr = FakeScr()
        self.sleeps = []
        self.playstate_event = threading.Event()
        space = ts.lift(
            HANDLERS,
            button_handler=lambda func: func,
            config=config,
            logger=ts.logging.getLogger("livemusic-buttons-test"),
            datetime=datetime,
            TMB=types.SimpleNamespace(scr=self.scr, screen_event=threading.Event()),
            playstate_event=self.playstate_event,
            sleep=self.sleeps.append,
        )
        self.handlers = {name: space[name] for name in HANDLERS}
        self.button = types.SimpleNamespace(_hold_time=0.2, is_pressed=False, is_held=False)

    def press(self, name):
        """One press, a while after the last, as a person would. Returns the commands the speaker got."""
        self.world.clock.now += ts.GROUP_CACHE_SECONDS
        self.world.speaker.forget()
        self.handlers[name](self.button, self.state)
        return self.world.speaker.sent()

    @property
    def speaker(self):
        return self.world.speaker

    def start_playing(self):
        """Load the show, press Play on the player, and tell the box so, as a Play press does."""
        self.world.load()
        self.world.press(self.world.player.play)
        config.PLAY_STATE = config.PLAYING
        self.world.speaker.forget()
        self.world.positions.clear()


@pytest.fixture
def box(world, archive, encoders, monkeypatch):  # noqa: F811
    y, m, d = encoders
    y.steps = 1969 - min(archive.year_list())
    m.steps, d.steps = 3, 5
    state = controls.state(controls.date_knob_reader(y, m, d, archive), world.player)
    # state.set writes every key of the state into config: put config back as it was afterwards.
    before = dict(config.__dict__)
    monkeypatch.setattr(config, "PLAY_STATE", config.INIT)
    yield Box(world, state)
    for key in set(config.__dict__) - set(before):
        del config.__dict__[key]
    config.__dict__.update(before)


def calls_of(speaker, name):
    return [(args, kwargs) for call, args, kwargs in speaker.calls if call == name]


def test_rewind_button__on_track_1_restarts_it(box):
    box.start_playing()
    box.speaker.position = 100  # well into track 1
    sent = box.press("rewind_button")
    assert sent == ["stop", "play_from_queue"]
    assert calls_of(box.speaker, "play_from_queue") == [((0,), {"start": True})]
    assert box.speaker.state == "PLAYING"
    assert (box.speaker.track, box.speaker.position) == (0, 0)
    assert box.world.player.get_prop("playlist-pos") == 0
    assert box.state.get_current()["TRACK_NUM"] == 0
    assert box.sleeps == [box.button._hold_time]


def test_rewind_button__a_held_button_does_nothing(box):
    box.start_playing()
    box.button.is_pressed = True
    assert box.press("rewind_button") == []
    assert box.sleeps == [box.button._hold_time]  # the handler got as far as its hold check
    assert box.speaker.state == "PLAYING"


def test_ffwd_button__mid_show_goes_to_the_next_track(box):
    box.start_playing()
    sent = box.press("ffwd_button")
    assert sent == ["seek"]
    assert calls_of(box.speaker, "seek") == [((), {"position": None, "track": 1})]
    assert (box.speaker.track, box.speaker.state) == (1, "PLAYING")
    assert box.world.positions == [1]
    current = box.state.get_current()
    assert current["TRACK_NUM"] == 1 and current["PLAY_STATE"] == config.PLAYING


def test_rewind_button__mid_show_goes_to_the_previous_track(box):
    box.start_playing()
    box.press("ffwd_button")
    sent = box.press("rewind_button")
    assert sent == ["seek"]
    assert calls_of(box.speaker, "seek") == [((), {"position": None, "track": 0})]
    assert (box.speaker.track, box.speaker.state) == (0, "PLAYING")
    assert box.state.get_current()["TRACK_NUM"] == 0
    assert box.state.get_current()["PLAY_STATE"] == config.PLAYING


def last_track(box):
    box.start_playing()
    box.press("ffwd_button")
    box.press("ffwd_button")
    assert (box.speaker.track, box.state.get_current()["TRACK_NUM"]) == (2, 2)


def test_ffwd_button__on_the_last_track_stops_the_room_and_the_box_shows_the_end(box):
    last_track(box)
    sent = box.press("ffwd_button")
    assert sent == ["stop"]
    assert box.speaker.state == "STOPPED"
    assert config.PLAY_STATE == config.ENDED
    current = box.state.get_current()
    assert current["PLAY_STATE"] == config.ENDED
    assert current["TAPE_ID"] == ts.ID
    # The player is armed at track 1, so nothing but a Play starts it again.
    assert box.world.player.get_prop("playlist-pos") == 0
    assert box.world.positions[-1] == 0


def test_play_pause_button__after_the_end_starts_the_show_from_track_1(box):
    last_track(box)
    box.press("ffwd_button")
    assert config.PLAY_STATE == config.ENDED
    sent = box.press("play_pause_button")
    assert sent[-1] == "play_from_queue" and "clear_queue" in sent  # the show is loaded again, then started
    assert calls_of(box.speaker, "play_from_queue")[-1] == ((0,), {"start": True})
    assert [item["uri"] for item in box.speaker.queue] == box.world.urls()
    assert (box.speaker.track, box.speaker.state) == (0, "PLAYING")
    current = box.state.get_current()
    assert current["PLAY_STATE"] == config.PLAYING and current["TRACK_NUM"] == 0
    assert box.playstate_event.is_set()
    assert ("show_playstate", {"staged_play": True, "force": True}) in box.scr.calls
