"""The nmcli adapter, the backup file and the QR text of the Wi-Fi setup. No real nmcli, network or sleep."""

import json
import logging
import os
import stat
import subprocess
from types import SimpleNamespace

import pytest
import segno

from timemachine.wifi import backup, nm, qr
from timemachine.wifi.nm import Network, NmError, Nmcli, Profile, Saved

from .wifi_fakes import FakeMachine, FakeNmcli

PASSWORD = "S3cret-pass!"
HOTSPOT_NEW = ["connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", "gizzstream-setup",
               "autoconnect", "no", "ssid", "TimeMachine-AB12", "802-11-wireless.mode", "ap",
               "802-11-wireless.band", "bg", "802-11-wireless.channel", "6", "ipv4.method", "shared",
               "ipv4.addresses", "10.42.0.1/24", "ipv6.method", "disabled"]
SHOW_HOTSPOT = ["-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", "gizzstream-setup"]
PROFILES = ["-t", "-f", "NAME,UUID,TYPE,FILENAME", "connection", "show"]
STATUS = ["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"]
SCAN = ["-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "yes"]
UUID = "0d8d4a3c-1111-4222-8333-444455556666"


# --- run_nmcli: how the real runner calls nmcli ---

def test_run__argv_list_no_shell_no_check_c_locale_and_a_timeout(monkeypatch):
    seen = {}

    def fake_run(argv, **kwargs):
        seen["argv"], seen["kwargs"] = argv, kwargs
        return SimpleNamespace(returncode=4, stdout="text")

    monkeypatch.setattr(nm.subprocess, "run", fake_run)
    assert nm.run_nmcli(["connection", "show"]) == (4, "text")
    assert seen["argv"] == ["nmcli", "connection", "show"]
    kwargs = seen["kwargs"]
    assert kwargs["timeout"] == 60 and kwargs["env"]["LC_ALL"] == "C"
    assert kwargs["capture_output"] and kwargs["text"]
    assert not kwargs.get("shell") and not kwargs.get("check")


def test_run__a_timeout_is_code_3(monkeypatch):
    def fake_run(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 60)

    monkeypatch.setattr(nm.subprocess, "run", fake_run)
    assert nm.run_nmcli(["connection", "up", "x"]) == (3, "")


def test_fields__colons_and_backslashes_are_unescaped_and_extra_colons_stay_in_the_last_field():
    assert nm.fields(r"A\:B:uuid:802-11-wireless:/run/x\:y.yaml", 4) == ["A:B", "uuid", "802-11-wireless", "/run/x:y.yaml"]
    assert nm.fields(r"back\\slash:rest", 2) == ["back\\slash", "rest"]
    assert nm.fields("a:b:c", 2) == ["a", "b:c"]


# --- profiles and health ---

def test_profiles__wifi_only_without_the_hotspot_with_escaped_names_and_good_files(tmp_path):
    keyfile = tmp_path / "This One.nmconnection"
    keyfile.write_text("[connection]")
    empty = tmp_path / "Empty.nmconnection"
    empty.write_text("")
    netplan = tmp_path / "netplan-A:B.nmconnection"
    netplan.write_text("[connection]")
    listing = "\n".join([
        f"This One:{UUID}:802-11-wireless:{keyfile}",
        f"Empty:u2:802-11-wireless:{empty}",
        r"A\:B:u3:802-11-wireless:" + str(netplan).replace(":", r"\:"),
        "Gone:u4:802-11-wireless:/no/such/file",
        "Blank:u8:802-11-wireless:",
        "gizzstream-setup:u5:802-11-wireless:/etc/x",
        "Wired connection 1:u6:802-3-ethernet:/run/NetworkManager/system-connections/w.nmconnection",
        "lo:u7:loopback:",
    ])
    fake = FakeNmcli().on(PROFILES, 0, listing)
    assert Nmcli(fake).wifi_profiles() == (
        Profile("This One", UUID, str(keyfile), True, False),
        Profile("Empty", "u2", str(empty), False, True),
        Profile("A:B", "u3", str(netplan), True, False),
        Profile("Gone", "u4", "/no/such/file", False, False),
        Profile("Blank", "u8", "", False, False),
    )


def test_profiles__a_run_filename_of_a_netplan_profile_is_listed():
    fake = FakeNmcli().on(PROFILES, 0, "Home:u1:802-11-wireless:/run/NetworkManager/system-connections/Home.nmconnection")
    stat_ = lambda path: SimpleNamespace(st_size=120)
    (profile,) = Nmcli(fake, stat=stat_).wifi_profiles()
    assert profile.filename.startswith("/run/") and profile.good


def test_profiles__a_failing_call_raises_nm_error_with_no_argv_in_the_text():
    fake = FakeNmcli().on(PROFILES, 8, "")
    with pytest.raises(NmError) as caught:
        Nmcli(fake).wifi_profiles()
    assert str(caught.value) == "profiles (code 8)"
    assert (caught.value.step, caught.value.code) == ("profiles", 8)


def test_active_wifi__the_profile_in_use_or_none():
    argv = PROFILES + ["--active"]
    fake = FakeNmcli().on(argv, 0, f"gizzstream-setup:u5:802-11-wireless:/x\nHome:{UUID}:802-11-wireless:/f\n")
    assert Nmcli(fake, stat=lambda p: SimpleNamespace(st_size=1)).active_wifi() == Profile("Home", UUID, "/f", True, False)
    fake = FakeNmcli().on(argv, 0, "Wired connection 1:u6:802-3-ethernet:/run/w\n")
    assert Nmcli(fake).active_wifi() is None


def test_empty_netplan__lists_only_the_zero_byte_yaml_files_by_name():
    sizes = {"/etc/netplan/90-NM-a.yaml": 0, "/etc/netplan/50-cloud.yaml": 300, "/etc/netplan/b.yaml": 0}

    def listdir(path):
        assert path == "/etc/netplan"
        return ["90-NM-a.yaml", "notes.txt", "50-cloud.yaml", "b.yaml"]

    adapter = Nmcli(FakeNmcli(), stat=lambda p: SimpleNamespace(st_size=sizes[p]), listdir=listdir)
    assert adapter.empty_netplan() == ("90-NM-a.yaml", "b.yaml")


def test_empty_netplan__no_folder_is_none_listed():
    def listdir(path):
        raise FileNotFoundError(path)

    assert Nmcli(FakeNmcli(), listdir=listdir).empty_netplan() == ()


# --- network address ---

def address_rig(listing, shown):
    fake = FakeNmcli().on(STATUS, 0, listing)
    for device, out in shown.items():
        fake.on(["-e", "no", "-g", "IP4.ADDRESS", "device", "show", device], 0, out)
    return fake


def test_address__the_hotspot_and_loopback_never_count_and_an_unconnected_device_neither():
    listing = "lo:loopback:connected (externally):lo\nwlan0:wifi:connected:gizzstream-setup\neth0:ethernet:unavailable:--\n"
    assert Nmcli(address_rig(listing, {})).network_address() == ""


def test_address__ethernet_counts_and_the_prefix_is_cut():
    listing = "wlan0:wifi:disconnected:--\neth0:ethernet:connected:Wired connection 1\n"
    fake = address_rig(listing, {"eth0": "192.168.1.20/24\n"})
    assert Nmcli(fake).network_address() == "192.168.1.20"


def test_address__a_wifi_address_is_found_by_default_and_the_first_of_several_is_taken():
    fake = address_rig("wlan0:wifi:connected:Home\n", {"wlan0": "192.168.0.9/24 | 10.0.0.2/8\n"})
    assert Nmcli(fake).network_address() == "192.168.0.9"


def test_address__types_filter_ethernet_only_ignores_a_second_wifi_device():
    listing = "wlan0:wifi:connected:Home\nwlan1:wifi:connected:Other\n"
    fake = address_rig(listing, {"wlan0": "192.168.0.9/24\n", "wlan1": "192.168.0.10/24\n"})
    assert Nmcli(fake).network_address(types=("ethernet",)) == ""
    assert Nmcli(fake).network_address(types=("wifi",)) == "192.168.0.9"


def test_address__skip_dev_leaves_that_device_out():
    listing = "wlan0:wifi:connected:Home\neth0:ethernet:connected:Wired\n"
    fake = address_rig(listing, {"wlan0": "192.168.0.9/24\n", "eth0": "10.0.0.5/24\n"})
    assert Nmcli(fake).network_address(skip_dev="wlan0") == "10.0.0.5"
    assert Nmcli(fake).network_address(types=("wifi",), skip_dev="wlan0") == ""


def test_address__a_connected_device_without_an_address_is_passed_over():
    listing = "eth0:ethernet:connected:Wired\nwlan0:wifi:connected:Home\n"
    fake = address_rig(listing, {"eth0": "", "wlan0": "192.168.0.9/24\n"})
    assert Nmcli(fake).network_address() == "192.168.0.9"


def test_address__a_failing_status_raises():
    with pytest.raises(NmError) as caught:
        Nmcli(FakeNmcli().on(STATUS, 8, "")).network_address()
    assert str(caught.value) == "device status (code 8)"


# --- secrets ---

SECRET_ARGV = ["-s", "-e", "no", "-g", "802-11-wireless.ssid,802-11-wireless-security.key-mgmt,"
               "802-11-wireless-security.psk,802-11-wireless.hidden", "connection", "show", UUID]


@pytest.mark.parametrize("out, expected", [
    (f"Home\nwpa-psk\n{PASSWORD}\nno\n", Saved("Home", PASSWORD, False, "wpa-psk")),
    (f"Home\nsae\n{PASSWORD}\nyes\n", Saved("Home", PASSWORD, True, "sae")),
    ("Cafe\n\n\nno\n", Saved("Cafe", None, False, "none")),
    ("Home\nwpa-psk\n\nno\n", None),                    # no stored password: cannot back up
    ("Home\nwpa-psk\n<hidden>\nno\n", None),
    ("Home\nwpa-eap\n\nno\n", None),
    ("\nwpa-psk\nabcdefgh\nno\n", None),
    ("Home\nwpa-psk\n", None),
])
def test_secrets__what_can_be_saved_and_what_cannot(out, expected):
    assert Nmcli(FakeNmcli().on(SECRET_ARGV, 0, out)).secrets(UUID) == expected


def test_secrets__a_failure_raises_without_the_password():
    fake = FakeNmcli().on(SECRET_ARGV, 4, f"Home\nwpa-psk\n{PASSWORD}\nno\n")
    with pytest.raises(NmError) as caught:
        Nmcli(fake).secrets(UUID)
    assert PASSWORD not in str(caught.value) and "nmcli" not in str(caught.value)


def test_ssid_of__reads_the_name_unescaped():
    argv = ["-e", "no", "-g", "802-11-wireless.ssid", "connection", "show", UUID]
    assert Nmcli(FakeNmcli().on(argv, 0, "My:Net\n")).ssid_of(UUID) == "My:Net"


# --- scan ---

def test_scan__dedupes_by_name_keeping_the_strongest_and_sorts_strongest_first():
    out = "\n".join(["Home:40:WPA2", "Cafe:80:--", r"My\:Net:60:WPA1 WPA2", "Home:70:WPA2", ":90:WPA2"])
    assert Nmcli(FakeNmcli().on(SCAN, 0, out)).scan() == (
        Network("Cafe", 80, "none"), Network("Home", 70, "wpa-psk"), Network("My:Net", 60, "wpa-psk"))


@pytest.mark.parametrize("security, expected", [
    ("--", "none"), ("", "none"), ("WPA2", "wpa-psk"), ("WPA1 WPA2", "wpa-psk"), ("WPA", "wpa-psk"),
    ("WPA2 WPA3", "wpa-psk"), ("WPA3", "sae"), ("WEP", None), ("WPA2 802.1X", None), ("802.1X", None),
])
def test_scan__security_mapping(security, expected):
    assert nm.scan_security(security) == expected


def test_scan__wep_and_enterprise_networks_are_dropped():
    out = "Old:50:WEP\nWork:60:WPA2 802.1X\nHome:40:WPA2\n"
    assert Nmcli(FakeNmcli().on(SCAN, 0, out)).scan() == (Network("Home", 40, "wpa-psk"),)


def test_scan__a_failed_scan_raises_so_the_caller_keeps_its_old_list():
    with pytest.raises(NmError) as caught:
        Nmcli(FakeNmcli().on(SCAN, 1, "")).scan()
    assert str(caught.value) == "scan (code 1)"


# --- add, up, connect, delete ---

def add_argv(*extra, name="Home"):
    return ["connection", "add", "type", "wifi", "ifname", "wlan0", "con-name", name, "ssid", name, *extra]


ADDED = "Connection 'Home' (" + UUID + ") successfully added.\n"


def test_add__wpa_argv_and_the_uuid_from_the_reply():
    argv = add_argv("wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", PASSWORD)
    fake = FakeNmcli().on(argv, 0, ADDED)
    assert Nmcli(fake).add(Saved("Home", PASSWORD, False, "wpa-psk")) == UUID
    assert fake.calls == [argv]


def test_add__sae_hidden_argv():
    argv = add_argv("wifi-sec.key-mgmt", "sae", "wifi-sec.psk", PASSWORD, "802-11-wireless.hidden", "yes")
    fake = FakeNmcli().on(argv, 0, ADDED)
    assert Nmcli(fake).add(Saved("Home", PASSWORD, True, "sae")) == UUID


def test_add__open_network_has_no_security_arguments():
    argv = add_argv(name="Cafe")
    fake = FakeNmcli().on(argv, 0, "Connection 'Cafe' (" + UUID + ") successfully added.\n")
    assert Nmcli(fake).add(Saved("Cafe", None, False, "none")) == UUID


def test_add__failure_text_and_log_never_carry_the_password(caplog):
    fake = FakeNmcli().on(add_argv("wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk", PASSWORD), 2, f"bad {PASSWORD}")
    with caplog.at_level(logging.DEBUG), pytest.raises(NmError) as caught:
        Nmcli(fake).add(Saved("Home", PASSWORD, False, "wpa-psk"))
    assert str(caught.value) == "add (code 2)"
    assert PASSWORD not in str(caught.value) and "wifi-sec" not in str(caught.value)
    assert PASSWORD not in caplog.text


def test_add__a_reply_without_a_uuid_is_an_error():
    fake = FakeNmcli().on(add_argv(name="Cafe"), 0, "something else\n")
    with pytest.raises(NmError):
        Nmcli(fake).add(Saved("Cafe", None, False, "none"))


def test_add__a_secured_network_without_a_password_runs_nothing():
    fake = FakeNmcli()
    with pytest.raises(NmError):
        Nmcli(fake).add(Saved("Home", None, False, "wpa-psk"))
    assert fake.calls == []


def test_up__waits_and_answers_by_exit_code_and_logs_step_and_code(caplog):
    argv = ["--wait", "30", "connection", "up", UUID]
    fake = FakeNmcli().sequence(argv, (0, ""), (4, f"Error: {PASSWORD}"))
    adapter = Nmcli(fake)
    with caplog.at_level(logging.DEBUG):
        assert adapter.up(UUID, 30) is True
        assert adapter.up(UUID, 30) is False
    assert "up failed (code 4)" in caplog.text and PASSWORD not in caplog.text


def test_connect_saved__and_delete_argv():
    fake = FakeNmcli().on(["--wait", "30", "device", "connect", "wlan0"], 0).on(["connection", "delete", UUID], 7)
    adapter = Nmcli(fake)
    assert adapter.connect_saved(30) is True
    assert adapter.delete(UUID) is False


# --- hotspot ---

def test_hotspot__name_is_the_last_four_mac_digits_upper_case():
    assert nm.hotspot_ssid("dc:a6:32:0b:ab:12") == "TimeMachine-AB12"
    mac_argv = ["-e", "no", "-g", "GENERAL.HWADDR", "device", "show", "wlan0"]
    assert Nmcli(FakeNmcli().on(mac_argv, 0, "DC:A6:32:0B:AB:12\n")).mac() == "DC:A6:32:0B:AB:12"


def test_hotspot__added_once_with_the_exact_argv_then_brought_up():
    fake = FakeNmcli().on(SHOW_HOTSPOT, 10).on(HOTSPOT_NEW, 0, "added").on(["connection", "up", "gizzstream-setup"], 0)
    Nmcli(fake).hotspot_up("TimeMachine-AB12")
    assert fake.calls == [SHOW_HOTSPOT, HOTSPOT_NEW, ["connection", "up", "gizzstream-setup"]]


def test_hotspot__kept_between_runs_when_the_name_matches_and_renamed_when_it_differs():
    up = ["connection", "up", "gizzstream-setup"]
    fake = FakeNmcli().on(SHOW_HOTSPOT, 0, "TimeMachine-AB12\n").on(up, 0)
    Nmcli(fake).hotspot_up("TimeMachine-AB12")
    assert fake.calls == [SHOW_HOTSPOT, up]
    modify = ["connection", "modify", "gizzstream-setup", "802-11-wireless.ssid", "TimeMachine-CD34"]
    fake = FakeNmcli().on(SHOW_HOTSPOT, 0, "TimeMachine-AB12\n").on(modify, 0).on(up, 0)
    Nmcli(fake).hotspot_up("TimeMachine-CD34")
    assert fake.calls == [SHOW_HOTSPOT, modify, up]


def test_hotspot__a_failed_up_raises_and_the_profile_is_never_deleted():
    up = ["connection", "up", "gizzstream-setup"]
    fake = FakeNmcli().on(SHOW_HOTSPOT, 0, "TimeMachine-AB12\n").on(up, 4)
    with pytest.raises(NmError) as caught:
        Nmcli(fake).hotspot_up("TimeMachine-AB12")
    assert str(caught.value) == "hotspot up (code 4)"
    assert not any("delete" in call for call in fake.calls)


def test_hotspot__a_failed_check_raises_before_anything_is_added():
    fake = FakeNmcli().on(SHOW_HOTSPOT, 8)
    with pytest.raises(NmError):
        Nmcli(fake).hotspot_up("TimeMachine-AB12")
    assert fake.calls == [SHOW_HOTSPOT]


def test_hotspot__down_is_fine_when_already_down_and_an_error_otherwise():
    down = ["connection", "down", "gizzstream-setup"]
    Nmcli(FakeNmcli().on(down, 0)).hotspot_down()
    Nmcli(FakeNmcli().on(down, 10)).hotspot_down()
    with pytest.raises(NmError) as caught:
        Nmcli(FakeNmcli().on(down, 5)).hotspot_down()
    assert str(caught.value) == "hotspot down (code 5)"


def test_hotspot__active_is_read_from_the_active_connections():
    argv = ["-e", "no", "-g", "NAME", "connection", "show", "--active"]
    assert Nmcli(FakeNmcli().on(argv, 0, "Home\ngizzstream-setup\n")).hotspot_active() is True
    assert Nmcli(FakeNmcli().on(argv, 0, "Home\n")).hotspot_active() is False


def test_fake_nmcli__raises_on_an_unscripted_argv_and_on_a_string():
    fake = FakeNmcli()
    with pytest.raises(NotImplementedError):
        fake(["connection", "show"])
    with pytest.raises(TypeError):
        fake("connection show")


# --- backup ---

def saved(ssid="Home", password=PASSWORD, hidden=False, security="wpa-psk"):
    return Saved(ssid, password, hidden, security)


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def test_backup__written_0600_in_a_0700_folder_made_for_it(tmp_path):
    path = str(tmp_path / "state" / "wifi-backup.json")
    assert backup.remember(path, saved(), 1700000000.7) is True
    assert mode_of(path) == 0o600 and mode_of(tmp_path / "state") == 0o700
    assert json.load(open(path)) == {"version": 1, "networks": [
        {"ssid": "Home", "password": PASSWORD, "hidden": False, "security": "wpa-psk", "joined": 1700000000}]}
    assert os.listdir(tmp_path / "state") == ["wifi-backup.json"]


def test_backup__the_write_goes_temp_in_the_same_folder_fsync_replace_then_folder_fsync(tmp_path, monkeypatch):
    order = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (order.append("fsync"), real_fsync(fd))[1])

    def replace(src, dst):
        order.append(("replace", os.path.dirname(src) == os.path.dirname(dst)))
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", replace)
    backup.write(str(tmp_path / "b.json"), (backup.Entry("Home", PASSWORD, False, "wpa-psk", 1),))
    assert order == ["fsync", ("replace", True), "fsync"]


