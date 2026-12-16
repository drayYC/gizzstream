"""The Wi-Fi setup state machine on a scripted NetworkManager: no real nmcli, network or sleep.

`World` is a small NetworkManager (devices, profiles, a hotspot) behind `FakeNmcli`. `Rig` wires a `Setup` to it on an
`AppClock`; tests move the clock and call `step`, or run `boot()` / `start_from_menu()` with a `wait` that advances
the clock instead of sleeping. The one real `PageServer` binds `127.0.0.1:0`.
"""

import http.client
import logging
import os
import threading
import time
import urllib.parse
from types import SimpleNamespace

import pytest
import segno

from timemachine.wifi import backup, qr, web
from timemachine.wifi.nm import Nmcli, NmError, Saved
from timemachine.wifi.setup import Setup, Status

from .ui_fakes import AppClock
from .wifi_fakes import FakeNmcli

PASSWORD = "S3cret-pass!"
MAC = "DC:A6:32:11:AB:12"
NAME = "TimeMachine-AB12"
HOME_ADDR = "192.168.1.20"
WIFI = "802-11-wireless"
STATUS = ["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"]
PROFILES = ["-t", "-f", "NAME,UUID,TYPE,FILENAME", "connection", "show"]
ACTIVE = PROFILES + ["--active"]
ACTIVE_NAMES = ["-e", "no", "-g", "NAME", "connection", "show", "--active"]
SCAN = ["-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes"]
MAC_ARGV = ["-e", "no", "-g", "GENERAL.HWADDR", "device", "show", "wlan0"]
SHOW_HOTSPOT = ["-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", "gizzstream-setup"]
HOTSPOT_NEW = ["connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", "gizzstream-setup",
               "autoconnect", "no", "ssid", NAME, "802-11-wireless.mode", "ap",
               "802-11-wireless.band", "bg", "802-11-wireless.channel", "6", "ipv4.method", "shared",
               "ipv4.addresses", "10.42.0.1/24", "ipv6.method", "disabled"]
HOTSPOT_MODIFY = ["connection", "modify", "gizzstream-setup", "802-11-wireless.ssid", NAME]
HOTSPOT_UP = ["connection", "up", "gizzstream-setup"]
HOTSPOT_DOWN = ["connection", "down", "gizzstream-setup"]
CONNECT = ["--wait", "30", "device", "connect", "wlan0"]
SECRET_FIELDS = ("802-11-wireless.ssid,802-11-wireless-security.key-mgmt,"
                 "802-11-wireless-security.psk,802-11-wireless.hidden")


def uid(n):
    return f"{n:08d}-1111-4222-8333-444455556666"


E1, E2, U1, U2, R1, N1, N2, OLD_HOME, OLD_ELSE, NEW_HOME = (uid(i) for i in range(101, 111))


def up_argv(uuid):
    return ["--wait", "30", "connection", "up", uuid]


def delete_argv(uuid):
    return ["connection", "delete", uuid]


def add_argv(ssid, security="wpa-psk", password=PASSWORD, hidden=False):
    argv = ["connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", ssid, "ssid", ssid]
    if security != "none":
        argv += ["wifi-sec.key-mgmt", security, "wifi-sec.psk", password]
    return argv + (["802-11-wireless.hidden", "yes"] if hidden else [])


def escaped(text):
    """A name as `nmcli -t` prints it: a backslash before each colon and backslash."""
    return text.replace("\\", "\\\\").replace(":", "\\:")


class World:
    """A small NetworkManager: three devices, saved profiles, the setup hotspot, a scan and timed arrivals."""

    def __init__(self, clock, log):
        self.clock = clock
        self.nmcli = FakeNmcli(log)
        self.profiles = []
        self.sizes = {}
        self.netplan = {}
        self.addr = {"wlan0": "", "eth0": "", "wlan1": ""}
        self.conn = {"wlan0": "", "eth0": "", "wlan1": ""}
        self.present = ("wlan0", "eth0")
        self.arrivals = []
        self.active_uuid = ""
        self.hotspot_ssid = None
        self.hotspot_on = False
        self.hotspot_code = 0
        self.scan_text = ""
        self.connect_code = 0
        self.up_codes = {}
        self.deleted = []
        n = self.nmcli
        n.when(STATUS, self._status).when(PROFILES, self._profile_lines).when(ACTIVE, self._active_lines)
        n.when(ACTIVE_NAMES, self._active_names).when(SCAN, lambda: (0, self.scan_text))
        n.on(MAC_ARGV, out=MAC + "\n").when(SHOW_HOTSPOT, self._show_hotspot).when(HOTSPOT_NEW, self._add_hotspot)
        n.when(HOTSPOT_MODIFY, self._modify_hotspot).when(HOTSPOT_UP, self._up_hotspot)
        n.when(HOTSPOT_DOWN, self._down_hotspot).when(CONNECT, self._connect)
        for device in self.addr:
            n.when(["-e", "no", "-g", "IP4.ADDRESS", "device", "show", device], lambda d=device: self._show(d))

    def _arrive(self):
        for item in [a for a in self.arrivals if a[0] <= self.clock()]:
            self.arrivals.remove(item)
            self.addr[item[1]], self.conn[item[1]] = item[2], item[3]

    def _status(self):
        self._arrive()
        lines = []
        for device in self.present:
            kind = "ethernet" if device.startswith("eth") else "wifi"
            lines.append(f"{device}:{kind}:{'connected' if self.conn[device] else 'disconnected'}:{self.conn[device]}")
        return 0, "\n".join(lines) + "\n"

    def _show(self, device):
        self._arrive()
        return 0, (self.addr[device] + "\n" if self.addr[device] else "")

    def _profile_lines(self):
        lines = [f"{escaped(p['name'])}:{p['uuid']}:{WIFI}:{p['file']}" for p in self.profiles]
        if self.hotspot_ssid:
            lines.append(f"gizzstream-setup:aaaaaaaa-0000-4000-8000-000000000000:{WIFI}:/run/hotspot.nmconnection")
        return 0, "\n".join(lines) + "\n"

    def _active_lines(self):
        lines = [f"{escaped(p['name'])}:{p['uuid']}:{WIFI}:{p['file']}" for p in self.profiles if p["uuid"] == self.active_uuid]
        if self.hotspot_on:
            lines.append(f"gizzstream-setup:aaaaaaaa-0000-4000-8000-000000000000:{WIFI}:/run/hotspot.nmconnection")
        return 0, "\n".join(lines) + "\n"

    def _active_names(self):
        return 0, "".join(name + "\n" for name in self.conn.values() if name)

    def _show_hotspot(self):
        return (0, self.hotspot_ssid + "\n") if self.hotspot_ssid else (10, "")

    def _add_hotspot(self):
        self.hotspot_ssid = NAME
        return 0, "Connection 'gizzstream-setup' (aaaaaaaa-0000-4000-8000-000000000000) successfully added.\n"

    def _modify_hotspot(self):
        self.hotspot_ssid = NAME
        return 0, ""

    def _up_hotspot(self):
        if self.hotspot_code:
            return self.hotspot_code, ""
        self.hotspot_on = True
        self.addr["wlan0"], self.conn["wlan0"] = "10.42.0.1/24", "gizzstream-setup"
        return 0, ""

    def _down_hotspot(self):
        if not self.hotspot_on:
            return 10, ""
        self.hotspot_on = False
        self.addr["wlan0"], self.conn["wlan0"] = "", ""
        return 0, ""

    def _connect(self):
        good = [p for p in self.profiles if self.sizes.get(p["file"])]
        if self.connect_code or not good:
            return self.connect_code or 10, ""
        self._join(good[0])
        return 0, ""

    def _join(self, profile):
        self.hotspot_on = False
        self.addr["wlan0"], self.conn["wlan0"] = HOME_ADDR + "/24", profile["name"]
        self.active_uuid = profile["uuid"]

    def stat(self, filename):
        if filename in self.sizes:
            return SimpleNamespace(st_size=self.sizes[filename])
        raise FileNotFoundError(filename)

    def listdir(self, folder):
        return list(self.netplan)

    def profile(self, ssid, password=PASSWORD, security="wpa-psk", uuid=None, size=100, hidden=False, file=None):
        """A saved profile (a file of `size` bytes, or no readable file when `size` is None) with its secrets, delete
        and up answers. `file` sets the FILENAME nmcli lists (blank with "")."""
        uuid = uuid or f"{len(self.profiles) + 1:08d}-1111-4222-8333-444455556666"
        file = f"/etc/NetworkManager/system-connections/{ssid}.nmconnection" if file is None else file
        profile = {"name": ssid, "uuid": uuid, "ssid": ssid, "file": file}
        if size is not None:
            self.sizes[file] = size
        self.profiles.append(profile)
        key = "" if security == "none" else security
        text = f"{ssid}\n{key}\n{password if security != 'none' else ''}\n{'yes' if hidden else 'no'}\n"
        self.nmcli.on(["-s", "-e", "no", "-g", SECRET_FIELDS, "connection", "show", uuid], out=text)
        self.nmcli.on(["-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", uuid], out=ssid + "\n")
        self.nmcli.when(delete_argv(uuid), lambda: self._delete(profile))
        self.nmcli.when(up_argv(uuid), lambda: self._up(profile))
        return profile

    def _delete(self, profile):
        self.profiles.remove(profile)
        self.deleted.append(profile["uuid"])
        return 0, ""

    def _up(self, profile):
        code = self.up_codes.get(profile["uuid"], 0)
        if code == 0:
            self._join(profile)
        return code, ""

    def will_add(self, ssid, uuid, security="wpa-psk", password=PASSWORD, hidden=False, code=0):
        """`connection add` for this network creates a profile with `uuid` (or fails with `code`)."""
        def add():
            if code:
                return code, ""
            self.profile(ssid, password, security, uuid, hidden=hidden)
            return 0, f"Connection '{ssid}' ({uuid}) successfully added.\n"
        self.nmcli.when(add_argv(ssid, security, password, hidden), add)


