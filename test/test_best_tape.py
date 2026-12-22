"""Tests for the tape side of best-tape: scraped fields, the ranking of real records, the venue line,
and the id-folder refresh with its checks, swap gate and rollback."""
import copy
import json
import logging
import os
import threading
import types
from pathlib import Path

import pytest

from timemachine import Archivary as A
from timemachine import config, showdata

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "best_tape"
GIZZ = "KingGizzardAndTheLizardWizard"


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def options(monkeypatch):
    monkeypatch.setattr(config, "optd", {"PLAY_LOSSLESS": False, "FAVORED_TAPER": []}, raising=False)


@pytest.fixture(scope="module")
def set_data():
    return A.GDSetBreaks(["GratefulDead"])


def make_tape(record, set_data, collection="GratefulDead", dbpath="/nonexistent"):
    return A.GDTape(dbpath, record, set_data, [collection])


def real_date(file, collection, date, set_data):
    return [make_tape(r, set_data, collection) for r in load(file) if r["date"][:10] == date]


# ---------------------------------------------------------------- scraped fields


def test_scrape_fields__venue_and_coverage_in_and_lineage_out():
    fields = A.IATapeDownloader().parms["fields"].split(",")
    assert "venue" in fields and "coverage" in fields and "title" in fields
    assert "lineage" not in fields


def test_tape__keeps_the_scraped_fields(set_data):
    rec = next(r for r in load("gd1977-05-08.json") if r["identifier"] == "gd1977-05-08.111493.mtx.seamons.sbeok.flac16")
    t = make_tape(rec, set_data)
    assert t.source_text.startswith("Matrix by Hunter Seamons")
    assert (t.scraped_venue, t.scraped_city) == ("Barton Hall", "Ithaca, NY")
    assert t.num_favorites == 293
    assert t.kind == showdata.MATRIX
    assert (t.avg_rating, t.num_reviews) == (4.91, 35)


def test_tape__keeps_the_scraped_title_cut_at_200_characters(set_data):
    rec = dict(load("gd1977-05-08.json")[0], title="Grateful Dead Live at Barton Hall on 1977-05-08")
    assert make_tape(rec, set_data).scraped_title == "Grateful Dead Live at Barton Hall on 1977-05-08"
    assert len(make_tape(dict(rec, title="x" * 500), set_data).scraped_title) == 200
    assert make_tape({k: v for k, v in rec.items() if k != "title"}, set_data).scraped_title == ""


def test_tape__an_old_file_record_loads_unrated_and_classified_by_identifier(set_data):
    rec = next(r for r in load("gd1977-05-08.json") if r["identifier"] == "gd1977-05-08.sbd.cantor.sacks.266.shnf")
    for k in ("avg_rating", "num_reviews", "num_favorites", "source", "venue", "coverage"):
        rec.pop(k, None)
    t = make_tape(rec, set_data)
    assert (t.avg_rating, t.num_reviews, t.num_favorites) == (0.0, 0, 0)
    assert (t.source_text, t.scraped_venue, t.scraped_city) == ("", "", "")
    assert t.kind == showdata.classify(t.identifier, "", stream_only=True)


def test_tape__null_rating_and_odd_scraped_values(set_data):
    rec = load("gd1977-05-08.json")[0]
    rec.update(avg_rating=None, num_reviews=None, venue=["First", "Second"], coverage=None, source="x" * 5000)
    t = make_tape(rec, set_data)
    assert (t.avg_rating, t.num_reviews) == (0.0, 0)
    assert (t.scraped_venue, t.scraped_city) == ("First", "")
    assert len(t.source_text) == A.SCRAPED_TEXT_MAX


# ---------------------------------------------------------------- ranking of real records

EXPECTED = [
    ("gizz-table.json", GIZZ, "2022-10-10", ["kg2022-10-10"]),
    ("gizz-table.json", GIZZ, "2022-10-02", ["kglw2022-10-02"]),
    ("gizz-table.json", GIZZ, "2024-08-30", ["kglw2024-08-30.bandcampbootlegger"]),
    ("gizz-table.json", GIZZ, "2024-09-01", ["kglw2024-09-01.SBD", "kglw2024-09-01.ToraTapesMX"]),
    ("gizz-table.json", GIZZ, "2016-05-23", ["kglw2016-05-23.ccm4.flac16"]),
    (
        "gd1977-05-08.json",
        "GratefulDead",
        "1977-05-08",
        [
            "gd1977-05-08.mtx.dan.29511.flac16",
            "gd1977-05-08.111493.mtx.seamons.sbeok.flac16",
            "gd77-05-08.sbd.hicks.4982.sbeok.shnf",
        ],
    ),
]