def test_backup__a_failed_write_leaves_the_old_file_and_no_temp(tmp_path, monkeypatch):
    path = str(tmp_path / "b.json")
    backup.remember(path, saved(), 1)
    before = open(path).read()

    def broken(src, dst):
        raise OSError(28, "disk full")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        backup.remember(path, saved("Other"), 2)
    assert open(path).read() == before
    assert os.listdir(tmp_path) == ["b.json"]


def test_backup__newest_first_one_per_name_at_most_five(tmp_path):
    path = str(tmp_path / "b.json")
    for i, name in enumerate(["A", "B", "C", "D", "E", "F", "C"]):
        backup.remember(path, saved(name), 100 + i)
    entries = backup.load(path)
    assert [e.ssid for e in entries] == ["C", "F", "E", "D", "B"]
    assert entries[0].joined == 106


def test_backup__remember_writes_only_when_something_changed(tmp_path):
    path = str(tmp_path / "b.json")
    assert backup.remember(path, saved("A"), 1) is True
    assert backup.remember(path, saved("A"), 2) is False
    assert backup.load(path)[0].joined == 1
    assert backup.remember(path, saved("B"), 3) is True
    assert backup.remember(path, saved("A"), 4) is True          # not first any more: moved to the front
    assert backup.remember(path, saved("A", password="another-pass"), 5) is True   # same name, new password
    assert [(e.ssid, e.password) for e in backup.load(path)] == [("A", "another-pass"), ("B", PASSWORD)]