class Rig:
    """A `Setup` on a `World`: `posts` is what the controller would get, `log` the call order of nmcli and the server."""

    def __init__(self, tmp_path):
        self.log = []
        self.clock = AppClock()
        self.world = World(self.clock, self.log)
        self.posts, self.syncs, self.servers, self.waits = [], [], [], []
        self.bind_error = None
        self.on_wait = None
        self.real_wait = False
        self.real_server = False
        self.backup_path = str(tmp_path / "home" / ".gizzstream" / "wifi-backup.json")
        nm = Nmcli(self.world.nmcli, stat=self.world.stat, listdir=self.world.listdir)
        self.setup = Setup(nm, self.post, self.clock, wait=self.wait, backup_path=self.backup_path,
                           make_server=self.make_server, sync=lambda: self.syncs.append(1), wall=lambda: 1_700_000_000.0)
        self.left = threading.Event()
        self.threads = []

    def post(self, message):
        self.posts.append(message)
        self.threads.append(threading.current_thread().name)
        if message[1] == "left":
            self.left.set()

    def wait(self, event, seconds):
        if self.real_wait:
            event.wait(0.01)
        else:
            self.clock.advance(seconds)
        self.waits.append(seconds)
        if self.on_wait:
            self.on_wait()
        return event.is_set()

    def make_server(self, machine, host, port):
        if self.bind_error:
            raise self.bind_error
        if not self.real_server:
            self.servers.append(FakeServer(self.log, host, port))
            return self.servers[-1]
        self.servers.append(web.make_server(machine, "127.0.0.1", 0))
        return LoggedServer(self.servers[-1], self.log)

    # driving the table
    def begin(self, origin, state):
        self.setup._origin, self.setup._state, self.setup._leave = origin, state, False
        return self

    def step(self):
        self.setup.step(self.clock())

    def tick(self, seconds=0.0):
        self.clock.advance(seconds)
        self.step()

    def settle(self, limit=12):
        """Steps until the machine reaches the end or stops changing state (waiting, hotspot)."""
        for _ in range(limit):
            before = self.setup.state
            self.step()
            if self.setup.state in ("online", "off") or self.setup.state == before:
                break

    def hotspot(self, origin="boot"):
        """Starts straight at `starting` and steps until the hotspot state."""
        self.begin(origin, "starting").step()
        assert self.setup.state == "hotspot"
        return self

    def events(self):
        return [p[1] for p in self.posts]

    def count(self, argv):
        return self.world.nmcli.count(argv)

    def index(self, entry):
        return self.log.index(entry)

    def write_backup(self, *entries):
        backup.write(self.backup_path, entries)


class FakeServer:
    """The page server's `start`/`stop`, recorded in the shared log."""

    def __init__(self, log, host, port):
        self.log, self.host, self.port = log, host, port

    def start(self):
        self.log.append(("server", "start"))

    def stop(self):
        self.log.append(("server", "stop"))


class LoggedServer:
    """A real `PageServer` that also records start and stop in the shared log."""

    def __init__(self, server, log):
        self.server, self.log = server, log

    def start(self):
        self.server.start()
        self.log.append(("server", "start"))

    def stop(self):
        self.server.stop()
        self.log.append(("server", "stop"))


@pytest.fixture
def rig(tmp_path):
    rig = Rig(tmp_path)
    yield rig
    rig.setup.close()
    for server in rig.servers:
        if rig.real_server:
            server.stop()


def entry(ssid, password=PASSWORD, joined=100, security="wpa-psk", hidden=False):
    return backup.Entry(ssid, password if security != "none" else None, hidden, security, joined)


