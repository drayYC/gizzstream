"""Tests of the artist list: the shipped file, the reader and the filter rules. Names are `test_r<n>_<detail>`.

No test reads the network; archive.org items are plain dicts. A test that needs its own list writes one to `tmp_path`
and points `artists.PATH` at it.
"""
import datetime
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import requests

from timemachine import Archivary as A
from timemachine import artists, config
from timemachine.ui import app as app_mod
from timemachine.ui import menus, states, theme

ROOT = Path(__file__).resolve().parent.parent
SHIPPED_ORDER = [
    "GratefulDead",
    "KingGizzardAndTheLizardWizard",
    "Phish",
    "BillyStrings",
    "WidespreadPanic",
    "DeadAndCompany",
    "JoeRussosAlmostDead",
    "DarkStarOrchestra",
    "AllmanBrothersBand",
    "JerryGarciaBand",
    "Osees",
    "RailroadEarth",
    "GreenskyBluegrass",
    "TedeschiTrucksBand",
    "Ratdog",
    "Drive-ByTruckers",
    "Ween",
    "LittleFeat",
    "DerekTrucksBand",
    "GovtMule",
    "PerpetualGroove",
    "KarlDensonsTinyUniverse",
    "Lettuce",
    "MyMorningJacket",
    "GalacticFunk",
    "PigeonsPlayingPingPong",
]
# Picks the live check leaves out for having fewer than 10 recordings; none so far.
LEFT_OUT = []


def _refuse_request(*args, **kwargs):
    # pytest.fail is not an Exception, so the retry loops in Archivary cannot swallow it.
    pytest.fail(f"a test sent a request it did not fake: {args} {kwargs}", pytrace=False)


@pytest.fixture(autouse=True)
def no_unfaked_requests(monkeypatch):
    """Any request a test did not fake fails that test at once; tests that fake `requests.get` replace this."""
    monkeypatch.setattr(requests, "get", _refuse_request)
    monkeypatch.setattr(requests.sessions.Session, "request", _refuse_request)


FROZEN_TODAY = "2026-07-15"


@pytest.fixture
def frozen_today(monkeypatch):
    """The date the code's own clock gives (`A.datetime.datetime.now()`), fixed; returns it as `YYYY-MM-DD`."""

    class Frozen(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 7, 15, 12, 0, 0)

    clock = type(datetime)("datetime")
    clock.__dict__.update(vars(datetime), datetime=Frozen)
    monkeypatch.setattr(A, "datetime", clock)
    return FROZEN_TODAY


@pytest.fixture(autouse=True)
def fresh_list():
    artists.reset()
    theme.set_listed(None)
    yield
    artists.reset()
    theme.set_listed(None)


def good(**over):
    entry = {"id": "Band", "find": {"collection": "Band"}}
    entry.update(over)
    return entry


def performer(**over):
    entry = {"id": "Perf", "find": {"performer": ["Perf"], "media": ["etree"]}}
    entry.update(over)
    return entry


def write_list(tmp_path, content, monkeypatch=None):
    path = tmp_path / "artists.json"
    path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode())
    if monkeypatch is not None:
        monkeypatch.setattr(artists, "PATH", str(path))
    return str(path)


def load_one(tmp_path, raw):
    """The (entries, problems) of a list holding the one raw entry."""
    return artists.load(write_list(tmp_path, [raw]))


def item(**over):
    base = {"identifier": "perf-1", "date": "2000-05-06", "addeddate": "2001-01-01T00:00:00Z", "collection": "etree"}
    base.update(over)
    return base


# --- the shipped file ---------------------------------------------------------------------


def shipped():
    entries, problems = artists.load(artists.PATH)
    assert problems == []
    return {e.id: e for e in entries}, [e.id for e in entries]


def test_r1_the_shipped_list_loads_without_a_problem_in_the_agreed_order():
    by_id, order = shipped()
    assert order == [i for i in SHIPPED_ORDER if i not in LEFT_OUT]
    assert len(order) == 26


def test_r1_the_first_eight_carry_only_id_and_find():
    raw = json.loads(Path(artists.PATH).read_text(encoding="utf-8"))
    for item_ in raw[:8]:
        assert set(item_) == {"id", "find"}
    assert raw[2]["find"] == {"phishin": True}
    assert all(e["find"] == {"collection": e["id"]} for e in raw[:8] if e["id"] != "Phish")


def test_r1_every_entry_after_the_eighth_has_a_name_and_years():
    by_id, order = shipped()
    for entry_id in order[8:]:
        assert by_id[entry_id].name, entry_id
        assert by_id[entry_id].years is not None, entry_id


def test_r1_the_performer_entries_are_exact():
    by_id, _ = shipped()
    abb, jgb, osees, mule = (by_id[i] for i in ("AllmanBrothersBand", "JerryGarciaBand", "Osees", "GovtMule"))
    assert (abb.kind, abb.name, abb.years) == ("performer", "Allman Brothers Band", (1969, 2014))
    assert abb.performers == ("Allman Brothers Band", "The Allman Brothers Band")
    assert abb.media == ("etree", "audio") and abb.identifier is None and abb.skip == frozenset()
    assert (jgb.name, jgb.years, jgb.identifier) == ("Jerry Garcia Band", (1975, 1995), "jgb")
    assert jgb.performers == ("Jerry Garcia", "Jerry Garcia Band") and jgb.media == ("etree", "audio")
    assert (osees.name, osees.years) == ("Osees", (1997, None))
    assert osees.performers == ("Osees", "Oh Sees", "Thee Oh Sees", "OCS")
    assert osees.skip == frozenset(
        {
            "ShockWavesandShrunkenHeads_20",
            "EXD-20-06-28",
            "Peanut_Butter_Oven_EP-476",
            "OCS_34_Songs_About_Death_and_Dying_Vol_3_Get_Stoved-2252",
        }
    )
    assert (mule.name, mule.years, mule.kind) == ("Gov't Mule", (1994, None), "performer")
    assert mule.performers == ("Gov't Mule", "Govt Mule", "Government Mule") and mule.media == ("etree", "audio")
    assert mule.skip == frozenset(
        {
            "whaynes2019122717blindmaninthedark",
            "trey-anastasio-2025-04-04-4ch-matrix",
            "trey-anastasio-2025-04-04-schoeps-mk21",
            "trey-anastasio-2025-04-04-sound-devices-mix",
        }
    )


def test_r1_the_picks_with_a_collection_use_their_id_as_the_collection():
    by_id, _ = shipped()
    assert by_id["Ratdog"].name == "RatDog" and by_id["Ratdog"].years == (1995, 2018)
    assert by_id["GalacticFunk"].name == "Galactic"
    assert by_id["Drive-ByTruckers"].name == "Drive-By Truckers"
    assert by_id["Phish"].kind == "phishin"
    assert by_id["Ween"].kind == "collection"


def test_r1_the_first_eight_ids_are_the_themed_bands():
    assert SHIPPED_ORDER[:8] == [i for i in SHIPPED_ORDER[:8] if i in theme.BANDS]


def test_r1_the_list_file_is_shipped_by_setup_py():
    assert '"metadata/artists.json"' in (ROOT / "setup.py").read_text(encoding="utf-8")


# --- bad entries and broken files ---------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        good(extra=1),
        good(id=7),
        good(id=".hidden"),
        good(id="a/b"),
        good(id="Band\n", find={"collection": "Band\n"}),  # a `$` anchor alone lets a trailing newline through
        good(id="Local_Band", find={"collection": "Local_Band"}),
        good(id="Plex_Band", find={"collection": "Plex_Band"}),
        good(id="Band_ids", find={"collection": "Band_ids"}),
        {"id": "Band"},
        good(find=[]),
        good(find={"collection": "Other"}),
        good(find={"collection": "Band", "phishin": True}),
        good(id="Other", find={"phishin": True}),
        good(id="Phish", find={"phishin": False}),
        performer(find={"performer": [], "media": ["etree"]}),
        performer(find={"performer": ["A\"B"], "media": ["etree"]}),
        performer(find={"performer": ["A\\B"], "media": ["etree"]}),
        performer(find={"performer": [""], "media": ["etree"]}),
        performer(find={"performer": ["A"], "media": []}),
        performer(find={"performer": ["A"], "media": ["video"]}),
        performer(find={"performer": ["A"]}),
        performer(find={"performer": ["A"], "media": ["etree"], "identifier": ""}),
        performer(find={"performer": ["A"], "media": ["etree"], "other": 1}),
        good(name=""),
        good(name=3),
        good(years=[1990]),
        good(years="1990-2000"),
        good(years=[1990.5, 2000]),
        good(years=[True, 2000]),
        good(years=[1899, 2000]),
        good(years=[1990, 2101]),
        good(years=[2000, 1990]),
        good(years=[None, 2000]),
        good(skip=["x"]),
        performer(skip="x"),
        performer(skip=[""]),
        performer(skip=[3]),
        "text",
        None,
    ],
)
def test_r2_an_entry_that_breaks_a_rule_is_dropped(tmp_path, raw):
    entries, problems = artists.load(write_list(tmp_path, [raw, {"id": "Keep", "find": {"collection": "Keep"}}]))
    assert [e.id for e in entries] == ["Keep"]
    assert len(problems) == 1


def test_r2_a_last_year_of_null_and_a_valid_performer_entry_are_accepted(tmp_path):
    raw = performer(name="Perf", years=[1990, None], skip=["a", "b"])
    entries, problems = load_one(tmp_path, raw)
    assert problems == []
    assert entries[0].years == (1990, None) and entries[0].skip == frozenset({"a", "b"})


def test_r2_the_later_of_two_ids_that_differ_only_in_case_is_dropped(tmp_path):
    entries, problems = artists.load(write_list(tmp_path, [good(), good(id="BAND", find={"collection": "BAND"})]))
    assert [e.id for e in entries] == ["Band"]
    assert len(problems) == 1 and "BAND" in problems[0]


def test_r2_two_bad_entries_give_one_warning_naming_both(tmp_path, monkeypatch, caplog):
    write_list(tmp_path, [good(id="One", extra=1), good(), good(id="Two", name=""), {"id": "Fine", "find": {"collection": "Fine"}}], monkeypatch)
    with caplog.at_level(logging.WARNING, logger=artists.logger.name):
        assert [e.id for e in artists.entries()] == ["Band", "Fine"]
        artists.entries()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    text = warnings[0].getMessage()
    assert "One" in text and "Two" in text and "Fine" not in text


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"\xff\xfe\x00bad",
        b'{"id": "Band"}',
        b"[]",
        json.dumps([{"id": 1}, {"id": 2}]).encode(),
    ],
    ids=["empty", "not-json", "not-utf8", "object", "empty-array", "all-bad"],
)
def test_r2_a_broken_file_gives_an_empty_list_and_one_warning_over_many_calls(tmp_path, monkeypatch, caplog, content):
    path = write_list(tmp_path, content, monkeypatch)
    with caplog.at_level(logging.WARNING, logger=artists.logger.name):
        for _ in range(5):
            assert artists.entries() == ()
            assert artists.entry("Band") is None
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert path not in warnings[0].getMessage() and str(tmp_path) not in warnings[0].getMessage()


def test_r2_a_missing_file_gives_an_empty_list_and_a_warning_without_the_path(tmp_path, monkeypatch, caplog):
    missing = tmp_path / "nowhere" / "artists.json"
    monkeypatch.setattr(artists, "PATH", str(missing))
    with caplog.at_level(logging.WARNING, logger=artists.logger.name):
        assert artists.entries() == ()
        assert artists.entries() == ()
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "FileNotFoundError" in warnings[0].getMessage() and "nowhere" not in warnings[0].getMessage()


