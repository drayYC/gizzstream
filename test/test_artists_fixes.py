"""Tests of artists-fixes: one section per behaviour, each test named `test_r<n>_<detail>`.

The loader harness runs the real loader code on a thread against the real render thread, with a fake downloader
that waits like archive.org does. Nothing here reads the network or starts mpv.
"""
import copy
import hashlib
import json
import os
import sys
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest

from timemachine import Archivary as A
from timemachine import config
from timemachine.ui import anim, screens, viz
from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod

from .test_ui_render import GD, panel_matches, rig, tick

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "artists_fixes"
BEST_TAPE = Path(__file__).resolve().parent / "fixtures" / "best_tape"

# --- the freeze --------------------------------------------------------------------------------------------

RECORDS = 18_000  # a Dead-sized list
PAGES = 5  # pages of one band; each waits like a request does
PAGE_WAIT = 0.2  # seconds each page waits for archive.org
MAX_GAP = 0.5  # seconds between two pictures on the Mac, best of RUNS
RUNS = 3
TAIL = 0.4  # seconds of drawing after the loader returns, to see the render thread recover
COLLECTIONS = ("GratefulDead", "Osees")


def make_records(count=RECORDS):
    """Dead-shaped records, ordered by date from 1965 on, with the fields a scrape holds."""
    base = json.loads((BEST_TAPE / "gd1977-05-08.json").read_text(encoding="utf-8"))[0]
    records = []
    for i in range(count):
        rec = copy.deepcopy(base)
        year = 1965 + (i * 30) // count
        day = i % 28 + 1
        month = (i // 28) % 12 + 1
        rec["identifier"] = f"gd{year}-{month:02d}-{day:02d}.{i:06d}.sbd.flac16"
        rec["date"] = f"{year}-{month:02d}-{day:02d}T00:00:00Z"
        rec["addeddate"] = f"2011-01-{i % 28 + 1:02d}T02:26:08Z"
        rec["venue"] = f"Venue {i % 400}"
        rec["coverage"] = f"Town {i % 300}, NY"
        records.append(rec)
    return records


class SlowDownloader(A.IATapeDownloader):
    """Pages of one band, each after a wait, stored by the real `store_metadata`; the other bands hold one record."""

    def __init__(self, records, pages=PAGES, wait=PAGE_WAIT):
        super().__init__()
        self.records, self.pages, self.wait = records, pages, wait
        self.store_seconds = []  # how long each page took to store

    def get_all_tapes(self, iddir, min_addeddate=None, date_range=None, on_page=None, **kw):
        if not os.path.basename(iddir).startswith("GratefulDead"):
            own = copy.deepcopy(self.records[0])
            own["identifier"] = "osees-" + os.path.basename(iddir)
            own["collection"] = [COLLECTIONS[1]]
            return self.store_metadata(iddir, [own])
        size = -(-len(self.records) // self.pages)
        kept = 0
        for p in range(self.pages):
            time.sleep(self.wait)  # the request: no GIL held
            began = time.perf_counter()
            kept += self.store_metadata(iddir, self.records[p * size:(p + 1) * size])
            self.store_seconds.append(time.perf_counter() - began)
            if on_page:
                on_page(kept)
        return kept


def make_archive(tmp_path, records):
    """A GDArchive that has not loaded yet, over a folder per band under `tmp_path`."""
    archive = object.__new__(A.GDArchive)
    archive.idpath = [str(tmp_path / f"{name}_ids") for name in COLLECTIONS]
    archive.tapes, archive.dbpath = [], str(tmp_path / "db")
    archive.collection_list = list(COLLECTIONS)
    archive.set_data = A.GDSetBreaks(list(COLLECTIONS))
    archive.date_range = [1960, 2030]
    archive.downloader = SlowDownloader(records)
    return archive


def threaded_renderer(make_panel):
    """The real renderer on its own thread, drawing on the fake panel by the real clock. Returns (renderer, pushes)."""
    panel = make_panel()
    light = sys.modules["gpiozero"].PWMLED(19)
    disp = display_mod.Display(panel=panel, clock=time.monotonic, psychedelic_row=False, bgr=False, light=light)
    pushes = []
    real = disp.push

    def push(data, x, y, w, h):
        pushes.append(time.monotonic())
        return real(data, x, y, w, h)

    disp.push = push
    return render_mod.Renderer(disp, clock=time.monotonic), pushes


def largest_gap(stamps, end):
    marks = list(stamps) + [end]
    return max(b - a for a, b in zip(marks, marks[1:]))


def freeze_run(tmp_path, make_panel, records):
    """One load while the renderer runs: Boot, then Collecting as the loader reports. Returns (largest gap, seconds, store seconds)."""
    archive = make_archive(tmp_path, records)
    renderer, pushes = threaded_renderer(make_panel)
    renderer.start()
    try:
        renderer.post(anim.Boot())
        deadline = time.monotonic() + 5
        while not pushes and time.monotonic() < deadline:
            time.sleep(0.01)
        assert pushes, "the first picture never reached the panel"
        began = time.monotonic()
        loaded = threading.Thread(
            target=lambda: archive.load_archive(
                progress=lambda done, total, count: renderer.post(anim.Collecting(COLLECTIONS, done, count))),
            name="ui-loader")
        loaded.start()
        loaded.join(120)
        assert not loaded.is_alive(), "the loader did not finish"
        time.sleep(TAIL)
        end = time.monotonic()
    finally:
        renderer.stop()
    assert len(archive.tapes) >= RECORDS
    return largest_gap(pushes, end), end - began, archive.downloader.store_seconds


def best_of(tmp_path, make_panel, records, runs=RUNS):
    """The smallest of the largest gaps of `runs` loads, with every run's numbers."""
    results = []
    for n in range(runs):
        folder = tmp_path / f"run{n}"
        folder.mkdir()
        results.append(freeze_run(folder, make_panel, records))
    return min(r[0] for r in results), results


@pytest.fixture(scope="module")
def dead_records():
    return make_records()


@pytest.fixture(autouse=True)
def options(monkeypatch):
    monkeypatch.setattr(config, "optd", {"PLAY_LOSSLESS": False, "FAVORED_TAPER": []}, raising=False)


def test_r11_the_render_thread_is_not_stalled_by_a_load(tmp_path, make_panel, dead_records, capsys):
    began = time.monotonic()
    gap, results = best_of(tmp_path, make_panel, dead_records)
    took = time.monotonic() - began
    with capsys.disabled():
        print(f"\nfreeze: best of {RUNS} largest gaps {gap:.3f} s; runs "
              + ", ".join(f"{g:.3f} s ({s:.1f} s load, page stores " + "/".join(f"{x:.2f}" for x in st) + ")"
                          for g, s, st in results))
    assert gap <= MAX_GAP, f"the picture stood still for {gap:.3f} s"
    assert took < 30, f"{RUNS} runs took {took:.1f} s"


@pytest.fixture
def switch_interval():
    saved = sys.getswitchinterval()
    yield saved
    sys.setswitchinterval(saved)


def test_r11_overlapping_loads_share_the_short_interval_and_the_last_one_out_restores_it(switch_interval):
    from timemachine import Archivary

    sys.setswitchinterval(0.004)
    original = sys.getswitchinterval()
    steps = [threading.Event() for _ in range(4)]  # a in, b in, a out, b out
    seen = {}

    def use(enter, leave, name):
        with Archivary.short_holds():
            seen[name] = sys.getswitchinterval()
            steps[enter].set()
            assert steps[leave].wait(5)

    a = threading.Thread(target=use, args=(0, 2, "a"))
    b = threading.Thread(target=use, args=(1, 3, "b"))
    a.start()
    assert steps[0].wait(5)
    b.start()
    assert steps[1].wait(5)
    a_left = False
    steps[2].set()  # a leaves while b is still inside
    a.join(5)
    a_left = not a.is_alive()
    during = sys.getswitchinterval()
    steps[3].set()
    b.join(5)
    assert a_left and not b.is_alive()
    assert seen == {"a": Archivary.SWITCH_INTERVAL, "b": Archivary.SWITCH_INTERVAL}
    assert during == Archivary.SWITCH_INTERVAL
    assert sys.getswitchinterval() == original


# --- no ghost ----------------------------------------------------------------------------------------------

BANDS = ("GratefulDead", "Osees", "Phish")


def collecting_picture(request, angle):
    return screens.collecting(request.collections, request.done, angle, request.count)


def test_r12_collecting_does_not_crossfade():
    assert getattr(anim.Collecting, "crossfades", True) is False


def test_r12_a_fade_held_midway_leaves_no_blend_under_collecting(make_panel, fake_clock):
    # Scenario: the Boot is on the panel, a Spin crossfades in and the renderer is held after its first blend; Collecting
    # is posted then. The panel must show Collecting's own first picture, not a blend of what was there.
    #
    #   test        renderer        panel
    #    |--Boot------>|--picture----->|
    #    |--Spin------>|--blend 1/4--->|   (held: no step until the post)
    #    |--Collecting>|--picture----->|   must equal screens.collecting at angle 0
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Boot())
    g.r.step()
    fake_clock.advance(0.1)
    g.r.step()
    g.r.post(anim.Spin(GD))
    g.r.step()  # the first blend is on the panel and the fade is midway
    request = anim.Collecting(BANDS, 1, 40)
    g.r.post(request)
    g.r.step()  # its own first picture; a fade would draw a blend here instead
    panel_matches(g, collecting_picture(request, 0.0))


def test_r12_the_record_goes_on_turning_across_two_posts(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    first = anim.Collecting(BANDS, 0, 5)
    g.r.post(first)
    g.r.step()
    for _ in range(6):
        tick(g, fake_clock)
    turned = anim.STEP * 6
    second = anim.Collecting(BANDS, 0, 9)
    g.r.post(second)
    tick(g, fake_clock)
    angles = [turned + anim.STEP * k for k in range(0, 3)]
    assert any(np.array_equal(g.disp.shown, display_mod.pack565(viz.to_panel(collecting_picture(second, a))))
               for a in angles), "the record started again from angle 0"


# --- only the allowed pictures change ----------------------------------------------------------------------

REFERENCE = ROOT / "test" / "reference"
PINNED = json.loads((FIXTURES / "reference-sha256.json").read_text(encoding="utf-8"))
REDRAWN = {"ui/screens/S18-fetch-failed.png", "ui/screens/S03b-collecting-many.png", "ui/screens/S03c-collecting-many-start.png"}
REDRAWN |= {f"ui/screens/{n}.png" for n in (  # newer than the pin
    "S25a-playing-heart", "S25b-dial-heart", "S25c-dial-heart-tapes", "S25d-favorites", "S25e-favorites-status",
    "S25f-favorites-empty", "S25g-favorite-added", "S25h-favorite-remove")}
# the paper look's pictures, by name from the folder they were delivered in, so that no other one passes
DELIVERED = ROOT / "plans" / "paper-engine" / "design" / "reference"
REDRAWN |= {f"papermoon/{p.relative_to(DELIVERED).as_posix()}" for p in DELIVERED.rglob("*.png")}


def test_r14_the_pin_holds_the_73_base_pictures_without_s18():
    assert len(PINNED) == 73
    assert sum(k.startswith("ui/anim/") for k in PINNED) == 6
    assert sum(k.startswith("ui/screens/") for k in PINNED) == 67
    assert "ui/screens/S18-fetch-failed.png" not in PINNED
    assert "ui/screens/S03-collecting.png" in PINNED


@pytest.mark.parametrize("name", sorted(PINNED))
def test_r14_a_reference_picture_keeps_its_sha256(name):
    assert hashlib.sha256((REFERENCE / name).read_bytes()).hexdigest() == PINNED[name]


def test_r14_no_other_picture_appears():
    found = {str(p.relative_to(REFERENCE)) for p in REFERENCE.rglob("*.png")}
    assert found - set(PINNED) <= REDRAWN


# --- progress, loader side ---------------------------------------------------------------------------------


class SpyDownloader(SlowDownloader):
    """SlowDownloader that keeps the keywords of each call."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.kw = []

    def get_all_tapes(self, iddir, *a, **kw):
        self.kw.append((os.path.basename(iddir), dict(kw)))
        return super().get_all_tapes(iddir, *a, **kw)


def small_archive(tmp_path, count=40):
    archive = make_archive(tmp_path, make_records(count))
    archive.downloader = SpyDownloader(make_records(count), pages=2, wait=0)
    return archive


def test_r13_started_comes_before_each_band_and_each_page_counts(tmp_path):
    # Scenario: two bands. The first downloads in two pages (20 records each), the second holds one record that the
    # collection filter drops. Expected order: start 1, a post per page, done 1, start 2, done 2.
    archive = small_archive(tmp_path)
    calls = []
    archive.load_tapes(progress=lambda done, total, count: calls.append(("progress", done, total, count)),
                       started=lambda index, total, count, name: calls.append(("started", index, total, count, name)))
    assert calls == [
        ("started", 1, 2, 0, "GratefulDead"),
        ("progress", 0, 2, 20), ("progress", 0, 2, 40),
        ("progress", 1, 2, 40),
        ("started", 2, 2, 40, "Osees"),
        ("progress", 2, 2, 40),
    ]


def test_r13_the_waiting_load_asks_for_1000_records_a_page_and_the_others_for_10000(tmp_path):
    archive = small_archive(tmp_path)
    archive.load_tapes(progress=lambda *a: None)
    waiting = dict(archive.downloader.kw)
    assert waiting["GratefulDead_ids"]["page_size"] == 1000 and callable(waiting["GratefulDead_ids"]["on_page"])
    archive.downloader.kw.clear()
    archive.download_ids(archive.idpath[0], str(tmp_path / "GratefulDead_ids.refresh"))
    assert "page_size" not in archive.downloader.kw[0][1]  # the refresh keeps the downloader's own 10,000


def test_r13_a_load_with_no_progress_passes_no_paging(tmp_path):
    archive = small_archive(tmp_path)
    archive.load_tapes()
    assert archive.downloader.kw and all("page_size" not in kw and "on_page" not in kw for _, kw in archive.downloader.kw)


def test_r13_get_piece_asks_for_the_page_size_it_is_given(monkeypatch):
    asked = []

    class Reply:
        status_code, url = 200, "u"

    monkeypatch.setattr(A.requests, "get", lambda api, params=None, timeout=None: asked.append(params["count"]) or Reply())
    dl = A.IATapeDownloader()
    dl._get_piece("1960-01-01", "2026-12-31", collection="GratefulDead")
    dl._get_piece("1960-01-01", "2026-12-31", collection="GratefulDead", page_size=1000)
    assert asked == ["10000", "1000"]


def test_r13_pages_of_a_year_split_count_on_from_the_year_before(tmp_path, monkeypatch):
    seen = []
    dl = A.IATapeDownloader()
    sizes = iter([3, 4, 5])

    def one_year(self_iddir, *a, **kw):
        seen.append(kw["page_size"])
        n = next(sizes)
        kw["on_page"](n)
        return n

    monkeypatch.setattr(dl, "get_all_tapes", one_year, raising=False)
    # The split calls the method on self, which is the patched attribute; call the class's own for the outer call.
    counts = []
    A.IATapeDownloader.get_all_tapes(dl, str(tmp_path / "x_ids"), date_range=[1970, 1971, 1972], page_size=1000,
                                     on_page=counts.append)
    assert seen == [1000, 1000, 1000] and counts == [3, 7, 12]


class FakePhish:
    tapes = [object()] * 7
    tape_dates, dates = {}, []

    def get_tape_dates(self):
        return {}


def phish_run(monkeypatch, chosen):
    calls = []

    class FakeIA:
        dates = []

        def __init__(self, **kw):
            names = kw["collection_list"]
            for i, name in enumerate(names, 1):
                kw["started"](i, len(names), 100 * (i - 1), name)
                kw["progress"](i - 1, len(names), 100 * (i - 1) + 50)
                kw["progress"](i, len(names), 100 * i)

    monkeypatch.setattr(A.utils, "get_local_mode", lambda: 0)
    monkeypatch.setattr(A, "PhishinArchive", lambda **kw: calls.append(("phish built",)) or FakePhish())
    monkeypatch.setattr(A, "GDArchive", FakeIA)
    A.Archivary(collection_list=chosen, progress=lambda *a: calls.append(("progress",) + a),
                started=lambda *a: calls.append(("started",) + a))
    return calls


def test_r13_phish_is_band_1_of_26(monkeypatch):
    chosen = ["GratefulDead", "Phish"] + [f"Band{i}" for i in range(24)]
    calls = phish_run(monkeypatch, chosen)
    assert calls[:3] == [("started", 1, 26, 0, "Phish"), ("phish built",), ("progress", 1, 26, 7)]
    assert calls[3] == ("started", 2, 26, 7, "GratefulDead")  # the archive.org bands count on from Phish's one
    assert calls[4] == ("progress", 1, 26, 57)  # done 0 plus Phish; count plus Phish's tapes
    assert calls[-1][:3] == ("progress", 26, 26) and calls[-1][3] == 100 * 25 + 7


def test_r13_without_phish_the_numbers_pass_through(monkeypatch):
    calls = phish_run(monkeypatch, ["GratefulDead", "Osees"])
    assert calls[0] == ("started", 1, 2, 0, "GratefulDead") and ("phish built",) not in calls


def test_r13_the_pinned_three_argument_progress_still_works_with_no_started(monkeypatch):
    calls = []

    class FakeIA:
        dates = []

        def __init__(self, **kw):
            assert kw["started"] is None
            kw["progress"](1, 1, 2)

    monkeypatch.setattr(A.utils, "get_local_mode", lambda: 0)
    monkeypatch.setattr(A, "GDArchive", FakeIA)
    A.Archivary(collection_list=["GratefulDead"], progress=lambda *a: calls.append(a))
    assert calls == [(1, 1, 2)]


def test_r13_default_archive_turns_a_start_into_a_post_with_the_name(monkeypatch):
    from timemachine.ui import app as app_mod

    got = {}
    monkeypatch.setattr(A, "Archivary", lambda *a, **kw: got.update(kw))
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["GratefulDead"])
    monkeypatch.setattr(config, "RELOAD_COLLECTIONS", False, raising=False)
    posts = []
    app_mod.default_archive(lambda *a, **kw: posts.append((a, kw)))
    got["started"](3, 26, 120, "Osees")
    assert posts == [((2, 26, 120), {"loading": "Osees"})]


def test_r13_the_loader_thread_posts_the_load_order_with_each_message(tmp_path):
    from .test_ui_app import make_app
    from .ui_fakes import RecordingRenderer

    posted = []

    def load(progress):
        progress(0, 3, 0, loading="Phish")
        progress(0, 3, 4)
        progress(1, 3, 9, loading="GratefulDead")
        progress(1, 3, 12, loading="GratefulDead")
        raise RuntimeError("stop here")

    app = make_app(RecordingRenderer(), time.monotonic, load_archive=load)
    app._die = lambda *a: None  # the load ends here: nothing to start
    app._wait_boot_ip = lambda: "10.0.0.2"
    app._load()
    while not app.inbox.empty():
        posted.append(app.inbox.get())
    assert [m for m in posted if m[0] == "collecting"] == [
        ("collecting", 0, 0, ("Phish",)), ("collecting", 0, 4, ("Phish",)),
        ("collecting", 1, 9, ("Phish", "GratefulDead")), ("collecting", 1, 12, ("Phish", "GratefulDead"))]


def test_r13_the_controller_posts_collecting_with_the_order_and_the_screen_names_the_band_from_it():
    from .test_ui_app import FlowRig

    rig = FlowRig()
    rig.ctl.on_ip("192.168.1.9")
    rig.ctl.on_collecting(("GratefulDead", "Osees", "Phish"), 0, 5, ["Phish", "GratefulDead"])
    assert rig.last == anim.Collecting(("GratefulDead", "Osees", "Phish"), 0, 5, ("Phish", "GratefulDead"))


@pytest.mark.parametrize("done, order, names", [
    (0, ("Phish",), ("Phish", "Osees", "Phish")),  # order[0] names band 0
    (1, ("Phish", "GratefulDead"), ("Phish", "GratefulDead", "Phish")),  # order[1] names band 1
    (1, ("Phish",), ("Phish", "Osees", "Phish")),  # order is shorter than done: band 1 falls back to collections[1]
])
def test_r13_the_screen_names_each_band_from_the_order_else_from_the_collections(done, order, names):
    collections = ("GratefulDead", "Osees", "Phish")
    named = screens.collecting(collections, done, 0.0, 5, order)
    assert np.array_equal(np.asarray(named), np.asarray(screens.collecting(names, done, 0.0, 5)))
    assert not np.array_equal(np.asarray(named), np.asarray(screens.collecting(collections, done, 0.0, 5)))


# --- the Collecting walk, the window and the pushed box ----------------------------------------------------

MANY = tuple(f"Band{i:02d}" for i in range(26))
WHOLE_PANEL = (0, 0, 160, 128)


def walk_of(g):
    return g.r._shared[anim.COLLECTING]["shown"]


def run_and_note(g, fake_clock, seconds):
    """Tick 0.05 s at a time; (time, shown) at each tick."""
    seen = []
    for _ in range(round(seconds / 0.05)):
        tick(g, fake_clock)
        seen.append((round(fake_clock(), 3), walk_of(g)))
    return seen


def test_r13_three_bands_done_in_one_call_step_one_at_a_time_0_15_s_apart_and_never_ahead(make_panel, fake_clock):
    # Scenario: the loader reports band 0, then bands 1-3 at once (one post). The record on show walks 0 -> 3, one band
    # every 0.15 s, and stops at 3.
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Collecting(MANY, 0, 10))
    g.r.step()
    g.r.post(anim.Collecting(MANY, 3, 400))
    seen = run_and_note(g, fake_clock, 1.0)
    shown = [s for _, s in seen]
    assert shown[0] == 1 and max(shown) == 3 and shown[-1] == 3
    assert all(b - a in (0, 1) for a, b in zip(shown, shown[1:])) and shown.index(1) < shown.index(2) < shown.index(3)
    at = {s: t for t, s in reversed(seen)}  # the first tick of each value
    assert at[2] - at[1] >= 0.15 - 1e-6 and at[3] - at[2] >= 0.15 - 1e-6
    assert at[2] - at[1] <= 0.20 + 1e-6 and at[3] - at[2] <= 0.20 + 1e-6


def test_r13_the_walk_never_passes_the_post(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Collecting(MANY, 5, 10))
    g.r.step()
    assert walk_of(g) == 5  # the first picture is the band the post names
    g.r.post(anim.Collecting(MANY, 2, 10))  # a post that goes back is shown as it is
    tick(g, fake_clock)
    assert walk_of(g) == 2
    run_and_note(g, fake_clock, 0.6)
    assert walk_of(g) == 2


def test_r13_the_count_is_the_posted_one_while_the_walk_is_behind(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Collecting(MANY, 0, 1))
    g.r.step()
    g.r.post(anim.Collecting(MANY, 4, 98765))
    tick(g, fake_clock)
    assert walk_of(g) == 1
    panel_matches_any_angle(g, MANY, 1, 98765)


def panel_matches_any_angle(g, collections, s, count):
    want = [display_mod.pack565(viz.to_panel(screens.collecting(collections, s, a * anim.STEP, count)))
            for a in range(anim.TURN)]
    assert any(np.array_equal(g.disp.shown, w) for w in want), "the panel is not the screen of this band and count"


def test_r13_the_dial_opening_drops_the_steps_not_yet_shown(make_panel, fake_clock):
    # The loader is done at band 25 and the Dial opens: the walk is at 1 and stays there; nothing of it is drawn after.
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Collecting(MANY, 0, 1))
    g.r.step()
    g.r.post(anim.Collecting(MANY, 25, 5000))
    tick(g, fake_clock)
    assert walk_of(g) == 1
    g.r.post(anim.Spin(GD))
    tick(g, fake_clock)
    run_and_note(g, fake_clock, 0.8)
    assert walk_of(g) == 1
    assert g.r._request == anim.Spin(GD)
    g.r.post(anim.Collecting(MANY, 7, 5))  # a Collecting after the Dial starts a new walk at the band it names
    tick(g, fake_clock)
    assert walk_of(g) == 7


def test_r13_only_the_turning_record_is_pushed_between_steps_and_the_whole_panel_when_anything_else_changes(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Collecting(MANY, 12, 500))
    g.r.step()
    assert g.pushes == [WHOLE_PANEL]
    box = (3 + 3 * 19, 103, 22, 22)  # slot 3 of the window 9..15
    for _ in range(4):
        del g.pushes[:]
        tick(g, fake_clock)
        assert g.pushes == [box]
    del g.pushes[:]
    g.r.post(anim.Collecting(MANY, 12, 501))  # the count changes: the first frame of the post is a diff of rows
    tick(g, fake_clock)
    panel_matches_any_angle(g, MANY, 12, 501)
    del g.pushes[:]
    tick(g, fake_clock)
    assert g.pushes == [box]
    g.r.post(anim.Collecting(MANY, 14, 501))  # its first frame steps to 13 and is a diff of rows, whatever the frame says
    tick(g, fake_clock)
    assert walk_of(g) == 13
    panel_matches_any_angle(g, MANY, 13, 501)
    stepped = []
    for _ in range(8):  # the step to 14 is the renderer's own: the window moves, so the whole panel goes out
        del g.pushes[:]
        tick(g, fake_clock)
        stepped.append(list(g.pushes))
        if walk_of(g) == 14:
            break
    assert stepped[-1] == [WHOLE_PANEL] and walk_of(g) == 14
    assert all(p == [(3 + 3 * 19, 103, 22, 22)] for p in stepped[:-1])
    panel_matches_any_angle(g, MANY, 14, 501)


def test_r13_a_blend_under_two_unread_posts_leaves_no_ghost(make_panel, fake_clock):
    # Scenario: a Spin crossfades in and is held after its second blend; two Collecting posts arrive before the next
    # round, and the slot keeps only the newest. Its own first picture is on the panel, not a blend.
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Boot())
    g.r.step()
    fake_clock.advance(0.1)
    g.r.step()
    g.r.post(anim.Spin(GD))
    g.r.step()
    tick(g, fake_clock)
    g.r.post(anim.Collecting(MANY, 1, 10))
    newest = anim.Collecting(MANY, 2, 20)
    g.r.post(newest)
    g.r.step()
    panel_matches(g, screens.collecting(MANY, 2, 0.0, 20))
    assert g.r._fade is None


# --- the Year knob steps over show-years --------------------------------------------------------------------

import datetime  # noqa: E402

from timemachine.ui import adapters  # noqa: E402

from .ui_fakes import MenuRig  # noqa: E402

OSEES_DATES = ("2009-03-05", "2010-06-10", "2013-04-12", "2022-01-15", "2022-01-25", "2022-08-20", "2023-05-05",
               "2024-05-05", "2025-05-05", "2026-02-02")
OSEES_YEARS = (2009, 2010, 2013, 2022, 2023, 2024, 2025, 2026)


def snapshot_of(dates, band="Osees"):
    """The snapshot of one band; `years` are the years that have a show, as `Snapshot.of` fills them."""
    return adapters.Snapshot(tuple(dates), {d: (band,) for d in dates}, {d: 1 for d in dates},
                             tuple(sorted({int(d[:4]) for d in dates})))


def osees_model(start="2009-03-05", dates=OSEES_DATES):
    model = adapters.DateModel(snapshot_of(dates))
    model.set_date(datetime.date.fromisoformat(start))
    return model


def years_visited(model, direction, turns):
    seen = []
    for _ in range(turns):
        model.turn("y", direction)
        seen.append(model.date.year)
    return seen


def test_r1_forward_visits_each_show_year_and_then_stays():
    model = osees_model()
    assert years_visited(model, 1, 10) == [2010, 2013, 2022, 2023, 2024, 2025, 2026, 2026, 2026, 2026]
    assert model.date == datetime.date(2026, 2, 2)


def test_r1_back_visits_each_show_year_and_then_stays():
    model = osees_model("2026-02-02")
    assert years_visited(model, -1, 9) == [2025, 2024, 2023, 2022, 2013, 2010, 2009, 2009, 2009]
    assert model.date == datetime.date(2009, 3, 5)


def test_r1_three_detents_from_2010_land_on_2023_and_nine_from_2013_stop_at_2026():
    model = osees_model("2010-06-10")
    model.turn("y", 3)
    assert model.date.year == 2023
    model = osees_model("2013-04-12")
    model.turn("y", 9)
    assert model.date.year == 2026
    model.turn("y", -20)
    assert model.date.year == 2009


def test_r1_from_an_empty_year_the_next_show_year_is_one_step():
    model = osees_model("2015-04-01")
    model.turn("y", 1)
    assert model.date.year == 2022
    model = osees_model("2015-04-01")
    model.turn("y", -1)
    assert model.date.year == 2013
    model = osees_model("2015-04-01")
    model.turn("y", 2)
    assert model.date.year == 2023


def test_r1_at_the_ends_the_date_and_the_show_are_kept():
    two = ("Osees", "Gizz")
    snap = adapters.Snapshot(("2009-03-05", "2026-02-02"), {"2009-03-05": ("Osees",), "2026-02-02": two},
                             {"2009-03-05": 1, "2026-02-02": 2}, (2009, 2026))
    model = adapters.DateModel(snap)
    model.set_date(datetime.date(2026, 2, 2), 1)
    model.turn("y", 1)
    assert (model.date, model.shownum) == (datetime.date(2026, 2, 2), 1)  # not reset to the first band
    model.turn("y", -1)
    assert (model.date, model.shownum) == (datetime.date(2009, 3, 5), 0)
    model.turn("y", -1)
    assert (model.date, model.shownum) == (datetime.date(2009, 3, 5), 0)


def test_r1_a_year_with_two_shows_lands_on_the_first_at_or_after_the_month_else_the_last():
    for start, expected in (("2013-01-12", "2022-01-15"), ("2013-04-12", "2022-08-20"), ("2013-12-31", "2022-08-20"),
                            ("2013-06-01", "2022-08-20")):
        model = osees_model(start)
        model.turn("y", 1)
        assert model.fmtdate() == expected, start


def test_r1_all_bands_move_over_the_union_of_years():
    dates = {"2009-03-05": ("Osees",), "2011-04-01": ("Gizz",), "2013-04-12": ("Osees", "Gizz")}
    model = adapters.DateModel(adapters.Snapshot(tuple(dates), dates, {d: len(a) for d, a in dates.items()},
                                                 (2009, 2011, 2013)))
    model.set_date(datetime.date(2009, 3, 5))
    assert years_visited(model, 1, 3) == [2011, 2013, 2013]


def test_r1_the_day_and_month_knobs_are_as_before():
    model = osees_model("2022-01-15")
    model.turn("d", 1)
    assert model.fmtdate() == "2022-01-25"  # the next show of the month
    model.turn("d", 1)
    assert model.fmtdate() == "2022-01-25"  # none left: stays
    model.turn("m", 1)
    assert model.fmtdate() == "2022-08-20"
    model.turn("m", -1)
    assert model.fmtdate() == "2022-01-25"


def test_r1_back_from_an_empty_year_counts_the_next_show_year_before_it_as_one_step():
    for steps, year in ((-1, 2013), (-2, 2010), (-3, 2009), (-9, 2009)):
        model = osees_model("2015-04-01")
        model.turn("y", steps)
        assert model.date.year == year, steps


def test_r1_turning_back_into_a_year_with_two_shows_lands_on_the_first_at_or_after_the_month_else_the_last():
    for start, expected in (("2023-01-01", "2022-01-15"), ("2023-02-01", "2022-08-20"), ("2023-12-01", "2022-08-20")):
        model = osees_model(start)
        model.turn("y", -1)
        assert model.fmtdate() == expected, start
    model = osees_model("2023-05-05")
    model.turn("y", -1)
    assert model.shownum == 0


# --- the footer, name and dots on an empty date with one band -------------------------------------------------

DOT_Y = 95  # the middle of a day dot
DAY_25_X = 3 + 24 * 5 + 1


def osees_rig(dates=OSEES_DATES, bands=("Osees",), saved=datetime.date(2022, 1, 15)):
    """A Controller on a snapshot of `bands`; the lookup answers as `App.lookup` does: nothing for an empty date."""
    snap = snapshot_of(dates, bands[0])
    if len(bands) > 1:
        artists = {d: tuple(bands) if d == dates[0] else (bands[0],) for d in dates}
        snap = adapters.Snapshot(tuple(dates), artists, {d: len(a) for d, a in artists.items()},
                                 snap.years)
    rig = MenuRig()
    rig.ctl.lookup = lambda iso, shownum: ((snap.artists[iso][shownum % len(snap.artists[iso])], "A venue")
                                           if iso in snap.artists else ("", ""))
    rig.dial(saved=saved, snapshot=snap)
    return rig


def dial_picture(rig):
    request = rig.last
    assert request.name == "Dial"
    return screens.dial(request.show, request.show_days, request.year_counts, hot=request.hot, **request.options)


def test_r2_an_empty_date_of_one_band_keeps_the_footer_name_and_dots_of_that_band():
    rig = osees_rig()
    on_show = dial_picture(rig)
    rig.ctl.model.set_date(datetime.date(2022, 1, 20))  # no show on this day
    rig.ctl._post_dial(settled=True)
    assert rig.last.show.collection == "Osees"
    on_empty = dial_picture(rig)
    crop = lambda im, box: im.crop(box).tobytes()  # noqa: E731
    assert crop(on_show, (0, 100, 160, 128)) == crop(on_empty, (0, 100, 160, 128))  # the year bars
    assert crop(on_show, (0, 0, 80, 12)) == crop(on_empty, (0, 0, 80, 12))  # the band name
    accent = screens.band("Osees")[1]
    assert on_show.getpixel((DAY_25_X, DOT_Y)) == on_empty.getpixel((DAY_25_X, DOT_Y)) == accent
    assert accent != screens.band("")[1]


@pytest.mark.parametrize("bands", [("Osees", "Gizz")])
def test_r2_with_two_bands_an_empty_date_keeps_no_band(bands):
    rig = osees_rig(bands=bands)
    rig.ctl.model.set_date(datetime.date(2022, 1, 20))
    rig.ctl._post_dial(settled=True)
    assert rig.last.show.collection == ""


def test_r2_all_bands_with_several_bands_draws_an_empty_date_with_no_band():
    rig = osees_rig(bands=("Osees", "Gizz", "Phish"))
    rig.ctl.model.set_date(datetime.date(2022, 1, 20))
    rig.ctl._post_dial(settled=True)
    assert rig.last.show.collection == ""
    picture = dial_picture(rig)
    assert picture.getpixel((DAY_25_X, DOT_Y)) == screens.band("")[1]


# --- Couldn't play, the route side -------------------------------------------------------------------------

from PIL import Image, ImageDraw  # noqa: E402

from timemachine.ui import text as ui_text  # noqa: E402

from .test_ui_app import HoldRig, nt_shows  # noqa: E402

CANT_PLAY_HINT = "SELECT tries again \u00b7 STOP goes back"
FAILED = "1971-06-01"


def failed_rig(playing=False):
    """A rig on Couldn't play for FAILED; with `playing`, a show started earlier still plays under it."""
    rig = HoldRig().dial()
    if playing:
        rig.start_show("1969-03-05")
        rig.turn("year")  # a knob opens the Dial; the show goes on
    rig.go_to(FAILED)
    rig.press("select")
    rig.ctl.take_commands()
    rig.ctl.on_player_error()
    rig.ctl.call_done("play")  # the player's failed play has returned: nothing of it is left to stop
    assert rig.ctl.state == "cantplay"
    return rig


def test_r9_the_hint_says_how_to_leave_and_the_sample_shows_the_same_text():
    from . import ui_samples

    rig = failed_rig()
    assert nt_shows(rig, ("COULDN'T PLAY", "JUN 1, 1971", CANT_PLAY_HINT))
    sample = ui_samples.SCREENS["S18-fetch-failed"]()
    assert sample.tobytes() == screens.notice("Couldn't play", "This show didn't load", CANT_PLAY_HINT).tobytes()


def test_r9_the_hint_wraps_to_at_most_two_lines_and_the_middle_dot_has_a_glyph():
    draw = ImageDraw.Draw(Image.new("RGB", (160, 128)))
    font = screens.TEXT(12, "Medium")
    lines = ui_text.wrap(draw, CANT_PLAY_HINT, font, 150, 2)
    assert len(lines) == 2 and " ".join(lines) == CANT_PLAY_HINT  # whole, no ellipsis

    def ink(char):
        im = Image.new("L", (20, 20))
        ImageDraw.Draw(im).text((4, 4), char, font=font, fill=255)
        return im.getbbox()

    box = ink("\u00b7")
    assert box is not None  # a drawn dot; this font draws nothing for a character it lacks
    assert box[2] - box[0] <= 4 and box[3] - box[1] <= 4  # small: 3 by 2 px here, a letter is 7 by 7


def test_r9_stop_goes_to_the_dial_on_the_failed_date_and_clears_the_load():
    rig = failed_rig()
    rig.go_to("1969-03-05")  # the model has moved on; Stop brings back the failed date
    rig.press("stop")
    assert rig.ctl.state == "dial" and rig.ctl.loading is None
    assert rig.ctl.model.fmtdate() == FAILED
    assert isinstance(rig.last, anim.Dial)
    assert [c for c in rig.ctl.take_commands() if c[0] in ("play", "stop")] == []


def test_r9_stop_with_a_show_already_playing_leaves_it_playing():
    rig = failed_rig(playing=True)
    rig.press("stop")
    commands = rig.ctl.take_commands()
    assert rig.ctl.state == "dial" and rig.ctl.model.fmtdate() == FAILED
    assert rig.ctl.play_state == "play" and rig.ctl.tape is not None
    assert not any(c[0] in ("play", "stop") for c in commands)


def test_r9_month_opens_the_menu_with_origin_dial_on_the_failed_date():
    rig = failed_rig()
    rig.go_to("1969-03-05")
    rig.press("month")
    assert rig.ctl.state == "menu" and rig.ctl.menus.origin == "dial" and rig.ctl.loading is None
    assert rig.ctl.model.fmtdate() == FAILED
    assert [c for c in rig.ctl.take_commands() if c[0] in ("play", "stop")] == []


def test_r9_stop_and_month_with_no_load_keep_the_models_date():
    for control, state in (("stop", "dial"), ("month", "menu")):
        rig = failed_rig()
        rig.ctl.loading = None
        rig.go_to("1970-02-02")
        rig.press(control)
        assert rig.ctl.state == state and rig.ctl.model.fmtdate() == "1970-02-02", control


@pytest.mark.parametrize("knob", ["day", "month", "year"])
@pytest.mark.parametrize("direction", [1, -1])
def test_r9_any_date_knob_turn_leaves_to_the_dial_and_nothing_loads(knob, direction):
    rig = failed_rig()
    rig.turn(knob, direction)
    assert rig.ctl.state == "dial" and isinstance(rig.last, anim.Dial)
    assert [c for c in rig.ctl.take_commands() if c[0] in ("play", "stop")] == []


def test_r9_select_retries_a_knob_leaves_and_the_other_buttons_stay_dead():
    rig = failed_rig()
    posted = len(rig.renderer.posts)
    for control in ("play_pause", "ffwd", "rewind", "day", "year"):
        rig.press(control)
    assert rig.ctl.state == "cantplay" and len(rig.renderer.posts) == posted and rig.ctl.take_commands() == []
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.ctl.take_commands() == [("play", FAILED, 0)]
    rig.ctl.on_player_error()
    rig.turn("month", 1)
    assert rig.ctl.state == "dial" and isinstance(rig.last, anim.Dial)


# --- map_track keeps the k-th repeated title --------------------------------------------------------------

from timemachine.ui.app import map_track  # noqa: E402


def test_r10_the_kth_repeat_maps_to_the_kth_repeat():
    old = ["A", "Jam", "B", "Jam", "C"]
    new = ["Jam", "Jam", "C"]
    assert [map_track(old, new, i) for i in (1, 3, 4)] == [0, 1, 2]


def test_r10_a_title_with_fewer_repeats_in_the_new_list_falls_back_to_the_clamped_index():
    old = ["A", "Jam", "B", "Jam", "C"]
    assert map_track(old, ["Jam", "C"], 3) == 1  # index 3 clamps to the last
    assert map_track(old, ["X", "Jam", "Y", "Z"], 3) == 3  # the same index, inside the list
    assert map_track(["Jam", "Jam", "Jam"], ["Jam", "Jam"], 2) == 1


def test_r10_equal_lists_keep_the_index_and_an_empty_new_list_gives_zero():
    titles = ["Jam", "B", "Jam"]
    assert [map_track(titles, list(titles), i) for i in range(3)] == [0, 1, 2]
    assert map_track(titles, [], 2) == 0


def test_r10_a_title_that_is_not_repeated_still_maps_by_title():
    assert map_track(["A", "B", "C"], ["C", "B"], 1) == 1
    assert map_track(["A", "B", "C"], ["C", "A"], 0) == 1


# --- tapes whose only audio is an original MP3 or Ogg get tracks -------------------------------------------

from timemachine import GD as gd_mod  # noqa: E402
from timemachine import sonos  # noqa: E402

from .test_sonos import Headers, make_tape, set_data  # noqa: E402,F401  (make_tape, set_data: fixtures)

WSP = "wsp2014-10-05.dpa4023.mp3v0"
KGLW_MP3 = "kglw2025-08-01.Soundboard"
PARK = "2017-10-29-ParkTheatre-MonteCarloHotelAndCasino-LasVegasNevada"
BELL = "Live_at_The_Bell_House_442009-2511"
GOLDEN_IDS = ("gd1977-05-08.sbd.cantor.sacks.266.shnf", "kglw2024-09-01.SBD", "gd1977-05-08.sbd.cube.87486.flac16")
# Before the date's only tape: its audio is .shn files labelled "64Kbps MP3", so none is a playable format
UNPLAYABLE = "gd84-10-18.nak701-beach.21131.sbeok.shnf"


def page_files(name):
    return json.loads((FIXTURES / f"meta-{name}.json").read_text(encoding="utf-8"))["files"]


def snapshot_tracks(tape):
    return [{"title": t.title, "original": t.original, "track": t.track, "files": [[f["format"], f["name"], f["size"]] for f in t.files]}
            for t in tape.tracks()]


def mp3_originals(files):
    """The MP3 originals in play order: by track number when each has its own, else as listed."""
    found = [f for f in files if f["source"] == "original" and f["format"] in ("VBR MP3", "MP3")]
    numbers = [str(f.get("track", "")) for f in found]
    if all(n.isdigit() for n in numbers) and len(set(numbers)) == len(numbers):
        found.sort(key=lambda f: int(f["track"]))
    return [f["name"] for f in found]


@pytest.mark.parametrize("name", [WSP, KGLW_MP3])
def test_r8_an_mp3_only_tape_gives_one_track_per_mp3_in_order_each_with_its_mp3(make_tape, name):
    files = page_files(name)
    tape = make_tape(files, identifier=name)
    tracks = tape.tracks()
    assert [t.original for t in tracks] == mp3_originals(files) and len(tracks) > 10
    assert all([f["format"] for f in t.files] == ["VBR MP3"] and f["name"] == t.original for t in tracks for f in t.files)
    assert all("original" not in t.files[0] for t in tracks)


def test_r8_an_mp3_only_tape_has_a_url_per_track_for_the_jack_and_for_sonos(make_tape):
    files = page_files(WSP)
    tape = make_tape(files, identifier=WSP)
    urls = gd_mod.extract_urls(tape)
    assert urls == [f"https://archive.org/download/{WSP}/{n}" for n in mp3_originals(files)]
    tracks, sonos_urls = sonos.show_urls(tape, Headers())
    assert tracks == tape.tracks() and [u.rsplit("/", 1)[1] for u in sonos_urls] == mp3_originals(files)


@pytest.mark.parametrize("name, listed", [(PARK, "after"), (BELL, "after"), (PARK, "before"), (BELL, "before")])
def test_r8_an_original_mp3_and_its_derived_ogg_are_one_track_in_either_listing_order(make_tape, name, listed):
    files = page_files(name)
    if listed == "before":  # every derived file ahead of the originals it came from
        files = sorted(files, key=lambda f: f["source"] != "derivative")
    tape = make_tape(files, identifier=name)
    originals = mp3_originals(files)
    assert sorted(t.original for t in tape.tracks()) == sorted(originals)
    assert all(sorted(f["format"] for f in t.files) == ["Ogg Vorbis", "VBR MP3"] for t in tape.tracks())
    if listed == "after":
        # Derived files carry no title; only a track an original started has one. A track a derived file starts
        # first keeps no title (unchanged from before this build), so the "before" order does not pin it.
        assert all(t.title for t in tape.tracks())
        assert [t.original for t in tape.tracks()] == originals


@pytest.mark.parametrize("lossless", [False, True])
@pytest.mark.parametrize("name", GOLDEN_IDS)
def test_r8_a_flac_or_shorten_tape_has_the_tracks_the_base_code_gave(make_tape, name, lossless):
    golden = json.loads((FIXTURES / "golden-tracks.json").read_text(encoding="utf-8"))[name]
    tape = make_tape(page_files(name), lossless_on=lossless, identifier=name)
    assert snapshot_tracks(tape) == golden["lossless" if lossless else "default"]
    assert len(tape.tracks()) > 5


def two_set_files(name, split):
    """The files of a one-set FLAC item as a two-set one: tracks after `split` become Set2 with their own numbers."""
    files = copy.deepcopy(page_files(name))
    for f in files:
        for key in ("name", "original"):
            m = re.match(r"(.*Set1t)(\d\d)(.*)", f.get(key, ""))
            if m and int(m.group(2)) > split:
                f[key] = f"{m.group(1).replace('Set1', 'Set2')}{int(m.group(2)) - split:02d}{m.group(3)}"
                if key == "name" and f.get("track"):
                    f["track"] = f"{int(m.group(2)) - split:02d}"
    return files


@pytest.mark.parametrize("listed", ["as fetched", "derived first"])
@pytest.mark.parametrize("lossless", [False, True])
def test_r8_a_two_set_flac_item_with_derived_mp3_and_ogg_admits_no_derived_or_mp3_track(make_tape, lossless, listed):
    name = "gd1977-05-08.sbd.cube.87486.flac16"
    files = two_set_files(name, 5)
    if listed == "derived first":
        files = sorted(files, key=lambda f: f["source"] != "derivative")
    golden = json.loads((FIXTURES / "golden-tracks.json").read_text(encoding="utf-8"))[name]["default"]
    tracks = make_tape(files, lossless_on=lossless, identifier=name).tracks()
    assert [t.original for t in tracks] == [f"gd77-05-08Set{1 + (i >= 5)}t{i % 5 + 1:02d}.flac" for i in range(10)]
    assert all(sorted(f["format"] for f in t.files) == ["Ogg Vorbis", "VBR MP3"] for t in tracks)
    if listed == "as fetched":  # a track a derived file starts first has no title or number: not pinned here
        assert [t.track for t in tracks] == [1, 2, 3, 4, 5, 1, 2, 3, 4, 5]
        assert [t.title for t in tracks] == [g["title"] for g in golden]


@pytest.mark.parametrize("lossless", [False, True])
def test_r8_an_mp3_only_tape_gives_its_tracks_with_and_without_play_lossless(make_tape, lossless):
    files = page_files(WSP)
    tracks = make_tape(files, lossless_on=lossless, identifier=WSP).tracks()
    assert [t.original for t in tracks] == mp3_originals(files)


def test_r8_nothing_that_is_not_a_playable_original_becomes_a_track(make_tape):
    mp3 = {"name": "t1.mp3", "source": "original", "format": "VBR MP3", "size": "100", "title": "One", "track": "1"}
    junk = [{"name": n, "source": "original", "format": f, "size": "10"} for n, f in (
        ("cover.jpg", "JPEG"), ("t.ffp", "Flac FingerPrint"), ("t.md5", "Checksums"), ("info.txt", "Text"),
        ("a.mp3", "64Kbps MP3"), ("b.mp3", "320Kbps MP3"), ("__ia_thumb.jpg", "Item Tile"))]
    assert [t.original for t in make_tape(junk + [mp3]).tracks()] == ["t1.mp3"]
    assert make_tape(junk).tracks() == []


@pytest.mark.parametrize("lossless_format", ["Flac", "24bit Flac", "Shorten", "WAVE", "AIFF", "Apple Lossless Audio"])
@pytest.mark.parametrize("lossless_on", [False, True])
def test_r8_an_item_with_a_lossless_original_admits_no_mp3_original(make_tape, lossless_format, lossless_on):
    files = [
        {"name": "t1.lossless", "source": "original", "format": lossless_format, "size": "1000", "title": "One"},
        {"name": "t1.mp3", "source": "original", "format": "VBR MP3", "size": "100", "title": "One"},
        {"name": "t2.mp3", "source": "original", "format": "VBR MP3", "size": "100", "title": "Two"},
    ]
    assert make_tape(files, lossless_on=lossless_on).tracks() == []


def test_r8_the_cached_page_gains_no_original_key_on_an_admitted_file(make_tape):
    tape = make_tape(page_files(WSP), identifier=WSP)
    cached = json.loads(Path(tape.meta_path).read_text(encoding="utf-8"))["files"]
    before = {f["name"]: set(f) for f in page_files(WSP)}
    assert len(tape.tracks()) == 22
    assert all("original" not in f for f in cached if f["name"] in set(mp3_originals(cached)))
    assert all(set(f) - before[f["name"]] <= {"title", "track"} for f in cached)


def test_r8_a_title_less_original_takes_its_name_and_a_file_with_a_track_number_keeps_it(make_tape):
    files = [
        {"name": "b.mp3", "source": "original", "format": "MP3", "size": "100", "track": "2"},
        {"name": "a.mp3", "source": "original", "format": "MP3", "size": "100", "track": "1"},
    ]
    tracks = make_tape(files).tracks()
    assert [(t.original, t.track) for t in tracks] == [("a.mp3", 1), ("b.mp3", 2)]  # reordered by track number


def test_r8_an_ogg_original_is_a_track_when_the_item_has_no_lossless_original(make_tape):
    files = [{"name": "t1.ogg", "source": "original", "format": "Ogg Vorbis", "size": "100", "title": "One"}]
    tape = make_tape(files)
    assert [(t.original, [f["format"] for f in t.files]) for t in tape.tracks()] == [("t1.ogg", ["Ogg Vorbis"])]


# --- the route to Couldn't play for a date whose only tape has no playable audio ---------------------------


def test_r9_a_tape_with_no_playable_audio_reaches_couldnt_play(make_tape):
    # Select -> the player's play work -> create_playlist finds no url -> "player_error" -> Couldn't play.
    tape = make_tape(page_files(UNPLAYABLE), identifier=UNPLAYABLE)
    assert tape.tracks() == [] and gd_mod.extract_urls(tape) == []
    tape.artist = "GratefulDead"
    played = []

    class Adapter:
        is_sonos = False
        player = None

        def insert_tape(self, inserted):
            played.append(inserted.identifier)
            stand_in = types.SimpleNamespace(
                tape=inserted, playlist_clear=lambda: None, command=lambda *a: None,
                extract_urls=lambda t: gd_mod.extract_urls(t))
            gd_mod.GDPlayer.create_playlist(stand_in)  # the player's own code: urls[0] of an empty list

    from .test_ui_app import make_app
    rig = HoldRig().dial()
    rig.go_to(FAILED)
    rig.press("select")
    assert rig.ctl.take_commands() == [("play", FAILED, 0)]
    app = make_app(rig.renderer, rig.clock)
    app._archive, app._adapter = types.SimpleNamespace(tape_dates={FAILED: [tape]}), Adapter()
    app.execute(("play", FAILED, 0, 0))
    assert played == [UNPLAYABLE] and tape._remove_from_archive is True
    assert app.inbox.get_nowait() == ("player_error",)
    rig.ctl.on_player_error()
    assert rig.ctl.state == "cantplay" and rig.ctl.loading is not None


# --- the venue line from an item title -------------------------------------------------------------------
# Nothing below reads the network: archive.org answers come from fakes and the live lists come from a fixture file.

import importlib.util  # noqa: E402
import logging  # noqa: E402
import re  # noqa: E402

from timemachine import artists as artists_mod  # noqa: E402
from timemachine import showdata  # noqa: E402

from .test_artists import (  # noqa: E402,F401  (the fixtures are used by name)
    FakeGet, FakeResponse, Reply, answers, folder_bytes, jgb_item, perf_list, raw, refreshed_world, run_tool, stored,
    tool, tool_list, write_folder,
)
from .test_best_tape import FakeArchive, load as load_best, make_tape as tape_of, set_data  # noqa: E402,F401

TITLES = json.loads((Path(__file__).parent / "fixtures" / "artists_fixes" / "titles.json").read_text(encoding="utf-8"))
OPTIONS = {"PLAY_LOSSLESS": False, "FAVORED_TAPER": []}


@pytest.fixture
def tape_options(monkeypatch):
    monkeypatch.setattr(config, "optd", dict(OPTIONS), raising=False)


SHIPPED = Path(__file__).resolve().parents[1] / "timemachine" / "metadata" / "artists.json"
SHIPPED_ENTRIES = {e.id: e for e in artists_mod.load(str(SHIPPED))[0]}


def names_of(artist_id):
    entry = SHIPPED_ENTRIES[artist_id]
    return showdata.title_names(artist_id, entry.name, entry.performers)


@pytest.fixture(autouse=True)
def forget_the_list():
    """The cached artist list is per process; a test that points PATH elsewhere must not inherit another's."""
    artists_mod.reset()
    yield
    artists_mod.reset()


@pytest.fixture
def shipped_list(monkeypatch):
    """The shipped artist list, for a tape that looks its artist up by id."""
    monkeypatch.setattr(artists_mod, "PATH", str(SHIPPED))
    artists_mod.reset()
    yield
    artists_mod.reset()


def item(identifier, date, artist="Osees", **over):
    base = {"identifier": identifier, "date": date, "addeddate": "2020-01-01T00:00:00Z", "collection": [artist]}
    base.update(over)
    return base


def venue_lines(records, set_data, artist="Osees"):
    """{date: [venue() of each tape, best first]} through the archive's own date ordering."""
    tapes = [tape_of(r, set_data, artist) for r in records]
    archive = FakeArchive(tapes)
    archive.collection_list = [artist]
    return {d: [t.venue() for t in ts] for d, ts in archive.date_order(tapes, sort_within=False).items()}


# the title is scraped and kept

def test_r3_the_scrape_asks_for_the_title_and_the_required_keys_do_not_include_it():
    assert "title" in A.IATapeDownloader().parms["fields"].split(",")
    assert "title" not in A.REQUIRED_KEYS


def test_r3_a_tape_keeps_the_title_cut_at_200_characters(set_data):
    assert tape_of(item("a", "2020-01-01", title="Osees at The Echo"), set_data, "Osees").scraped_title == "Osees at The Echo"
    assert len(tape_of(item("a", "2020-01-01", title="x" * 300), set_data, "Osees").scraped_title) == 200
    assert tape_of(item("a", "2020-01-01"), set_data, "Osees").scraped_title == ""


def test_r3_a_title_that_is_not_text_is_kept_as_empty(set_data):
    for odd in (None, 7, ["a", "b"], {"x": 1}):
        assert isinstance(tape_of(item("a", "2020-01-01", title=odd), set_data, "Osees").scraped_title, str)


def test_r3_a_stored_item_without_a_title_still_loads(perf_list, tmp_path):
    write_folder(tmp_path / "Perf_ids", [raw("no-title", "1980-05-05")])
    assert [t.identifier for t in A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"]).tapes] == ["no-title"]


# title_place

OSEES = ("Osees", "Oh Sees", "Thee Oh Sees", "OCS")
ABB = ("AllmanBrothersBand", "Allman Brothers Band", "The Allman Brothers Band")
MULE = ("GovtMule", "Govt Mule", "Gov't Mule")


@pytest.mark.parametrize(
    "title, names, date, expected",
    [
        ("Osees 2013-02-16 The Echo, Los Angeles, CA", OSEES, "2013-02-16", "The Echo, Los Angeles, CA"),
        ("Thee Oh Sees Live at Bimbo's 365 Club on 2013-02-16", OSEES, "2013-02-16", "Bimbo's 365 Club"),
        ("Osees - The Echo - 02/16/2013", OSEES, "2013-02-16", "The Echo"),
        ("Osees 16 February 2013 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees Feb. 16, 2013 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees Februray 16 2013 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees Wednesday, February 16th, 2013 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees 20130216 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees 130216 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees 2013.02.16 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Osees '13 The Echo", OSEES, "2013-02-16", "The Echo"),
        ("Gov't Mule 2023 08 05 Council Bluffs", MULE, "2023-08-05", "Council Bluffs"),
        ("Allman Brothers Band 6/20/98 Reading, PA", ABB, "1998-06-20", "Reading, PA"),
        ("The Allman Brothers Band 1994-04-01 Beacon Theatre (New York, NY)", ABB, "1994-04-01",
         "Beacon Theatre (New York, NY)"),
        ("Osees 2013-02-16 (Reading, PA)", OSEES, "2013-02-16", "(Reading, PA)"),
        ("Osees 2013-02-16 [Source: Soundboard]", OSEES, "2013-02-16", ""),
        ("Osees 2013-02-16 The Echo (SBD)", OSEES, "2013-02-16", "The Echo"),
        ("Osees 2013-02-16 The Echo (Remastered by Mr. Sifter)", OSEES, "2013-02-16", "The Echo"),
        ("Osees 2013-02-16 The Echo (24bit 96kHz matrix)", OSEES, "2013-02-16", "The Echo"),
        ("Osees 2013-02-16 The Echo (Feb 16 2013)", OSEES, "2013-02-16", "The Echo"),
    ],
)
def test_r4_title_place_table(title, names, date, expected):
    assert showdata.title_place(title, names, date, "some-identifier") == expected


@pytest.mark.parametrize(
    "title",
    [
        "Jerry Garcia live at Unknown Venue on 1975-09-xx",
        "Unknown",
        "Unknown Venue",
        "Allman Brothers 07.19.96",
        "Gov't Mule - 1998-05-06",
        "Osees",
        "",
        "Osees 2013-02-16",
        "Osees 2013-02-16 (SBD)",
        "the-identifier-2013-02-16.flac16",
    ],
)
def test_r4_title_place_gives_no_venue_when_the_title_holds_none(title):
    names = OSEES + ("Jerry Garcia", "Jerry Garcia Band", "JerryGarciaBand") + ABB + MULE
    assert showdata.title_place(title, names, "2013-02-16", "the-identifier-2013-02-16.flac16") == ""


@pytest.mark.parametrize(
    "date_text",
    ["1994/08/30", "2015-09.12", "1975-09-xx", "9/10/2010", "06.20.98", "9-30-14", "July 31, 1999",
     "26 Ocobter 2025", "'25", "1999", "2100", "1900"],
)
def test_r4_each_date_form_is_dropped_also_when_it_is_not_the_date_of_the_tape(date_text):
    for title in (f"Osees {date_text} The Echo", f"Osees The Echo {date_text}", f"Osees - {date_text} - The Echo"):
        assert showdata.title_place(title, OSEES, "2013-02-16", "x") == "The Echo", title


@pytest.mark.parametrize(
    "title, expected",
    [
        ("Osees Live at The Echo", "The Echo"),
        ("Osees Live @ The Echo", "The Echo"),
        ("Osees Live in Paris", "Paris"),
        ("Osees Live from The Echo", "The Echo"),
        ("Osees on The Echo on", "The Echo"),
        ("The Echo at", "The Echo"),
        ("Osees @ The Echo @", "The Echo"),
        ("Osees Sessions The Echo", "The Echo"),
        ("Osees The Echo Session", "The Echo"),
        ("Osees - : , | / @ . The Echo . @ / | , : -", "The Echo"),
        ("Osees (SBD) (AUD) (Matrix) (FM) (24 bit) (96 kHz) (Remaster) (set 2) (disc 1) (source: DAT) The Echo", "The Echo"),
        ("Osees [SBD] [anything at all] The Echo", "The Echo"),
        ("Osees The Echo (Reading, PA) [SBD]", "The Echo (Reading, PA)"),
        ("Osees The Echo 2150", "The Echo 2150"),
    ],
)
def test_r4_the_words_notes_and_separators_of_the_steps_are_dropped_and_the_rest_is_kept(title, expected):
    assert showdata.title_place(title, OSEES, "2013-02-16", "x") == expected


@pytest.mark.parametrize("title", ["Osees 12345", "Osees Unknown", "Osees unknown venue", "Osees 2013-02-16 / 12 ."])
def test_r4_digits_and_separators_only_and_unknown_are_no_venue(title):
    assert showdata.title_place(title, OSEES, "2013-02-16", "the-id") == ""


def test_r4_a_title_that_is_the_identifier_is_no_venue():
    assert showdata.title_place("Mule-2025-09-06-MK4", MULE, "2025-09-06", "mule-2025-09-06-mk4") == ""


def test_r4_title_place_is_not_fooled_by_a_name_inside_a_place():
    assert showdata.title_place("Osees 2013-02-16 Osee Hall", OSEES, "2013-02-16", "x") == "Osee Hall"


def test_r4_only_the_closest_month_spellings_count_as_dates():
    # edit distance 2 from a month word, at length 5 or more; "Mar" and "Marx" are a name and a word, not a month.
    assert showdata.title_place("Osees Septmber 5 2013 Rock Hall", OSEES, "2013-09-05", "x") == "Rock Hall"
    assert showdata.title_place("Osees Jan Lemon Club", OSEES, "2013-09-05", "x") == "Jan Lemon Club"


def test_r4_title_names_cover_the_id_split_at_capitals_and_the_entry_names():
    names = set(showdata.title_names("JerryGarciaBand", "Jerry Garcia Band", ("Jerry Garcia",)))
    assert {"JerryGarciaBand", "Jerry Garcia Band", "Jerry Garcia"} <= names


@pytest.mark.parametrize("row", TITLES, ids=[r["identifier"] for r in TITLES])
def test_r4_the_live_titles_give_the_checked_line(row):
    # The rows from the live lists of the four artists are a regression snapshot of what `title_place` gave; the
    # hand-written table of cases above is the specification.
    got = showdata.title_place(row["title"], names_of(row["id"]), row["date"], row["identifier"])
    assert got == row["expected"]


def test_r4_the_live_titles_cover_the_four_artists_and_every_kept_item():
    assert {row["id"] for row in TITLES} == {"AllmanBrothersBand", "JerryGarciaBand", "Osees", "GovtMule"}
    assert all(row["identifier"] and row["title"] and isinstance(row["expected"], str) for row in TITLES)  # "" is a valid answer
    assert all(set(row) == {"id", "identifier", "date", "title", "expected"} for row in TITLES)


# precedence

def test_r5_the_title_gives_the_line_when_nothing_else_does(set_data, tape_options, shipped_list):
    lines = venue_lines([item("o1", "2013-02-16", title="Osees 2013-02-16 The Echo, Los Angeles, CA")], set_data)
    assert lines == {"2013-02-16": ["The Echo, Los Angeles, CA"]}


def test_r5_scraped_text_beats_the_title(set_data, tape_options, shipped_list):
    lines = venue_lines(
        [item("o1", "2013-02-16", title="Osees 2013-02-16 The Echo", venue="Teragram Ballroom", coverage="Los Angeles, CA")],
        set_data,
    )
    assert lines == {"2013-02-16": ["Teragram Ballroom, Los Angeles, CA"]}


def test_r5_scraped_text_on_one_tape_beats_a_title_on_another_tape_of_the_date(set_data, tape_options, shipped_list):
    lines = venue_lines(
        [
            item("o1", "2013-02-16", title="Osees 2013-02-16 The Echo"),
            item("o2", "2013-02-16", title="x", venue="Teragram Ballroom", coverage="Los Angeles, CA"),
        ],
        set_data,
    )
    assert set(lines["2013-02-16"]) == {"Teragram Ballroom, Los Angeles, CA"}


def two_artist_lines(records, set_data):
    """{identifier: venue()} for tapes of two artists on one date, each tape built for its own artist."""
    tapes = [tape_of(r, set_data, r["collection"][0]) for r in records]
    archive = FakeArchive(tapes)
    archive.collection_list = ["Osees", "GovtMule"]
    archive.date_order(tapes, sort_within=False)
    return {t.identifier: t.venue() for t in tapes}


def test_r5_a_scraped_line_of_one_artist_is_the_line_of_every_artist_on_the_date(set_data, tape_options, shipped_list):
    lines = two_artist_lines(
        [
            item("o1", "2013-02-16", "Osees", venue="Teragram Ballroom", coverage="Los Angeles, CA"),
            item("m1", "2013-02-16", "GovtMule", title="Govt Mule 2013-02-16 The Echo, Los Angeles, CA"),
        ],
        set_data,
    )
    assert lines == {"o1": "Teragram Ballroom, Los Angeles, CA", "m1": "Teragram Ballroom, Los Angeles, CA"}


def test_r5_with_no_scraped_line_each_artist_on_the_date_gets_its_own_title_line(set_data, tape_options, shipped_list):
    lines = two_artist_lines(
        [
            item("o1", "2013-02-16", "Osees", title="Osees 2013-02-16 The Echo"),
            item("m1", "2013-02-16", "GovtMule", title="Govt Mule 2013-02-16 Teragram Ballroom"),
        ],
        set_data,
    )
    assert lines == {"o1": "The Echo", "m1": "Teragram Ballroom"}


def test_r5_set_data_beats_the_title(set_data, tape_options, shipped_list):
    rec = dict(load_best("gd1977-05-08.json")[0], title="Grateful Dead 1977-05-08 Somewhere Else, XX")
    [line] = venue_lines([rec], set_data, "GratefulDead")["1977-05-08"]
    assert "Cornell" in line and "Somewhere Else" not in line


def test_r5_no_title_line_is_worked_out_for_a_date_with_set_data(set_data, tape_options, monkeypatch, shipped_list):
    calls = []
    real = showdata.title_place
    monkeypatch.setattr(showdata, "title_place", lambda *a: calls.append(a) or real(*a))
    rec = dict(load_best("gd1977-05-08.json")[0], title="Grateful Dead 1977-05-08 Somewhere Else, XX")
    venue_lines([rec], set_data, "GratefulDead")
    assert calls == []


def test_r5_the_first_tape_in_date_order_whose_title_gives_a_line_wins(set_data, tape_options, shipped_list):
    tapes = [
        tape_of(item("o1", "2013-02-16", title="Osees 2013-02-16"), set_data, "Osees"),
        tape_of(item("o2", "2013-02-16", title="Osees 2013-02-16 The Echo"), set_data, "Osees"),
        tape_of(item("o3", "2013-02-16", title="Osees 2013-02-16 Teragram Ballroom"), set_data, "Osees"),
    ]
    archive = FakeArchive(tapes)
    archive.collection_list = ["Osees"]
    td = archive.date_order(tapes, sort_within=False)
    assert [t.venue() for t in td["2013-02-16"]] == ["The Echo"] * 3


def test_r5_a_date_whose_titles_give_nothing_has_no_line_and_never_the_identifier(set_data, tape_options, shipped_list):
    lines = venue_lines([item("osees2013-02-16", "2013-02-16", title="osees2013-02-16")], set_data)
    assert lines == {"2013-02-16": [""]}


def test_r5_the_title_line_is_per_date(set_data, tape_options, shipped_list):
    lines = venue_lines(
        [
            item("o1", "2013-02-16", title="Osees 2013-02-16 The Echo"),
            item("o2", "2013-02-17", title="Osees 2013-02-17 Teragram Ballroom"),
        ],
        set_data,
    )
    assert lines == {"2013-02-16": ["The Echo"], "2013-02-17": ["Teragram Ballroom"]}


def test_r5_venue_returns_the_title_line_for_every_screen_that_calls_it(set_data, tape_options, shipped_list):
    # The classic and Sonos screens print `tape.venue()`, so the title line has to come out of that one call.
    tapes = [tape_of(item("o1", "2013-02-16", title="Osees 2013-02-16 The Echo"), set_data, "Osees")]
    archive = FakeArchive(tapes)
    archive.collection_list = ["Osees"]
    archive.date_order(tapes)
    assert tapes[0].venue() == "The Echo" and tapes[0].place == "The Echo"


def test_r5_a_collection_artist_with_no_venue_gets_the_title_line(perf_list, tmp_path, set_data):
    write_folder(tmp_path / "Band_ids", [raw("b-1", "1970-01-02", collection=["Band"], title="Band 1970-01-02 Fillmore East")])
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Band"])
    assert archive.tape_dates["1970-01-02"][0].venue() == "Fillmore East"


# the fields marker

def test_r6_the_marker_is_fields_v3():
    assert A.FIELDS_MARKER == "fields-v3"


def test_r6_a_fields_v2_folder_is_refreshed_once_and_gets_fields_v3(perf_list, answers, tmp_path):
    folder, archive, arch = refreshed_world(tmp_path, {"ids_1980.json": [raw("old-1", "1980-05-05")]})
    (folder / "fields-v2").write_text("")
    assert not A.ids_current(folder) and archive.stale_id_dirs() == [str(folder)]
    fake = answers(Reply([raw("old-1", "1980-05-05", title="Perf 1980-05-05 The Roxy")]))
    assert arch.refresh_ids(threading.Lock()) == ["Perf_ids"]
    assert len(fake.calls) == 1
    assert (folder / "fields-v3").exists() and not (folder / "fields-v2").exists()
    assert archive.stale_id_dirs() == [] and A.ids_current(folder)
    assert archive.tape_dates["1980-05-05"][0].scraped_title == "Perf 1980-05-05 The Roxy"
    assert arch.refresh_ids(threading.Lock()) == [] and len(fake.calls) == 1  # the second boot asks for nothing


def test_r6_a_fields_v3_folder_is_not_refreshed_and_stays_as_it_is(perf_list, answers, tmp_path):
    folder, archive, arch = refreshed_world(tmp_path, {"ids_1980.json": [raw("old-1", "1980-05-05")]})
    (folder / "fields-v3").write_text("")
    before = folder_bytes(folder)
    fake = answers()  # a request fails the test
    assert archive.stale_id_dirs() == [] and arch.refresh_ids(threading.Lock()) == []
    assert fake.calls == [] and folder_bytes(folder) == before


def test_r6_an_archive_with_no_id_folder_as_phish_has_is_left_alone(perf_list, answers, tmp_path):
    folder, archive, arch = refreshed_world(tmp_path, {"ids_1980.json": [raw("old-1", "1980-05-05")]})
    phish = types.SimpleNamespace(tapes=[], tape_dates={}, dates=[], collection_list=["Phish"], get_tape_dates=lambda: {})
    arch.archives.append(phish)
    fake = answers(Reply([raw("old-1", "1980-05-05")]))
    assert arch.refresh_ids(threading.Lock()) == ["Perf_ids"]
    assert len(fake.calls) == 1 and "Phish" not in fake.queries[0]
    assert sorted(p.name for p in tmp_path.iterdir() if "hish" in p.name) == []


# tool check

def test_r7_the_tool_asks_for_the_venue_and_coverage_fields(tool, tool_list, capsys):
    get = FakeGet(FakeResponse(body={"items": []}))
    run_tool(tool, capsys, ["check", "Ween"], get, tool_list)
    assert set(get.calls[0][1]["fields"].split(",")) == {
        "identifier", "title", "date", "addeddate", "collection", "venue", "coverage",
    }


def test_r7_check_prints_the_venue_line_of_each_kept_item_and_a_dash_when_none(tool, tool_list, capsys):
    items = [
        jgb_item("jgb1980-01-01", "1980-01-01", "Jerry Garcia live at The Roxy, West Hollywood, CA on 1980-01-01"),
        jgb_item("jgb1981-01-01", "1981-01-01", "Jerry Garcia live at Unknown Venue on 1981-01-01"),
        jgb_item("jgb1982-01-01", "1982-01-01", "Title says Bad Place", venue="Warfield", coverage="San Francisco, CA"),
        jgb_item("garcia1983-01-01", "1983-01-01", "Skipped Hall"),
    ]
    code, out, _ = run_tool(tool, capsys, ["check", "JerryGarciaBand"], FakeGet(FakeResponse(body={"items": items})), tool_list)
    assert code == 0
    assert out.splitlines()[1:5] == [
        "1980-01-01\tjgb1980-01-01\tJerry Garcia live at The Roxy, West Hollywood, CA on 1980-01-01\tkept\t"
        "The Roxy, West Hollywood, CA",
        "1981-01-01\tjgb1981-01-01\tJerry Garcia live at Unknown Venue on 1981-01-01\tkept\t-",
        "1982-01-01\tjgb1982-01-01\tTitle says Bad Place\tkept\tWarfield, San Francisco, CA",
        "1983-01-01\tgarcia1983-01-01\tSkipped Hall\tskipped: no \"jgb\" in the identifier",
    ]


def test_r7_the_venue_line_is_taken_from_the_whole_title_not_the_cut_one(tool, tool_list, capsys):
    title = "Jerry Garcia live at " + "A" * 100 + " Hall on 1980-01-01"
    code, out, _ = run_tool(
        tool, capsys, ["check", "JerryGarciaBand"],
        FakeGet(FakeResponse(body={"items": [jgb_item("jgb1980-01-01", "1980-01-01", title)]})), tool_list,
    )
    row = out.splitlines()[1].split("\t")
    assert len(row[2]) == 80 and row[4].endswith("Hall") and len(row[4]) > 100


def test_r7_the_showdata_module_is_not_left_in_sys_modules(tool, tool_list, capsys):
    for argv in (["check", "JerryGarciaBand"], ["check", "Nobody"], ["list"]):
        run_tool(tool, capsys, argv, FakeGet(FakeResponse(body={"items": []})), tool_list)
        assert tool.SHOWDATA_NAME == "_gizzstream_showdata" and tool.SHOWDATA_NAME not in sys.modules
        assert tool.READER_NAME not in sys.modules


def test_r7_the_showdata_module_is_not_left_when_the_check_fails(tool, tool_list, capsys):
    run_tool(tool, capsys, ["check", "JerryGarciaBand"], FakeGet(FakeResponse(status=500)), tool_list)
    assert tool.SHOWDATA_NAME not in sys.modules


# --- docs ---------------------------------------------------------------------------------------------------------


def _doc(name):
    return (ROOT / "docs" / name).read_text(encoding="utf-8")


def test_r15_architecture_names_the_current_marker():
    text = _doc("ARCHITECTURE.md")
    assert A.FIELDS_MARKER == "fields-v3" and "fields-v3" in text


def test_r15_architecture_has_no_old_marker():
    # the `fields-v2` history entry lives in agents/IMPLEMENTATION.md, not in the architecture doc
    assert "fields-v2" not in _doc("ARCHITECTURE.md")
    assert "fields-v2" in (ROOT / "agents" / "IMPLEMENTATION.md").read_text(encoding="utf-8")


def test_r15_no_doc_writes_the_nineteen_px_step():
    for name in ("ARCHITECTURE.md", "UI.md"):
        assert "19 px" not in _doc(name)