# --- health: what the box has saved at boot ---

def test_health__no_wifi_profile_goes_to_restoring(rig):
    rig.begin("boot", "checking").step()
    assert rig.setup.state == "restoring"


def test_health__only_empty_files_go_to_restoring(rig):
    rig.world.profile("Home", size=0)
    rig.begin("boot", "checking").step()
    assert rig.setup.state == "restoring"


def test_health__a_good_profile_goes_to_waiting(rig):
    rig.world.profile("Home")
    rig.begin("boot", "checking").step()
    assert rig.setup.state == "waiting"


def test_health__the_setup_hotspot_profile_is_no_saved_network(rig):
    rig.world.hotspot_ssid = NAME
    rig.begin("boot", "checking").step()
    assert rig.setup.state == "restoring"


def test_health__empty_netplan_files_are_logged_by_name(rig, caplog):
    rig.world.netplan = {"50-cloud-init.yaml": 0}
    rig.world.sizes["/etc/netplan/50-cloud-init.yaml"] = 0
    rig.world.profile("Home")
    with caplog.at_level(logging.WARNING):
        rig.begin("boot", "checking").step()
    assert "50-cloud-init.yaml" in caplog.text


def test_health__a_hotspot_left_by_a_crash_is_taken_down(rig):
    rig.world.hotspot_on = True
    rig.world.conn["wlan0"], rig.world.addr["wlan0"] = "gizzstream-setup", "10.42.0.1/24"
    rig.world.profile("Home")
    rig.begin("boot", "checking").step()
    assert rig.count(HOTSPOT_DOWN) == 1 and not rig.world.hotspot_on


def profile_list_fails(rig, times):
    """The saved-profile list fails `times` times, then answers as the world does."""
    answer, left = rig.world._profile_lines, [times]

    def lines():
        if left[0] > 0:
            left[0] -= 1
            return 1, ""
        return answer()
    rig.world.nmcli.when(PROFILES, lines)


def changed_profiles(rig):
    """The `connection add` and `connection delete` calls so far."""
    return [c for c in rig.world.nmcli.calls if c[:2] in (["connection", "add"], ["connection", "delete"])]


def test_health__a_failed_list_then_a_good_profile_waits_and_changes_nothing(rig):
    rig.world.profile("Home")
    rig.write_backup(entry("Cafe"))
    profile_list_fails(rig, 1)
    rig.begin("boot", "checking").step()
    assert rig.setup.state == "waiting"
    rig.tick(2.0)
    assert rig.setup.state == "waiting" and rig.setup._blind is False
    rig.tick(2.0)
    assert rig.setup.state == "waiting" and changed_profiles(rig) == []


def test_health__a_failed_list_then_no_good_profile_restores(rig):
    rig.write_backup(entry("Cafe"))
    profile_list_fails(rig, 2)
    rig.begin("boot", "checking").step()
    rig.tick(2.0)
    assert rig.setup.state == "waiting" and changed_profiles(rig) == []  # still failing: no restore yet
    rig.tick(2.0)
    assert rig.setup.state == "restoring" and changed_profiles(rig) == []


def test_health__a_list_that_keeps_failing_ends_the_boot_wait_in_starting_and_changes_nothing(rig):
    rig.world.profile("Empty", size=0)
    rig.write_backup(entry("Cafe"))
    profile_list_fails(rig, 10_000)
    rig.begin("boot", "checking").step()
    rig.tick(89.9)
    assert rig.setup.state == "waiting"
    rig.tick(0.2)
    assert rig.setup.state == "starting" and changed_profiles(rig) == [] and rig.syncs == []


def test_health__a_failed_list_and_an_address_that_arrives_is_online(rig):
    rig.write_backup(entry("Cafe"))
    profile_list_fails(rig, 10_000)
    rig.world.arrivals.append((rig.clock() + 10, "eth0", "192.168.1.5/24", "Wired"))
    rig.begin("boot", "checking").step()
    for _ in range(6):
        rig.tick(2.0)
    assert rig.setup.state == "online" and rig.setup._address == "192.168.1.5"
    assert changed_profiles(rig) == [] and rig.count(HOTSPOT_UP) == 0


# --- restore from the backup ---

def test_restore__empty_profiles_go_the_backup_is_added_and_the_newest_in_range_comes_up(rig):
    rig.world.profile("Old1", size=0, uuid=E1)
    rig.world.profile("Old2", size=0, uuid=E2)
    rig.write_backup(entry("Cafe", joined=200), entry("Home", joined=100, security="sae"))
    rig.world.will_add("Cafe", U1)
    rig.world.will_add("Home", U2, security="sae")
    rig.world.scan_text = "Home:70:WPA3\n"
    rig.begin("boot", "restoring").step()
    assert rig.world.deleted == [E1, E2]
    assert rig.count(add_argv("Cafe")) == 1 and rig.count(add_argv("Home", "sae")) == 1
    assert rig.count(up_argv(U2)) == 1 and rig.count(up_argv(U1)) == 0
    assert rig.syncs == [1] and rig.setup.state == "waiting"


def test_restore__only_listed_wifi_profiles_with_an_empty_file_are_deleted(rig):
    rig.world.profile("Empty", size=0, uuid=E1)
    rig.write_backup(entry("Home"))
    rig.world.will_add("Home", U1)
    rig.begin("boot", "restoring").step()
    assert rig.world.deleted == [E1]


def test_restore__a_profile_with_a_missing_file_or_a_blank_filename_is_not_deleted(rig):
    rig.world.profile("Missing", size=None, uuid=E1)
    rig.world.profile("Blank", size=None, uuid=E2, file="")
    rig.world.profile("Empty", size=0, uuid=R1)
    rig.write_backup(entry("Home"))
    rig.world.will_add("Home", U1)
    rig.begin("boot", "restoring").step()
    assert rig.world.deleted == [R1]


def test_restore__a_hidden_network_counts_as_in_range(rig):
    rig.write_backup(entry("Quiet", hidden=True))
    rig.world.will_add("Quiet", U1, hidden=True)
    rig.begin("boot", "restoring").step()
    assert rig.count(up_argv(U1)) == 1


def test_restore__no_backup_goes_to_starting_and_changes_nothing(rig):
    rig.world.profile("Old", size=0, uuid=E1)
    rig.begin("boot", "restoring").step()
    assert rig.setup.state == "starting" and rig.world.deleted == [] and rig.syncs == []
    assert not any(c[:2] == ["connection", "add"] for c in rig.world.nmcli.calls)


def test_restore__a_list_that_fails_in_restoring_goes_to_starting_and_changes_nothing(rig):
    rig.world.profile("Old", size=0, uuid=E1)
    rig.write_backup(entry("Cafe"))
    rig.begin("boot", "checking").step()  # the list works and has no good profile
    assert rig.setup.state == "restoring"
    profile_list_fails(rig, 1)  # the list fails in restoring
    rig.step()
    assert rig.setup.state == "starting" and changed_profiles(rig) == [] and rig.syncs == []