def test_r2_load_does_not_raise_and_does_not_log(tmp_path, caplog):
    with caplog.at_level(logging.DEBUG):
        entries, problems = artists.load(str(tmp_path / "missing.json"))
    assert entries == () and len(problems) == 1 and caplog.records == []


def test_r2_a_good_list_logs_nothing_and_is_read_once(tmp_path, monkeypatch, caplog):
    write_list(tmp_path, [good()], monkeypatch)
    with caplog.at_level(logging.DEBUG, logger=artists.logger.name):
        first = artists.entries()
        os.remove(artists.PATH)
        assert artists.entries() is first
    assert caplog.records == []
    artists.reset()
    assert artists.entries() == ()


def test_r2_entry_finds_an_id_exactly(tmp_path, monkeypatch):
    write_list(tmp_path, [good()], monkeypatch)
    assert artists.entry("Band").id == "Band"
    assert artists.entry("band") is None


def test_r2_threads_asking_at_once_read_the_file_once_and_log_one_warning(tmp_path, monkeypatch, caplog):
    write_list(tmp_path, [good(extra=1), good(id="Fine", find={"collection": "Fine"})], monkeypatch)
    real_load, reads = artists.load, []

    def slow_load(path):
        reads.append(path)
        time.sleep(0.05)  # long enough for every thread to be inside `entries()` before the first one is done
        return real_load(path)

    monkeypatch.setattr(artists, "load", slow_load)
    ready, got = threading.Barrier(6), []

    def ask():
        ready.wait(timeout=5)
        got.append(artists.entries())

    threads = [threading.Thread(target=ask) for _ in range(6)]
    with caplog.at_level(logging.WARNING, logger=artists.logger.name):
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
    assert len(reads) == 1 and len(got) == 6
    assert all(g is got[0] for g in got) and [e.id for e in got[0]] == ["Fine"]
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 1


# --- the module stands alone ----------------------------------------------------------------


