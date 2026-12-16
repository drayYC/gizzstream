"""Fakes for the Wi-Fi setup tests: the nmcli runner and the page seam. Helpers, not tests.

Both raise on anything they were not told to do, as the other fakes of this suite do, so code under test cannot
lean on a call the test did not expect.
"""

from collections import namedtuple

from timemachine.wifi.nm import Network

# What the page reads from the real machine's `status()`: the state (ready, joining, failed) and a network name.
Status = namedtuple("Status", "state network")


class FakeNmcli:
    """Stands in for `nm.run_nmcli`: `fake(argv) -> (code, stdout)`.

    An argv is scripted with `on` (one fixed answer), `sequence` (answers in order, the last one repeats) or
    `when` (a function that gives the answer). An argv nobody scripted raises, and so does a string argv. Every call
    is kept in `calls`, and in `log` too when a shared list is given, so a test sees the order across fakes."""

    def __init__(self, log=None):
        self.calls = []
        self.log = log if log is not None else []
        self._answers = {}

    def on(self, argv, code=0, out=""):
        self._answers[tuple(argv)] = lambda: (code, out)
        return self

    def sequence(self, argv, *results):
        pending = list(results)
        self._answers[tuple(argv)] = lambda: pending.pop(0) if len(pending) > 1 else pending[0]
        return self

    def when(self, argv, answer):
        self._answers[tuple(argv)] = answer
        return self

    def __call__(self, argv):
        if not isinstance(argv, (list, tuple)):
            raise TypeError(f"nmcli must run as an argv list, got {type(argv).__name__}")
        self.calls.append(list(argv))
        self.log.append(("nmcli", list(argv)))
        try:
            answer = self._answers[tuple(argv)]
        except KeyError:
            raise NotImplementedError(f"FakeNmcli has no answer for {list(argv)}") from None
        return answer()

    def count(self, argv):
        """How many times exactly this argv ran."""
        return sum(1 for call in self.calls if call == list(argv))

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"FakeNmcli has no {name}")


class FakeMachine:
    """Stands in for the setup machine's page seam: `networks()`, `status()`, `seen()`, `join(...)`.

    `join` records what the page sent in `joins`. It answers `answer` ("ok", "busy" or "invalid"); after an "ok" the
    state is `joining` and the next join answers "busy", as the real machine does. `seen_count` counts page visits."""

    def __init__(self, networks=(), state="ready", network="", answer="ok"):
        self._networks = tuple(Network(*n) if not isinstance(n, Network) else n for n in networks)
        self.state = state
        self.network = network
        self.answer = answer
        self.joins = []
        self.seen_count = 0

    def networks(self):
        return self._networks

    def status(self):
        return Status(self.state, self.network)

    def seen(self):
        self.seen_count += 1

    def join(self, ssid, password, hidden):
        self.joins.append((ssid, password, hidden))
        if self.state == "joining":
            return "busy"
        if self.answer == "ok":
            self.state = "joining"
            self.network = ssid
        return self.answer

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"FakeMachine has no {name}")