def test_restore__nothing_added_goes_to_starting(rig):
    rig.write_backup(entry("Home"))
    rig.world.will_add("Home", U1, code=4)
    rig.begin("boot", "restoring").step()
    assert rig.setup.state == "starting"


def test_restore__an_invalid_backup_file_is_no_backup(rig):
    os.makedirs(os.path.dirname(rig.backup_path))
    with open(rig.backup_path, "w") as f:
        f.write("{not json")
    rig.begin("boot", "restoring").step()
    assert rig.setup.state == "starting"


# --- timing of the boot wait ---

def test_timing__starting_at_90_seconds_and_not_before(rig):
    rig.world.profile("Home")
    rig.begin("boot", "checking").step()
    rig.tick(89.9)
    assert rig.setup.state == "waiting"
    rig.tick(0.2)
    assert rig.setup.state == "starting"


def test_timing__an_address_before_90_seconds_is_online_and_never_starting(rig):
    rig.world.profile("Home")
    rig.world.arrivals.append((rig.clock() + 30, "eth0", "192.168.1.5/24", "Wired"))
    rig.begin("boot", "checking").step()
    for _ in range(16):
        rig.tick(2.0)
        assert rig.setup.state != "starting"
    assert rig.setup.state == "online"
    assert not rig.count(HOTSPOT_UP) and "setup" not in rig.events()


def test_timing__the_hotspots_own_address_never_ends_waiting(rig):
    rig.world.profile("Home")
    rig.world.hotspot_on = True
    rig.world.conn["wlan0"], rig.world.addr["wlan0"] = "gizzstream-setup", "10.42.0.1/24"
    rig.begin("boot", "waiting").setup._since = rig.clock()
    rig.tick(60.0)
    assert rig.setup.state == "waiting"


def test_timing__the_hotspots_own_address_never_ends_setup(rig):
    rig.hotspot()
    rig.tick(2.0)
    assert rig.setup.state == "hotspot" and rig.world.addr["wlan0"] == "10.42.0.1/24"


def test_timing__an_address_while_waiting_refreshes_the_backup(rig):
    profile = rig.world.profile("Home")
    rig.world._join(profile)
    rig.begin("boot", "waiting").tick()
    loaded = backup.load(rig.backup_path)
    assert rig.setup.state == "online" and [(e.ssid, e.password) for e in loaded] == [("Home", PASSWORD)]


# --- starting: the hotspot and the page server ---

def test_starting__scans_then_brings_up_the_hotspot_named_from_the_mac_and_serves(rig):
    rig.world.scan_text = "Home:80:WPA2\n"
    rig.begin("boot", "starting").step()
    assert rig.setup.state == "hotspot"
    assert rig.index(("nmcli", SCAN)) < rig.index(("nmcli", HOTSPOT_UP)) < rig.index(("server", "start"))
    assert (rig.servers[0].host, rig.servers[0].port) == ("10.42.0.1", 80)
    message = rig.posts[0]
    assert message[:3] == ("wifi", "setup", NAME) and message[4] == "boot"
    assert message[3] == qr.matrix(qr.join_text(NAME))
    assert [n.ssid for n in rig.setup.networks()] == ["Home"]


def test_starting__the_hotspot_is_added_once_and_kept_between_runs(rig):
    rig.hotspot()
    rig.setup.leave()
    rig.begin("menu", "leaving").step()
    rig.hotspot("menu")
    assert rig.count(HOTSPOT_NEW) == 1 and rig.count(HOTSPOT_UP) == 2 and rig.count(HOTSPOT_DOWN) == 1


def test_starting__a_hotspot_with_another_name_is_renamed_not_added(rig):
    rig.world.hotspot_ssid = "TimeMachine-OLD1"
    rig.hotspot()
    assert rig.count(HOTSPOT_MODIFY) == 1 and rig.count(HOTSPOT_NEW) == 0


def test_starting__a_failed_scan_keeps_the_old_list_and_still_starts(rig):
    rig.world.scan_text = "Home:80:WPA2\n"
    rig.hotspot()
    rig.world.nmcli.on(SCAN, code=1)
    rig.begin("boot", "starting").step()
    assert [n.ssid for n in rig.setup.networks()] == ["Home"] and rig.setup.state == "hotspot"


# --- refused starts ---

def test_refused__a_hotspot_that_will_not_come_up_boot_waits_a_new_90_seconds(rig):
    rig.world.hotspot_code = 4
    rig.begin("boot", "starting").step()
    assert rig.posts == [("wifi", "refused", "boot", "install")] and rig.setup.state == "waiting"
    assert rig.count(HOTSPOT_DOWN) == 1 and rig.servers == []
    rig.tick(89.9)
    assert rig.setup.state == "waiting"
    rig.tick(0.2)
    assert rig.setup.state == "starting"


def test_refused__a_server_that_cannot_bind_takes_the_hotspot_down_again(rig):
    rig.bind_error = OSError(98, "Address already in use")
    rig.begin("boot", "starting").step()
    assert rig.posts == [("wifi", "refused", "boot", "install")] and rig.setup.state == "waiting"
    assert rig.count(HOTSPOT_UP) == 1 and rig.count(HOTSPOT_DOWN) == 1


def test_refused__from_the_menu_it_leaves_and_says_left(rig):
    rig.world.hotspot_code = 4
    rig.begin("menu", "starting").step()
    assert rig.setup.state == "leaving"
    rig.step()
    assert rig.events() == ["refused", "left"] and rig.setup.state == "off"


def test_refused__leaving_tries_the_saved_network_when_there_is_one(rig):
    rig.world.hotspot_code = 4
    rig.world.profile("Home")
    rig.begin("menu", "starting").step()
    rig.step()
    assert rig.count(CONNECT) == 1


def test_refused__leaving_with_no_saved_network_tries_none(rig):
    rig.world.hotspot_code = 4
    rig.begin("menu", "starting").step()
    rig.step()
    assert rig.count(CONNECT) == 0


# --- a cable (Ethernet) means no setup ---

def test_cable__menu_start_with_ethernet_is_refused_and_nothing_else_runs(rig):
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    rig.begin("menu", "starting").step()
    assert rig.posts == [("wifi", "refused", "menu", "cable")] and rig.setup.state == "leaving"
    assert rig.count(HOTSPOT_UP) == 0 and rig.count(SCAN) == 0 and rig.servers == []
    assert not any(c[:2] == ["connection", "add"] for c in rig.world.nmcli.calls)
    rig.step()
    assert rig.events() == ["refused", "left"] and rig.setup.state == "off"
    assert rig.count(HOTSPOT_UP) == 0 and rig.count(HOTSPOT_DOWN) == 0 and rig.servers == []