@pytest.mark.parametrize("file, collection, date, leading", EXPECTED, ids=[e[2] for e in EXPECTED])
def test_rank__the_expected_winner_leads_the_real_records(set_data, file, collection, date, leading):
    tapes = real_date(file, collection, date, set_data)
    assert len(tapes) >= 2
    ranked = [t.identifier for t in A.rank_gd_tapes(tapes)]
    assert ranked[: len(leading)] == leading
    assert sorted(ranked) == sorted(t.identifier for t in tapes)


@pytest.mark.parametrize("file, collection, date, leading", EXPECTED, ids=[e[2] for e in EXPECTED])
def test_rank__the_input_order_does_not_matter(set_data, file, collection, date, leading):
    tapes = real_date(file, collection, date, set_data)
    forward = [t.identifier for t in A.rank_gd_tapes(tapes)]
    assert [t.identifier for t in A.rank_gd_tapes(tapes[::-1])] == forward


def test_rank__two_tapes_with_one_identifier_both_survive(set_data):
    rec = load("gd1977-05-08.json")[0]
    tapes = [make_tape(copy.deepcopy(rec), set_data) for _ in range(2)]
    ranked = A.rank_gd_tapes(tapes)
    assert sorted(map(id, ranked)) == sorted(map(id, tapes))


def test_rank__a_tape_without_sound_goes_last(set_data):
    tapes = real_date("gd1977-05-08.json", "GratefulDead", "1977-05-08", set_data)
    best = A.rank_gd_tapes(tapes)[0]
    best._remove_from_archive = True
    ranked = A.rank_gd_tapes(tapes)
    assert ranked[-1] is best
    assert best.compute_score() == showdata.solo_score(best.facts(A.favored_taper()))


def test_rank__favoured_taper_points_follow_the_option(set_data, monkeypatch):
    tapes = real_date("gd1977-05-08.json", "GratefulDead", "1977-05-08", set_data)
    t = next(x for x in tapes if "ecm33p" in x.identifier)
    assert t.facts({}).points == 0
    assert t.facts({"miller": 2}).points == 2
    monkeypatch.setattr(config, "optd", {"FAVORED_TAPER": "miller"})
    assert A.favored_taper() == {"miller": 1}
    monkeypatch.setattr(config, "optd", {"FAVORED_TAPER": {"miller": 5}})
    assert A.favored_taper() == {"miller": 5}


def test_score__compute_score_is_the_solo_score(set_data):
    for t in real_date("gd1977-05-08.json", "GratefulDead", "1977-05-08", set_data):
        assert t.compute_score() == showdata.solo_score(t.facts(A.favored_taper()))


class FakeArchive(A.GDArchive):
    """A GDArchive over tapes already in hand."""

    def __init__(self, tapes):  # no disk, no network
        self.tapes = tapes
        self.collection_list = ["GratefulDead"]


def test_archive__sorting_and_resort_use_the_ranking(set_data, monkeypatch):
    monkeypatch.setattr(A.GDTape, "tracks", lambda self: [])  # the real one fetches metadata
    shuffled = real_date("gd1977-05-08.json", "GratefulDead", "1977-05-08", set_data)[::-1]
    archive = FakeArchive(shuffled)
    want = [t.identifier for t in A.rank_gd_tapes(shuffled)]
    assert [t.identifier for t in archive.get_tape_dates()["1977-05-08"]] == want
    archive.dates = ["1977-05-08"]
    assert [t.identifier for t in archive.resort_tape_date("1977-05-08")] == want
    assert archive.best_tape("1977-05-08").identifier == want[0]


def test_archive__a_failed_ranking_keeps_the_date_order_and_logs(set_data, monkeypatch, caplog):
    tapes = real_date("gd1977-05-08.json", "GratefulDead", "1977-05-08", set_data)

    def boom(_):
        raise RuntimeError("planted")

    monkeypatch.setattr(A, "rank_gd_tapes", boom)
    with caplog.at_level(logging.WARNING):
        td = FakeArchive(tapes).date_order(tapes)
    assert [t.identifier for t in td["1977-05-08"]] == [t.identifier for t in tapes]
    assert "Failed to sort tapes on 1977-05-08" in caplog.text


