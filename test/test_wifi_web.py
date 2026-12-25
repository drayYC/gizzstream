"""The Wi-Fi setup phone page and its server, over a real socket on 127.0.0.1 with port 0 (never port 80)."""

import html
import http.client
import logging
import re
import socket
import threading
import time
from urllib.parse import urlencode

import pytest

from timemachine.ui.papermoon import letters, looks
from timemachine.wifi.web import layout, make_server
from timemachine.wifi.web.router import Request, Response, Router
from .wifi_fakes import FakeMachine

HOST = "127.0.0.1"
PASSWORD = "S3cret-pass!"
NETWORKS = (("Cafe", 80, "wpa-psk"), ("Library", 60, "none"), ("Home", 40, "sae"))
PROBES = (
    "/hotspot-detect.html",
    "/library/test/success.html",
    "/generate_204",
    "/gen_204",
    "/ncsi.txt",
    "/connecttest.txt",
)


@pytest.fixture
def served():
    """Builds a real server for a `FakeMachine`; every server it made is stopped after the test."""
    made = []

    def serve(machine=None, **machine_args):
        machine = machine or FakeMachine(NETWORKS, **machine_args)
        server = make_server(machine, HOST, 0)
        server.start()
        made.append(server)
        return machine, server

    yield serve
    for server in made:
        server.stop()


def ask(server, method, path, host=None, form=None, body=None, headers=None):
    """One request; returns (status, headers, body text). `form` is url-encoded for you."""
    headers = dict(headers or {})
    if form is not None:
        body = urlencode(form)
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    headers["Host"] = host if host is not None else f"{HOST}:{server.port}"
    conn = http.client.HTTPConnection(HOST, server.port, timeout=2)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read().decode("utf-8")
    finally:
        conn.close()


def post_join(server, host=None, **fields):
    return ask(server, "POST", "/join", host=host, form=fields)


def bound(server):
    return f"{HOST}:{server.port}"


# --- page: the list ---


def test_page__lists_the_networks_in_the_machine_order_with_lock_marks(served):
    machine, server = served()
    status, _, text = ask(server, "GET", "/")
    assert status == 200
    names = re.findall(r'name="ssid" value="([^"]*)"', text)
    assert names == ["Cafe", "Library", "Home"]
    rows = re.findall(r'<label class="row"><input type="radio".*?</label>', text)
    assert ['class="lock"' in row for row in rows] == [True, False, True]
    assert machine.seen_count == 1


def test_page__says_the_list_is_from_when_setup_began_and_has_no_scan_again(served):
    _, server = served()
    _, _, text = ask(server, "GET", "/")
    assert "Networks found when setup began" in text
    assert "scan again" not in text.lower()
    assert "rescan" not in text.lower()


def test_page__a_later_list_is_shown_as_the_machine_gives_it(served):
    machine, server = served()
    machine._networks = FakeMachine((("After retry", 70, "wpa-psk"),)).networks()
    _, _, text = ask(server, "GET", "/")
    assert re.findall(r'name="ssid" value="([^"]*)"', text) == ["After retry"]


def test_page__an_empty_list_says_so_and_keeps_the_typed_name_field(served):
    _, server = served(FakeMachine(()))
    _, _, text = ask(server, "GET", "/")
    assert "No networks were found" in text
    assert 'name="typed"' in text


def test_page__the_password_field_is_masked_limited_and_has_a_show_checkbox(served):
    _, server = served()
    _, _, text = ask(server, "GET", "/")
    assert re.search(r'<input type="password"[^>]*maxlength="63"', text)
    assert 'type="checkbox" id="show"' in text
    assert "<script>" in text and 'box.checked ? "text" : "password"' in text


def test_page__a_network_name_with_html_is_escaped(served):
    _, server = served(FakeMachine((("<script>alert(1)</script>", 50, "none"), ('a"b', 40, "none"))))
    _, _, text = ask(server, "GET", "/")
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert 'value="a&quot;b"' in text


# --- page: status line ---


def test_page__a_failed_join_says_couldnt_join_and_keeps_the_form(served):
    _, server = served(state="failed", network="Cafe")
    _, _, text = ask(server, "GET", "/")
    assert "Couldn&#x27;t join Cafe. Check the password." in text
    assert "<form" in text


def test_page__while_joining_the_form_is_gone(served):
    _, server = served(state="joining", network="Cafe")
    _, _, text = ask(server, "GET", "/")
    assert "The box is joining Cafe" in text
    assert "<form" not in text


# --- join ---