def test_cable__boot_start_with_ethernet_is_online_with_no_notice_and_no_hotspot(rig):
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    rig.begin("boot", "starting").step()
    assert rig.setup.state == "online" and rig.posts == [] and rig.count(HOTSPOT_UP) == 0
    assert rig.setup._address == "192.168.1.5"


def test_cable__a_second_wifi_device_is_not_a_cable(rig):
    rig.world.present = ("wlan0", "eth0", "wlan1")
    rig.world.addr["wlan1"], rig.world.conn["wlan1"] = "192.168.9.9/24", "Other"
    rig.begin("menu", "starting").step()
    rig.tick(2.0)
    assert rig.setup.state == "hotspot" and rig.events() == ["setup"]


def test_cable__the_menus_own_wifi_client_link_is_not_a_cable(rig):
    rig.world._join(rig.world.profile("Home"))
    rig.begin("menu", "starting").step()
    assert rig.setup.state == "hotspot"


def test_cable__a_boot_return_to_starting_with_ethernet_up_is_online_without_the_hotspot(rig):
    rig.world.scan_text = "Home:80:WPA2\n"
    rig.hotspot()
    rig.setup.join("Home", PASSWORD, False)
    rig.world.will_add("Home", N1)
    rig.world.up_codes[N1] = 4
    rig.step()
    rig.step()
    assert rig.setup.state == "starting" and rig.events()[-1] == "failed"
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    ups = rig.count(HOTSPOT_UP)
    rig.step()
    assert rig.setup.state == "online" and rig.count(HOTSPOT_UP) == ups


def test_cable__ethernet_appearing_in_a_boot_hotspot_ends_setup_online(rig):
    rig.hotspot()
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    rig.tick(2.0)
    assert rig.setup.state == "online" and rig.events() == ["setup"]
    assert rig.index(("server", "stop")) < rig.index(("nmcli", HOTSPOT_DOWN))


def test_cable__ethernet_appearing_in_a_menu_hotspot_refuses_and_leaves(rig):
    rig.hotspot("menu")
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    rig.tick(2.0)
    assert rig.events() == ["setup", "refused"] and rig.posts[-1] == ("wifi", "refused", "menu", "cable")
    assert rig.setup.state == "leaving" and not rig.world.hotspot_on
    assert rig.index(("server", "stop")) < rig.index(("nmcli", HOTSPOT_DOWN))
    rig.step()
    assert rig.events()[-1] == "left" and rig.setup.state == "off"


# --- the hotspot state ---

def test_hotspot__the_first_page_hit_posts_phone_once(rig):
    rig.hotspot()
    rig.setup.seen()
    rig.setup.seen()
    assert rig.events() == ["setup", "phone"]


def test_hotspot__a_page_hit_before_the_hotspot_is_up_posts_nothing(rig):
    rig.setup.seen()
    assert rig.posts == []


def test_hotspot__leave_from_the_menu_reconnects_the_saved_network_and_says_left(rig):
    rig.world.profile("Home")
    rig.hotspot("menu")
    rig.setup.leave()
    rig.step()
    assert rig.setup.state == "leaving"
    rig.step()
    assert rig.setup.state == "off" and rig.events() == ["setup", "left"]
    assert rig.count(CONNECT) == 1 and rig.index(("server", "stop")) < rig.index(("nmcli", HOTSPOT_DOWN))


def test_hotspot__leave_with_no_saved_network_does_not_try_one(rig):
    rig.hotspot("menu")
    rig.setup.leave()
    rig.step()
    rig.step()
    assert rig.count(CONNECT) == 0 and rig.events()[-1] == "left"


def test_hotspot__leave_before_the_hotspot_is_up_never_brings_it_up(rig):
    rig.begin("menu", "starting")
    rig.setup.leave()
    rig.step()
    assert rig.setup.state == "leaving" and rig.count(HOTSPOT_UP) == 0


# --- the 300 s retry of the saved network ---

def test_retry__after_300_seconds_with_a_saved_network_the_box_tries_it(rig):
    rig.world.profile("Home")
    rig.world.scan_text = "Alpha:80:WPA2\n"
    rig.hotspot()
    rig.tick(299.0)
    assert rig.setup.state == "hotspot"
    rig.world.scan_text = "Beta:80:WPA2\n"
    rig.world.connect_code = 10
    rig.tick(1.0)
    assert rig.setup.state == "retrying" and rig.events() == ["setup", "trying"]
    rig.step()
    assert rig.setup.state == "starting"
    assert rig.count(CONNECT) == 1 and rig.count(SCAN) == 2
    assert [n.ssid for n in rig.setup.networks()] == ["Beta"]
    assert rig.index(("server", "stop")) < rig.index(("nmcli", HOTSPOT_DOWN)) < rig.index(("nmcli", CONNECT))
    rig.step()
    assert rig.setup.state == "hotspot" and rig.events() == ["setup", "trying", "setup"]
    assert [n.ssid for n in rig.setup.networks()] == ["Beta"]


def test_retry__a_page_hit_in_the_last_300_seconds_skips_it_until_the_next_tick(rig):
    rig.world.profile("Home")
    rig.hotspot()
    rig.tick(100.0)
    rig.setup.seen()
    rig.tick(200.0)
    assert rig.setup.state == "hotspot"
    rig.tick(300.0)
    assert rig.setup.state == "retrying"


def test_retry__never_with_no_saved_network(rig):
    rig.hotspot()
    rig.tick(300.0)
    rig.tick(300.0)
    assert rig.setup.state == "hotspot" and rig.count(CONNECT) == 0


def test_retry__boot_joined_is_online_and_the_backup_is_refreshed(rig):
    rig.world.profile("Home")
    rig.hotspot()
    rig.tick(300.0)
    rig.step()
    assert rig.setup.state == "online" and rig.setup._address == HOME_ADDR
    assert [e.ssid for e in backup.load(rig.backup_path)] == ["Home"]


def test_retry__menu_joined_ends_with_left(rig):
    rig.world.profile("Home")
    rig.hotspot("menu")
    rig.tick(300.0)
    rig.step()
    assert rig.setup.state == "off" and rig.events() == ["setup", "trying", "left"]


# --- joining from the phone ---

def hotspot_with_home(rig, origin="boot"):
    rig.world.scan_text = "Home:80:WPA2\nOpen:60:--\n"
    rig.hotspot(origin)