# ---------------------------------------------------------------- venue line


def test_venue__a_date_gets_one_line_and_never_the_identifier(set_data):
    # a Gizz date: no set data, so the line comes from the scraped fields of the date's tapes
    tapes = real_date("gizz-table.json", GIZZ, "2022-10-02", set_data)
    td = FakeArchive(tapes).date_order(tapes)
    lines = {t.venue() for t in td["2022-10-02"]}
    assert len(lines) == 1
    line = lines.pop()
    assert line and not any(t.identifier in line for t in tapes)


def test_venue__no_fields_and_no_metadata_is_empty(set_data):
    rec = load("gizz-table.json")[0]
    for k in ("venue", "coverage"):
        rec.pop(k, None)
    assert make_tape(rec, set_data, GIZZ).venue() == ""


def test_venue__cached_metadata_none_never_shows_none(set_data, monkeypatch):
    t = make_tape(load("gizz-table.json")[0], set_data, GIZZ)
    monkeypatch.setattr(t, "get_metadata", lambda only_if_cached=False: None)
    t.meta_loaded, t.venue_name, t.coverage = True, None, None
    assert "None" not in t.venue()
    t.venue_name, t.coverage = "Red Rocks", None
    assert t.venue() == "Red Rocks"


def test_venue__set_data_still_wins(set_data):
    t = make_tape(load("gd1977-05-08.json")[0], set_data)
    t.place = "Somewhere, XX"
    assert "Cornell" in t.venue()


# ---------------------------------------------------------------- get_all_tapes

class FakeResponse:
    def json(self):
        return {"total": 0, "count": 0, "items": []}


def test_get_all_tapes__recursion_keeps_collection_period_and_timeout(monkeypatch, tmp_path):
    dl = A.IATapeDownloader()
    pieces, periods = [], []
    monkeypatch.setattr(dl, "_get_piece", lambda *a, **kw: pieces.append((a, kw)) or FakeResponse())
    monkeypatch.setattr(dl, "store_metadata", lambda iddir, tapes, period_func=None: periods.append(period_func) or 0)
    folder = tmp_path / "renamed_folder"
    dl.get_all_tapes(str(folder), date_range=[1970, 1972, 1975], collection="GratefulDead", period_func=A.to_year, timeout=7)
    assert len(pieces) == 3
    assert all(kw["collection"] == "GratefulDead" and kw["timeout"] == 7 for _, kw in pieces)
    assert periods == [A.to_year] * 3
    assert [a[0] for a, _ in pieces] == ["1970-01-01", "1972-01-01", "1975-01-01"]


# ---------------------------------------------------------------- id-folder checks


def rec(i, date="1977-05-08T00:00:00Z"):
    return {"identifier": f"gd1977-05-08.t{i}", "date": date, "addeddate": "2011-01-11T02:26:08Z", "collection": ["GratefulDead"]}


def write_ids(folder, records, name="ids_1970.json"):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(records), encoding="utf-8")


def snapshot(folder):
    folder = Path(folder)
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def siblings(folder):
    return sorted(p.name for p in Path(folder).parent.iterdir())


def downloads(records, name="ids_1970.json"):
    return lambda tmp: write_ids(tmp, records, name)


def raising(tmp):
    write_ids(tmp, [rec(1)])
    raise ConnectionError("planted")


@pytest.fixture
def old_dir(tmp_path):
    d = tmp_path / "GratefulDead_ids"
    write_ids(d, [rec(i) for i in range(100)])
    write_ids(d, [rec(1000, "1985-01-01T00:00:00Z")], "ids_1980.json")
    return d


def test_refresh__success_marks_the_new_folder_and_leaves_the_old_alone(old_dir):
    before = snapshot(old_dir)
    new = [rec(i) for i in range(100)]
    ok = A.refresh_id_dir(str(old_dir), lambda tmp: (write_ids(tmp, new), write_ids(tmp, [rec(1000)], "ids_1980.json")))
    assert ok
    assert snapshot(old_dir) == before
    tmp = Path(str(old_dir) + A.REFRESH_SUFFIX)
    assert A.ids_current(tmp) and not A.ids_current(old_dir)


