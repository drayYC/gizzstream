"""Extra Sonos tests from the Phase 10 test review: R22 (command order), R27 (follow_player), R28 (volume).

The fakes and the `lift` helper come from test_sonos.py, imported as `ts` so its tests are not collected twice.
"""
import threading

import pytest

from . import test_sonos as ts
from .test_sonos import make_tape, set_data, world  # noqa: F401  (fixtures used below)
from .test_sonos import playing  # noqa: F401
from .test_sonos import loaded  # noqa: F401  (playing needs it)


def test_follow_player__the_observer_on_a_playing_player_sends_the_room_nothing(playing):  # noqa: F811
    # Scenario: a show is loaded and playing; follow_player registers on the real player; the room reports
    # "playing" while the box says paused, then "not playing" while the box says playing.
    #   Poller -> Player -> Observer (on_play_state) -> config only; the Speaker is never called.
    follow, cfg, free_event, playstate_event = ts.follow_space(state=3)
    free_event.set()
    follow(playing.player)
    observers = list(playing.player._play_observers)
    assert len(observers) == 2  # the World's own recorder and the one follow_player added
    playing.speaker.forget()

    cfg.PLAY_STATE = 3  # the box shows paused
    for observer in observers:
        observer(True)
    assert cfg.PLAY_STATE == 2 and playstate_event.is_set()
    playstate_event.clear()
    for observer in observers:
        observer(False)
    assert cfg.PLAY_STATE == 3 and playstate_event.is_set()

    assert playing.speaker.calls == [] and playing.speaker.requests == 0


def test_locking__a_second_command_waits_until_the_first_has_left_the_speaker(playing):  # noqa: F811
    # Scenario (R22): Pause is held inside the speaker's pause call; Stop is pressed meanwhile.
    #   A: pause() -> Speaker.pause (held)       B: stop() -> waits for the lock, sends nothing
    #   release -> A returns -> B takes the lock -> Speaker.stop
    release = threading.Event()
    playing.speaker.hold["pause"] = release
    playing.clock.now += ts.GROUP_CACHE_SECONDS
    first = threading.Thread(target=playing.player.pause, daemon=True)
    second_started, second_done = threading.Event(), threading.Event()

    def second_command():
        second_started.set()
        playing.player.stop()
        second_done.set()

    second = threading.Thread(target=second_command, daemon=True)
    try:
        first.start()
        assert playing.speaker.held.wait(2)
        second.start()
        assert second_started.wait(2)
        assert not second_done.wait(0.2)
        assert playing.speaker.sent() == ["pause"]  # the second sent nothing while the first was inside the speaker
    finally:
        release.set()
    first.join(2)
    second.join(2)
    assert second_done.is_set() and not first.is_alive()
    assert playing.speaker.sent() == ["pause", "stop"]
    assert playing.speaker.state == "STOPPED"


def test_volume__a_start_with_a_missing_room_gives_the_jack_its_number_back(world, tmp_path, monkeypatch):  # noqa: F811
    # Scenario (R28): a Sonos session leaves the jack's 70 in the file; the next start cannot find its room.
    #   start_player -> jack player (name "Attic" not found) -> load_saved_state -> save_state -> 70 still.
    sonos_run = ts.SavedFile(tmp_path, world.player)
    sonos_run.write(70)
    sonos_run.start()
    sonos_run.current["VOLUME"] = 35
    assert sonos_run.save() == 70

    monkeypatch.setattr(ts.sonos, "PLAYER_SEARCH_SECONDS", 0.1)
    calls = []
    start = ts.startup_space(calls, {"SONOS_SPEAKER": "Attic", "PULSEAUDIO_ENABLE": False}, lambda t: ts.rooms_of("Kitchen"))
    jack, missing = start()
    assert isinstance(jack, ts.JackPlayer) and missing == "Attic"

    jack_run = ts.SavedFile(tmp_path, jack)
    jack_run.start()
    assert jack_run.current["VOLUME"] == 70
    assert jack_run.save() == 70