def test_r3_the_reader_imports_only_the_standard_library_and_reads_nothing_at_import(tmp_path):
    code = (
        "import builtins, importlib.util, io, sys\n"
        "def refuse(*a, **k): raise AssertionError('file read at import')\n"
        "builtins.open = io.open = refuse\n"
        "before = set(sys.modules)\n"
        "spec = importlib.util.spec_from_file_location('artists_alone', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "sys.modules['artists_alone'] = mod\n"
        "spec.loader.exec_module(mod)\n"
        "added = {m.split('.')[0] for m in set(sys.modules) - before} - {'artists_alone'}\n"
        "foreign = sorted(m for m in added if m not in sys.stdlib_module_names and not m.startswith('_'))\n"
        "assert not foreign, foreign\n"
        "assert 'timemachine' not in sys.modules\n"
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code, str(ROOT / "timemachine" / "artists.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert done.returncode == 0, done.stderr


# --- which items a performer entry keeps ----------------------------------------------------


@pytest.fixture
def jgb(tmp_path):
    entries, problems = load_one(
        tmp_path,
        performer(id="Perf", years=[1975, 1995], skip=["skipped-jgb"], find={"performer": ["P"], "media": ["etree"], "identifier": "jgb"}),
    )
    assert problems == []
    return entries[0]


def test_r5_a_wanted_item_is_kept(jgb):
    assert artists.reason(jgb, item(identifier="jgb1980-01-01", date="1980-01-01")) == ""


def test_r5_each_reason_is_named(jgb):
    assert artists.reason(jgb, item(identifier="skipped-jgb")) == "in skip"
    assert artists.reason(jgb, item(identifier="jgb1", date="19800101")) == "no usable date"
    assert artists.reason(jgb, item(identifier="jgb1", date=None)) == "no usable date"
    assert artists.reason(jgb, item(identifier="jgb1", date="1980-13-45")) == "no usable date"
    assert artists.reason(jgb, item(identifier="jgb1", date="1980-01-01", addeddate="")) == "no added date"
    assert artists.reason(jgb, {"identifier": "jgb1", "date": "1980-01-01"}) == "no added date"
    assert artists.reason(jgb, item(identifier="jgb1", date="2019-01-01")) == "year 2019 outside 1975-1995"
    assert artists.reason(jgb, item(identifier="other", date="1980-01-01")) == 'no "jgb" in the identifier'


def test_r5_the_identifier_text_is_matched_ignoring_case(jgb):
    assert artists.reason(jgb, item(identifier="JGB1980", date="1980-01-01")) == ""


def test_r5_the_first_matching_rule_wins(jgb):
    # Every rule fails here; each step removes the one that was reported.
    bad = item(identifier="skipped-jgb", date="junk", addeddate="")
    assert artists.reason(jgb, bad) == "in skip"
    bad["identifier"] = "jgb"  # no longer skipped, so the date rule is the first to match
    assert artists.reason(jgb, bad) == "no usable date"
    bad["date"] = "2019-01-01"
    assert artists.reason(jgb, bad) == "no added date"
    bad["addeddate"] = "2020-01-01"
    assert artists.reason(jgb, bad) == "year 2019 outside 1975-1995"
    bad["date"] = "1980-01-01"
    bad["identifier"] = "x"
    assert artists.reason(jgb, bad) == 'no "jgb" in the identifier'


def test_r5_a_date_list_is_judged_by_its_first_element_and_only_ten_characters_count(jgb):
    assert artists.reason(jgb, item(identifier="jgb", date=["1980-02-03", "2019-01-01"])) == ""
    assert artists.reason(jgb, item(identifier="jgb", date="1980-02-03T00:00:00Z")) == ""
    assert artists.reason(jgb, item(identifier="jgb", date=[])) == "no usable date"
    assert artists.reason(jgb, item(identifier="jgb", date=[5])) == "no usable date"


def test_r5_the_last_year_null_means_this_year_and_moves_with_the_calendar(tmp_path):
    entries, _ = load_one(tmp_path, performer(years=[2000, None]))
    entry = entries[0]
    assert artists.reason(entry, item(date="2026-12-31"), this_year=2026) == ""
    assert artists.reason(entry, item(date="2027-01-01"), this_year=2026) == "year 2027 outside 2000-2026"
    assert artists.reason(entry, item(date="2027-01-01"), this_year=2027) == ""


def test_r5_an_entry_without_years_or_identifier_keeps_any_year(tmp_path):
    entries, _ = load_one(tmp_path, performer())
    assert artists.reason(entries[0], item(date="1901-01-01", identifier="anything")) == ""


def test_r5_a_non_performer_entry_is_judged_by_its_date_only(tmp_path):
    entries, _ = load_one(tmp_path, good(years=[1990, 1991]))
    entry = entries[0]
    assert artists.reason(entry, {"identifier": "x", "date": "2020-01-01"}) == ""
    assert artists.reason(entry, {"identifier": "x"}) == "no usable date"


def test_r5_kept_copies_and_tags_the_items(jgb):
    items = [
        item(identifier="jgb1", date=["1980-01-01", "x"], collection="etree"),
        item(identifier="jgb2", date="1981-01-01", collection=["etree", "other"]),
        item(identifier="jgb3", date="1982-01-01"),
        item(identifier="drop", date="1982-01-01"),
    ]
    del items[2]["collection"]
    result = artists.kept(jgb, items)
    assert [i["identifier"] for i in result] == ["jgb1", "jgb2", "jgb3"]
    assert result[0]["date"] == "1980-01-01" and result[0]["collection"] == ["etree", "Perf"]
    assert result[1]["collection"] == ["etree", "other", "Perf"]
    assert result[2]["collection"] == ["Perf"]
    assert all(isinstance(i["date"], str) for i in result)


def test_r5_kept_twice_gives_what_kept_once_does(jgb):
    items = [item(identifier="jgb1", date=["1980-01-01"]), item(identifier="jgb2", date="1981-01-01", collection="x")]
    once = artists.kept(jgb, items)
    assert artists.kept(jgb, once) == once


def test_r5_kept_leaves_its_input_alone_and_returns_new_dicts(jgb):
    items = [item(identifier="jgb1", date=["1980-01-01"], collection=["etree"])]
    before = json.loads(json.dumps(items))
    result = artists.kept(jgb, items)
    result[0]["collection"].append("changed")
    assert items == before
    assert result[0] is not items[0]


def test_r5_kept_does_not_tag_twice(jgb):
    result = artists.kept(jgb, [item(identifier="jgb1", date="1980-01-01", collection=["Perf"])])
    assert result[0]["collection"] == ["Perf"]


# --- the query term -------------------------------------------------------------------------


def test_r5_find_clause_for_performers_and_collections(tmp_path, monkeypatch):
    write_list(
        tmp_path,
        [
            {"id": "Two", "find": {"performer": ["A B", "The A B"], "media": ["etree", "audio"]}},
            {"id": "One", "find": {"performer": ["Solo"], "media": ["audio"]}},
            good(),
        ],
        monkeypatch,
    )
    assert artists.find_clause("Two") == 'creator:("A B" OR "The A B") AND mediatype:(etree OR audio)'
    assert artists.find_clause("One") == 'creator:("Solo") AND mediatype:(audio)'
    assert artists.find_clause(["One"]) == 'creator:("Solo") AND mediatype:(audio)'
    assert artists.find_clause("Band") == "collection:Band"
    assert artists.find_clause("Unlisted") == "collection:Unlisted"
    assert artists.find_clause(["Two", "Band"]) == "collection:['Two', 'Band']"
    assert artists.find_clause(["Band"]) == "collection:['Band']"


# --- archive.org answers as fixtures ----------------------------------------------------------


@pytest.fixture(autouse=True)
def options(monkeypatch):
    monkeypatch.setattr(config, "optd", {"PLAY_LOSSLESS": False, "FAVORED_TAPER": []}, raising=False)


class Reply:
    status_code = 200
    url = "https://archive.test/scrape"

    def __init__(self, items, total=0):
        # A `total` of 0 ends the paging after this page. A test of paging gives the real total.
        self.body = {"total": total, "count": len(items), "items": items}

    def json(self):
        return self.body


class Answers:
    """Stands in for `requests.get`: answers each call with the next page and records what was asked."""

    def __init__(self, *pages):
        self.pages = list(pages)
        self.calls = []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append({"q": params["q"], "params": dict(params), "timeout": timeout})
        if not self.pages:
            pytest.fail("more requests than pages")  # not an Exception: the download would retry it after a sleep
        return self.pages.pop(0)

    @property
    def queries(self):
        return [c["q"] for c in self.calls]


@pytest.fixture
def answers(monkeypatch):
    def install(*pages):
        fake = Answers(*pages)
        monkeypatch.setattr(A.requests, "get", fake)
        return fake

    return install


def raw(identifier, date, **over):
    """One item as the scrape API returns it."""
    base = {"identifier": identifier, "date": date, "addeddate": "2011-01-11T02:26:08Z", "collection": ["etree"]}
    base.update(over)
    return base


def stored(folder):
    """{file name: parsed content} of the period files in `folder`."""
    return {p.name: json.loads(p.read_text()) for p in sorted(Path(folder).glob("ids_*.json"))}


def stored_ids(folder):
    return sorted(i["identifier"] for items in stored(folder).values() for i in items)


def broken_list(tmp_path, monkeypatch):
    return write_list(tmp_path, b"not json", monkeypatch)


# --- queries (shipped list) -------------------------------------------------------------------

ABB_TERM = 'creator:("Allman Brothers Band" OR "The Allman Brothers Band") AND mediatype:(etree OR audio)'
JGB_TERM = 'creator:("Jerry Garcia" OR "Jerry Garcia Band") AND mediatype:(etree OR audio)'
OSEES_TERM = 'creator:("Osees" OR "Oh Sees" OR "Thee Oh Sees" OR "OCS") AND mediatype:(etree OR audio)'
TOP_UP = datetime.datetime(2026, 3, 4, 5, 6, 7)


def test_r4_the_collection_query_is_as_before_in_both_forms(answers):
    fake = answers(Reply([]), Reply([]), Reply([]))
    dl = A.IATapeDownloader()
    dl._get_piece("1960-01-01", "2026-12-31", collection="GratefulDead")
    dl._get_piece("1960-01-01", "2026-12-31", TOP_UP, collection="GratefulDead")
    dl._get_piece("1960-01-01", "2026-12-31")
    assert fake.queries == [
        "collection:GratefulDead AND date:[1960-01-01 TO 2026-12-31]",
        "collection:GratefulDead AND date:[1960-01-01 TO 2026-12-31] AND addeddate:[2026-03-04 05:06:07 TO 2026-12-31]",
        "collection:etree AND date:[1960-01-01 TO 2026-12-31]",
    ]


def test_r4_the_chunk_query_with_a_list_of_collections_is_as_before(answers):
    fake = answers(Reply([]), Reply([]))
    A.IATapeDownloader(collection_list=["GratefulDead", "Phish"])._get_chunk(1977)
    A.IATapeDownloader(collection_list="GratefulDead")._get_chunk(1977, cursor="abc")
    assert fake.queries == [
        "collection:['GratefulDead', 'Phish'] AND year:1977",
        "collection:GratefulDead AND year:1977",
    ]
    assert fake.calls[1]["params"]["cursor"] == "abc"


def test_r6_a_collection_pages_by_what_was_new_and_asks_the_same_questions_as_before(answers, tmp_path):
    # Three pages overlap on their last date. The third brings nothing new, so the loop stops there although
    # the rows seen (5) are still under 1.25 * the total (10).
    fake = answers(
        Reply([raw("a", "1970-01-01T00:00:00Z"), raw("b", "1970-02-02T00:00:00Z")], total=10),
        Reply([raw("b", "1970-02-02T00:00:00Z"), raw("c", "1970-03-03T00:00:00Z")], total=10),
        Reply([raw("c", "1970-03-03T00:00:00Z")], total=10),
    )
    folder = tmp_path / "GratefulDead_ids"
    assert A.IATapeDownloader().get_all_tapes(str(folder), date_range=[1960, 2026]) == 3
    assert fake.queries == [
        "collection:GratefulDead AND date:[1960-01-01 TO 2026-12-31]",
        "collection:GratefulDead AND date:[1970-02-02 TO 2026-12-31]",
        "collection:GratefulDead AND date:[1970-03-03 TO 2026-12-31]",
    ]
    assert fake.pages == []
    assert stored_ids(folder) == ["a", "b", "c"]


@pytest.mark.parametrize(
    "entry_id, term",
    [("AllmanBrothersBand", ABB_TERM), ("JerryGarciaBand", JGB_TERM), ("Osees", OSEES_TERM)],
)
def test_r4_a_performer_query_is_the_list_term_and_the_date_window_on_every_path(answers, tmp_path, entry_id, term, frozen_today):
    window = "date:[1960-01-01 TO 2026-12-31]"
    today = frozen_today
    fake = answers(*[Reply([]) for _ in range(6)])
    dl = A.IATapeDownloader()
    dl._get_piece("1960-01-01", "2026-12-31", collection=entry_id)  # first download
    dl._get_piece("1960-01-01", "2026-12-31", TOP_UP, collection=entry_id)
    dl.get_all_tapes(str(tmp_path / f"{entry_id}_ids"), TOP_UP)  # the top-up of the updater: no date range
    A.IATapeDownloader(collection_list=entry_id)._get_chunk(1975)
    archive = object.__new__(A.GDArchive)  # the refresh asks for a folder named `<id>_ids.refresh`
    archive.downloader, archive.date_range = dl, (1960, 2026)
    archive.download_ids(str(tmp_path / f"{entry_id}_ids"), str(tmp_path / f"{entry_id}_ids.refresh"))
    dl.get_all_tapes(str(tmp_path / f"{entry_id}_ids"), date_range=[1960, 2026])
    assert fake.queries == [
        f"{term} AND {window}",
        f"{term} AND {window} AND addeddate:[2026-03-04 05:06:07 TO 2026-12-31]",
        f"{term} AND date:[1880-01-01 TO {today}] AND addeddate:[2026-03-04 05:06:07 TO {today}]",
        f"{term} AND year:1975",
        f"{term} AND {window}",
        f"{term} AND {window}",
    ]
    assert fake.calls[4]["timeout"] == A.PIECE_TIMEOUT


def test_r4_the_allman_brothers_query_is_the_literal_string_of_the_spec(answers):
    fake = answers(Reply([]))
    A.IATapeDownloader()._get_piece("1960-01-01", "2026-12-31", collection="AllmanBrothersBand")
    assert fake.queries == [
        'creator:("Allman Brothers Band" OR "The Allman Brothers Band") AND mediatype:(etree OR audio) '
        "AND date:[1960-01-01 TO 2026-12-31]"
    ]


def test_r4_jerry_garcia_band_is_found_by_performer_and_the_identifier_text_is_not_in_the_query(answers):
    fake = answers(Reply([]))
    A.IATapeDownloader()._get_piece("1960-01-01", "2026-12-31", collection="JerryGarciaBand")
    assert "jgb" not in fake.queries[0].lower().replace("jerry garcia band", "")


def test_r4_with_a_broken_list_every_name_is_a_collection_query(answers, tmp_path, monkeypatch):
    broken_list(tmp_path, monkeypatch)
    fake = answers(Reply([]), Reply([]), Reply([]), Reply([]), Reply([]), Reply([]))
    dl = A.IATapeDownloader()
    for name in ("AllmanBrothersBand", "GratefulDead"):
        dl._get_piece("1960-01-01", "2026-12-31", collection=name)
        dl._get_piece("1960-01-01", "2026-12-31", TOP_UP, collection=name)
    A.IATapeDownloader(collection_list="AllmanBrothersBand")._get_chunk(1975)
    A.IATapeDownloader(collection_list=["GratefulDead", "Phish"])._get_chunk(1975)
    assert fake.queries == [
        "collection:AllmanBrothersBand AND date:[1960-01-01 TO 2026-12-31]",
        "collection:AllmanBrothersBand AND date:[1960-01-01 TO 2026-12-31] AND addeddate:[2026-03-04 05:06:07 TO 2026-12-31]",
        "collection:GratefulDead AND date:[1960-01-01 TO 2026-12-31]",
        "collection:GratefulDead AND date:[1960-01-01 TO 2026-12-31] AND addeddate:[2026-03-04 05:06:07 TO 2026-12-31]",
        "collection:AllmanBrothersBand AND year:1975",
        "collection:['GratefulDead', 'Phish'] AND year:1975",
    ]


def test_r4_the_year_download_keeps_what_the_performer_entry_keeps(answers, tmp_path, monkeypatch):
    write_list(tmp_path, [performer(years=[1975, 1995])], monkeypatch)
    answers(Reply([raw("keep", "1980-01-01"), raw("old", "1960-01-01")], total=2))
    tapes = A.IATapeDownloader(collection_list="Perf")._get_tapes_year(1980)
    assert [t["identifier"] for t in tapes] == ["keep"]
    assert tapes[0]["collection"] == ["etree", "Perf"]


def test_r4_an_id_that_differs_from_a_listed_one_only_in_case_is_a_plain_collection_for_the_query_and_the_filter(
    answers, tmp_path, monkeypatch
):
    write_list(tmp_path, [performer(years=[1975, 1995])], monkeypatch)
    fake = answers(Reply([raw("old", "1970-01-01", collection=["perf"])]))
    assert artists.entry("perf") is None and artists.performer_entry("perf") is None
    assert artists.find_clause("perf") == "collection:perf"
    folder = tmp_path / "perf_ids"
    assert download(folder) == 1  # outside the list's years, but the list does not know this name: stored as it came
    assert fake.queries == ["collection:perf AND date:[1960-01-01 TO 2026-12-31]"]
    assert [i["collection"] for part in stored(folder).values() for i in part] == [["perf"]]


# --- performer items: what is stored and how the pages go ---------------------------------------


@pytest.fixture
def perf_list(tmp_path, monkeypatch):
    """A list with one performer entry, `Perf`, for years 1975-1995, skipping `skipped`, and one collection, `Band`."""
    return write_list(tmp_path, [performer(years=[1975, 1995], skip=["skipped"]), good()], monkeypatch)


def download(folder, **kw):
    return A.IATapeDownloader().get_all_tapes(str(folder), date_range=[1960, 2026], **kw)


def test_r5_only_wanted_performer_items_are_stored_and_tagged(perf_list, answers, tmp_path):
    answers(
        Reply(
            [
                raw("p-good", "1980-05-05T00:00:00Z", collection="etree"),
                raw("p-listdate", ["1981-01-01", "zz"], collection=["etree", "audio"]),
                raw("skipped", "1982-02-02"),
                raw("p-old", "1970-01-01"),
                raw("p-nodate", None),
                raw("p-noadded", "1983-03-03", addeddate=""),
            ]
        )
    )
    folder = tmp_path / "Perf_ids"
    assert download(folder) == 2
    items = {i["identifier"]: i for items in stored(folder).values() for i in items}
    assert sorted(items) == ["p-good", "p-listdate"]
    assert items["p-good"]["collection"] == ["etree", "Perf"]
    assert items["p-listdate"]["collection"] == ["etree", "audio", "Perf"]
    assert items["p-listdate"]["date"] == "1981-01-01"


def test_r5_a_collection_entrys_items_are_stored_untouched_whatever_its_years(answers, tmp_path, monkeypatch):
    write_list(tmp_path, [good(years=[1990, 1991])], monkeypatch)
    items = [
        raw("c-1", "1970-01-01T00:00:00Z", collection="Band"),  # a bare string stays a string
        raw("c-2", ["1980-02-02", "x"], collection=["Band", "etree"]),  # outside `years`; a date list stays a list
        raw("c-3", "1980-03-03", addeddate="", extra=[1, 2]),
    ]
    answers(Reply(json.loads(json.dumps(items))))
    folder = tmp_path / "Band_ids"
    assert download(folder) == 3
    on_disk = [i for part in stored(folder).values() for i in part]
    assert sorted(on_disk, key=lambda i: i["identifier"]) == items


def test_r5_the_refresh_folder_is_tagged_by_the_name_passed_in(perf_list, answers, tmp_path):
    answers(Reply([raw("p-good", "1980-05-05")]))
    archive = object.__new__(A.GDArchive)
    archive.downloader, archive.date_range = A.IATapeDownloader(), (1960, 2026)
    into = tmp_path / "Perf_ids.refresh"
    archive.download_ids(str(tmp_path / "Perf_ids"), str(into))
    assert [i["collection"] for part in stored(into).values() for i in part] == [["etree", "Perf"]]


def test_r6_a_first_page_that_is_all_filtered_out_does_not_stop_the_paging(perf_list, answers, tmp_path):
    # Page 1 holds only items before the entry's years. Page 2 starts at the date of page 1's last item and
    # brings the wanted one. Page 3 repeats it, so nothing is new and the loop ends.
    fake = answers(
        Reply([raw("old-1", "1970-01-01"), raw("old-2", "1970-02-02")], total=6),
        Reply([raw("old-2", "1970-02-02"), raw("p-good", "1980-05-05")], total=6),
        Reply([raw("p-good", "1980-05-05")], total=6),
    )
    folder = tmp_path / "Perf_ids"
    assert download(folder) == 1
    assert fake.queries == [
        f"{artists.find_clause('Perf')} AND date:[{d} TO 2026-12-31]" for d in ("1960-01-01", "1970-02-02", "1980-05-05")
    ]
    assert fake.queries[0].startswith("creator:")
    assert stored_ids(folder) == ["p-good"]


def test_r6_the_paging_stops_when_a_page_brings_no_identifier_not_seen_before(perf_list, answers, tmp_path):
    fake = answers(Reply([raw("a", "1980-01-01")], total=100), Reply([raw("a", "1980-01-01")], total=100))
    assert download(tmp_path / "Perf_ids") == 1
    assert len(fake.calls) == 2


def test_r6_the_paging_stops_at_one_and_a_quarter_times_the_total(perf_list, answers, tmp_path):
    fake = answers(
        Reply([raw("a", "1980-01-01"), raw("b", "1980-02-02")], total=3),
        Reply([raw("c", "1980-03-03")], total=3),
        Reply([raw("d", "1980-04-04")], total=3),
    )
    assert download(tmp_path / "Perf_ids") == 4
    assert len(fake.calls) == 3


@pytest.mark.parametrize(
    "last_items, next_date",
    [
        ([raw("b", ["1981-02-03", "zz"])], "1981-02-03"),  # a list gives its first element
        ([raw("b", "junk")], "1980-01-01"),  # a broken date: the one before it
        ([{"identifier": "b", "addeddate": "2001-01-01T00:00:00Z"}], "1980-01-01"),  # no date at all
        ([raw("b", "1981-02-03T04:05:06Z")], "1981-02-03"),
    ],
    ids=["list", "broken", "missing", "timestamp"],
)
def test_r6_the_next_date_is_that_of_the_last_raw_item_with_a_usable_date(perf_list, answers, tmp_path, last_items, next_date):
    fake = answers(
        Reply([raw("a", "1980-01-01")] + last_items, total=10),
        Reply([raw("a", "1980-01-01")], total=10),
    )
    download(tmp_path / "Perf_ids")
    assert fake.queries[1].endswith(f"date:[{next_date} TO 2026-12-31]")


def test_r6_a_raw_page_without_any_usable_date_ends_the_paging(perf_list, answers, tmp_path):
    fake = answers(Reply([raw("a", "junk"), raw("b", None)], total=10))
    assert download(tmp_path / "Perf_ids") == 0
    assert len(fake.calls) == 1


def test_r6_nothing_kept_writes_no_period_file_and_no_marker_and_the_search_runs_at_each_start(perf_list, answers, tmp_path):
    fake = answers(Reply([raw("old", "1970-01-01")]), Reply([raw("old", "1970-01-01")]))
    for _ in range(2):  # two starts
        archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
        assert archive.tapes == []
    folder = tmp_path / "Perf_ids"
    assert not list(folder.glob("ids_*.json")) and not (folder / A.FIELDS_MARKER).exists()
    assert len(fake.calls) == 2


def test_r6_a_finished_first_download_stores_tagged_items_and_sets_the_marker(perf_list, answers, tmp_path):
    answers(Reply([raw("p-good", "1980-05-05"), raw("old", "1970-01-01")]))
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
    assert [(t.identifier, t.artist) for t in archive.tapes] == [("p-good", "Perf")]
    assert (tmp_path / "Perf_ids" / A.FIELDS_MARKER).exists()


# --- loading folders already on the card -------------------------------------------------------


def write_folder(path, items, name="ids_1980.json"):
    path.mkdir(parents=True, exist_ok=True)
    (path / name).write_text(json.dumps(items), encoding="utf-8")
    return path


def folder_bytes(folder):
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


def test_r7_a_folder_stored_without_the_tag_loads_its_usable_items(perf_list, tmp_path):
    folder = write_folder(
        tmp_path / "Perf_ids",
        [
            raw("untagged", "1980-05-05", collection=["etree"]),
            raw("bare-string", "1981-01-01", collection="etree"),
            raw("listdate", ["1982-02-02", "x"], collection=["etree"]),
            raw("too-old", "1970-01-01"),
        ],
    )
    before = folder_bytes(folder)
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
    assert sorted(t.identifier for t in archive.tapes) == ["bare-string", "listdate", "untagged"]
    assert {t.artist for t in archive.tapes} == {"Perf"}
    assert folder_bytes(folder) == before


def test_r7_a_skip_added_later_hides_a_stored_item_and_the_files_stay(tmp_path, monkeypatch):
    items = [raw("keep", "1980-05-05", collection=["etree", "Perf"]), raw("skipped", "1980-06-06", collection=["etree", "Perf"])]
    folder = write_folder(tmp_path / "Perf_ids", items)
    before = folder_bytes(folder)
    write_list(tmp_path, [performer()], monkeypatch)
    assert sorted(t.identifier for t in A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"]).tapes) == ["keep", "skipped"]
    artists.reset()
    write_list(tmp_path, [performer(skip=["skipped"])], monkeypatch)
    assert [t.identifier for t in A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"]).tapes] == ["keep"]
    assert folder_bytes(folder) == before


def test_r7_the_newest_added_date_is_taken_from_the_raw_items(perf_list, tmp_path):
    write_folder(
        tmp_path / "Perf_ids",
        [
            raw("keep", "1980-05-05", addeddate="2011-01-01T00:00:00Z"),
            raw("skipped", "1980-06-06", addeddate="2020-02-02T00:00:00Z"),
            raw("too-old", "1970-01-01", addeddate="2019-09-09T00:00:00Z"),
        ],
    )
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
    tapes, newest = archive.load_current_tapes(meta_path=str(tmp_path / "Perf_ids"))
    assert [t["identifier"] for t in tapes] == ["keep"]
    assert newest == "2020-02-02T00:00:00Z"


def test_r7_a_collection_folder_is_loaded_as_before(perf_list, tmp_path):
    write_folder(tmp_path / "Band_ids", [raw("b-1", "1970-01-01", collection=["Band"]), raw("other", "1970-01-01", collection=["etree"])])
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Band"])
    assert [t.identifier for t in archive.tapes] == ["b-1"]


def test_r7_a_folder_whose_every_stored_item_is_filtered_out_loads_no_tapes_and_asks_for_nothing(perf_list, tmp_path):
    # The suite's request guard fails the test if the load or the with_latest top-up asks archive.org for anything.
    folder = write_folder(
        tmp_path / "Perf_ids", [raw("too-old", "1970-01-01"), raw("skipped", "1980-06-06")], name="ids_1980.json"
    )
    before = folder_bytes(folder)
    for with_latest in (False, True):
        archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"], with_latest=with_latest)
        assert archive.tapes == [] and archive.dates == [] and archive.tape_dates == {}
    assert archive.load_current_tapes(meta_path=str(folder)) == ([], None)
    assert folder_bytes(folder) == before


def test_r6_a_top_up_whose_new_items_are_all_filtered_out_stores_nothing_and_keeps_the_tapes(perf_list, answers, tmp_path, frozen_today):
    folder = write_folder(tmp_path / "Perf_ids", [raw("keep", "1980-05-05", addeddate="2011-01-11T02:26:08Z")])
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
    before = folder_bytes(folder)
    fake = answers(Reply([raw("too-old", "1970-01-01", addeddate="2012-01-01T00:00:00Z"), raw("skipped", "1980-06-06")]))
    archive.load_archive(reload_ids=False, with_latest=True)  # what the updater does
    today = frozen_today
    assert fake.queries == [
        f"{artists.find_clause('Perf')} AND date:[1880-01-01 TO {today}] AND addeddate:[2011-01-11 01:26:08 TO {today}]"
    ]
    assert [t.identifier for t in archive.tapes] == ["keep"]
    assert folder_bytes(folder) == before and not (folder / A.FIELDS_MARKER).exists()


def refreshed_world(tmp_path, old_files):
    """A GDArchive over `Perf_ids` holding `old_files` ({file: items}, no marker), inside an Archivary that holds it."""
    folder = tmp_path / "Perf_ids"
    for name, items in old_files.items():
        write_folder(folder, items, name=name)
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
    arch = object.__new__(A.Archivary)
    arch.collection_list, arch.archives = ["Perf"], [archive]
    arch.tape_dates = arch.get_tape_dates()
    arch.dates = sorted(arch.tape_dates)
    return folder, archive, arch


def test_r7_a_refreshed_performer_folder_is_swapped_in_with_the_tag_and_loads_as_its_artist(perf_list, answers, tmp_path):
    folder, archive, arch = refreshed_world(
        tmp_path, {"ids_1980.json": [raw("old-1", "1980-05-05"), raw("old-2", "1981-01-01")]}
    )
    assert archive.stale_id_dirs() == [str(folder)]  # no marker: downloaded before the venue fields
    fake = answers(
        Reply([raw("old-1", "1980-05-05"), raw("old-2", "1981-01-01"), raw("new-3", "1982-02-02"), raw("old", "1970-01-01")])
    )
    assert arch.refresh_ids(threading.Lock()) == ["Perf_ids"]
    assert fake.queries[0].startswith(artists.find_clause("Perf")) and len(fake.calls) == 1
    assert sorted(t.identifier for t in archive.tapes) == ["new-3", "old-1", "old-2"]
    assert {t.artist for t in archive.tapes} == {"Perf"}
    assert sorted(i["identifier"] for part in stored(folder).values() for i in part) == ["new-3", "old-1", "old-2"]
    assert all(i["collection"] == ["etree", "Perf"] for part in stored(folder).values() for i in part)
    assert A.ids_current(folder) and archive.stale_id_dirs() == []
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith("Perf")) == ["Perf_ids"]
    assert [t.identifier for t in arch.tape_dates["1982-02-02"]] == ["new-3"]


def test_r7_a_refresh_is_refused_when_the_old_folder_has_a_period_file_that_only_held_filtered_items(
    perf_list, answers, tmp_path, caplog
):
    # The accepted limit of the spec: the new folder cannot hold a file for a period in which nothing is kept.
    folder, archive, arch = refreshed_world(
        tmp_path,
        {"ids_1980.json": [raw("old-1", "1980-05-05")], "ids_1970.json": [raw("too-old", "1970-01-01")]},
    )
    before = folder_bytes(folder)
    answers(Reply([raw("old-1", "1980-05-05"), raw("too-old", "1970-01-01")]))
    with caplog.at_level(logging.WARNING):
        assert arch.refresh_ids(threading.Lock()) == []
    assert "id refresh failed for Perf_ids" in caplog.text
    assert folder_bytes(folder) == before and not A.ids_current(folder)
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith("Perf")) == ["Perf_ids"]
    assert [t.identifier for t in archive.tapes] == ["old-1"]


# --- who a tape belongs to -------------------------------------------------------------------


def test_r8_the_artist_of_a_performer_tape_is_its_id_with_one_name_or_several(perf_list, tmp_path):
    write_folder(tmp_path / "Perf_ids", [raw("p-1", "1980-05-05", collection=["etree"])])
    write_folder(tmp_path / "Band_ids", [raw("b-1", "1970-01-01", collection=["Band", "etree"])])
    one = A.GDArchive(dbpath=str(tmp_path), collection_list=["Perf"])
    assert [(t.identifier, t.artist) for t in one.tapes] == [("p-1", "Perf")]
    both = A.GDArchive(dbpath=str(tmp_path), collection_list=["Band", "Perf"])
    assert sorted((t.identifier, t.artist) for t in both.tapes) == [("b-1", "Band"), ("p-1", "Perf")]


def test_r8_one_recording_in_two_folders_is_two_tapes_one_for_each_artist(perf_list, tmp_path):
    write_folder(tmp_path / "Perf_ids", [raw("shared", "1980-05-05", collection=["etree"])])
    write_folder(tmp_path / "Band_ids", [raw("shared", "1980-05-05", collection=["Band", "etree"])])
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Band", "Perf"])
    assert sorted((t.identifier, t.artist) for t in archive.tapes) == [("shared", "Band"), ("shared", "Perf")]


def test_r8_a_raw_collection_with_an_earlier_chosen_name_wins(perf_list, tmp_path):
    write_folder(tmp_path / "Perf_ids", [raw("shared", "1980-05-05", collection=["Band", "etree"])])
    write_folder(tmp_path / "Band_ids", [raw("b-1", "1970-01-01", collection=["Band"])])
    archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["Band", "Perf"])
    assert sorted((t.identifier, t.artist) for t in archive.tapes) == [("b-1", "Band"), ("shared", "Band")]


# --- set breaks -----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def breaks():
    return A.GDSetBreaks(["JerryGarciaBand"])


def test_r9_jerry_garcia_band_gets_its_set_breaks_and_the_files_venue(breaks):
    info = breaks.get_date("JerryGarciaBand", "1975-09-18")
    assert info.n_sets > 0
    assert info.location == ("Sophie's", "Palo Alto", "CA")
    assert info.longbreaks == ["Edward", "How Sweet It Is (To Be Loved By You)"]
    tape = A.GDTape("/nonexistent", raw("jgb1975-09-18", "1975-09-18", collection=["JerryGarciaBand"]), breaks, ["JerryGarciaBand"])
    assert tape.artist == "JerryGarciaBand"
    assert tape.venue() == "Sophie's, Palo Alto, CA"


@pytest.mark.parametrize("artist", ["GratefulDead", "Ratdog", "DeadAndCompany", "DarkStarOrchestra"])
def test_r9_other_artists_match_their_rows_exactly_as_before(breaks, artist):
    want = {}
    for row in breaks.set_rows:
        if row.artist == artist:
            want.setdefault(row.date, []).append(row)
    got = breaks.get_artist_set_dict(artist)
    assert want and got == want


def test_r9_the_spaces_come_out_of_the_files_name_only(breaks):
    assert breaks.get_artist_set_dict("Jerry Garcia Band") == breaks.get_artist_set_dict("JerryGarciaBand")
    assert breaks.get_artist_set_dict("JerryGarcia") == {}


# --- tools/artists.py -------------------------------------------------------------------------------------------

TOOL_FILE = ROOT / "tools" / "artists.py"
TOOL_LIST = [
    {"id": "Phish", "find": {"phishin": True}},
    {"id": "Ween", "name": "Ween", "years": [1989, 2024], "find": {"collection": "Ween"}},
    {
        "id": "JerryGarciaBand",
        "name": "Jerry Garcia Band",
        "years": [1975, 1995],
        "find": {"performer": ["Jerry Garcia", "Jerry Garcia Band"], "media": ["etree", "audio"], "identifier": "jgb"},
        "skip": ["jgb1980-skipme"],
    },
]


class FakeResponse:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self._text = text

    def json(self):
        if self._text is not None:
            return json.loads(self._text)
        return self._body


class FakeGet:
    """Stands for requests.get: answers from a queue (or one answer for ever) and records each call."""

    def __init__(self, *answers, forever=None):
        self.answers = list(answers)
        self.forever = forever
        self.calls = []

    def __call__(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {}), timeout))
        answer = self.answers.pop(0) if self.answers else self.forever
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def tool():
    import importlib.util

    name = "_tool_artists_under_test"
    spec = importlib.util.spec_from_file_location(name, TOOL_FILE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    yield module
    sys.modules.pop(name, None)


@pytest.fixture
def tool_list(tmp_path):
    path = tmp_path / "list.json"
    path.write_text(json.dumps(TOOL_LIST), encoding="utf-8")
    return str(path)


def jgb_item(identifier, date, title="A show", added="2020-01-01T00:00:00Z", **more):
    item = {"identifier": identifier, "title": title, "date": date, "addeddate": added, "collection": ["etree"]}
    item.update(more)
    return item


def run_tool(tool, capsys, argv, get=None, list_path=None):
    code = tool.main(argv, get=get, list_path=list_path)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_r10_list_prints_one_tab_separated_line_per_entry_without_the_network(tool, tool_list, capsys):
    get = FakeGet()
    code, out, err = run_tool(tool, capsys, ["list"], get, tool_list)
    assert (code, err, get.calls) == (0, "", [])
    lines = out.splitlines()
    assert [line.split("\t") for line in lines] == [
        ["Phish", "-", "phish.in", "-"],
        ["Ween", "Ween", "collection Ween", "1989-2024"],
        ["JerryGarciaBand", "Jerry Garcia Band",
         "performer Jerry Garcia, Jerry Garcia Band; etree, audio; identifier jgb", "1975-1995"],
    ]


def test_r10_list_of_the_shipped_file_has_one_line_per_artist(tool, capsys):
    code, out, err = run_tool(tool, capsys, ["list"], FakeGet())
    assert code == 0 and err == ""
    assert [line.split("\t")[0] for line in out.splitlines()] == SHIPPED_ORDER
    assert {len(line.split("\t")) for line in out.splitlines()} == {4}
    assert "Osees\tOsees\tperformer Osees, Oh Sees, Thee Oh Sees, OCS; etree, audio\t1997-now" in out.splitlines()


def test_r10_a_list_with_a_null_last_year_prints_now(tool, tmp_path, capsys):
    path = tmp_path / "now.json"
    path.write_text(json.dumps([{"id": "Ween", "years": [1989, None], "find": {"collection": "Ween"}}]), encoding="utf-8")
    code, out, _ = run_tool(tool, capsys, ["list"], FakeGet(), str(path))
    assert code == 0 and out == "Ween\t-\tcollection Ween\t1989-now\n"


def test_r10_check_says_kept_or_why_for_every_item_and_totals_the_kept(tool, tool_list, capsys):
    items = [
        jgb_item("jgb1990-02-02.late", "1990-02-02", "Late"),
        jgb_item("jgb1980-skipme", "1980-05-05", "Skipped one"),
        jgb_item("jgb-undated", None, "No date"),
        {"identifier": "jgb1981-01-01", "title": "No added", "date": "1981-01-01"},
        jgb_item("jgb2019-01-01", "2019-01-01", "Too late"),
        jgb_item("garcia1982-01-01", "1982-01-01", "Wrong id"),
        jgb_item("jgb1976-06-06", ["1976-06-06T00:00:00Z", "x"], "Early, a list"),
        jgb_item("jgb-broken", "1980-13-45", "Broken date"),
    ]
    get = FakeGet(FakeResponse(body={"items": items}))
    code, out, err = run_tool(tool, capsys, ["check", "JerryGarciaBand"], get, tool_list)
    assert (code, err) == (0, "")
    lines = out.splitlines()
    assert lines[0] == (
        'query: creator:("Jerry Garcia" OR "Jerry Garcia Band") AND mediatype:(etree OR audio)'
    )
    assert lines[1:] == [
        "1976-06-06\tjgb1976-06-06\tEarly, a list\tkept\tEarly, a list",
        "1980-05-05\tjgb1980-skipme\tSkipped one\tskipped: in skip",
        "1981-01-01\tjgb1981-01-01\tNo added\tskipped: no added date",
        "1982-01-01\tgarcia1982-01-01\tWrong id\tskipped: no \"jgb\" in the identifier",
        "1990-02-02\tjgb1990-02-02.late\tLate\tkept\tLate",
        "2019-01-01\tjgb2019-01-01\tToo late\tskipped: year 2019 outside 1975-1995",
        "-\tjgb-broken\tBroken date\tskipped: no usable date",
        "-\tjgb-undated\tNo date\tskipped: no usable date",
        "found 8, kept 2, first year 1976, last year 1990",
    ]


def test_r10_check_asks_for_the_fields_without_a_date_window_and_with_a_timeout(tool, tool_list, capsys):
    get = FakeGet(FakeResponse(body={"items": []}))
    code, out, _ = run_tool(tool, capsys, ["check", "Ween"], get, tool_list)
    assert code == 0
    assert out.splitlines() == ["query: collection:Ween", "found 0, kept 0, first year -, last year -"]
    (url, params, timeout), = get.calls
    assert params["q"] == "collection:Ween" and "date:[" not in params["q"]
    assert set(params["fields"].split(",")) == {
        "identifier", "title", "date", "addeddate", "collection", "venue", "coverage"
    }
    assert int(params["count"]) >= 100 and "cursor" not in params
    assert timeout == 60


def test_r10_check_follows_the_cursor_to_the_last_page_and_sorts_across_pages(tool, tool_list, capsys):
    page1 = {"items": [jgb_item("jgb1990-01-01", "1990-01-01", "Second")], "cursor": "CUR1"}
    page2 = {"items": [jgb_item("jgb1980-01-01", "1980-01-01", "First")], "cursor": "CUR2"}
    page3 = {"items": [jgb_item("jgb1985-01-01", "1985-01-01", "Middle")]}
    get = FakeGet(FakeResponse(body=page1), FakeResponse(body=page2), FakeResponse(body=page3))
    code, out, _ = run_tool(tool, capsys, ["check", "JerryGarciaBand"], get, tool_list)
    assert code == 0
    assert [c[1].get("cursor") for c in get.calls] == [None, "CUR1", "CUR2"]
    assert len({c[1]["sorts"] for c in get.calls}) == 1 and len({c[1]["q"] for c in get.calls}) == 1
    assert [line.split("\t")[2] for line in out.splitlines()[1:4]] == ["First", "Middle", "Second"]
    assert out.splitlines()[-1] == "found 3, kept 3, first year 1980, last year 1990"


def test_r10_a_title_is_cleaned_of_control_characters_and_cut_at_eighty(tool, tool_list, capsys):
    nasty = "Live\tat\nthe \x1b[31mred\x07 room\x00 \u202e\u200b" + "x" * 200
    items = [jgb_item("jgb1980-01-01", "1980-01-01", nasty), jgb_item("jgb1981-01-01\x1b]0;pwn\x07", "1981-01-01\x1b", ["T1", "T2"])]
    get = FakeGet(FakeResponse(body={"items": items}))
    code, out, _ = run_tool(tool, capsys, ["check", "JerryGarciaBand"], get, tool_list)
    assert code == 0
    for line in out.splitlines():
        assert all(c.isprintable() or c == "\t" for c in line)
    first = out.splitlines()[1].split("\t")
    assert len(first) == 5
    assert first[2].startswith("Live at the [31mred room ") and len(first[2]) == 80
    assert first[4].startswith("the [31mred room xxx") and len(first[4]) > 200  # the venue line is not cut
    second = out.splitlines()[2].split("\t")
    assert len(second) == 5 and second[1] == "jgb1981-01-01]0;pwn" and second[2] == "T1"


def test_r10_a_collection_item_without_a_date_is_listed_with_a_reason(tool, tool_list, capsys):
    items = [{"identifier": "w1", "title": "Dated", "date": "2001-02-03"}, {"identifier": "w2", "title": "Undated"}]
    code, out, _ = run_tool(tool, capsys, ["check", "Ween"], FakeGet(FakeResponse(body={"items": items})), tool_list)
    assert code == 0
    assert out.splitlines()[1:] == [
        "2001-02-03\tw1\tDated\tkept\tDated",
        "-\tw2\tUndated\tskipped: no usable date",
        "found 2, kept 1, first year 2001, last year 2001",
    ]


def test_r10_check_of_phish_prints_where_its_shows_come_from_and_asks_nothing(tool, tool_list, capsys):
    get = FakeGet()
    code, out, err = run_tool(tool, capsys, ["check", "Phish"], get, tool_list)
    assert (code, err, get.calls) == (0, "", [])
    assert "phish.in" in out


@pytest.mark.parametrize("argv", [[], ["check"], ["check", ""], ["list", "x"], ["check", "a", "b"], ["frobnicate"], ["--help"]])
def test_r10_wrong_usage_exits_2_and_asks_nothing(tool, tool_list, capsys, argv):
    get = FakeGet()
    code, out, err = run_tool(tool, capsys, argv, get, tool_list)
    assert code == 2 and out == "" and "usage" in err and get.calls == []


def test_r10_an_id_not_in_the_list_exits_2_and_asks_nothing(tool, tool_list, capsys):
    get = FakeGet()
    code, out, err = run_tool(tool, capsys, ["check", "Nobody\x1b[2J"], get, tool_list)
    assert code == 2 and out == "" and get.calls == []
    assert "\x1b" not in err and "Nobody" in err


def test_r10_an_http_error_exits_1_with_the_code_and_no_address(tool, tool_list, capsys):
    get = FakeGet(FakeResponse(status=503, text="<html>secret body https://archive.org/x</html>"))
    code, out, err = run_tool(tool, capsys, ["check", "Ween"], get, tool_list)
    assert code == 1
    assert err.strip() == "archive.org answered 503"
    assert "body" not in out + err and "http" not in out + err and "Traceback" not in out + err


def test_r10_a_timeout_exits_1_with_the_error_type_and_no_address(tool, tool_list, capsys):
    import requests

    get = FakeGet(requests.Timeout("HTTPSConnectionPool(host='archive.org'): https://archive.org/services/x?q=1"))
    code, out, err = run_tool(tool, capsys, ["check", "Ween"], get, tool_list)
    assert code == 1
    assert err.strip() == "archive.org did not answer (Timeout)"
    assert "archive.org/" not in out + err and "HTTPS" not in out + err and "Traceback" not in out + err


@pytest.mark.parametrize(
    "answer",
    [
        FakeResponse(text="<html>not json https://archive.org/leak</html>"),
        FakeResponse(body={"total": 3}),
        FakeResponse(body={"items": "no"}),
        FakeResponse(body=["items"]),
        FakeResponse(body={"items": [], "cursor": 5}),
        FakeResponse(body=None),
    ],
)
def test_r10_an_answer_that_cannot_be_read_exits_1_without_the_body(tool, tool_list, capsys, answer):
    code, out, err = run_tool(tool, capsys, ["check", "Ween"], FakeGet(answer), tool_list)
    assert code == 1
    assert err.strip() == "archive.org did not answer (ValueError)"
    assert "leak" not in out + err and "Traceback" not in out + err


def test_r10_a_cursor_that_repeats_stops_the_tool_after_two_requests(tool, tool_list, capsys):
    get = FakeGet(forever=FakeResponse(body={"items": [], "cursor": "SAME"}))
    code, out, err = run_tool(tool, capsys, ["check", "Ween"], get, tool_list)
    assert code == 1 and len(get.calls) == 2
    assert err.strip() == "archive.org did not answer (endless paging)"


def test_r10_a_cursor_that_always_changes_stops_at_the_page_limit(tool, tool_list, capsys, monkeypatch):
    monkeypatch.setattr(tool, "MAX_PAGES", 7)

    class Counting(FakeGet):
        def __call__(self, url, params=None, timeout=None):
            super().__call__(url, params, timeout)
            return FakeResponse(body={"items": [], "cursor": f"C{len(self.calls)}"})

    get = Counting()
    code, out, err = run_tool(tool, capsys, ["check", "Ween"], get, tool_list)
    assert code == 1 and len(get.calls) == 7
    assert err.strip() == "archive.org did not answer (endless paging)"


def test_r10_dropped_entries_go_to_stderr_and_the_rest_is_used(tool, tmp_path, capsys):
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps([{"id": "Ween", "find": {"collection": "Ween"}}, {"id": "bad id"}, {"id": "x", "find": 3}]), encoding="utf-8")
    for argv, get in (["list"], FakeGet()), (["check", "Ween"], FakeGet(FakeResponse(body={"items": []}))):
        code, out, err = run_tool(tool, capsys, argv, get, str(path))
        assert code == 0 and out.startswith(("Ween\t", "query:"))
        assert "bad id" in err and "x:" in err and str(tmp_path) not in err