def test_refresh__a_raising_download_changes_nothing(old_dir, caplog):
    before = snapshot(old_dir)
    with caplog.at_level(logging.WARNING):
        assert A.refresh_id_dir(str(old_dir), raising) is False
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]
    assert "id refresh failed for GratefulDead_ids: ConnectionError" in caplog.text


def bad_download_cases():
    two = lambda tmp, recs: (write_ids(tmp, recs), write_ids(tmp, [rec(1000)], "ids_1980.json"))
    good = [rec(i) for i in range(100)]
    return {
        "missing period file": lambda tmp: write_ids(tmp, good),
        "non-JSON file": lambda tmp: (write_ids(tmp, good), (Path(tmp) / "ids_1980.json").write_text("<html>")),
        "not a list": lambda tmp: (write_ids(tmp, good), (Path(tmp) / "ids_1980.json").write_text('{"a": 1}')),
        "record without a required key": lambda tmp: two(tmp, good[:-1] + [{"identifier": "x", "date": "1977-05-08"}]),
        "record that is not an object": lambda tmp: two(tmp, good[:-1] + ["x"]),
        "empty": lambda tmp: None,
    }


@pytest.mark.parametrize("case", list(bad_download_cases()))
def test_refresh__an_incomplete_folder_is_refused_and_removed(old_dir, case):
    before = snapshot(old_dir)
    assert A.refresh_id_dir(str(old_dir), bad_download_cases()[case]) is False
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]


@pytest.mark.parametrize("kept, passes", [(98, True), (97, False)])
def test_refresh__the_keep_bound_is_98_of_100_tapes(tmp_path, kept, passes):
    d = tmp_path / "GratefulDead_ids"
    write_ids(d, [rec(i) for i in range(99)])
    write_ids(d, [rec(1000)], "ids_1980.json")  # 100 tapes in all
    new = lambda tmp: (write_ids(tmp, [rec(i) for i in range(kept - 1)]), write_ids(tmp, [rec(1000)], "ids_1980.json"))
    assert A.refresh_id_dir(str(d), new) is passes


def test_refresh__a_leftover_refresh_folder_is_cleared_first(old_dir):
    leftover = Path(str(old_dir) + A.REFRESH_SUFFIX)
    write_ids(leftover, [rec(7)], "ids_stale.json")
    new = [rec(i) for i in range(100)]
    assert A.refresh_id_dir(str(old_dir), lambda tmp: (write_ids(tmp, new), write_ids(tmp, [rec(1000)], "ids_1980.json")))
    assert not (leftover / "ids_stale.json").exists()  # the kept folder holds the download alone
    assert A.ids_current(leftover)


def test_refresh__an_old_folder_that_does_not_load_is_no_bound(tmp_path):
    d = tmp_path / "GratefulDead_ids"
    write_ids(d, [rec(1)])
    (d / "ids_1980.json").write_text("garbage")
    both = lambda tmp: (write_ids(tmp, [rec(1)]), write_ids(tmp, [rec(2)], "ids_1980.json"))
    assert A.refresh_id_dir(str(d), both)


# ---------------------------------------------------------------- swap, undo, recover


def test_swap__then_drop_leaves_only_the_new_folder(old_dir):
    assert A.refresh_id_dir(str(old_dir), lambda tmp: (write_ids(tmp, [rec(1)] * 100), write_ids(tmp, [rec(2)], "ids_1980.json")))
    A.swap_id_dir(str(old_dir))
    assert A.ids_current(old_dir)
    assert siblings(old_dir) == [old_dir.name, old_dir.name + A.OLD_SUFFIX]
    A.drop_old_id_dir(str(old_dir))
    assert siblings(old_dir) == [old_dir.name]


def test_unswap__restores_the_old_files_and_removes_the_rest(old_dir):
    before = snapshot(old_dir)
    assert A.refresh_id_dir(str(old_dir), lambda tmp: (write_ids(tmp, [rec(1)] * 100), write_ids(tmp, [rec(2)], "ids_1980.json")))
    A.swap_id_dir(str(old_dir))
    A.unswap_id_dir(str(old_dir))
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]


