"""The NetworkManager adapter: every nmcli call the Wi-Fi setup makes.

nmcli runs as an argv list, never through a shell and never with `check`, because a failed call's text carries the
whole argv and so the password. A failed step raises `NmError` with the step name and the exit code only.
"""

import logging
import os
import re
import subprocess
from collections import namedtuple

logger = logging.getLogger(__name__)

HOTSPOT = "gizzstream-setup"
WLAN = "wlan0"
NETPLAN = "/etc/netplan"
TIMEOUT_CODE = 3  # nmcli's own code for a timeout; a call that outlives `TIMEOUT` seconds reports it too
TIMEOUT = 60
NOT_FOUND = 10
WIFI_TYPE = "802-11-wireless"

Profile = namedtuple("Profile", "name uuid filename good empty")
Saved = namedtuple("Saved", "ssid password hidden security")
Network = namedtuple("Network", "ssid signal security")


class NmError(Exception):
    """A step that failed: its name and nmcli's exit code, never the argv or nmcli's text."""

    def __init__(self, step, code):
        super().__init__(f"{step} (code {code})")
        self.step = step
        self.code = code


def run_nmcli(argv):
    """Runs nmcli with `argv`; returns (exit code, stdout). A timeout is code 3."""
    try:
        done = subprocess.run(["nmcli", *argv], capture_output=True, text=True, timeout=TIMEOUT,
                              env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        return TIMEOUT_CODE, ""
    return done.returncode, done.stdout


def valid_ssid(ssid):
    """True for a name of 1 to 32 UTF-8 bytes without control characters."""
    if not isinstance(ssid, str) or any(ord(c) < 32 or ord(c) == 127 for c in ssid):
        return False
    try:
        return 1 <= len(ssid.encode("utf-8")) <= 32
    except UnicodeEncodeError:
        return False


def hotspot_ssid(mac):
    """The open network's name: TimeMachine- and the last four hex digits of the Wi-Fi MAC, upper case."""
    return "TimeMachine-" + mac.replace(":", "").strip()[-4:].upper()


def fields(line, count):
    """Splits one `nmcli -t` line into at most `count` fields on unescaped colons, undoing `\\:` and `\\\\`.

    Colons past the last field stay in it."""
    parts, current, i = [], [], 0
    while i < len(line):
        char = line[i]
        if char == "\\" and i + 1 < len(line):
            current.append(line[i + 1])
            i += 2
            continue
        if char == ":" and len(parts) < count - 1:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
        i += 1
    parts.append("".join(current))
    return parts


def scan_security(text):
    """`wpa-psk`, `sae` or `none` for a scan's SECURITY column; None for what this setup cannot join (WEP, 802.1X)."""
    words = text.split()
    if not words or words == ["--"]:
        return "none"
    if "WEP" in words or "802.1X" in words:
        return None
    if "WPA3" in words and "WPA2" not in words and "WPA1" not in words:
        return "sae"
    if any(w.startswith("WPA") for w in words):
        return "wpa-psk"
    return None


class Nmcli:
    """nmcli behind `run(argv) -> (code, stdout)`; `stat` and `listdir` are injected for the health check."""

    def __init__(self, run=run_nmcli, stat=os.stat, listdir=os.listdir):
        self._run = run
        self._stat = stat
        self._listdir = listdir

    def _out(self, step, argv):
        """Stdout of a call that must succeed."""
        code, out = self._run(argv)
        if code != 0:
            raise NmError(step, code)
        return out

    def _flag(self, step, argv):
        """True when the call exited 0; a failure is logged by step and code."""
        code, _ = self._run(argv)
        if code != 0:
            logger.warning("%s failed (code %s)", step, code)
        return code == 0

    def _profiles(self, step, argv):
        profiles = []
        for line in self._out(step, argv).splitlines():
            parts = fields(line, 4)
            if len(parts) != 4 or parts[2] != WIFI_TYPE or parts[0] == HOTSPOT:
                continue
            name, uuid, _, filename = parts
            size = self._size(filename)
            profiles.append(Profile(name, uuid, filename, bool(size), size == 0))
        return tuple(profiles)

    def _size(self, filename):
        """The file's size in bytes, or None when it cannot be read."""
        try:
            return self._stat(filename).st_size
        except OSError:
            return None

    def wifi_profiles(self):
        """Every saved Wi-Fi profile except the setup hotspot; `good` when its file exists and is not empty, `empty`
        only when it exists and is 0 bytes (a missing or unreadable file is neither)."""
        return self._profiles("profiles", ["-t", "-f", "NAME,UUID,TYPE,FILENAME", "connection", "show"])

    def active_wifi(self):
        """The Wi-Fi profile in use (not the hotspot), or None."""
        profiles = self._profiles("active profile",
                                  ["-t", "-f", "NAME,UUID,TYPE,FILENAME", "connection", "show", "--active"])
        return profiles[0] if profiles else None

    def empty_netplan(self):
        """Names of the 0-byte netplan files; they are reported, never deleted."""
        try:
            names = sorted(n for n in self._listdir(NETPLAN) if n.endswith(".yaml"))
        except OSError:
            return ()
        empty = []
        for name in names:
            try:
                if self._stat(os.path.join(NETPLAN, name)).st_size == 0:
                    empty.append(name)
            except OSError:
                continue
        return tuple(empty)

    def network_address(self, types=("wifi", "ethernet"), skip_dev=""):
        """The first IPv4 address of a connected device of one of `types` (not `skip_dev`, not the hotspot); "" if none."""
        listing = self._out("device status", ["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"])
        for line in listing.splitlines():
            parts = fields(line, 4)
            if len(parts) != 4:
                continue
            device, kind, state, connection = parts
            if kind not in types or device == skip_dev or state != "connected" or connection == HOTSPOT:
                continue
            code, out = self._run(["-e", "no", "-g", "IP4.ADDRESS", "device", "show", device])
            tokens = [t for t in re.split(r"[\s|]+", out) if t] if code == 0 else []
            if tokens:
                return tokens[0].split("/")[0]
        return ""

    def secrets(self, uuid):
        """The profile's Saved (name, password, hidden, security), or None when it cannot be saved again."""
        out = self._out("secrets", ["-s", "-e", "no", "-g",
                                    "802-11-wireless.ssid,802-11-wireless-security.key-mgmt,"
                                    "802-11-wireless-security.psk,802-11-wireless.hidden",
                                    "connection", "show", uuid])
        lines = out.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        if len(lines) != 4 or not valid_ssid(lines[0]):
            return None
        ssid, key_mgmt, psk, hidden = lines
        hidden = hidden.strip().lower() in ("yes", "true")
        if key_mgmt in ("", "--"):
            return Saved(ssid, None, hidden, "none")
        if key_mgmt in ("wpa-psk", "sae") and psk and psk != "<hidden>":
            return Saved(ssid, psk, hidden, key_mgmt)
        return None

    def ssid_of(self, uuid):
        """The network name of a profile."""
        return self._out("ssid", ["-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", uuid]).rstrip("\n")

    def scan(self):
        """Networks in range this setup can join: one per name (the strongest), strongest first."""
        out = self._out("scan", ["-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes"])
        best = {}
        for line in out.splitlines():
            parts = fields(line, 3)
            if len(parts) != 3 or not parts[0]:
                continue
            ssid, signal, security = parts[0], parts[1], scan_security(parts[2])
            if security is None or not signal.isdigit():
                continue
            if ssid not in best or int(signal) > best[ssid].signal:
                best[ssid] = Network(ssid, int(signal), security)
        return tuple(sorted(best.values(), key=lambda n: (-n.signal, n.ssid)))

    def mac(self):
        """The Wi-Fi device's hardware address."""
        return self._out("mac", ["-e", "no", "-g", "GENERAL.HWADDR", "device", "show", WLAN]).strip()

    def hotspot_up(self, ssid):
        """Makes sure the open hotspot profile exists with this name, then brings it up."""
        code, out = self._run(["-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", HOTSPOT])
        if code == NOT_FOUND:
            self._out("hotspot add", ["connection", "add", "type", "wifi", "ifname", WLAN, "con-name", HOTSPOT,
                                      "autoconnect", "no", "ssid", ssid, "802-11-wireless.mode", "ap",
                                      "802-11-wireless.band", "bg", "802-11-wireless.channel", "6",
                                      "ipv4.method", "shared", "ipv4.addresses", "10.42.0.1/24",
                                      "ipv6.method", "disabled"])
        elif code != 0:
            raise NmError("hotspot check", code)
        elif out.rstrip("\n") != ssid:
            self._out("hotspot rename", ["connection", "modify", HOTSPOT, "802-11-wireless.ssid", ssid])
        self._out("hotspot up", ["connection", "up", HOTSPOT])

    def hotspot_down(self):
        """Takes the hotspot down; already down is fine."""
        code, _ = self._run(["connection", "down", HOTSPOT])
        if code not in (0, NOT_FOUND):
            raise NmError("hotspot down", code)

    def hotspot_active(self):
        """True while the hotspot is an active connection."""
        out = self._out("hotspot state", ["-e", "no", "-g", "NAME", "connection", "show", "--active"])
        return HOTSPOT in out.splitlines()

    def add(self, saved):
        """Saves a profile for `saved` and returns its UUID."""
        argv = ["connection", "add", "type", "wifi", "ifname", WLAN, "con-name", saved.ssid, "ssid", saved.ssid]
        if saved.security != "none":
            if not saved.password:
                raise NmError("add", 2)
            argv += ["wifi-sec.key-mgmt", saved.security, "wifi-sec.psk", saved.password]
        if saved.hidden:
            argv += ["802-11-wireless.hidden", "yes"]
        found = re.search(r"\(([0-9a-fA-F-]{36})\)", self._out("add", argv))
        if not found:
            raise NmError("add", 1)
        return found.group(1)

    def up(self, uuid, wait):
        """Brings a profile up, waiting up to `wait` seconds; True when it came up."""
        return self._flag("up", ["--wait", str(wait), "connection", "up", uuid])

    def connect_saved(self, wait):
        """Lets NetworkManager pick the best saved network; True when one connected."""
        return self._flag("connect saved", ["--wait", str(wait), "device", "connect", WLAN])

    def delete(self, uuid):
        """Deletes a profile; True when it is gone."""
        return self._flag("delete", ["connection", "delete", uuid])