@pytest.mark.parametrize("content", [None, b"", b"{}", b"\xff\xfe", b"[]", b'[{"id": 1}]'])
def test_r10_a_broken_list_exits_1_with_one_message_and_no_path(tool, tmp_path, capsys, content):
    path = tmp_path / "broken.json"
    if content is not None:
        path.write_bytes(content)
    for argv in (["list"], ["check", "Ween"]):
        get = FakeGet()
        code, out, err = run_tool(tool, capsys, argv, get, str(path))
        assert code == 1 and out == "" and get.calls == []
        assert err.strip() and str(tmp_path) not in err and "Traceback" not in err


def test_r10_the_tool_writes_nothing(tool, tool_list, tmp_path, capsys, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setenv("HOME", str(work))
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    items = [jgb_item("jgb1980-01-01", "1980-01-01")]
    run_tool(tool, capsys, ["list"], FakeGet(), tool_list)
    run_tool(tool, capsys, ["check", "JerryGarciaBand"], FakeGet(FakeResponse(body={"items": items})), tool_list)
    run_tool(tool, capsys, ["check", "Ween"], FakeGet(FakeResponse(status=500)), tool_list)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
    assert list(work.iterdir()) == []


def test_r10_the_tool_leaves_the_module_table_and_the_package_reader_alone(tool, tool_list, capsys):
    assert artists is sys.modules["timemachine.artists"]
    before = {k: sys.modules.get(k) for k in ("artists", "timemachine.artists")}
    run_tool(tool, capsys, ["list"], FakeGet(), tool_list)
    run_tool(tool, capsys, ["check", "Phish"], FakeGet(), tool_list)
    assert {k: sys.modules.get(k) for k in before} == before
    assert tool.READER_NAME not in sys.modules
    assert "artists" not in sys.modules or sys.modules["artists"] is not tool
    assert artists.entries() == artists.entries() and artists.PATH.endswith("artists.json")


def test_r10_running_the_tool_as_a_script_lists_the_artists(tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", str(TOOL_FILE), "list"], cwd=tmp_path, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0 and result.stderr == ""
    assert [line.split("\t")[0] for line in result.stdout.splitlines()] == SHIPPED_ORDER
    assert list(tmp_path.iterdir()) == []


def test_r10_running_the_tool_as_a_script_with_no_arguments_exits_2(tmp_path):
    result = subprocess.run([sys.executable, "-I", str(TOOL_FILE)], cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert result.returncode == 2 and "usage" in result.stderr and result.stdout == ""


# --- the artist list in the UI ---------------------------------------------------------------


def listed_of(entries):
    """What main hands to theme.set_listed."""
    return {e.id: (e.name, e.years) for e in entries} or None


def small_list(tmp_path, monkeypatch, ids=("Zed", "Alpha", "Mid"), names=None):
    """A list of collection entries on disk, the card's metadata folder, and theme told of the names."""
    names = names or {"Zed": "Alpha Band", "Alpha": None, "Mid": "Beta Band"}
    write_list(tmp_path, [good(id=i, find={"collection": i}, **({"name": names[i]} if names[i] else {})) for i in ids],
               monkeypatch)
    db = tmp_path / "db"
    db.mkdir()
    monkeypatch.setattr(config, "DB_PATH", str(db))
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["Zed"])
    theme.set_listed(listed_of(artists.entries()))
    return db


def test_r11_the_rows_are_all_bands_every_entry_by_name_and_back(tmp_path, monkeypatch):
    small_list(tmp_path, monkeypatch)
    rows = [r.text for r in menus.artist_rows(app_mod.installed_collections())]
    assert rows == [menus.ALL_BANDS, "Alpha", "Alpha Band", "Beta Band", "BACK"]


def test_r11_a_folder_outside_the_list_is_not_shown_and_stays_on_disk(tmp_path, monkeypatch):
    db = small_list(tmp_path, monkeypatch)
    (db / "Stray_ids").mkdir()
    (db / "Zed_ids").mkdir()
    assert app_mod.installed_collections() == menus.installed_names(["Zed", "Alpha", "Mid"])
    assert (db / "Stray_ids").is_dir()


def test_r11_a_chosen_name_outside_the_list_has_no_row_and_shows_its_name_or_a_count(tmp_path, monkeypatch):
    small_list(tmp_path, monkeypatch)
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["StrayBand"])
    installed = app_mod.installed_collections()
    assert "StrayBand" not in installed
    assert menus.band_label(installed, ("StrayBand",)) == "Stray Band"
    assert menus.band_label(installed, ("StrayBand", "Zed")) == "2 bands"
    assert menus.current_band(installed, ("StrayBand",)) == "Stray Band"


def test_r11_all_bands_is_current_when_the_chosen_set_is_the_list_and_saves_the_lists_ids(tmp_path, monkeypatch):
    from .ui_fakes import MenuRig

    small_list(tmp_path, monkeypatch)
    installed = tuple(app_mod.installed_collections())
    assert menus.band_label(installed, ("Mid", "Alpha", "Zed")) == menus.ALL_BANDS
    rig = MenuRig().dial()
    rig.ctl.installed, rig.ctl.chosen = installed, ("Zed",)
    rig.ctl._artist_switch(menus.artist_rows(installed)[0])
    assert [c for c in rig.ctl.take_commands() if c[0] == "artist"] == [("artist", ("Alpha", "Zed", "Mid"))]


@pytest.mark.parametrize("content", [None, b"not json", []])
def test_r11_a_broken_list_gives_the_folders_on_the_card_and_the_chosen_names(tmp_path, monkeypatch, content):
    db = tmp_path / "db"
    db.mkdir()
    (db / "Folder_ids").mkdir()
    (db / "Stray.refresh").mkdir()
    monkeypatch.setattr(config, "DB_PATH", str(db))
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["Chosen"])
    monkeypatch.setattr(artists, "PATH", str(tmp_path / "artists.json") if content is None else write_list(tmp_path, content))
    assert app_mod.installed_collections() == menus.installed_names(["Folder", "Chosen"])