def test_unswap__without_old_removes_only_the_refresh_folder(old_dir):
    before = snapshot(old_dir)
    write_ids(str(old_dir) + A.REFRESH_SUFFIX, [rec(1)])
    A.unswap_id_dir(str(old_dir))
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]


def test_recover__nothing_to_do_and_missing_paths_are_harmless(tmp_path, old_dir):
    before = snapshot(old_dir)
    A.recover_id_dir(str(old_dir))
    A.recover_id_dir(str(tmp_path / "does_not_exist_ids"))
    assert snapshot(old_dir) == before


def test_recover__old_beside_a_missing_folder_comes_back(old_dir):
    before = snapshot(old_dir)
    os.rename(old_dir, str(old_dir) + A.OLD_SUFFIX)
    A.recover_id_dir(str(old_dir))
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]


def test_recover__old_beside_a_marked_folder_is_dropped(old_dir):
    A.refresh_id_dir(str(old_dir), lambda tmp: (write_ids(tmp, [rec(1)] * 100), write_ids(tmp, [rec(2)], "ids_1980.json")))
    A.swap_id_dir(str(old_dir))
    marked = snapshot(old_dir)
    A.recover_id_dir(str(old_dir))
    assert snapshot(old_dir) == marked
    assert siblings(old_dir) == [old_dir.name]


def test_recover__old_beside_an_unmarked_folder_is_left_alone(old_dir, caplog):
    write_ids(str(old_dir) + A.OLD_SUFFIX, [rec(5)])
    before = snapshot(old_dir)
    with caplog.at_level(logging.WARNING):
        A.recover_id_dir(str(old_dir))
    assert snapshot(old_dir) == before
    assert (Path(str(old_dir) + A.OLD_SUFFIX) / "ids_1970.json").exists()
    assert "not touching it" in caplog.text


def test_recover__a_crash_in_the_middle_of_unswap_ends_with_the_old_files(old_dir):
    before = snapshot(old_dir)
    # crash after the failed folder was set aside, before the old one came back
    write_ids(str(old_dir) + A.FAILED_SUFFIX, [rec(9)])
    os.rename(old_dir, str(old_dir) + A.OLD_SUFFIX)
    A.recover_id_dir(str(old_dir))
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]


def test_recover__failed_beside_an_unmarked_folder_leaves_the_old_files(old_dir):
    before = snapshot(old_dir)
    write_ids(str(old_dir) + A.FAILED_SUFFIX, [rec(9)])
    A.recover_id_dir(str(old_dir))
    assert snapshot(old_dir) == before
    assert siblings(old_dir) == [old_dir.name]


# ---------------------------------------------------------------- refresh_ids on a real archive


class World:
    """A real GDArchive over `GratefulDead_ids` in a tmp folder, inside an Archivary that holds it."""

    def __init__(self, tmp_path, monkeypatch, set_data):
        records = load("gd1977-05-08.json")
        self.old_records = records[:4]
        self.new_records = records[:4] + [dict(records[4], identifier="gd1977-05-08.new.only")]
        self.dir = tmp_path / "GratefulDead_ids"
        write_ids(self.dir, self.old_records)
        self.archive = A.GDArchive(dbpath=str(tmp_path), collection_list=["GratefulDead"])
        self.arch = object.__new__(A.Archivary)
        self.arch.collection_list = ["GratefulDead"]
        self.arch.archives = [self.archive]
        self.arch.tape_dates = self.arch.get_tape_dates()
        self.arch.dates = sorted(self.arch.tape_dates)
        self.lock = threading.Lock()
        self.fail_download = False
        world = self

        def download_ids(archive, id_dir, into):
            if world.fail_download:
                raise ConnectionError("planted")
            write_ids(into, world.new_records)

        monkeypatch.setattr(A.GDArchive, "download_ids", download_ids)
        self.before_files = snapshot(self.dir)

    def state(self):
        a = self.archive
        return (a.tapes, a.tape_dates, a.dates, self.arch.tape_dates, self.arch.dates)

    def identifiers(self):
        return sorted(t.identifier for t in self.archive.tapes)


@pytest.fixture
def world(tmp_path, monkeypatch, set_data):
    return World(tmp_path, monkeypatch, set_data)