def test_backup__a_network_it_cannot_restore_is_not_written(tmp_path):
    path = str(tmp_path / "b.json")
    assert backup.remember(path, saved(password="short"), 1) is False
    assert backup.remember(path, saved("x" * 33), 1) is False
    assert not os.path.exists(path)


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"version": 2, "networks": []}',
                                     '{"version": 1, "networks": "x"}', '\xff'])
def test_backup__an_invalid_file_is_no_backup(tmp_path, content):
    path = tmp_path / "b.json"
    path.write_text(content, errors="surrogateescape")
    assert backup.load(str(path)) == ()


def test_backup__a_missing_file_is_no_backup_and_a_bad_file_is_replaced_by_the_next_write(tmp_path):
    path = tmp_path / "b.json"
    assert backup.load(str(path)) == ()
    path.write_text("garbage")
    assert backup.remember(str(path), saved(), 1) is True
    assert [e.ssid for e in backup.load(str(path))] == ["Home"]


def test_backup__invalid_entries_are_dropped_and_the_rest_kept(tmp_path):
    good = {"ssid": "Home", "password": PASSWORD, "hidden": False, "security": "wpa-psk", "joined": 5}
    bad = [
        {**good, "ssid": ""}, {**good, "ssid": "x" * 33}, {**good, "ssid": "a\nb"}, {**good, "security": "wep"},
        {**good, "password": "short"}, {**good, "password": None}, {**good, "hidden": "no"}, {**good, "joined": "5"},
        {**good, "joined": True}, {**good, "joined": -1}, {"ssid": "Cafe", "password": "x", "hidden": False,
                                                           "security": "none", "joined": 1}, "text", 7,
    ]
    open_ok = {"ssid": "Cafe", "password": None, "hidden": True, "security": "none", "joined": 4}
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"version": 1, "networks": bad + [good, dict(good), open_ok]}))
    assert backup.load(str(path)) == (backup.Entry("Home", PASSWORD, False, "wpa-psk", 5),
                                      backup.Entry("Cafe", None, True, "none", 4))