def test_join__ok_deletes_same_name_profiles_keeps_others_and_backs_up(rig):
    hotspot_with_home(rig)
    rig.world.profile("Home", uuid=OLD_HOME)
    rig.world.profile("Elsewhere", uuid=OLD_ELSE)
    rig.world.will_add("Home", NEW_HOME)
    assert rig.setup.join("Home", PASSWORD, False) == "ok"
    assert rig.setup.status() == Status("joining", "Home")
    rig.step()
    assert rig.setup.state == "joining" and rig.waits[-1] == 1.0
    rig.step()
    assert rig.setup.state == "online" and rig.events() == ["setup", "joining", "joined"]
    assert rig.posts[-2:] == [("wifi", "joining", "Home"), ("wifi", "joined", "Home")]
    assert rig.world.deleted == [OLD_HOME] and [p["uuid"] for p in rig.world.profiles] == [OLD_ELSE, NEW_HOME]
    assert rig.syncs and rig.setup.status() == Status("ready", "")
    assert rig.count(up_argv(NEW_HOME)) == 1
    assert rig.index(("server", "stop")) < rig.index(("nmcli", HOTSPOT_DOWN)) < rig.index(("nmcli", add_argv("Home")))
    assert [(e.ssid, e.password) for e in backup.load(rig.backup_path)] == [("Home", PASSWORD)]


def test_join__ok_from_the_menu_ends_the_thread_without_left(rig):
    hotspot_with_home(rig, "menu")
    rig.world.will_add("Home", N1)
    rig.setup.join("Home", PASSWORD, False)
    rig.step()
    rig.step()
    assert rig.setup.state == "off" and rig.events() == ["setup", "joining", "joined"]


def test_join__a_wrong_password_deletes_only_the_new_profile_and_returns_to_setup(rig):
    hotspot_with_home(rig)
    rig.world.profile("Home", uuid=OLD_HOME)
    rig.world.will_add("Home", NEW_HOME)
    rig.world.up_codes[NEW_HOME] = 4
    rig.setup.join("Home", PASSWORD, False)
    rig.step()
    rig.step()
    assert rig.setup.state == "starting" and rig.world.deleted == [NEW_HOME] and rig.syncs
    assert rig.events() == ["setup", "joining", "failed"] and rig.posts[-1] == ("wifi", "failed", "Home")
    assert rig.setup.status() == Status("failed", "Home")
    assert backup.load(rig.backup_path) == ()
    rig.step()
    assert rig.setup.state == "hotspot" and rig.count(HOTSPOT_UP) == 2 and len(rig.servers) == 2
    assert rig.setup.status() == Status("failed", "Home")


def test_join__a_failed_add_is_a_failed_join(rig):
    hotspot_with_home(rig)
    rig.world.will_add("Home", N1, code=4)
    rig.setup.join("Home", PASSWORD, False)
    rig.step()
    rig.step()
    assert rig.events()[-1] == "failed" and rig.world.deleted == []


def test_join__a_second_join_while_one_is_pending_is_busy(rig):
    hotspot_with_home(rig)
    assert rig.setup.join("Home", PASSWORD, False) == "ok"
    assert rig.setup.join("Home", PASSWORD, False) == "busy"


def test_join__before_the_hotspot_is_up_is_busy(rig):
    assert rig.setup.join("Home", PASSWORD, False) == "busy"


def test_join__an_open_network_joins_without_a_password(rig):
    hotspot_with_home(rig)
    rig.world.will_add("Open", N1, security="none", password=None)
    assert rig.setup.join("Open", "", False) == "ok"
    rig.step()
    rig.step()
    assert rig.events()[-1] == "joined"
    assert [(e.ssid, e.password, e.security) for e in backup.load(rig.backup_path)] == [("Open", None, "none")]


def test_join__a_typed_name_is_hidden_and_secured_when_it_has_a_password(rig):
    hotspot_with_home(rig)
    rig.world.will_add("Quiet", N1, hidden=True)
    assert rig.setup.join("Quiet", PASSWORD, True) == "ok"
    rig.step()
    rig.step()
    assert rig.count(add_argv("Quiet", hidden=True)) == 1 and rig.events()[-1] == "joined"


def test_join__a_name_with_accents_an_emoji_a_colon_and_a_backslash_goes_page_to_nmcli_to_backup_whole(rig):
    """
    Sequence: phone -> POST /join (utf-8 form) -> Setup.join -> nmcli add (argv, no shell) -> up -> backup file
    The scan lists the name as `nmcli -t` prints it (colon and backslash escaped); the backup holds the plain name.
    """
    ssid = "Café 🎉:a\\b"
    rig.real_server = True
    rig.world.scan_text = f"{escaped(ssid)}:80:WPA2\n"
    rig.hotspot()
    port = rig.servers[-1].port
    assert ssid in get_page(port)[1]  # listed under its plain name
    rig.world.will_add(ssid, N1)
    assert post_join(port, ssid, PASSWORD)[0] == 200
    rig.step()
    rig.step()
    assert rig.setup.state == "online" and rig.posts[-1] == ("wifi", "joined", ssid)
    assert rig.count(add_argv(ssid)) == 1 and rig.world.deleted == []
    assert [(e.ssid, e.password, e.hidden) for e in backup.load(rig.backup_path)] == [(ssid, PASSWORD, False)]


@pytest.mark.parametrize("ssid, password", [
    ("", PASSWORD), ("x" * 33, PASSWORD), ("Home", "short"), ("Home", "x" * 64), ("Home", "bad\x00password"),
    ("Open", PASSWORD),
])
def test_join__invalid_input_is_refused_and_nothing_runs(rig, ssid, password):
    hotspot_with_home(rig)
    assert rig.setup.join(ssid, password, False) == "invalid"
    assert rig.setup.status() == Status("ready", "")
    rig.step()
    assert rig.setup.state == "hotspot"


# --- the backup after boot: address() ---

def test_address__the_first_wifi_address_refreshes_the_backup_and_repeats_do_not(rig):
    rig.world._join(rig.world.profile("Home"))
    secrets = ["-s", "-e", "no", "-g", SECRET_FIELDS, "connection", "show", rig.world.profiles[0]["uuid"]]
    assert rig.setup.address() == HOME_ADDR
    assert rig.setup.address() == HOME_ADDR
    assert rig.count(secrets) == 1 and [e.ssid for e in backup.load(rig.backup_path)] == ["Home"]


def test_address__no_address_then_a_wifi_address_refreshes_again(rig):
    rig.world._join(rig.world.profile("Home"))
    secrets = ["-s", "-e", "no", "-g", SECRET_FIELDS, "connection", "show", rig.world.profiles[0]["uuid"]]
    rig.setup.address()
    rig.world.addr["wlan0"], rig.world.conn["wlan0"] = "", ""
    assert rig.setup.address() == ""
    rig.world._join(rig.world.profiles[0])
    rig.setup.address()
    assert rig.count(secrets) == 2


def test_address__an_ethernet_only_address_does_not_refresh(rig):
    rig.world.profile("Home")
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    assert rig.setup.address() == "192.168.1.5"
    assert rig.count(ACTIVE) == 0 and not os.path.exists(rig.backup_path)


def test_address__the_hotspots_address_is_no_address(rig):
    rig.hotspot()
    assert rig.setup.address() == ""