# --- names and years -----------------------------------------------------------------------


def test_r12_names_and_years_come_from_the_list_for_the_artists_without_a_built_in_entry():
    theme.set_listed(listed_of(artists.entries()))
    assert theme.band("AllmanBrothersBand")[0] == "Allman Brothers Band"
    assert theme.band("JerryGarciaBand")[0] == "Jerry Garcia Band"
    assert theme.band("Drive-ByTruckers")[0] == "Drive-By Truckers"
    assert theme.year_range("AllmanBrothersBand") == (1969, 2014)
    assert theme.year_range("JerryGarciaBand") == (1975, 1995)
    assert theme.year_range("Osees") == (1997, None)


def test_r12_an_override_wins_over_the_list():
    theme.set_listed({"Osees": ("Osees", (1997, None))})
    over = {"Osees": {"name": "Oh Sees", "years": [2000, 2020]}}
    assert theme.band("Osees", over)[0] == "Oh Sees"
    assert theme.year_range("Osees", over) == (2000, 2020)
    theme.set_overrides(over)
    try:
        assert theme.band("Osees")[0] == "Oh Sees" and theme.year_range("Osees") == (2000, 2020)
    finally:
        theme.set_overrides(None)


def test_r12_the_built_in_table_wins_over_the_list():
    theme.set_listed({"GratefulDead": ("Dead", (1, 2)), "Phish": ("Fish", (3, 4))})
    assert theme.band("GratefulDead")[0] == "Grateful Dead"
    assert theme.year_range("GratefulDead") == theme.BANDS["GratefulDead"][3]
    assert theme.year_range("Phish") == theme.BANDS["Phish"][3]