def test_backup__a_file_of_more_than_five_reads_five(tmp_path):
    items = [{"ssid": f"N{i}", "password": None, "hidden": False, "security": "none", "joined": i} for i in range(8)]
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"version": 1, "networks": items}))
    assert len(backup.load(str(path))) == 5


def test_backup__logs_carry_no_password(tmp_path, caplog):
    path = tmp_path / "b.json"
    path.write_text(f'{{"version": 1, "networks": [{{"password": "{PASSWORD}"}}]}} trailing')
    with caplog.at_level(logging.DEBUG):
        backup.load(str(path))
        backup.remember(str(path), saved(password="short" + PASSWORD * 3), 1)
    assert PASSWORD not in caplog.text


# --- QR text and matrix ---

@pytest.mark.parametrize("ssid, text", [
    ("TimeMachine-AB12", "WIFI:T:nopass;S:TimeMachine-AB12;;"),
    ('a;b,c:d"e\\f', 'WIFI:T:nopass;S:a\\;b\\,c\\:d\\"e\\\\f;;'),
])
def test_qr__join_text_escapes_the_special_characters(ssid, text):
    assert qr.join_text(ssid) == text


def test_qr__matrix_is_the_segno_code_as_rows_of_bytes_without_a_quiet_zone():
    text = qr.join_text("TimeMachine-AB12")
    rows = qr.matrix(text)
    reference = segno.make(text, micro=False, error="L", boost_error=False)
    assert rows == tuple(bytes(r) for r in reference.matrix)
    assert len(rows) == len(rows[0]) == 29          # version 3: this text is 34 bytes
    assert set(b for row in rows for b in row) == {0, 1}


def test_qr__the_same_text_always_gives_the_same_matrix():
    assert qr.matrix("WIFI:T:nopass;S:x;;") == qr.matrix("WIFI:T:nopass;S:x;;")


# --- the page fake ---

def test_fake_machine__one_join_then_busy_and_the_page_seam_methods():
    machine = FakeMachine(networks=[("Home", 70, "wpa-psk")])
    assert machine.networks() == (Network("Home", 70, "wpa-psk"),)
    assert machine.status() == ("ready", "")
    machine.seen()
    assert machine.seen_count == 1
    assert machine.join("Home", PASSWORD, False) == "ok"
    assert machine.status().state == "joining" and machine.status().network == "Home"
    assert machine.join("Home", PASSWORD, False) == "busy"
    assert len(machine.joins) == 2
    with pytest.raises(NotImplementedError):
        machine.rescan()