def assert_untouched(w, state):
    assert snapshot(w.dir) == w.before_files
    assert siblings(w.dir) == [w.dir.name]
    assert all(a is b for a, b in zip(w.state(), state))
    assert w.identifiers() == sorted(r["identifier"] for r in w.old_records)
    assert not w.lock.locked()


def test_world__an_unmarked_folder_with_files_is_stale(world):
    assert world.archive.stale_id_dirs() == [str(world.dir)]
    assert not Path(world.dir / A.FIELDS_MARKER).exists()


def test_refresh_ids__success_swaps_and_reloads(world, caplog):
    state = world.state()
    with caplog.at_level(logging.INFO):
        assert world.arch.refresh_ids(world.lock) == ["GratefulDead_ids"]
    assert "gd1977-05-08.new.only" in world.identifiers()
    assert all(a is not b for a, b in zip(world.state(), state))
    assert A.ids_current(world.dir)
    assert siblings(world.dir) == [world.dir.name]
    assert "gd1977-05-08.new.only" in [t.identifier for t in world.arch.tape_dates["1977-05-08"]]
    assert world.arch.dates == ["1977-05-08"]
    assert "id refresh finished: GratefulDead_ids" in caplog.text
    assert not world.lock.locked()
    assert world.archive.stale_id_dirs() == []
    assert world.arch.refresh_ids(world.lock) == []  # nothing stale: no second download


def test_refresh_ids__a_failed_download_changes_nothing(world, caplog):
    state = world.state()
    world.fail_download = True
    with caplog.at_level(logging.WARNING):
        assert world.arch.refresh_ids(world.lock) == []
    assert_untouched(world, state)
    assert "id refresh failed for GratefulDead_ids: ConnectionError" in caplog.text


def test_refresh_ids__an_old_folder_beside_the_folder_is_skipped(world, caplog):
    state = world.state()
    write_ids(str(world.dir) + A.OLD_SUFFIX, [rec(1)])
    with caplog.at_level(logging.WARNING):
        assert world.arch.refresh_ids(world.lock) == []
    assert "id refresh skipped" in caplog.text
    assert snapshot(world.dir) == world.before_files
    assert all(a is b for a, b in zip(world.state(), state))


def test_refresh_ids__a_failed_reload_rolls_back(world, monkeypatch, caplog):
    state = world.state()
    real, calls = A.GDTape, []

    def third_call_fails(*args, **kw):
        calls.append(1)
        if len(calls) == 3:
            raise RuntimeError("planted")
        return real(*args, **kw)

    monkeypatch.setattr(A, "GDTape", third_call_fails)
    with caplog.at_level(logging.WARNING):
        assert world.arch.refresh_ids(world.lock) == []
    assert len(calls) == 3
    assert_untouched(world, state)
    assert "id refresh failed: RuntimeError; tried again at the next boot" in caplog.text


def test_refresh_ids__a_failure_after_the_attributes_changed_restores_them(world, monkeypatch):
    state = world.state()
    original = A.Archivary.get_tape_dates

    def late_failure(self, *args, **kw):
        original(self, *args, **kw)  # the archive's own tape_dates is assigned by now
        raise RuntimeError("planted")

    monkeypatch.setattr(A.Archivary, "get_tape_dates", late_failure)
    assert world.arch.refresh_ids(world.lock) == []
    assert_untouched(world, state)


def test_refresh_ids__a_failed_second_rename_of_the_swap_rolls_back(world, monkeypatch, caplog):
    state = world.state()
    real = os.rename

    def rename(src, dst, *args, **kw):
        if str(src).endswith(A.REFRESH_SUFFIX):
            raise OSError("planted")
        return real(src, dst, *args, **kw)

    monkeypatch.setattr(os, "rename", rename)
    with caplog.at_level(logging.WARNING):
        assert world.arch.refresh_ids(world.lock) == []
    assert_untouched(world, state)
    assert "id refresh failed: OSError" in caplog.text


def test_refresh_ids__a_failed_undo_is_logged_and_can_be_run_again(world, monkeypatch, caplog):
    state = world.state()
    real_unswap = A.unswap_id_dir

    def reload_fails(*args, **kw):
        raise RuntimeError("planted")

    def no_undo(_):
        raise OSError("planted")

    monkeypatch.setattr(A, "GDTape", reload_fails)
    monkeypatch.setattr(A, "unswap_id_dir", no_undo)
    with caplog.at_level(logging.WARNING):
        assert world.arch.refresh_ids(world.lock) == []
    assert "id refresh could not undo GratefulDead_ids: OSError" in caplog.text
    assert all(a is b for a, b in zip(world.state(), state))
    real_unswap(str(world.dir))
    assert snapshot(world.dir) == world.before_files