def test_address__a_failing_nmcli_is_no_address(rig):
    rig.world.nmcli.on(STATUS, code=1)
    assert rig.setup.address() == ""


# --- boot(), start_from_menu() and close() with a wait that moves the clock ---

def test_boot__returns_the_address_that_appears_at_30_seconds(rig):
    rig.world.profile("Home")
    rig.world.arrivals.append((rig.clock() + 30, "wlan0", HOME_ADDR + "/24", "Home"))
    assert rig.setup.boot(threading.Event()) == HOME_ADDR
    assert 30 <= rig.clock() - 1000.0 < 34 and rig.count(HOTSPOT_UP) == 0


def test_boot__a_stop_set_while_the_hotspot_is_up_returns_empty_and_cleans_up(rig):
    stop = threading.Event()
    rig.on_wait = lambda: stop.set() if rig.world.hotspot_on else None
    assert rig.setup.boot(stop) == ""
    assert not rig.world.hotspot_on and rig.log[-1] == ("nmcli", HOTSPOT_DOWN)
    assert ("server", "stop") in rig.log and rig.setup.state == "off"


def test_boot__a_stop_set_before_the_start_does_nothing(rig):
    stop = threading.Event()
    stop.set()
    assert rig.setup.boot(stop) == "" and rig.world.nmcli.calls == []


def test_boot__no_network_ends_in_the_hotspot_after_the_boot_wait_and_a_join_ends_it(rig):
    rig.world.scan_text = "Home:80:WPA2\n"
    rig.world.will_add("Home", N1)
    stop = threading.Event()

    def phone():
        if rig.world.hotspot_on and rig.setup.status().state == "ready":
            assert rig.setup.join("Home", PASSWORD, False) == "ok"
    rig.on_wait = phone
    assert rig.setup.boot(stop) == HOME_ADDR
    assert rig.events() == ["setup", "joining", "joined"]


def test_boot__an_unexpected_error_is_logged_by_type_and_ends_in_off(rig, caplog):
    rig.bind_error = RuntimeError(PASSWORD)
    with caplog.at_level(logging.DEBUG):
        assert rig.setup.boot(threading.Event()) == ""
    assert "RuntimeError" in caplog.text and PASSWORD not in caplog.text
    assert rig.setup.state == "off" and not rig.world.hotspot_on


def test_menu__start_from_menu_runs_on_its_own_thread_to_a_retry_join_and_says_left(rig):
    rig.world.profile("Home")
    rig.setup.start_from_menu()
    assert rig.left.wait(5)
    rig.setup.close()
    assert set(rig.threads) == {"wifi-setup"}
    assert rig.events() == ["setup", "trying", "left"]
    assert not any(t.name == "wifi-setup" for t in threading.enumerate())


def test_menu__a_failed_status_from_an_earlier_session_is_gone_at_the_next_start(rig):
    rig.world.addr["eth0"], rig.world.conn["eth0"] = HOME_ADDR, "Wired connection 1"  # a cable ends the session at once
    rig.setup._status = Status("failed", "Home")
    rig.setup.start_from_menu()
    assert rig.setup.status() == Status("ready", "")
    assert rig.left.wait(5)
    rig.setup.close()


def test_menu__an_unexpected_error_on_the_menu_thread_says_left_after_teardown(rig):
    rig.bind_error = RuntimeError(PASSWORD)
    rig.setup.start_from_menu()
    assert rig.left.wait(5)
    rig.setup.close()
    assert rig.events() == ["left"] and rig.setup.state == "off" and not rig.world.hotspot_on
    assert rig.log[-1] == ("nmcli", HOTSPOT_DOWN) and rig.posts[-1] == ("wifi", "left")


def test_menu__close_ends_a_thread_waiting_in_its_hotspot_state(rig):
    rig.real_wait = True
    rig.setup.start_from_menu()
    for _ in range(400):
        if "setup" in rig.events():
            break
        threading.Event().wait(0.005)
    assert "setup" in rig.events()
    started = time.monotonic()
    rig.setup.close()
    assert time.monotonic() - started < 1.0
    assert not any(t.name == "wifi-setup" for t in threading.enumerate())
    assert not rig.world.hotspot_on and rig.log[-1] == ("nmcli", HOTSPOT_DOWN) and ("server", "stop") in rig.log


def test_menu__close_with_a_join_pending_adds_nothing_and_takes_the_hotspot_down(rig):
    """
    Sequence: menu thread in hotspot -> page join accepted ("ok", request kept) -> close() before the next pass
              -> the thread ends without the request -> hotspot down, server stopped, no profile added.
    """
    rig.real_wait = True
    answers = []

    def join_then_close():  # runs on the setup thread at its first wait in the hotspot state
        if rig.setup.state == "hotspot" and not answers:
            answers.append(rig.setup.join("Home", PASSWORD, False))
            rig.setup.close()  # called from the thread itself: sets the halt, joins nothing

    rig.on_wait = join_then_close
    rig.world.scan_text = "Home:80:WPA2\n"
    rig.setup.start_from_menu()
    rig.setup._thread.join(5)
    assert not rig.setup._thread.is_alive()
    assert answers == ["ok"]
    assert not any(call[:3] == ["connection", "add", "type"] and "Home" in call for call in rig.world.nmcli.calls)
    assert "joined" not in rig.events() and not rig.world.hotspot_on
    assert rig.log[-1] == ("nmcli", HOTSPOT_DOWN) and ("server", "stop") in rig.log
    assert backup.load(rig.backup_path) == ()


def test_menu__a_second_start_while_one_runs_is_ignored(rig):
    rig.real_wait = True
    rig.setup.start_from_menu()
    rig.setup.start_from_menu()
    for _ in range(400):
        if "setup" in rig.events():
            break
        threading.Event().wait(0.005)
    assert "setup" in rig.events()
    rig.setup.start_from_menu()  # a third try while the hotspot is up
    assert [t.name for t in threading.enumerate()].count("wifi-setup") == 1
    assert len(rig.servers) == 1 and rig.count(HOTSPOT_UP) == 1
    rig.setup.close()
    assert not any(t.name == "wifi-setup" for t in threading.enumerate())


def test_menu__start_after_close_does_nothing(rig):
    rig.setup.close()
    rig.setup.start_from_menu()
    assert rig.world.nmcli.calls == [] and rig.posts == []


# --- I/O failures that must not stop setup ---

def failing_sync():
    raise OSError("no sync")


def test_failure__a_sync_that_fails_in_restoring_still_goes_on_waiting(rig, caplog):
    rig.write_backup(entry("Home"))
    rig.world.will_add("Home", U1)
    rig.setup._sync = failing_sync
    with caplog.at_level(logging.WARNING):
        rig.begin("boot", "restoring").step()
    assert rig.setup.state == "waiting" and rig.count(add_argv("Home")) == 1 and "sync failed" in caplog.text


