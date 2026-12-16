"""The Wi-Fi setup state machine: finds out whether the box has a network and, when it has none, makes an open
hotspot with a phone page so the owner can pick one.

One pass of the table is `step(now)`; `boot()` and the menu thread loop it, pausing through the injected
`wait(event, seconds)` so a set event ends any pause at once. A running nmcli call finishes first. Nothing here
logs a password, an nmcli argv or nmcli's text: only state names, step names and exit codes.
"""

import logging
import os
import threading
import time
from collections import namedtuple

from timemachine.wifi import backup, qr, web
from timemachine.wifi.nm import Nmcli, NmError, Saved, hotspot_ssid, valid_ssid

logger = logging.getLogger(__name__)

SETUP_AFTER = 90.0  # seconds with a saved network and no address before the hotspot comes up
RETRY_SAVED = 300.0  # seconds between quiet tries of the saved network while the hotspot is up
PHONE_WINDOW = 300.0  # a page hit this recently keeps the box from leaving the hotspot
TRY_SAVED = 30  # nmcli --wait for a try of the saved network
JOIN_WAIT = 30  # nmcli --wait for a join
NET_POLL = 2.0  # seconds between looks at the network while waiting or in the hotspot
JOIN_GRACE = 1.0  # lets the phone's "joining" page flush before the hotspot goes down
CLOSE_JOIN = 5.0  # how long `close()` waits for the menu thread
END = ("online", "off")

# What the page reads from `status()`: "ready", "joining" or "failed", and a network name.
Status = namedtuple("Status", "state network")


def event_wait(event, seconds):
    """Pauses up to `seconds`; True as soon as `event` is set."""
    return event.wait(seconds)


def why(error):
    """A log-safe reason: the step and code of an NmError, else only the exception's type."""
    return str(error) if isinstance(error, NmError) else type(error).__name__