# ---------------------------------------------------------------- the swap gate


def test_refresh_ids__nothing_stale_never_takes_the_lock_or_downloads(world, monkeypatch):
    A.refresh_id_dir(str(world.dir), lambda tmp: write_ids(tmp, world.new_records))
    A.swap_id_dir(str(world.dir))
    A.drop_old_id_dir(str(world.dir))

    def never_called(*args):
        raise AssertionError("called, and it must not be")

    monkeypatch.setattr(A.GDArchive, "download_ids", never_called)
    lock = types.SimpleNamespace(acquire=never_called, release=never_called)
    assert world.arch.refresh_ids(lock, ready=never_called, wait=never_called) == []


def test_gate__no_swap_until_ready_is_true(world):
    seen = []
    answers = iter([False, False, True])

    def ready():
        value = next(answers, True)
        seen.append((value, (world.dir.parent / (world.dir.name + A.OLD_SUFFIX)).exists()))
        return value

    waits = []

    def wait():
        waits.append(1)
        return True

    assert world.arch.refresh_ids(world.lock, ready=ready, wait=wait) == ["GratefulDead_ids"]
    assert len(waits) == 2
    assert seen[:3] == [(False, False), (False, False), (True, False)]  # no swap while it said no
    assert not world.lock.locked()


def test_gate__ready_turning_false_under_the_lock_frees_the_lock_and_waits(world):
    answers = iter([True, False, False, True, True])  # outer check, re-check under the lock, then the wait loop
    during_wait = []

    def wait():
        during_wait.append((world.lock.locked(), (world.dir.parent / (world.dir.name + A.OLD_SUFFIX)).exists()))
        return True

    assert world.arch.refresh_ids(world.lock, ready=lambda: next(answers, True), wait=wait) == ["GratefulDead_ids"]
    assert during_wait == [(False, False)]
    assert "gd1977-05-08.new.only" in world.identifiers()


def test_gate__wait_giving_up_leaves_the_old_folder_and_returns_nothing(world):
    state = world.state()
    assert world.arch.refresh_ids(world.lock, ready=lambda: False, wait=lambda: False) == []
    assert snapshot(world.dir) == world.before_files
    assert all(a is b for a, b in zip(world.state(), state))
    assert not world.lock.locked()
    # the refreshed copy stays beside it for the next boot, which removes and downloads again
    assert A.ids_current(str(world.dir) + A.REFRESH_SUFFIX)
    assert world.arch.refresh_ids(world.lock) == ["GratefulDead_ids"]


def test_gate__no_wait_function_means_give_up(world):
    assert world.arch.refresh_ids(world.lock, ready=lambda: False) == []
    assert snapshot(world.dir) == world.before_files


def test_gate__the_lock_is_held_while_swapping(world, monkeypatch):
    held = []
    real = A.swap_id_dir
    monkeypatch.setattr(A, "swap_id_dir", lambda d: (held.append(world.lock.locked()), real(d)))
    assert world.arch.refresh_ids(world.lock) == ["GratefulDead_ids"]
    assert held == [True]


# ---------------------------------------------------------------- marker on a fresh download


def test_marker__a_fresh_download_is_marked_and_existing_files_are_not(tmp_path, set_data):
    archive = object.__new__(A.GDArchive)
    archive.date_range = [1977, 1977]

    class Downloader:
        def get_all_tapes(self, path, date_range=None):
            write_ids(path, [rec(1)])
            return 1

    archive.downloader = Downloader()
    archive.idpath = [str(tmp_path / "GratefulDead_ids")]
    archive.load_current_tapes(False, meta_path=archive.idpath[0])
    assert A.ids_current(archive.idpath[0])

    other = tmp_path / "Other_ids"
    write_ids(other, [rec(1)], "ids_1960.json")  # a period outside the years loaded: not fetched with the new fields
    archive.load_current_tapes(False, meta_path=str(other))
    assert not A.ids_current(other)