def test_join__a_listed_network_with_a_good_password_joins_once(served):
    machine, server = served()
    status, _, text = post_join(server, ssid="Cafe", password=PASSWORD)
    assert status == 200
    assert machine.joins == [("Cafe", PASSWORD, False)]
    assert "The box is joining Cafe. Your phone will leave this Wi-Fi. Look at the box's screen." in html.unescape(text)
    assert PASSWORD not in text


def test_join__a_second_join_while_joining_is_busy_and_does_not_reach_the_machine_twice(served):
    machine, server = served()
    post_join(server, ssid="Cafe", password=PASSWORD)
    status, _, text = post_join(server, ssid="Home", password=PASSWORD)
    assert status == 200
    assert "The box is already joining a network" in text
    assert PASSWORD not in text
    assert [j[0] for j in machine.joins] == ["Cafe", "Home"]  # the machine is asked and answers busy


@pytest.mark.parametrize("password", ["", "short", "x" * 7, "x" * 64, "bad\x00pass1"])
def test_join__a_password_outside_8_to_63_is_refused_on_the_page(served, password):
    machine, server = served()
    _, _, text = post_join(server, ssid="Cafe", password=password)
    assert "The password must be 8 to 63 characters" in text
    assert "<form" in text
    assert machine.joins == []


@pytest.mark.parametrize("password", ["x" * 8, "x" * 63])
def test_join__the_password_limits_are_accepted(served, password):
    machine, server = served()
    post_join(server, ssid="Cafe", password=password)
    assert machine.joins == [("Cafe", password, False)]


def test_join__an_open_network_needs_an_empty_password(served):
    machine, server = served()
    _, _, text = post_join(server, ssid="Library", password=PASSWORD)
    assert "This network has no password" in text
    assert PASSWORD not in text
    assert machine.joins == []
    post_join(server, ssid="Library", password="")
    assert machine.joins == [("Library", "", False)]


def test_join__a_typed_name_is_a_hidden_network_and_wins_over_the_list(served):
    machine, server = served()
    post_join(server, ssid="Cafe", typed="Secret net", password=PASSWORD)
    assert machine.joins == [("Secret net", PASSWORD, True)]


def test_join__a_typed_name_with_no_password_is_open_and_a_short_one_is_refused(served):
    machine, server = served()
    post_join(server, typed="Pop-up", password="")
    assert machine.joins == [("Pop-up", "", True)]
    _, _, text = post_join(server, typed="Other", password="short")
    assert "The password must be 8 to 63 characters" in text
    assert len(machine.joins) == 1


def test_join__a_name_not_in_the_list_is_joined_as_hidden(served):
    machine, server = served()
    post_join(server, ssid="Gone since", password=PASSWORD)
    assert machine.joins == [("Gone since", PASSWORD, True)]


def test_join__the_hidden_field_is_honoured_for_a_listed_name(served):
    machine, server = served()
    post_join(server, ssid="Cafe", password=PASSWORD, hidden="1")
    assert machine.joins == [("Cafe", PASSWORD, True)]


@pytest.mark.parametrize("fields", [{}, {"ssid": ""}, {"typed": "x" * 33}, {"ssid": "x" * 33}, {"ssid": "bad\nname"}])
def test_join__a_missing_or_invalid_name_is_refused_on_the_page(served, fields):
    machine, server = served()
    _, _, text = post_join(server, password=PASSWORD, **fields)
    assert "Pick a network from the list, or type its name" in text
    assert machine.joins == []


def test_join__a_name_of_32_utf8_bytes_is_accepted_and_33_is_not(served):
    machine, server = served()
    post_join(server, typed="é" * 16, password=PASSWORD)
    _, _, text = post_join(server, typed="é" * 16 + "a", password=PASSWORD)
    assert machine.joins == [("é" * 16, PASSWORD, True)]
    assert "Pick a network from the list" in text


def test_join__the_machine_refusing_the_join_shows_a_notice(served):
    _, server = served(answer="invalid")
    _, _, text = post_join(server, ssid="Cafe", password=PASSWORD)
    assert "can't join that network from this page" in text.replace("&#x27;", "'")
    assert PASSWORD not in text


def test_join__the_password_is_in_no_response_and_no_log(served, caplog, capfd):
    machine, server = served()
    caplog.set_level(logging.DEBUG)
    bodies = [
        post_join(server, ssid="Cafe", password=PASSWORD)[2],
        post_join(server, ssid="Library", password=PASSWORD)[2],
        post_join(server, typed="x" * 40, password=PASSWORD)[2],
        post_join(server, ssid="Home", password=PASSWORD)[2],
        ask(server, "GET", "/")[2],
    ]
    assert not any(PASSWORD in body for body in bodies)
    assert not any(PASSWORD in record.getMessage() or PASSWORD in str(record.args) for record in caplog.records)
    out, err = capfd.readouterr()
    assert PASSWORD not in caplog.text and PASSWORD not in out and PASSWORD not in err