def test_r12_a_listed_entry_without_a_name_or_years_gets_the_derived_name_and_no_range():
    before = (theme.band("RailroadEarth"), theme.year_range("RailroadEarth"))
    theme.set_listed({"RailroadEarth": (None, None)})
    assert (theme.band("RailroadEarth"), theme.year_range("RailroadEarth")) == before == (before[0], None)


def test_r12_the_list_changes_no_color_and_clearing_it_gives_todays_answers():
    before = {c: (theme.band(c), theme.year_range(c)) for c in ("Osees", "GratefulDead", "Stray")}
    theme.set_listed({"Osees": ("The Osees", (1997, None))})
    assert theme.band("Osees")[1:] == before["Osees"][0][1:]
    theme.set_listed(None)
    assert {c: (theme.band(c), theme.year_range(c)) for c in before} == before


def test_r12_main_hands_the_list_to_the_theme_before_the_board_and_the_screen_are_built(monkeypatch, tmp_path):
    from timemachine import controls

    monkeypatch.setenv("HOME", str(tmp_path))
    seen = []

    class Stop(Exception):
        pass

    def board(**_):
        seen.append((theme.band("AllmanBrothersBand")[0], theme.year_range("Osees")))
        raise Stop

    monkeypatch.setattr(controls, "Time_Machine_Board", board)
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["GratefulDead"])
    with pytest.raises(Stop):
        app_mod.main(type("P", (), {"verbose": 0, "debug": 0})())
    assert seen == [("Allman Brothers Band", (1997, None))]


