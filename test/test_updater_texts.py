"""The text the status screen shows for each state of an update, through `follow_update`.

The expected texts are written out here, not read from the module. `run`, the clock and
`sleep` are fakes: nothing runs `sudo` or `systemctl`, and nothing waits. Each `sleep` makes
the next state appear in `update.json`, so the screen sees the states in the given order.
"""
import json
import subprocess

import pytest

from timemachine import updater


class Screen:
    """A fake clock and sleep that play a list of states into update.json, and a fake `show`."""

    def __init__(self, folder, states):
        self.folder = folder
        self.states = list(states)
        self.now = 0.0
        self.shown = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        if self.states:
            (self.folder / "update.json").write_text(json.dumps({"state": self.states.pop(0)}))

    def run(self, args, timeout, **popen):
        return subprocess.CompletedProcess(args, 0)

    def follow(self):
        final = updater.follow_update(
            self.shown.append, data_dir=self.folder, run=self.run, clock=self.clock, sleep=self.sleep
        )
        return final, self.shown


def shown_for(tmp_path, states):
    return Screen(tmp_path, states).follow()


@pytest.mark.parametrize("state", ["available", "downloading", "installing"])
def test_updating_state_shows_updating(tmp_path, state):
    final, shown = shown_for(tmp_path, ["checking", state, "restarting", "done"])
    assert shown == ["Checking...", "Updating...", "Restarting..."]
    assert final == "done"


def test_restarting_shows_restarting(tmp_path):
    final, shown = shown_for(tmp_path, ["checking", "restarting", "done"])
    assert shown == ["Checking...", "Restarting..."]
    assert final == "done"


@pytest.mark.parametrize(
    "state, text",
    [
        ("up_to_date", "Up to date"),
        ("offline", "No network"),
        ("failed", "Update failed"),
        ("rolled_back", "Rolled back"),
    ],
)
def test_final_state_shows_its_text(tmp_path, state, text):
    final, shown = shown_for(tmp_path, ["checking", state])
    assert shown == ["Checking...", text]
    assert final == state


def test_done_shows_no_text(tmp_path):
    final, shown = shown_for(tmp_path, ["checking", "done"])
    assert shown == ["Checking..."]
    assert final == "done"