def test_join__a_page_that_raises_answers_500_and_logs_only_the_error_type(served, caplog):
    class Broken(FakeMachine):
        def join(self, ssid, password, hidden):
            raise RuntimeError(f"boom {password}")

    _, server = served(Broken(NETWORKS))
    caplog.set_level(logging.DEBUG)
    status, _, text = post_join(server, ssid="Cafe", password=PASSWORD)
    assert status == 500 and text == ""
    assert "RuntimeError" in caplog.text
    assert PASSWORD not in caplog.text and "boom" not in caplog.text


# --- captive portal and host rules ---


def test_captive__an_unknown_path_or_host_redirects_to_the_bound_address(served):
    _, server = served()
    target = f"http://{bound(server)}/"
    for method, path, host in (
        ("GET", "/nope", None),
        ("GET", "/", "evil.example"),
        ("GET", "/anything/else", "captive.apple.com"),
        ("POST", "/hotspot-detect.html", None),
        ("GET", "/join", None),
    ):
        status, headers, _ = ask(server, method, path, host=host, form={} if method == "POST" else None)
        assert (status, headers["Location"]) == (302, target), (method, path, host)


def test_captive__the_probe_urls_answer_the_page_on_any_host(served):
    machine, server = served()
    for path in PROBES:
        for host in ("captive.apple.com", "connectivitycheck.gstatic.com", bound(server)):
            status, _, text = ask(server, "GET", path, host=host)
            assert status == 200 and "Wi-Fi setup" in text, (path, host)
    assert machine.seen_count == len(PROBES) * 3


def test_captive__a_probe_query_string_is_ignored_for_the_path(served):
    _, server = served()
    assert ask(server, "GET", "/generate_204?x=1", host="clients3.google.com")[0] == 200


def test_captive__the_root_on_the_bound_host_answers_with_or_without_the_port(served):
    _, server = served()
    assert ask(server, "GET", "/", host=HOST)[0] == 200
    assert ask(server, "GET", "/", host=bound(server))[0] == 200
    assert ask(server, "GET", "/", host=bound(server).upper())[0] == 200


def test_captive__the_form_action_is_the_bound_address_on_every_page_even_a_probe_on_a_foreign_host(served):
    _, server = served()
    expected = f'action="http://{bound(server)}/join"'
    for path, host in (("/", None), ("/hotspot-detect.html", "captive.apple.com"), ("/generate_204", "evil.example")):
        assert expected in ask(server, "GET", path, host=host)[2], (path, host)


def test_join_host__the_bound_host_with_or_without_the_port_is_accepted(served):
    machine, server = served()
    post_join(server, host=HOST, ssid="Cafe", password=PASSWORD)
    machine.state = "ready"
    post_join(server, host=bound(server), ssid="Home", password=PASSWORD)
    assert [j[0] for j in machine.joins] == ["Cafe", "Home"]


@pytest.mark.parametrize("host", ["evil.example", "evil.example:{port}", "", "127.0.0.2", "127.0.0.1.evil.example"])
def test_join_host__a_foreign_host_is_redirected_and_never_joins(served, host):
    machine, server = served()
    status, headers, text = post_join(server, host=host.format(port=server.port), ssid="Cafe", password=PASSWORD)
    assert status == 302
    assert headers["Location"] == f"http://{bound(server)}/"
    assert machine.joins == []
    assert PASSWORD not in text


def test_join_host__a_host_in_capitals_or_with_spaces_around_it_is_the_bound_host(served):
    machine, server = served()
    post_join(server, host=f"  {bound(server).upper()} ", ssid="Cafe", password=PASSWORD)
    assert [j[0] for j in machine.joins] == ["Cafe"]


def test_join_host__a_trailing_dot_is_not_the_bound_host_so_it_is_redirected_and_never_joins(served):
    machine, server = served()
    status, headers, _ = post_join(server, host=f"{HOST}.:{server.port}", ssid="Cafe", password=PASSWORD)
    assert status == 302 and headers["Location"] == f"http://{bound(server)}/"
    assert machine.joins == []


# --- request limits ---


def test_limits__a_body_over_4096_bytes_is_413_and_never_joins(served):
    machine, server = served()
    status, _, _ = ask(server, "POST", "/join", form={"ssid": "Cafe", "password": "x" * 5000})
    assert status == 413
    assert machine.joins == []


def test_limits__a_body_of_exactly_4096_bytes_is_read(served):
    machine, server = served()
    padding = "x" * (4096 - len(urlencode({"ssid": "Cafe", "password": PASSWORD, "pad": ""})))
    status, _, _ = ask(server, "POST", "/join", form={"ssid": "Cafe", "password": PASSWORD, "pad": padding})
    assert status == 200
    assert machine.joins == [("Cafe", PASSWORD, False)]