def test_r12_main_with_a_broken_list_leaves_the_theme_as_it_was(monkeypatch, tmp_path):
    from timemachine import controls

    monkeypatch.setenv("HOME", str(tmp_path))
    theme.set_listed({"Osees": ("Osees", (1997, None))})  # `main` has to clear this
    seen = []

    def board(**_):
        seen.append(theme.year_range("Osees"))
        raise RuntimeError

    monkeypatch.setattr(controls, "Time_Machine_Board", board)
    monkeypatch.setattr(artists, "PATH", str(tmp_path / "missing.json"))
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["GratefulDead"])
    with pytest.raises(RuntimeError):
        app_mod.main(type("P", (), {"verbose": 0, "debug": 0})())
    assert seen == [None]


class TopRng:
    """The first date, and always the highest year asked for."""

    def choice(self, seq):
        return seq[0]

    def randint(self, low, high):
        return high


def hold_play_years(monkeypatch, last_year, listed):
    from .ui_fakes import MenuRig

    rig = MenuRig(extra={"rng": TopRng()}).dial()
    rig.ctl.model.last_year = last_year
    theme.set_listed(listed)
    rig.ctl.lookup = lambda iso, i: ("Osees",)
    trips = []
    monkeypatch.setattr(rig.ctl, "_start_travel", lambda iso, sel, now, years=None: trips.append(years))
    rig.ctl._hold_play(None, 0)
    return trips[0]


def test_r12_hold_play_on_a_band_still_playing_ends_its_years_at_the_last_recorded_year(monkeypatch):
    years = hold_play_years(monkeypatch, 2003, {"Osees": ("Osees", (1997, None))})
    assert years == (2003,) * states.TRIP_YEARS


def test_r12_hold_play_never_ends_below_the_first_year(monkeypatch):
    years = hold_play_years(monkeypatch, 1990, {"Osees": ("Osees", (1997, None))})
    assert years == (1997,) * states.TRIP_YEARS


def test_r12_hold_play_with_a_closed_range_keeps_its_last_year(monkeypatch):
    years = hold_play_years(monkeypatch, 2003, {"Osees": ("Osees", (1997, 2001))})
    assert years == (2001,) * states.TRIP_YEARS


# --- the start year ------------------------------------------------------------------------


@pytest.fixture
def start(monkeypatch, tmp_path, caplog):
    """default_archive on a made-up Archivary: what it was asked for, the names file opens, the log."""
    import builtins

    asked, opened = [], []
    monkeypatch.setattr(config, "RELOAD_COLLECTIONS", False, raising=False)
    monkeypatch.setattr(A, "Archivary", lambda *a, **kw: asked.append(kw) or kw)
    monkeypatch.setenv("HOME", str(tmp_path))
    real_open = builtins.open

    def spy(file, *a, **kw):
        opened.append(str(file))
        return real_open(file, *a, **kw)

    monkeypatch.setattr(builtins, "open", spy)
    write_list(tmp_path, [good(id="Listed", find={"collection": "Listed"})], monkeypatch)

    def run(chosen, names=None):
        monkeypatch.setitem(config.optd, "COLLECTIONS", chosen)
        if names is not None:
            (tmp_path / ".etree_collection_names.json").write_text(
                json.dumps({"items": [{"identifier": n} for n in names]}))
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            kw = app_mod.default_archive(None)
        names_opens = [f for f in opened if f.endswith(".etree_collection_names.json")]
        warned = [r for r in caplog.records if "collection names" in r.getMessage()]
        return kw["date_range"][0], names_opens, warned

    return run


def test_r13_all_chosen_names_in_the_list_start_in_1960_without_opening_the_names_file(start):
    first, opened, warned = start(["listed"])  # the case of the id does not matter
    assert (first, opened, warned) == (1960, [], [])


def test_r13_an_unlisted_name_the_names_file_knows_starts_in_1960(start):
    first, opened, warned = start(["Listed", "Known"], names=["known"])  # "Listed" is not in the file
    assert first == 1960 and len(opened) == 1 and warned == []


def test_r13_an_unlisted_name_the_names_file_does_not_know_starts_in_1880(start):
    first, opened, warned = start(["Listed", "Unknown"], names=["other"])
    assert first == 1880 and len(opened) == 1 and warned == []


def test_r13_an_unlisted_name_and_no_names_file_starts_in_1880_with_the_warning(start):
    first, opened, warned = start(["Unknown"])
    assert first == 1880 and len(warned) == 1 and "FileNotFoundError" in warned[0].getMessage()


def test_r13_with_a_broken_list_every_name_is_looked_up_as_before(start, tmp_path, monkeypatch):
    monkeypatch.setattr(artists, "PATH", str(tmp_path / "missing.json"))
    artists.reset()
    first, opened, warned = start(["Known"], names=["known"])
    assert first == 1960 and len(opened) == 1


# --- the years footer ------------------------------------------------------------------------

from PIL import Image, ImageDraw  # noqa: E402

from test import ui_samples  # noqa: E402
from timemachine.ui import screens  # noqa: E402

DIM_DEAD = (114, 28, 37)  # the Grateful Dead accent (255, 64, 84) at 45%
DIM_NEUTRAL = (109, 109, 106)  # NEUTRAL[1] at 45%
TOP_CROPS = Path(__file__).resolve().parent / "fixtures" / "artists_footer"  # rows 0-104 as drawn before the new footer


def view(collection="Newcomer", year=2002):
    return screens.ShowView(collection, (5, 8, year), "The Hall")


def footer(collection, counts, year=2002, combined=None):
    return screens.dial(view(collection, year), set(), counts, combined=combined)


def column(image, x, top=100):
    """The colours of one column from `top` to row 124, upwards from the bottom."""
    return [image.getpixel((x, row)) for row in range(124, top - 1, -1)]


def bar_rows(image, x, colour):
    """How many rows of one colour a bar has, counted on rows 110-124 where no triangle is."""
    return sum(1 for c in column(image, x, 110) if c == colour)


def bar_start(i, n):
    return 5 + int(i * 150 / n)


def row_runs(image, row, colour=None):
    """(first x, last x) of each run of non-black pixels on one row, or of `colour` only."""
    runs, start = [], None
    for x in range(161):
        on = x < 160 and image.getpixel((x, row)) != (0, 0, 0) and colour in (None, image.getpixel((x, row)))
        if on and start is None:
            start = x
        if not on and start is not None:
            runs.append((start, x - 1))
            start = None
    return runs


# The Dial's year span

def test_r14_a_band_with_a_range_takes_the_range_when_every_recording_is_inside():
    assert screens._year_span("GratefulDead", {1970: 3, 1990: 1}, 1977) == (1965, 1995)


def test_r14_a_recorded_year_before_or_after_the_range_widens_it_at_that_end():
    assert screens._year_span("GratefulDead", {1960: 1, 1977: 3}, 1977) == (1960, 1995)
    assert screens._year_span("GratefulDead", {1977: 3, 1999: 1}, 1977) == (1965, 1999)
    assert screens._year_span("GratefulDead", {1960: 1, 1999: 1}, 1977) == (1960, 1999)


def test_r14_a_year_with_a_zero_count_never_widens_the_span():
    assert screens._year_span("GratefulDead", {1960: 0, 1977: 3, 1999: 0}, 1977) == (1965, 1995)


def test_r14_the_span_is_never_stretched_to_the_chosen_year():
    assert screens._year_span("GratefulDead", {1977: 3}, 2010) == (1965, 1995)
    assert screens._year_span("Newcomer", {2000: 1, 2004: 1}, 1990) == (2000, 2004)


def test_r14_a_range_without_a_last_year_ends_at_the_latest_recorded_year():
    theme.set_listed({"Newcomer": ("Newcomer", (1990, None))})
    assert screens._year_span("Newcomer", {1992: 1, 1998: 3}, 1992) == (1990, 1998)
    assert screens._year_span("Newcomer", {1985: 1, 1998: 3}, 1992) == (1985, 1998)  # and still widens at the start
    assert screens._year_span("Newcomer", {1995: 0}, 1992) == (1990, 1990)  # no year with a count: the first year


def test_r14_a_band_without_a_range_takes_its_first_to_its_last_recorded_year():
    assert screens._year_span("Newcomer", {2000: 1, 2001: 0, 2004: 5}, 2002) == (2000, 2004)


def test_r14_with_no_range_and_no_count_the_span_is_the_chosen_year_alone():
    assert screens._year_span("Newcomer", {}, 2002) == (2002, 2002)
    assert screens._year_span("Newcomer", {2000: 0}, 2002) == (2002, 2002)


def test_r14_the_span_is_the_same_for_every_chosen_year():
    counts = {1970: 3, 1980: 6, 1999: 1}
    spans = {screens._year_span("GratefulDead", counts, y) for y in range(1965, 2000)}
    assert len(spans) == 1
    bars = {tuple(row_runs(footer("GratefulDead", counts, y), 124)[0:1]) for y in (1965, 1977, 1999)}
    assert len(bars) == 1  # the first bar sits where it did, whichever year is chosen