def test_failure__a_sync_that_fails_after_a_join_still_joins(rig, caplog):
    hotspot_with_home(rig)
    rig.world.will_add("Home", N1)
    rig.setup._sync = failing_sync
    rig.setup.join("Home", PASSWORD, False)
    with caplog.at_level(logging.WARNING):
        rig.step()
        rig.step()
    assert rig.setup.state == "online" and rig.events()[-1] == "joined" and "sync failed" in caplog.text


def test_failure__a_backup_that_cannot_be_written_after_a_join_is_still_reported_joined(rig, monkeypatch, caplog):
    def refuse(*args):
        raise OSError("disk full")
    monkeypatch.setattr(backup, "remember", refuse)
    hotspot_with_home(rig)
    rig.world.will_add("Home", N1)
    rig.setup.join("Home", PASSWORD, False)
    with caplog.at_level(logging.WARNING):
        rig.step()
        rig.step()
    assert rig.setup.state == "online" and rig.events() == ["setup", "joining", "joined"]
    assert rig.setup.status() == Status("ready", "") and "wifi backup failed" in caplog.text


def test_failure__a_hotspot_that_will_not_go_down_does_not_stop_the_teardown(rig, caplog):
    rig.hotspot()
    rig.world.nmcli.on(HOTSPOT_DOWN, code=1)
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    with caplog.at_level(logging.WARNING):
        rig.step()
    assert rig.setup.state == "online" and ("server", "stop") in rig.log and "teardown failed" in caplog.text


def test_failure__a_cable_check_that_fails_is_no_cable_and_setup_starts(rig, caplog):
    rig.world.nmcli.on(STATUS, code=1)
    with caplog.at_level(logging.WARNING):
        rig.begin("boot", "starting").step()
    assert rig.setup.state == "hotspot" and rig.events() == ["setup"] and "cable check failed" in caplog.text


def test_cable__a_refusal_with_a_saved_network_tries_it_and_makes_no_hotspot_call(rig):
    rig.world.profile("Home")
    rig.world.addr["eth0"], rig.world.conn["eth0"] = "192.168.1.5/24", "Wired"
    rig.begin("menu", "starting").step()
    rig.step()
    assert rig.events() == ["refused", "left"] and rig.setup.state == "off"
    assert rig.count(CONNECT) == 1 and rig.count(HOTSPOT_DOWN) == 0 and rig.count(HOTSPOT_UP) == 0
    assert rig.servers == []


# --- the QR the controller gets ---

def test_qr__the_posted_matrix_is_what_segno_makes_for_the_join_text(rig):
    rig.hotspot()
    expected = tuple(bytes(row) for row in segno.make(f"WIFI:T:nopass;S:{NAME};;", micro=False, error="L",
                                                       boost_error=False).matrix)
    assert rig.posts[0][3] == expected and len(expected) == 29


# --- secrets: the password stays out of logs, files and pages ---

def post_join(port, ssid, password):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    body = urllib.parse.urlencode({"ssid": ssid, "password": password})
    connection.request("POST", "/join", body, {"Content-Type": "application/x-www-form-urlencoded"})
    response = connection.getresponse()
    return response.status, response.read().decode()


def get_page(port, path="/"):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", path)
    response = connection.getresponse()
    return response.status, response.read().decode()


def test_secrets__the_whole_flow_keeps_the_password_out_of_logs_files_and_pages(rig, tmp_path, caplog, capfd):
    rig.real_server = True
    rig.world.scan_text = "Home:80:WPA2\n"
    rig.write_backup(entry("Home"))
    rig.world.will_add("Home", R1)
    rig.world.up_codes[R1] = 4
    bodies = []
    with caplog.at_level(logging.DEBUG):
        rig.begin("boot", "restoring").step()
        assert rig.setup.state == "waiting"
        rig.tick(90.0)
        rig.step()
        assert rig.setup.state == "hotspot"
        bodies.append(get_page(rig.servers[-1].port)[1])
        rig.world.will_add("Home", N1)
        rig.world.up_codes[N1] = 4
        status, body = post_join(rig.servers[-1].port, "Home", PASSWORD)
        bodies.append(body)
        assert status == 200 and rig.setup.status() == Status("joining", "Home")
        rig.step()
        rig.step()
        rig.step()
        assert rig.setup.state == "hotspot"
        status, body = get_page(rig.servers[-1].port)
        bodies.append(body)
        assert "Couldn&#x27;t join Home" in body or "Couldn't join Home" in body
        rig.world.will_add("Home", N2)
        assert post_join(rig.servers[-1].port, "Home", PASSWORD)[0] == 200
        rig.step()
        rig.step()
        assert rig.setup.state == "online"
    assert [e.password for e in backup.load(rig.backup_path)] == [PASSWORD]
    for record in caplog.records:
        assert PASSWORD not in record.getMessage() and PASSWORD not in str(record.args)
        assert PASSWORD not in str(record.exc_info)
    out, err = capfd.readouterr()
    assert PASSWORD not in caplog.text and PASSWORD not in out and PASSWORD not in err
    for folder, _, names in os.walk(tmp_path):
        for name in names:
            if name != "wifi-backup.json":
                with open(os.path.join(folder, name), "rb") as f:
                    assert PASSWORD.encode() not in f.read()
    assert all(PASSWORD not in body for body in bodies)
    assert oct(os.stat(rig.backup_path).st_mode & 0o777) == "0o600"


def test_secrets__an_nmerror_from_the_adapter_carries_no_password(rig):
    rig.world.will_add("Home", N1, code=4)
    with pytest.raises(NmError) as caught:
        rig.setup._nm.add(Saved("Home", PASSWORD, False, "wpa-psk"))
    assert PASSWORD not in str(caught.value) and "connection" not in str(caught.value)


# --- the page and the machine together ---

def test_page__the_list_is_from_when_setup_began_and_a_retry_replaces_it(rig):
    rig.real_server = True
    rig.world.profile("Home")
    rig.world.scan_text = "Alpha:80:WPA2\n"
    rig.hotspot()
    status, body = get_page(rig.servers[-1].port)
    assert "Alpha" in body and "Scan again" not in body and "from when setup began" in body
    assert rig.events() == ["setup", "phone"]
    rig.world.scan_text = "Beta:70:WPA2\n"
    rig.world.connect_code = 10
    rig.tick(300.0)
    rig.tick(300.0)
    rig.step()
    rig.step()
    assert rig.setup.state == "hotspot"
    body = get_page(rig.servers[-1].port)[1]
    assert "Beta" in body and "Alpha" not in body


def test_page__the_stop_frees_the_port(rig):
    rig.real_server = True
    rig.hotspot("menu")
    port = rig.servers[-1].port
    rig.setup.leave()
    rig.step()
    rig.step()
    with pytest.raises(OSError):
        get_page(port)