def test_limits__a_body_without_a_length_or_with_the_wrong_type_is_400(served):
    machine, server = served()
    assert ask(server, "POST", "/join")[0] == 400
    assert ask(server, "POST", "/join", body="ssid=Cafe", headers={"Content-Type": "text/plain"})[0] == 400
    assert machine.joins == []


def test_limits__a_stalled_client_does_not_keep_stop_from_joining_its_threads(served):
    _, server = served()
    stalled = socket.create_connection((HOST, server.port), timeout=2)
    stalled.sendall(f"POST /join HTTP/1.0\r\nHost: {bound(server)}\r\nContent-Length: 50\r\n"
                    "Content-Type: application/x-www-form-urlencoded\r\n\r\nssid=".encode())
    time.sleep(0.05)  # the request thread is now waiting for the rest of the body
    started = time.monotonic()
    server.stop()
    stalled.close()
    assert time.monotonic() - started < 1.0
    assert [t.name for t in threading.enumerate() if t.name.startswith("wifi-web")] == []


# --- server life ---


def test_server__binds_a_free_port_and_stop_frees_it_and_joins_the_thread(served):
    _, server = served()
    port = server.port
    assert port != 0
    assert any(t.name == "wifi-web" for t in threading.enumerate())
    server.stop()
    assert not any(t.name.startswith("wifi-web") for t in threading.enumerate())
    with socket.socket() as probe:
        probe.bind((HOST, port))  # the port is free again
    server.stop()  # a second stop is harmless


def test_server__a_bound_port_is_an_error_at_start(served):
    _, first = served()
    second = make_server(FakeMachine(NETWORKS), HOST, first.port)
    with pytest.raises(OSError):
        second.start()
    second.stop()


def test_server__response_headers_forbid_caching_and_the_body_length_matches(served):
    _, server = served()
    _, headers, text = ask(server, "GET", "/")
    assert headers["Cache-Control"] == "no-store"
    assert headers["Content-Type"] == "text/html; charset=utf-8"
    assert int(headers["Content-Length"]) == len(text.encode("utf-8"))


# --- the page document ---


def test_layout__the_colours_equal_the_screens_colours():
    canyon = looks.POOL["canyon"]
    screen = {"BLACK": canyon[6], "INK": tuple(int(v) for v in letters.INK), "MUTE": canyon[1], "FAINT": canyon[3],
              "OFF": canyon[5], "AMBER": letters.AMBER}
    for name, color in screen.items():
        assert getattr(layout, name) == color, name
    page = layout.page("t", "").decode()
    for name, color in screen.items():
        assert layout.hexcolor(color) in page, name


def test_layout__touch_targets_are_at_least_44_px():
    assert layout.STYLE.count("min-height:44px") >= 3
    heights = [int(h) for h in re.findall(r"min-height:(\d+)px", layout.STYLE)]
    assert heights and min(heights) >= 44


def test_layout__the_page_has_no_outside_address_and_its_urls_are_the_bound_address(served):
    _, server = served()
    for path, host in (("/", None), ("/hotspot-detect.html", "captive.apple.com")):
        text = ask(server, "GET", path, host=host)[2]
        assert "https://" not in text
        urls = re.findall(r"http://[^\"'\s<>]+", text)
        assert urls and all(url.startswith(f"http://{bound(server)}/") for url in urls)


def test_layout__the_title_is_escaped_and_the_document_is_utf8_bytes():
    document = layout.page("<b>", "<p>é</p>")
    assert isinstance(document, bytes)
    assert b"<title>&lt;b&gt;</title>" in document and "<p>é</p>".encode() in document


# --- router ---


def test_router__port_80_is_left_out_of_the_bound_address_and_matches_with_or_without_it():
    router = Router()
    router.add("GET", "/", lambda request, bound: Response(200, {}, bound.encode()))
    router.bind("10.42.0.1", 80)
    assert router.bound == "10.42.0.1"
    assert router.handle(Request("GET", "/", "10.42.0.1", {})).body == b"10.42.0.1"
    assert router.handle(Request("GET", "/", "10.42.0.1:80", {})).body == b"10.42.0.1"
    other = router.handle(Request("GET", "/", "example.com", {}))
    assert (other.status, other.headers["Location"]) == (302, "http://10.42.0.1/")


def test_router__another_port_is_part_of_the_bound_address():
    router = Router()
    router.bind("127.0.0.1", 8080)
    assert router.bound == "127.0.0.1:8080"
    assert router.redirect().headers["Location"] == "http://127.0.0.1:8080/"