def test_r14_several_bands_span_the_first_to_the_last_year_with_a_count_whatever_the_table_says():
    combined = {1970: 3, 1975: 0, 1980: 1}
    assert screens._year_span("GratefulDead", combined, 1975, combined=True) == (1970, 1980)
    one = footer("GratefulDead", {}, 1975, combined=combined)  # two bands
    runs = row_runs(one, 124)
    assert runs[0][0] == 5 and runs[-1][1] == 153 and len(runs) == 11  # 1970-1980, a gap after each bar


def test_r14_all_bands_spans_its_recorded_years_and_stays_when_the_date_changes():
    years = ui_samples.ALL_BANDS_YEARS
    first, last = min(years), max(years)
    assert screens._year_span("GratefulDead", {}, 1977, combined=True) == (1977, 1977)  # nothing recorded
    assert screens._year_span("GratefulDead", dict(years), 1977, combined=True) == (first, last)
    masks = {tuple(c != (0, 0, 0) for c in [footer("Phish", {}, y, combined=years).getpixel((x, 124))
                                            for x in range(160)]) for y in (1977, 1990, 2020)}
    assert len(masks) == 1


def test_r14_a_chosen_year_outside_the_span_has_no_amber_bar_and_no_triangle():
    shot = footer("GratefulDead", {1970: 3}, 2010)
    below_the_dots = [shot.getpixel((x, row)) for x in range(160) for row in range(99, 128)]
    assert screens.AMBER not in below_the_dots


# The year bars and the chosen-year triangle

def test_r15_a_year_with_shows_is_at_least_one_row_and_the_tallest_is_fifteen():
    counts = {2000: 40, 2001: 1, 2002: 20, 2004: 1}  # five years, 2003 has none and is the chosen one
    shot = footer("Newcomer", counts, 2003)
    dim = tuple(int(c * 0.45) for c in screens.band("Newcomer")[1])
    x = [bar_start(i, 5) + 1 for i in range(5)]
    assert bar_rows(shot, x[0], dim) == 15
    assert bar_rows(shot, x[1], dim) == 1  # round(15 / 40) is 0: still one row
    assert bar_rows(shot, x[2], dim) == 8  # round(7.5)
    assert bar_rows(shot, x[4], dim) == 1


def test_r15_a_year_without_shows_is_one_row_in_the_off_colour():
    shot = footer("Newcomer", {2000: 40, 2002: 20, 2004: 1}, 2000)
    x = bar_start(1, 5) + 1  # 2001
    assert column(shot, x, 110) == [screens.OFF] + [(0, 0, 0)] * 14


def test_r15_the_chosen_year_is_at_least_three_rows_whether_quiet_busy_or_empty():
    counts = {2000: 40, 2001: 1, 2002: 40, 2004: 1}
    quiet = footer("Newcomer", counts, 2001)
    busy = footer("Newcomer", counts, 2002)
    empty = footer("Newcomer", counts, 2003)
    assert bar_rows(quiet, bar_start(1, 5) + 1, screens.AMBER) == 3
    assert bar_rows(busy, bar_start(2, 5) + 1, screens.AMBER) == 15
    assert bar_rows(empty, bar_start(3, 5) + 1, screens.AMBER) == 3
    for shot, i in ((quiet, 1), (busy, 2), (empty, 3)):
        assert shot.getpixel((bar_start(i, 5) + 1, 124)) == screens.AMBER


def test_r15_a_bar_between_three_and_the_tallest_follows_the_count():
    shot = footer("Newcomer", {2000: 30, 2001: 12, 2002: 4}, 2002)
    assert bar_rows(shot, bar_start(2, 3) + 1, screens.AMBER) == 3  # round(15 * 4 / 30) = 2, raised to 3
    dim = tuple(int(c * 0.45) for c in screens.band("Newcomer")[1])
    assert bar_rows(shot, bar_start(1, 3) + 1, dim) == 6


def test_r15_the_colours_are_the_dimmed_accent_the_dimmed_neutral_off_and_amber():
    one = footer("GratefulDead", {1970: 4, 1980: 2}, 1980)
    assert one.getpixel((bar_start(5, 31) + 1, 124)) == DIM_DEAD  # 1970
    assert one.getpixel((bar_start(4, 31) + 1, 124)) == screens.OFF  # 1969 has no show
    assert one.getpixel((bar_start(15, 31) + 1, 124)) == screens.AMBER
    both = footer("GratefulDead", {}, 1970, combined={1970: 4, 1972: 2})
    assert both.getpixel((bar_start(2, 3) + 1, 124)) == DIM_NEUTRAL
    assert both.getpixel((bar_start(1, 3) + 1, 124)) == screens.OFF
    assert both.getpixel((bar_start(0, 3) + 1, 124)) == screens.AMBER


def gap_columns(n):
    """The black columns between 5 and 154 of a footer of n years that all have a show."""
    shot = footer("Newcomer", {2000 + i: 1 for i in range(n)}, 2000)
    return [x for x in range(5, 155) if shot.getpixel((x, 124)) == (0, 0, 0)], shot


def test_r15_the_bars_have_a_gap_up_to_37_years_and_each_bar_keeps_three_pixels():
    black, shot = gap_columns(37)
    assert len(black) == 37  # one gap after each bar, the last at 154
    runs = row_runs(shot, 124)
    assert len(runs) == 37 and all(b - a + 1 >= 3 for a, b in runs)


@pytest.mark.parametrize("n", [38, 62])
def test_r15_from_38_years_on_the_bars_touch_and_fill_5_to_154(n):
    black, shot = gap_columns(n)
    assert black == []
    assert row_runs(shot, 124) == [(5, 154)]  # one unbroken strip: no gap anywhere, the last bar ends at 154


def triangle_of(shot):
    return {row: row_runs(shot, row, screens.AMBER) for row in (105, 106, 107)}


@pytest.mark.parametrize("n, i", [(5, 2), (10, 3), (5, 0), (5, 4), (1, 0)])
def test_r15_the_triangle_is_7_5_3_wide_and_centred_left_of_centre_on_an_even_bar(n, i):
    shot = footer("Newcomer", {2000 + k: 1 for k in range(n)}, 2000 + i)
    x0 = bar_start(i, n)
    x1 = max(x0, bar_start(i + 1, n) - 2)  # n <= 37: gap
    cx = (x0 + x1) // 2
    assert triangle_of(shot) == {105: [(cx - 3, cx + 3)], 106: [(cx - 2, cx + 2)], 107: [(cx - 1, cx + 1)]}
    assert shot.getpixel((x0, 124)) == screens.AMBER and shot.getpixel((x1, 124)) == screens.AMBER


def test_r15_an_odd_and_an_even_bar_have_their_centre_on_the_bar():
    odd = footer("Newcomer", {2000 + k: 1 for k in range(5)}, 2002)  # bar 65..93, 29 wide: centre 79
    assert triangle_of(odd)[105] == [(76, 82)]
    even = footer("Newcomer", {2000 + k: 1 for k in range(10)}, 2003)  # bar 50..63, 14 wide: 56, left of 56.5
    assert triangle_of(even)[105] == [(53, 59)]


def test_r15_the_rows_between_the_triangle_and_the_bars_are_clear():
    shot = footer("Newcomer", {2000: 40, 2001: 40, 2002: 40}, 2001)
    for row in (99, 100, 101, 102, 103, 104, 108, 109):
        assert all(shot.getpixel((x, row)) == (0, 0, 0) for x in range(160)), row
    assert any(shot.getpixel((x, 110)) != (0, 0, 0) for x in range(160))  # the tallest bar starts on 110


@pytest.mark.parametrize("x0, x1, left, right", [(0, 0, 0, 6), (1, 2, 0, 6), (159, 159, 153, 159), (156, 158, 153, 159)])
def test_r15_the_marker_is_kept_inside_the_screen(x0, x1, left, right):
    image = Image.new("RGB", (160, 128), (0, 0, 0))
    screens._year_marker(ImageDraw.Draw(image), x0, x1)
    assert row_runs(image, 105) == [(left, right)]
    assert len(row_runs(image, 106)) == 1 and len(row_runs(image, 107)) == 1


@pytest.mark.parametrize("name", ["S04b-dial", "S04g-dial-all-bands"])
def test_r15_nothing_above_row_105_changes_for_one_band_and_for_all_bands(name):
    assert ui_samples.raqm_problem() is None, ui_samples.RAQM_MESSAGE
    before = Image.open(TOP_CROPS / f"{name}-top.png").convert("RGB")
    now = ui_samples.SCREENS[name]().convert("RGB").crop((0, 0, 160, 105))
    found = ui_samples.compare(before, now)
    assert found.ok and found.pixels == 0, found  # the references differ by font noise of a few levels, no more


# The redrawn reference pictures

NINE_REFERENCES = [
    "S04a-dial-first-run", "S04b-dial", "S04b2-dial-rolling", "S04c-dial-noshow", "S04d-dial-noyear",
    "S04f-dial-today", "S04g-dial-all-bands", "S04h-dial-two-bands", "S15-dial-year-range",
]


def test_r16_every_redrawn_reference_has_the_new_footer():
    # The comparison with a fresh picture is the screen test's; this pins the shape of the new footer alone.
    for name in NINE_REFERENCES:
        reference = Image.open(ui_samples.REFERENCES / "screens" / f"{name}.png").convert("RGB")
        assert row_runs(reference, 108) == [] and row_runs(reference, 109) == [], name
        assert reference.getpixel((0, 105)) == (0, 0, 0)
        triangle = [x for x in range(160) if reference.getpixel((x, 106))[0] > 200 and reference.getpixel((x, 106))[2] < 100]
        assert len(triangle) == 5, name  # the middle row of the amber triangle (dithered pictures are not exact)


# The docs

DOCS_NAMING_THE_LIST = ["README.md", "docs/AddingArchives.md", "docs/ARCHITECTURE.md", "docs/CODEMAP.md", "docs/UI.md"]


def doc_text(name):
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", DOCS_NAMING_THE_LIST)
def test_r17_the_docs_name_the_list_file_and_the_tool(name):
    text = doc_text(name)
    if name not in ("docs/UI.md", "docs/CODEMAP.md"):  # CODEMAP names it under its `tools/` header
        assert "tools/artists.py" in text, name
    assert "artists.json" in text, name


def test_r17_adding_an_artist_says_what_needs_a_download_again():
    text = doc_text("docs/AddingArchives.md")
    for needle in ("`null`", "`skip`", "next start", "`<id>_ids`", "Move that", "never delete", "ALL BANDS"):
        assert needle in text, needle


def test_r17_the_change_log_has_an_artists_entry_with_its_decisions():
    text = doc_text("agents/IMPLEMENTATION.md")
    log = text.split("## Change log", 1)[1]
    entry = next(e for e in log.split("\n### ")[1:] if e.split("\n", 1)[0].endswith(" artists"))
    for needle in ("GZ-D-044", "D-638", "D-639", "D-640"):
        assert needle in entry, needle


def test_r17_no_doc_still_describes_the_old_footer_or_start_year():
    arch, ui = doc_text("docs/ARCHITECTURE.md"), doc_text("docs/UI.md")
    for text in (arch, ui):
        assert "19 px" not in text and "two-pixel" not in text
        assert " ".join(text.split()).count("neutral bars, the current year amber") == " ".join(text.split()).count(
            "dimmed neutral bars, the current year amber")
    assert "installed bands, BACK" not in ui