class Setup:
    """The setup machine. App side: `boot`, `address`, `start_from_menu`, `leave`, `close`. Page side: `networks`,
    `status`, `seen`, `join`. `post` takes one `("wifi", event, *args)` message."""

    def __init__(self, nm, post, clock, *, wait=event_wait, backup_path=backup.PATH, make_server=web.make_server,
                 sync=os.sync, wall=time.time, host="10.42.0.1", port=80):
        self._nm, self._post_message, self._clock, self._wait = nm, post, clock, wait
        self._backup_path, self._make_server, self._sync, self._wall = backup_path, make_server, sync, wall
        self._host, self._port = host, port
        self._lock = threading.Lock()  # state shared with the page's threads
        self._backup_lock = threading.Lock()
        self._halt = threading.Event()
        self._event = self._halt
        self._thread = None
        self._server = None
        self._hotspot_on = False
        self._blind = False  # waiting without knowing the saved profiles: the list failed at the check
        self._armed = True  # the next Wi-Fi address from `address()` refreshes the backup
        self._networks = ()
        self._status = Status("ready", "")
        self._request = None
        self._leave = False
        self._phone_sent = False
        self._seen_at = None
        self._state, self._origin, self._address = "off", "boot", ""
        self._since = self._retry_at = 0.0

    @property
    def state(self):
        return self._state

    # --- the page's seam ---

    def networks(self):
        return self._networks

    def status(self):
        return self._status

    def seen(self):
        """The page was fetched: the first hit of a hotspot session tells the controller a phone is here."""
        with self._lock:
            self._seen_at = self._clock()
            first = self._state == "hotspot" and not self._phone_sent
            self._phone_sent = self._phone_sent or first
        if first:
            self._post("phone")

    def join(self, ssid, password, hidden):
        """The page's Join: "ok" (the machine takes it at its next pass), "busy" or "invalid"."""
        listed = next((n for n in self._networks if n.ssid == ssid), None)
        security = listed.security if listed else ("wpa-psk" if password else "none")
        secured = security != "none"
        valid = (valid_ssid(ssid) and isinstance(password, str) and
                 (8 <= len(password) <= 63 and not any(ord(c) < 32 or ord(c) == 127 for c in password)
                  if secured else not password))
        if not valid:
            return "invalid"
        with self._lock:
            if self._state != "hotspot" or self._request is not None:
                return "busy"
            self._request = Saved(ssid, password if secured else None, bool(hidden) or listed is None, security)
            self._status = Status("joining", ssid)
        return "ok"

    # --- the app's seam ---

    def boot(self, stop):
        """Runs the boot wait: the network's address once there is one, "" when `stop` ended it first."""
        self._origin, self._state, self._address = "boot", "checking", ""
        self._drive(stop)
        self._armed = True
        return self._address if self._state == "online" else ""

    def address(self):
        """The network's address now ("" if none). The first Wi-Fi address since boot, or since a "", refreshes the backup."""
        address = self._address_now()
        if not address:
            self._armed = True
        elif self._armed and self._address_now(("wifi",)):
            self._armed = False
            self._refresh_backup()
        return address

    def start_from_menu(self):
        """Starts setup on its own thread; ignored while one runs or after `close()`."""
        if self._halt.is_set() or (self._thread is not None and self._thread.is_alive()):
            return
        self._origin, self._state, self._leave = "menu", "starting", False
        with self._lock:
            self._status = Status("ready", "")
        self._thread = threading.Thread(target=self._drive, args=(self._halt,), name="wifi-setup", daemon=True)
        self._thread.start()

    def leave(self):
        """Stop from the menu: the machine reconnects the saved network at its next pass."""
        self._leave = True

    def close(self):
        """Ends every wait; the menu thread takes the hotspot down and ends."""
        self._halt.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(CLOSE_JOIN)

    # --- the loop ---

    def _drive(self, event):
        self._event = event
        failed = False
        try:
            while self._state not in END and not (event.is_set() or self._halt.is_set()):
                self.step(self._clock())
                if self._state in ("waiting", "hotspot") and self._wait(event, NET_POLL):
                    break
        except Exception as e:  # nothing may leave the thread
            failed = True
            logger.error("wifi setup stopped: %s", why(e))
        self._teardown_quietly()
        if self._state != "online":
            self._state = "off"
        if failed and self._origin == "menu":
            self._post("left")  # the controller must not stay in setup

    def step(self, now):
        """One pass of the state table at time `now`."""
        getattr(self, "_" + self._state, lambda now: None)(now)

    def _go(self, state):
        self._state = state
        logger.info("wifi setup: %s", state)

    def _post(self, event, *args):
        self._post_message(("wifi", event, *args))

    # --- states ---

    def _checking(self, now):
        try:
            if self._nm.hotspot_active():
                self._nm.hotspot_down()
        except (NmError, OSError) as e:
            logger.warning("hotspot check failed: %s", why(e))
        listed = self._profile_list()
        if listed is None:  # can't tell: wait, look again, and never restore on a list that failed
            return self._start_waiting(blind=True)
        if self._judge(listed):
            self._start_waiting()
        else:
            self._go("restoring")

    def _restoring(self, now):
        entries = backup.load(self._backup_path)
        if not entries:
            return self._go("starting")
        listed = self._profile_list()
        if listed is None:  # can't tell what is saved: restoring could duplicate profiles
            return self._go("starting")
        profiles, _ = listed
        added = []
        for profile in profiles:
            if profile.empty:
                self._nm.delete(profile.uuid)
        for entry in entries:
            try:
                added.append((entry, self._nm.add(Saved(*entry[:4]))))
            except (NmError, OSError) as e:
                logger.warning("restore skipped a network: %s", why(e))
        if added:
            self._join_newest(added)
        try:
            self._sync()
        except OSError as e:
            logger.warning("sync failed: %s", why(e))
        if added:
            self._start_waiting()
        else:
            self._go("starting")

    def _waiting(self, now):
        address = self._address_now()
        if address:
            self._refresh_backup()
            self._address = address
            self._go("online")
            return
        if self._blind:
            listed = self._profile_list()
            if listed is not None:
                self._blind = False
                if not self._judge(listed):
                    return self._go("restoring")
        if now - self._since >= SETUP_AFTER:
            self._go("starting")

    def _starting(self, now):
        try:
            cable = self._nm.network_address(types=("ethernet",))
        except (NmError, OSError) as e:
            logger.warning("cable check failed: %s", why(e))
            cable = ""
        if cable:
            return self._cable(cable)
        if self._origin == "menu" and self._leave:
            return self._go("leaving")
        try:
            try:
                self._networks = self._nm.scan()
            except NmError as e:
                logger.warning("scan failed: %s", why(e))
            ssid = hotspot_ssid(self._nm.mac())
            self._hotspot_on = True
            self._nm.hotspot_up(ssid)
            self._server = self._make_server(self, self._host, self._port)
            self._server.start()
        except (NmError, OSError) as e:
            logger.warning("setup start refused: %s", why(e))
            self._teardown_quietly()
            self._post("refused", self._origin, "install")
            return self._start_waiting() if self._origin == "boot" else self._go("leaving")
        self._post("setup", ssid, qr.matrix(qr.join_text(ssid)), self._origin)
        with self._lock:
            self._phone_sent, self._seen_at, self._request = False, None, None
            self._retry_at = self._clock()
            self._go("hotspot")

    def _hotspot(self, now):
        if self._request is not None:
            self._wait(self._event, JOIN_GRACE)
            return self._go("joining")
        if self._origin == "menu" and self._leave:
            return self._go("leaving")
        # A second Wi-Fi device is no cable: only boot counts it as the network it was waiting for.
        address = self._address_now(("wifi", "ethernet") if self._origin == "boot" else ("ethernet",))
        if address:
            self._teardown_quietly()
            return self._cable(address)
        if now - self._retry_at >= RETRY_SAVED:
            self._retry_at = now
            idle = self._seen_at is None or now - self._seen_at >= PHONE_WINDOW
            if idle and any(p.good for p in self._saved_profiles()[0]):
                self._go("retrying")
                self._post("trying")

    def _joining(self, now):
        saved = self._request
        self._post("joining", saved.ssid)
        uuid, joined = None, ""
        try:
            self._teardown()
            uuid = self._nm.add(saved)
            joined = self._nm.network_address() if self._nm.up(uuid, JOIN_WAIT) else ""
        except (NmError, OSError) as e:
            logger.warning("join failed: %s", why(e))
        with self._lock:
            self._request = None
            self._status = Status("ready" if joined else "failed", "" if joined else saved.ssid)
        if not joined:
            self._discard(uuid)
            self._post("failed", saved.ssid)
            return self._go("starting")
        self._drop_duplicates(saved.ssid, uuid)
        self._syncing()
        with self._backup_lock:
            try:
                backup.remember(self._backup_path, saved, self._wall())
            except OSError as e:
                logger.warning("wifi backup failed: %s", why(e))
        self._post("joined", saved.ssid)
        self._finish(joined)

    def _retrying(self, now):
        joined = ""
        try:
            self._teardown()
            try:
                self._networks = self._nm.scan()
            except NmError as e:
                logger.warning("scan failed: %s", why(e))
            if self._nm.connect_saved(TRY_SAVED):
                joined = self._nm.network_address()
        except (NmError, OSError) as e:
            logger.warning("saved network try failed: %s", why(e))
        if not joined:
            return self._go("starting")
        self._refresh_backup()
        self._finish(joined)
        if self._origin == "menu":
            self._post("left")

    def _leaving(self, now):
        try:
            self._teardown()
            if any(p.good for p in self._saved_profiles()[0]):
                self._nm.connect_saved(TRY_SAVED)
        except (NmError, OSError) as e:
            logger.warning("leaving failed: %s", why(e))
        self._go("off")
        self._post("left")

    # --- pieces ---

    def _start_waiting(self, blind=False):
        """`blind`: the saved-profile list failed, so each pass of waiting asks again."""
        self._blind = blind
        self._since = self._clock()
        self._go("waiting")

    def _finish(self, address):
        """Setup is over with a network: boot goes online with its address, the menu thread ends."""
        self._address = address
        self._go("online" if self._origin == "boot" else "off")

    def _cable(self, address):
        """Another network is up, so the hotspot must not be: boot is online, the menu says so and leaves."""
        if self._origin == "boot":
            self._finish(address)
        else:
            self._post("refused", "menu", "cable")
            self._go("leaving")

    def _address_now(self, types=("wifi", "ethernet")):
        try:
            return self._nm.network_address(types=types)
        except (NmError, OSError) as e:
            logger.warning("network address failed: %s", why(e))
            return ""

    def _profile_list(self):
        """(Wi-Fi profiles, empty netplan names), or None when nmcli fails (can't tell)."""
        try:
            return self._nm.wifi_profiles(), self._nm.empty_netplan()
        except (NmError, OSError) as e:
            logger.warning("profile list failed: %s", why(e))
            return None

    def _saved_profiles(self):
        """(Wi-Fi profiles, empty netplan names); both empty when nmcli fails."""
        return self._profile_list() or ((), ())

    def _judge(self, listed):
        """Logs the empty netplan files; True when at least one saved profile is good."""
        profiles, empty = listed
        if empty:
            logger.warning("empty netplan files: %s", ", ".join(empty))
        return any(p.good for p in profiles)

    def _join_newest(self, added):
        """Brings up the newest restored network that is in range (a hidden one cannot be seen, so it counts)."""
        try:
            seen = {n.ssid for n in self._nm.scan()}
        except (NmError, OSError) as e:
            logger.warning("scan failed: %s", why(e))
            seen = set()
        for entry, uuid in added:
            if entry.ssid in seen or entry.hidden:
                self._nm.up(uuid, JOIN_WAIT)
                return

    def _drop_duplicates(self, ssid, keep):
        """Deletes the other saved profiles for `ssid`; other networks' profiles stay."""
        for profile in self._saved_profiles()[0]:
            try:
                if profile.uuid != keep and self._nm.ssid_of(profile.uuid) == ssid:
                    self._nm.delete(profile.uuid)
            except (NmError, OSError) as e:
                logger.warning("duplicate check failed: %s", why(e))

    def _discard(self, uuid):
        """After a failed join: the profile just made goes, older ones stay."""
        if uuid:
            try:
                self._nm.delete(uuid)
            except (NmError, OSError) as e:
                logger.warning("delete failed: %s", why(e))
        self._syncing()

    def _syncing(self):
        try:
            self._sync()
        except OSError as e:
            logger.warning("sync failed: %s", why(e))

    def _refresh_backup(self):
        """Puts the Wi-Fi profile in use first in the backup; no Wi-Fi in use or any failure changes nothing."""
        with self._backup_lock:
            try:
                profile = self._nm.active_wifi()
                saved = self._nm.secrets(profile.uuid) if profile else None
                if saved is not None:
                    backup.remember(self._backup_path, saved, self._wall())
            except (NmError, OSError) as e:
                logger.warning("wifi backup refresh failed: %s", why(e))

    def _teardown(self):
        """Server stopped, then the hotspot down (when this run brought it up)."""
        server, self._server = self._server, None
        if server is not None:
            server.stop()
        if self._hotspot_on:
            self._nm.hotspot_down()
            self._hotspot_on = False

    def _teardown_quietly(self):
        try:
            self._teardown()
        except (NmError, OSError) as e:
            logger.warning("teardown failed: %s", why(e))


def make(post, clock):
    """The real machine on the real nmcli."""
    return Setup(Nmcli(), post, clock)
