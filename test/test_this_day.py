"""Tests of THIS DAY, TOUR MODE and VOLUME. Each layer adds its own classes below; none reads the network."""
import json
import logging
import os
import threading
import types

import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine.ui import adapters, menus, screens, settings


# ---------------------------------------------------------------- adapters: Snapshot.shows_on, Snapshot.next_show


def snap(artists):
    """A `Snapshot` of date -> artists, dates sorted as `Snapshot.of` leaves them."""
    dates = tuple(sorted(artists))
    return adapters.Snapshot(dates, {d: tuple(a) for d, a in artists.items()}, {d: 1 for d in dates}, ())


SHOWS = snap({
    "1969-12-17": ("GD",),
    "1977-05-08": ("GD",),
    "1977-12-17": ("GD", "JGB"),
    "1979-12-17": ("JGB",),
    "1980-02-29": ("GD",),
    "1984-12-17": ("GD",),
    "1987-07-04": ("GD", "JGB"),
    "1991-03-01": ("JGB",),
})


class TestShowsOn:
    def test_every_year_of_the_day_oldest_first(self):
        assert [s[0] for s in SHOWS.shows_on(12, 17)] == [
            "1969-12-17", "1977-12-17", "1977-12-17", "1979-12-17", "1984-12-17"]

    def test_two_bands_on_one_date_are_two_entries_in_artist_order_with_their_index(self):
        assert SHOWS.shows_on(7, 4) == (("1987-07-04", 0, "GD"), ("1987-07-04", 1, "JGB"))

    def test_entry_is_iso_shownum_artist(self):
        assert SHOWS.shows_on(5, 8) == (("1977-05-08", 0, "GD"),)

    def test_a_day_with_no_show_is_empty(self):
        assert SHOWS.shows_on(1, 1) == ()

    def test_single_digit_month_and_day_match_their_padded_dates(self):
        assert SHOWS.shows_on(3, 1) == (("1991-03-01", 0, "JGB"),)

    def test_29_february_has_rows_only_on_the_day_that_holds_them(self):
        assert SHOWS.shows_on(2, 29) == (("1980-02-29", 0, "GD"),)
        assert SHOWS.shows_on(2, 28) == ()

    def test_an_empty_snapshot_has_no_shows(self):
        assert adapters.Snapshot().shows_on(12, 17) == ()


class TestNextShow:
    def test_the_next_date_of_the_artist_across_a_gap_of_months(self):
        assert SHOWS.next_show("GD", "1977-05-08") == ("1977-12-17", 0)

    def test_another_bands_date_is_skipped(self):
        assert SHOWS.next_show("GD", "1977-12-17") == ("1980-02-29", 0)
        assert SHOWS.next_show("JGB", "1977-12-17") == ("1979-12-17", 0)

    def test_a_two_band_date_gives_the_artists_own_index(self):
        assert SHOWS.next_show("JGB", "1979-12-17") == ("1987-07-04", 1)
        assert SHOWS.next_show("GD", "1984-12-17") == ("1987-07-04", 0)

    def test_none_after_the_last_show_of_the_artist_and_no_wrap(self):
        assert SHOWS.next_show("GD", "1987-07-04") is None
        assert SHOWS.next_show("JGB", "1991-03-01") is None

    def test_an_iso_that_is_not_a_show_date_starts_at_the_next_date(self):
        assert SHOWS.next_show("GD", "1970-01-01") == ("1977-05-08", 0)

    def test_an_artist_with_no_show_gives_none(self):
        assert SHOWS.next_show("XX", "1960-01-01") is None


# ---------------------------------------------------------------- adapters: STATE_LOCK, save_state, save_volume

CLASSIC = {"DATE": "1977-05-08", "TRACK_NUM": 3, "TAPE_ID": "gd77", "VOLUME": 100.0, "EXTRA": [1, {"a": None}]}


def read(path):
    with open(path) as f:
        return json.load(f)


def leftovers(folder):
    return sorted(n for n in os.listdir(folder) if n.startswith(".state-"))


class TestSaveVolume:
    def test_sets_volume_and_keeps_every_other_key_equal(self, tmp_path):
        path = tmp_path / "etree_state.json"
        path.write_text(json.dumps(CLASSIC))
        adapters.save_volume(35, str(path))
        assert read(path) == dict(CLASSIC, VOLUME=35)
        assert leftovers(tmp_path) == []

    def test_no_show_played_and_no_file_writes_only_volume(self, tmp_path):
        path = tmp_path / "etree_state.json"
        adapters.save_volume(0, str(path))
        assert read(path) == {"VOLUME": 0}

    def test_a_file_without_a_show_keeps_its_keys(self, tmp_path):
        path = tmp_path / "etree_state.json"
        path.write_text(json.dumps({"JACK_VOLUME": 70}))
        adapters.save_volume(60, str(path))
        assert read(path) == {"JACK_VOLUME": 70, "VOLUME": 60}

    @pytest.mark.parametrize("text", ["{not json", "[1, 2]", "", '"text"'])
    def test_a_corrupt_or_non_object_file_is_replaced(self, tmp_path, text):
        path = tmp_path / "etree_state.json"
        path.write_text(text)
        adapters.save_volume(55, str(path))
        assert read(path) == {"VOLUME": 55}
        assert leftovers(tmp_path) == []

    def test_a_read_oserror_writes_nothing_and_logs_the_type(self, tmp_path, caplog):
        path = tmp_path / "etree_state.json"
        path.mkdir()  # opening a folder raises IsADirectoryError, an OSError that is not FileNotFoundError
        with caplog.at_level(logging.WARNING, logger=adapters.logger.name):
            adapters.save_volume(55, str(path))
        assert path.is_dir()
        assert leftovers(tmp_path) == []
        assert "IsADirectoryError" in caplog.text

    def test_a_failed_write_raises_and_leaves_no_temp_file(self, tmp_path, monkeypatch):
        path = tmp_path / "etree_state.json"
        path.write_text(json.dumps(CLASSIC))

        def boom(src, dst):
            raise OSError("disk full")

        monkeypatch.setattr(adapters.os, "replace", boom)
        with pytest.raises(OSError):
            adapters.save_volume(10, str(path))
        assert read(path) == CLASSIC
        assert leftovers(tmp_path) == []

    def test_a_missing_folder_raises_as_save_state_does(self, tmp_path):
        with pytest.raises(OSError):
            adapters.save_volume(10, str(tmp_path / "nope" / "etree_state.json"))

    def test_the_default_path_is_the_state_file_of_the_database_folder(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config, "DB_PATH", str(tmp_path))
        adapters.save_volume(42)
        assert read(tmp_path / "etree_state.json") == {"VOLUME": 42}


class TestSaveState:
    def test_output_is_the_classic_json_text(self, tmp_path):
        path = tmp_path / "etree_state.json"
        adapters.save_state(dict(CLASSIC), object(), 100.0, str(path))
        assert path.read_text() == json.dumps(CLASSIC, indent=1, default=str)
        assert leftovers(tmp_path) == []

    def test_a_failed_write_raises_and_leaves_no_temp_file(self, tmp_path, monkeypatch):
        def boom(src, dst):
            raise OSError("disk full")

        monkeypatch.setattr(adapters.os, "replace", boom)
        with pytest.raises(OSError):
            adapters.save_state(dict(CLASSIC), object(), 100.0, str(tmp_path / "s.json"))
        assert leftovers(tmp_path) == []

    def test_a_missing_folder_still_raises(self, tmp_path):
        with pytest.raises(OSError):
            adapters.save_state(dict(CLASSIC), object(), 100.0, str(tmp_path / "nope" / "s.json"))


class TestStateLock:
    """Scenario: the lock is held by one writer; the other writer must wait for its release.

    main            thread (save_state or save_volume)
     |-- hold STATE_LOCK
     |-- start --------> call the writer, which blocks on the lock
     |-- file untouched, thread alive
     |-- release lock
     |<-- thread ends, file written
    """

    @pytest.mark.parametrize("writer", ["save_state", "save_volume"])
    def test_a_writer_waits_for_the_lock(self, tmp_path, writer):
        path = tmp_path / "etree_state.json"
        path.write_text(json.dumps(CLASSIC))
        calls = {
            "save_state": lambda: adapters.save_state(dict(CLASSIC, VOLUME=1.0), object(), 100.0, str(path)),
            "save_volume": lambda: adapters.save_volume(2, str(path)),
        }
        thread = threading.Thread(target=calls[writer])
        adapters.STATE_LOCK.acquire()
        try:
            thread.start()
            thread.join(0.2)
            assert thread.is_alive()
            assert read(path) == CLASSIC
        finally:
            adapters.STATE_LOCK.release()
        thread.join(5)
        assert not thread.is_alive()
        assert read(path)["VOLUME"] in (1.0, 2)

    def test_the_lock_is_free_after_each_writer_even_when_it_fails(self, tmp_path):
        with pytest.raises(OSError):
            adapters.save_state(dict(CLASSIC), object(), 100.0, str(tmp_path / "nope" / "s.json"))
        with pytest.raises(OSError):
            adapters.save_volume(1, str(tmp_path / "nope" / "s.json"))
        assert adapters.STATE_LOCK.acquire(blocking=False)
        adapters.STATE_LOCK.release()

    def test_two_threads_never_lose_a_key(self, tmp_path):
        """Interleaved volume saves and state saves leave a whole file: the state keys and one of the volumes."""
        path = tmp_path / "etree_state.json"
        path.write_text(json.dumps(CLASSIC))
        errors = []

        def run(fn):
            try:
                for i in range(25):
                    fn(i)
            except BaseException as e:  # noqa: BLE001  (surfaced by the assert below)
                errors.append(e)

        threads = [
            threading.Thread(target=run, args=(lambda i: adapters.save_volume(i, str(path)),)),
            threading.Thread(target=run, args=(lambda i: adapters.save_state(dict(CLASSIC), object(), 100.0, str(path)),)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        assert errors == []
        assert not any(t.is_alive() for t in threads)
        done = read(path)
        assert {k: v for k, v in done.items() if k != "VOLUME"} == {k: v for k, v in CLASSIC.items() if k != "VOLUME"}
        assert leftovers(tmp_path) == []


# ---------------------------------------------------------------- settings: tour


class TestTourSetting:
    def test_default_is_off(self):
        assert settings.Settings().tour is False
        assert "tour" in settings.SETTING_KEYS

    @pytest.mark.parametrize("value", [True, False])
    def test_a_bool_loads(self, tmp_path, value):
        path = tmp_path / "ui.json"
        path.write_text(json.dumps({"tour": value}))
        assert settings.load(str(path)).tour is value

    def test_a_missing_key_loads_false(self, tmp_path):
        path = tmp_path / "ui.json"
        path.write_text(json.dumps({"visuals": False}))
        assert settings.load(str(path)).tour is False

    @pytest.mark.parametrize("value", [1, 0, "true", None, [True], 1.0])
    def test_a_non_bool_loads_false_with_the_usual_log_line(self, tmp_path, caplog, value):
        path = tmp_path / "ui.json"
        path.write_text(json.dumps({"tour": value}))
        with caplog.at_level(logging.WARNING, logger=settings.logger.name):
            assert settings.load(str(path)).tour is False
        assert "tour has the wrong type" in caplog.text

    def test_tour_is_kept_across_a_save_and_reload(self, tmp_path):
        path = tmp_path / "ui.json"
        path.write_text(json.dumps({"visuals": False, "extra": 7}))
        loaded = settings.load(str(path))
        loaded.tour = True
        assert settings.save(loaded, str(path))
        again = settings.load(str(path))
        assert again.tour is True
        assert again.visuals is False
        assert again.file["extra"] == 7

    def test_an_unchanged_tour_is_not_written_into_a_file_that_lacks_it(self, tmp_path):
        path = tmp_path / "ui.json"
        path.write_text(json.dumps({"visuals": False}))
        loaded = settings.load(str(path))
        loaded.visuals = True
        assert settings.save(loaded, str(path))
        assert "tour" not in read(path)


# ---------------------------------------------------------------- menus: the pure rows of S10 and THIS DAY


def rows_of(**over):
    facts = dict(today=(12, 17), today_count=6, tour=False, jack=True, level=80, favorites=0)
    facts.update(over)
    return menus.main_rows("Grateful Dead", "This box", 9, "1977-05-08", True, **facts)


def row(rows, name):
    return next(r for r in rows if r.text == name)


class TestValues:
    @pytest.mark.parametrize("count, text", [
        (6, "Dec 17: 6 shows"), (1, "Dec 17: 1 show"), (0, "No shows on Dec 17"), (2, "Dec 17: 2 shows")])
    def test_this_day_value_counts_shows(self, count, text):
        assert menus.this_day_value(12, 17, count) == text

    def test_this_day_value_has_no_leading_zero_on_the_day(self):
        assert menus.this_day_value(1, 5, 3) == "Jan 5: 3 shows"

    def test_this_day_value_names_the_month_in_title_case(self):
        assert [menus.this_day_value(m, 1, 1)[:3] for m in (2, 9)] == ["Feb", "Sep"]

    def test_tour_value(self):
        assert menus.tour_value(True) == "On: next show plays after"
        assert menus.tour_value(False) == "Off: stop at the end"

    def test_volume_value(self):
        assert menus.volume_value(True, 60) == "Headphone jack: 60"
        assert menus.volume_value(False, 60) == "Set in the Sonos app"


class TestMainRows:
    def test_fifteen_rows_in_the_ruling_order(self):
        assert [r.text for r in rows_of()] == [
            "ARTIST", "SPEAKER", "RANDOM SHOW", "FAVORITES", "THIS DAY", "TOUR MODE", "TAPES", "VISUALS",
            "VOLUME", "INFO", "WI-FI", "UPDATE", "RESTART", "SHUT DOWN", "BACK"]
        assert [name for name, _ in menus.MAIN] == [r.text for r in rows_of()]

    def test_values_come_from_the_facts(self):
        rows = rows_of(tour=True)
        assert row(rows, "THIS DAY").value == "Dec 17: 6 shows"
        assert row(rows, "TOUR MODE").value == "On: next show plays after"
        assert row(rows, "VOLUME").value == "Headphone jack: 80"

    def test_nothing_is_muted_with_shows_today_and_the_jack(self):
        assert [r.kind for r in rows_of()].count("muted") == 0
        assert rows_of()[-1].kind == "back"

    def test_this_day_is_muted_with_no_show_on_the_date(self):
        rows = rows_of(today_count=0)
        assert (row(rows, "THIS DAY").kind, row(rows, "THIS DAY").value) == ("muted", "No shows on Dec 17")

    def test_one_show_is_not_muted(self):
        assert row(rows_of(today_count=1), "THIS DAY").kind == "item"

    def test_volume_is_muted_off_the_jack(self):
        rows = rows_of(jack=False)
        assert (row(rows, "VOLUME").kind, row(rows, "VOLUME").value) == ("muted", "Set in the Sonos app")

    def test_tour_mode_is_never_muted(self):
        assert row(rows_of(today_count=0, jack=False), "TOUR MODE").kind == "item"

    def test_tapes_is_muted_with_fewer_than_two_tapes(self):
        rows = menus.main_rows("A", "B", 1, "1977-05-08", True, today=(12, 17), today_count=1, tour=False,
                               jack=True, level=0)
        assert row(rows, "TAPES").kind == "muted"
        assert [r.kind for r in rows].count("muted") == 1

    @pytest.mark.parametrize("missing", ["today", "today_count", "tour", "jack", "level"])
    def test_the_new_facts_are_required_keywords(self, missing):
        facts = dict(today=(12, 17), today_count=6, tour=False, jack=True, level=80)
        del facts[missing]
        with pytest.raises(TypeError):
            menus.main_rows("A", "B", 9, "1977-05-08", True, **facts)

    def test_the_facts_cannot_be_given_by_position(self):
        with pytest.raises(TypeError):
            menus.main_rows("A", "B", 9, "1977-05-08", True, (12, 17), 6, False, True, 80)

    def test_the_levels_name_the_two_new_screens(self):
        assert "thisday" in menus.LEVELS and "volume" in menus.LEVELS
        assert menus.VOLUME_STEP == 5


class TestThisDayRows:
    SHOWS = (("1977-12-17", 0, "GD"), ("1977-12-17", 1, "JGB"), ("2019-12-17", 0, "Osees"))

    def test_one_row_per_show_then_back(self):
        rows = menus.thisday_rows(self.SHOWS, ["Grateful Dead", "JGB", "Osees"], ["Winterland", "", "Levitation"])
        assert [(r.text, r.value, r.kind) for r in rows] == [
            ("Grateful Dead", "1977 \u00b7 Winterland", "item"), ("JGB", "1977 \u00b7 ...", "item"),
            ("Osees", "2019 \u00b7 Levitation", "item"), ("BACK", "", "back")]

    def test_no_show_leaves_only_back(self):
        assert [r.text for r in menus.thisday_rows((), [], [])] == ["BACK"]

    def test_an_unknown_venue_reads_as_dots(self):
        assert menus.thisday_rows(self.SHOWS[:1], ["GD"], [None])[0].value == "1977 \u00b7 ..."


class TestVolumeScreen:
    ACC = (255, 60, 90)

    def test_the_level_is_held_inside_0_to_100(self):
        assert screens.volume(150, self.ACC).tobytes() == screens.volume(100, self.ACC).tobytes()
        assert screens.volume(-5, self.ACC).tobytes() == screens.volume(0, self.ACC).tobytes()

    def test_the_picture_is_160_by_128_and_changes_with_the_level(self):
        a, b = screens.volume(20, self.ACC), screens.volume(80, self.ACC)
        assert a.size == b.size == (160, 128)
        assert a.tobytes() != b.tobytes()

    def test_the_new_screens_name_their_pictures(self):
        assert "S23a-volume, S23b-volume-zero" in screens.volume.__doc__
        assert "S22a-this-day, S22b-this-day-scrolled" in screens.main_menu.__doc__


# ---------------------------------------------------------------- controller: THIS DAY, TOUR MODE, VOLUME

import datetime  # noqa: E402

from timemachine.ui import states, theme  # noqa: E402

from .ui_fakes import MENU_TWO, MenuRig  # noqa: E402

ROWS = ("ARTIST", "SPEAKER", "RANDOM SHOW", "FAVORITES", "THIS DAY", "TOUR MODE", "TAPES", "VISUALS", "VOLUME", "INFO", "WI-FI",
        "UPDATE", "RESTART", "SHUT DOWN", "BACK")
TOUR_DATES = ("1969-03-05", "1969-03-12", "1969-05-20")
TOUR_SNAP = adapters.Snapshot(TOUR_DATES, {d: ("GratefulDead",) for d in TOUR_DATES}, {d: 1 for d in TOUR_DATES},
                              (1969,))


def at_row(rig, name):
    """Turn S10 until `name` is the highlight; fails when it cannot be reached (a muted row is stepped over)."""
    for _ in range(len(ROWS)):
        if rig.ctl.menus.at("menu") == ROWS.index(name):
            return rig
        rig.turn("month", 1)
    raise AssertionError(f"{name} is not reachable")


def open_menu(rig):
    rig.press("month")
    assert rig.ctl.state == "menu"
    return rig


def open_row(rig, name):
    at_row(open_menu(rig), name)
    rig.press("select")
    return rig


def rig_playing(tour=True, **kw):
    """A rig on Playing the first show of a three-show archive of one band, tour as asked. Today is Mar 12, so
    THIS DAY has one show."""
    kw.setdefault("today", datetime.date(2026, 3, 12))
    rig = MenuRig(tour=tour, **kw).dial(snapshot=TOUR_SNAP)
    rig.start_show(TOUR_DATES[0])
    rig.commands()
    return rig


def to_dial_running(rig):
    """A knob turn on Playing goes to the Dial; the show is forged as still running (it ended by itself)."""
    rig.turn("year", 1)
    assert rig.ctl.state == "dial"
    rig.ctl.play_state = "play"
    rig.commands()
    return rig


def land(rig, iso, shownum=0):
    rig.ctl.on_playing(states.Tape("GratefulDead", datetime.date.fromisoformat(iso), venue="The Hall",
                                   titles=("One", "Two"), sbd=True))
    rig.ctl.call_done("play")


def plays(rig):
    return [c for c in rig.commands() if c[0] in ("play", "cancel_play", "stop")]


class TestMenuRows:
    def test_the_rows_and_values_of_s10(self):
        rig = MenuRig().dial()
        rig.go_to(MENU_TWO)
        open_menu(rig)
        rows = {r.text: r.value for r in rig.ctl._level_rows("menu")}
        assert tuple(rows) == ROWS
        assert rows["THIS DAY"] == "May 8: 2 shows"
        assert rows["TOUR MODE"] == "Off: stop at the end"
        assert rows["VOLUME"] == "Headphone jack: 100"

    def test_the_knob_steps_over_muted_this_day_and_volume(self):
        rig = MenuRig(today=datetime.date(2026, 1, 1)).dial()
        rig.ctl.speaker = "Kitchen"
        open_menu(rig)
        seen = []
        for _ in range(len(ROWS)):
            seen.append(rig.ctl.menus.at("menu"))
            rig.turn("month", 1)
        assert ROWS.index("THIS DAY") not in seen and ROWS.index("VOLUME") not in seen

    def test_select_on_a_muted_row_does_nothing(self):
        rig = MenuRig(today=datetime.date(2026, 1, 1)).dial()
        open_menu(rig)
        rig.ctl.menus.sel["menu"] = ROWS.index("THIS DAY")
        rig.commands()
        rig.press("select")
        assert rig.ctl.state == "menu" and rig.commands() == []

    def test_today_is_read_at_each_draw(self):
        days = [datetime.date(2026, 5, 8)]
        rig = MenuRig(today=lambda: days[0]).dial()
        open_menu(rig)
        assert dict((r.text, r.value) for r in rig.ctl._level_rows("menu"))["THIS DAY"] == "May 8: 2 shows"
        days[0] = datetime.date(2026, 1, 1)
        assert dict((r.text, r.value) for r in rig.ctl._level_rows("menu"))["THIS DAY"] == "No shows on Jan 1"

    def test_the_count_is_made_once_per_day_and_snapshot(self):
        rig = MenuRig().dial()
        rig.ctl._count_key = None
        assert rig.ctl._today_count(5, 8) == 2
        key = rig.ctl._count_key
        assert rig.ctl._today_count(5, 8) == 2 and rig.ctl._count_key is key
        assert rig.ctl._today_count(5, 9) == 0 and rig.ctl._count_key is not key
        key = rig.ctl._count_key
        rig.ctl.model.snap = adapters.Snapshot(TOUR_DATES, {d: ("GratefulDead",) for d in TOUR_DATES},
                                               {d: 1 for d in TOUR_DATES}, (1969,))
        assert rig.ctl._today_count(5, 9) == 0 and rig.ctl._count_key is not key

    def test_repeated_s10_draws_scan_the_snapshot_once_per_day(self):
        class Counting(adapters.Snapshot):
            scans = []

            def shows_on(self, month, day):
                self.scans.append((month, day))
                return super().shows_on(month, day)

        rig = MenuRig().dial()
        base = rig.ctl.model.snap
        rig.ctl.model.snap = Counting(base.dates, base.artists, base.tapes, base.years)
        open_menu(rig)
        for _ in range(4):
            rig.turn("month", 1)  # every turn draws S10 again
            rig.ctl._level_rows("menu")
        assert Counting.scans == [(5, 8)]


class TestThisDayControllerRows:
    """Scenario: THIS DAY lists the date's shows; the venue is "..." until its facts arrive, then the open list
    is redrawn from the same rows.

    owner          Controller                  lookup / renderer
     |-- open THIS DAY -> rows (venue unknown) ---> lookup (None)
     |                                         |<- facts arrive: lookup now answers
     |-- on_facts(iso) -> post rows with the venue
     |-- Select on BACK -> S10
    """

    def venue_rig(self):
        venue = {"now": None}
        rig = MenuRig(today=datetime.date(2026, 3, 12)).dial(snapshot=TOUR_SNAP)
        rig.ctl.lookup = lambda iso, n: ("GratefulDead", venue["now"])
        return rig, venue

    def test_rows_read_year_name_venue_then_back_and_the_venue_appears_after_the_facts(self):
        rig, venue = self.venue_rig()
        open_row(rig, "THIS DAY")
        name = theme.band("GratefulDead", rig.ctl.bands)[0]
        assert [(r.text, r.value, r.kind) for r in rig.ctl._level_rows("thisday")] == [
            (name, "1969 \u00b7 ...", "item"), ("BACK", "", "back")]
        venue["now"] = "Barton Hall"
        posted = len(rig.renderer.posts)
        rig.ctl.on_facts("1969-03-12")
        expected = (menus.RowView(name, "1969 \u00b7 Barton Hall"), menus.RowView("BACK", "", "back"))
        assert [(r.text, r.value, r.kind) for r in rig.ctl._level_rows("thisday")] == [
            (name, "1969 \u00b7 Barton Hall", "item"), ("BACK", "", "back")]
        assert len(rig.renderer.posts) == posted + 1
        request, knob = rig.renderer.posts[-1]
        picture = screens.main_menu(expected, 0, rig.ctl._level_accent(), "This day")
        assert request.draw().tobytes() == picture.tobytes() and knob is True

    def test_select_on_back_returns_to_s10_with_no_play(self):
        rig, _ = self.venue_rig()
        open_row(rig, "THIS DAY")
        rig.turn("month", 1)  # one show, then BACK
        assert rig.ctl.menus.at("thisday") == 1
        rig.commands()
        rig.press("select")
        assert rig.ctl.state == "menu" and plays(rig) == []

    def test_each_show_is_asked_for_once_per_draw(self):
        rig = MenuRig(today=datetime.date(2026, 3, 12)).dial(snapshot=TOUR_SNAP)
        asked = []
        real = rig.ctl.lookup
        rig.ctl.lookup = lambda iso, n: asked.append((iso, n)) or real(iso, n)
        open_row(rig, "THIS DAY")
        before = asked.count(("1969-03-12", 0))
        assert before >= 1
        rig.ctl.on_facts("1969-03-12")
        assert asked.count(("1969-03-12", 0)) == before + 1  # one more per redraw, never one per row per draw


class TestThisDayLevel:
    def test_it_opens_on_the_first_row_whatever_was_chosen_before_and_asks_each_date(self):
        rig = MenuRig().dial()
        asked = []
        real = rig.ctl.lookup
        rig.ctl.lookup = lambda iso, n: asked.append((iso, n)) or real(iso, n)
        rig.ctl.menus.sel["thisday"] = 1
        open_row(rig, "THIS DAY")
        assert rig.ctl.state == "thisday" and rig.ctl.menus.at("thisday") == 0
        assert {"1972-05-08", "1977-05-08"} <= {iso for iso, _ in asked}

    def test_month_and_play_keys_and_stop_and_idle_close_it(self):
        rig = open_row(MenuRig().dial(), "THIS DAY")
        rig.press("month")
        assert rig.ctl.state == "menu"
        at_row(rig, "THIS DAY")
        rig.press("select")
        rig.press("stop")
        assert rig.ctl.state == "dial"
        open_row(rig, "THIS DAY")
        rig.after(states.MENU_IDLE + 1)
        assert rig.ctl.state == "dial"

    @pytest.mark.parametrize("key", ["play_pause", "ffwd", "rewind"])
    def test_music_keys_act_as_on_the_artist_list(self, key):
        def outcome(level):
            rig = rig_playing(tour=False, today=datetime.date(2026, 3, 12))
            open_row(rig, level)
            rig.ctl.track = 1  # so that a rewind has a track to go back to
            rig.commands()
            rig.press(key)
            rig.after(2.0)  # a skip burst is sent once the taps stop
            return (rig.ctl.state, rig.ctl.play_state, rig.ctl.track, rig.commands())

        this_day, artist = outcome("THIS DAY"), outcome("ARTIST")
        assert (this_day[0], artist[0]) == ("thisday", "artist")  # neither key leaves its level
        assert this_day[1:] == artist[1:]
        assert this_day[3] != []  # the key reaches the player

    def test_on_facts_redraws_only_this_day_and_keeps_the_highlight(self):
        rig = open_row(MenuRig().dial(), "THIS DAY")
        rig.turn("month", 1)
        sel, posted = rig.ctl.menus.at("thisday"), len(rig.renderer.posts)
        rig.ctl.on_facts("1972-05-08")
        assert len(rig.renderer.posts) == posted + 1 and rig.ctl.menus.at("thisday") == sel
        rig.press("month")
        posted = len(rig.renderer.posts)
        rig.ctl.on_facts("1972-05-08")
        assert len(rig.renderer.posts) == posted

    def test_a_row_plays_that_show_through_travel_and_sets_the_dial(self):
        rig = open_row(MenuRig().dial(), "THIS DAY")
        rig.commands()
        rig.press("select")
        assert rig.ctl.state == "travel"
        assert ("play", "1972-05-08", 0) in rig.commands()
        assert rig.ctl.model.fmtdate() == "1972-05-08"

    def test_select_on_the_playing_show_returns_to_playing_with_no_play(self):
        dates = {"1972-05-08": ("GratefulDead",)}
        rig = MenuRig().dial(snapshot=adapters.Snapshot(tuple(dates), dates, {"1972-05-08": 1}, (1972,)))
        rig.start_show("1972-05-08")
        open_row(rig, "THIS DAY")
        rig.commands()
        rig.press("select")
        assert rig.ctl.state == "playing" and plays(rig) == []


    def test_the_second_row_of_a_two_band_date_plays_the_second_bands_index(self):
        dates = {"1977-03-12": ("GratefulDead", "Phish")}
        snap_ = adapters.Snapshot(tuple(dates), dates, {"1977-03-12": 1}, (1977,))
        rig = open_row(MenuRig(today=datetime.date(2026, 3, 12)).dial(snapshot=snap_), "THIS DAY")
        rig.turn("month", 1)
        assert rig.ctl.menus.at("thisday") == 1
        rig.commands()
        rig.press("select")
        assert rig.ctl.state == "travel"
        assert plays(rig) == [("play", "1977-03-12", 1)]


class TestTourToggle:
    def test_select_flips_it_emits_it_and_redraws_s10_with_the_value_each_time(self):
        rig = open_row(MenuRig(tour=False).dial(), "TOUR MODE")
        assert rig.ctl.tour is True and rig.ctl.state == "menu"
        assert rig.commands() == [("tour", True)]
        assert {r.text: r.value for r in rig.ctl._level_rows("menu")}["TOUR MODE"] == "On: next show plays after"
        assert row(rig.ctl._level_rows("menu"), "TOUR MODE").kind == "item"
        posted = len(rig.renderer.posts)
        rig.press("select")
        assert rig.ctl.tour is False and rig.commands() == [("tour", False)]
        assert {r.text: r.value for r in rig.ctl._level_rows("menu")}["TOUR MODE"] == "Off: stop at the end"
        assert len(rig.renderer.posts) == posted + 1


class TestTourFromPlayback:
    def test_playing_goes_to_travel_and_plays_the_next_show(self, caplog):
        rig = rig_playing()
        with caplog.at_level(logging.INFO):
            rig.ctl.on_ended()
        assert rig.ctl.state == "travel"
        assert ("play", "1969-03-12", 0) in rig.commands()
        assert "tour: next show 1969-03-12 GratefulDead" in caplog.text

    def test_ambient_tours_too(self):
        rig = rig_playing()
        rig.run(50)
        assert rig.ctl.state == "ambient"
        rig.ctl.on_ended()
        assert rig.ctl.state == "travel"

    def test_paused_with_a_running_show_tours(self):
        rig = rig_playing()
        rig.ctl.state, rig.ctl.play_state = "paused", "play"
        rig.ctl.on_ended()
        assert rig.ctl.state == "travel"

    def test_no_next_show_behaves_like_tour_off(self):
        rig = MenuRig(tour=True).dial(snapshot=TOUR_SNAP)
        rig.start_show(TOUR_DATES[-1])
        rig.commands()
        rig.ctl.on_ended()
        assert rig.ctl.state == "paused" and rig.ctl.play_state == "ended" and plays(rig) == []

    def test_tour_off_stops_at_the_end(self):
        rig = rig_playing(tour=False)
        rig.ctl.on_ended()
        assert rig.ctl.state == "paused" and plays(rig) == []

    def test_a_pause_then_ended_does_not_tour(self):
        rig = rig_playing()
        rig.press("play_pause")
        rig.commands()
        rig.ctl.on_ended()
        assert rig.ctl.state == "paused" and plays(rig) == []

    def test_after_stop_it_does_not_tour(self):
        rig = rig_playing()
        rig.press("stop")
        rig.commands()
        rig.ctl.on_ended()
        assert plays(rig) == []

    def test_it_follows_the_band_of_the_show_picked_on_this_day(self):
        dates = {"1969-05-08": ("GratefulDead",), "1971-05-08": ("Other",), "1972-01-01": ("Other",),
                 "1973-01-01": ("GratefulDead",)}
        snap_ = adapters.Snapshot(tuple(sorted(dates)), dates, {d: 1 for d in dates}, (1969, 1971, 1972, 1973))
        rig = MenuRig(tour=True).dial(snapshot=snap_)
        rig.ctl.lookup = lambda iso, n: (dates.get(iso, ("GratefulDead",))[0], "V")
        open_row(rig, "THIS DAY")
        rig.turn("month", 1)
        rig.press("select")
        rig.ctl.on_playing(states.Tape("Other", datetime.date(1971, 5, 8), venue="V", titles=("A",), sbd=True))
        rig.ctl.call_done("play")
        rig.commands()
        rig.ctl.on_ended()
        assert ("play", "1972-01-01", 0) in rig.commands()

    @pytest.mark.parametrize("state", ["power", "setup", "switching", "boot", "loading", "collecting", "cantplay",
                                       "update"])
    def test_it_never_starts_in_these_states(self, state):
        rig = rig_playing()
        rig.ctl.state = state
        rig.ctl.on_ended()
        assert rig.commands() == [] and rig.ctl.loading is None

    @pytest.mark.parametrize("state", ["dial", "menu", "playing"])
    def test_it_never_starts_while_the_player_is_stopping(self, state):
        rig = rig_playing()
        rig.ctl.state = state
        rig.ctl._player_stopping = lambda: True
        rig.ctl.on_ended()
        assert rig.commands() == [] and rig.ctl.loading is None

    def test_a_tape_of_another_band_picked_from_the_tape_list_tours_by_its_artist(self):
        dates = {"1969-03-05": ("GratefulDead", "Phish"), "1969-03-12": ("GratefulDead",), "1969-05-20": ("Phish",)}
        snap_ = adapters.Snapshot(tuple(dates), dates, {d: 1 for d in dates}, (1969,))
        rig = MenuRig({"artists_of": lambda iso: ("GratefulDead", "Phish") if iso == MENU_TWO else ()}, tour=True)
        rig.dial(snapshot=snap_)
        rig.go_to(MENU_TWO)
        rig.press("select")
        assert rig.ctl.state == "bandpick"  # two bands on the date: Select opens the band list
        rig.press("select")  # the first row, the Dead
        rig.ctl.on_playing(states.Tape("GratefulDead", datetime.date.fromisoformat(MENU_TWO), venue="The Hall",
                                       titles=("A", "B"), sbd=True))
        rig.ctl.call_done("play")
        rig.ctl.take_commands()
        rig.ctl.on_position(0.0, 200.0, rig.clock())
        rig.press("month")
        at_row(rig, "TAPES")
        rig.press("select")
        rig.turn("month", 1)  # the second tape: Phish's
        rig.press("select")
        assert rig.ctl.state == "travel"
        rig.ctl.on_playing(states.Tape("Phish", datetime.date.fromisoformat(MENU_TWO), venue="V", titles=("A",),
                                       sbd=True, index=1))
        rig.ctl.call_done("play")
        assert rig.ctl.state == "playing" and rig.ctl.tape.collection == "Phish"
        rig.commands()
        rig.ctl.on_ended()
        assert plays(rig) == [("play", "1969-05-20", 0)]  # Phish's next date, not the Dead's 1969-03-12

    def test_it_never_starts_on_the_wifi_setup_notice(self):
        rig = rig_playing()
        rig.ctl.state = "notice"
        rig.ctl._notice = types.SimpleNamespace(kind="setup", left="dial")
        rig.ctl.on_ended()
        assert plays(rig) == []

    def test_it_never_starts_over_a_running_load(self):
        rig = rig_playing()
        rig.ctl.loading = states.Loading("1969-05-20", 0, rig.clock(), None)
        rig.ctl.on_ended()
        assert plays(rig) == []


class TestQuietTour:
    def at_dial(self):
        rig = rig_playing()
        rig.press("stop")
        rig.commands()
        rig.ctl.play_state = "play"  # the show was running when the room went to the Dial
        return rig

    def test_from_the_dial_the_load_is_quiet_and_posts_nothing(self):
        rig = to_dial_running(rig_playing())
        posted = len(rig.renderer.posts)
        rig.ctl.on_ended()
        assert rig.ctl.state == "dial" and rig.ctl.loading.quiet
        assert ("play", "1969-03-12", 0) in rig.commands()
        assert len(rig.renderer.posts) == posted

    @pytest.mark.parametrize("level", ["menu", "thisday", "volume"])
    def test_from_the_menu_levels_the_screen_stays(self, level):
        rig = rig_playing()
        open_menu(rig)
        if level != "menu":
            at_row(rig, {"thisday": "THIS DAY", "volume": "VOLUME"}[level])
            rig.press("select")
        assert rig.ctl.state == level
        posted = len(rig.renderer.posts)
        rig.commands()
        rig.ctl.on_ended()
        assert rig.ctl.state == level and rig.ctl.loading.quiet
        assert [c for c in rig.commands() if c[0] == "play"] == [("play", "1969-03-12", 0)]
        assert len(rig.renderer.posts) == posted

    @pytest.mark.parametrize("state", ["tapes", "notice", "sleep", "artist", "speaker", "confirm", "info"])
    def test_from_every_other_screen_of_the_gate_the_load_is_quiet(self, state):
        rig = rig_playing()
        rig.ctl.state = state
        rig.ctl._notice = types.SimpleNamespace(kind="nowifi", left="dial")
        posted = len(rig.renderer.posts)
        rig.ctl.on_ended()
        assert rig.ctl.state == state and rig.ctl.loading.quiet and rig.ctl.play_state == "ended"
        assert rig.commands() == [("play", "1969-03-12", 0)]
        assert len(rig.renderer.posts) == posted

    @pytest.mark.parametrize("left, home", [("dial", True), ("playing", False)])
    def test_dial_home_through_the_tape_list(self, left, home):
        rig = rig_playing()
        rig.ctl.state, rig.ctl._tapes = "tapes", types.SimpleNamespace(left=left)
        assert rig.ctl._dial_home() is home

    def test_playing_lands_after_the_menu_closed_early_and_after_it_closes_later(self):
        rig = rig_playing()
        open_menu(rig)
        rig.ctl.on_ended()
        land(rig, "1969-03-12")
        assert rig.ctl.state == "menu" and rig.ctl.loading is None and rig.ctl.tape.date.isoformat() == "1969-03-12"
        rig.press("month")
        assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"
        rig = rig_playing()
        open_menu(rig)
        rig.ctl.on_ended()
        rig.press("month")
        assert rig.ctl.state == "paused" and rig.ctl.play_state == "ended"
        land(rig, "1969-03-12")
        assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"

    def test_the_dial_date_moves_only_when_the_dial_is_not_home(self):
        rig = to_dial_running(rig_playing())
        rig.go_to("1969-05-20")
        rig.ctl.on_ended()
        land(rig, "1969-03-12")
        assert rig.ctl.model.fmtdate() == "1969-05-20"
        rig = rig_playing()
        open_menu(rig)
        rig.ctl.on_ended()
        land(rig, "1969-03-12")
        assert rig.ctl.model.fmtdate() == "1969-03-12"

    def test_dial_home_for_the_dial_the_menu_origin_and_the_screens_that_return(self):
        rig = MenuRig().dial()
        assert rig.ctl._dial_home()
        open_menu(rig)
        assert rig.ctl._dial_home()
        rig = rig_playing()
        open_menu(rig)
        assert not rig.ctl._dial_home()
        rig = MenuRig().dial()
        rig.ctl.on_rolled_back()
        rig.after(0.1)
        assert rig.ctl.state == "notice" and rig.ctl._dial_home()
        rig = MenuRig().dial()
        rig.ctl.state, rig.ctl._sleeping_from = "sleep", "dial"
        assert rig.ctl._dial_home()
        rig.ctl._sleeping_from = "playing"
        assert not rig.ctl._dial_home()

    @pytest.mark.parametrize("inflight", [True, False], ids=["play-in-flight", "play-already-done"])
    @pytest.mark.parametrize("how", ["error", "no_wifi", "timeout"])
    def test_it_gives_up_without_a_word(self, how, inflight):
        """`cancel_play` always; `stop` right after it only while the play is still on ui-player."""
        rig = rig_playing()
        open_menu(rig)
        rig.ctl.on_ended()
        if not inflight:
            rig.ctl.call_done("play")
        rig.commands()
        posted = len(rig.renderer.posts)
        if how == "timeout":  # the load is made that old at once: a clock that ran so long would close the menu
            rig.ctl.loading = rig.ctl.loading._replace(started=rig.clock() - states.NO_AUDIO)
        {"error": rig.ctl.on_player_error, "no_wifi": rig.ctl.on_no_wifi,
         "timeout": lambda: rig.after(0)}[how]()
        assert rig.ctl.loading is None and rig.ctl.state == "menu" and rig.ctl.play_state == "ended"
        # the periodic autosave is not the give-up's
        assert [c for c in rig.commands() if c != ("save",)] == [("cancel_play",)] + ([("stop",)] if inflight else [])
        assert len(rig.renderer.posts) == posted
        land(rig, "1969-03-12")  # a late start of the dropped load
        assert rig.ctl.tape.date.isoformat() == "1969-03-05" and rig.ctl.state == "menu"

    @pytest.mark.parametrize("inflight", [True, False], ids=["play-in-flight", "play-already-done"])
    @pytest.mark.parametrize("how", ["error", "no_wifi", "timeout"])
    def test_on_the_dial_it_gives_up_and_redraws_the_dial(self, how, inflight):
        rig = to_dial_running(rig_playing())
        rig.ctl.on_ended()
        if not inflight:
            rig.ctl.call_done("play")
        rig.commands()
        posted = len(rig.renderer.posts)
        {"error": rig.ctl.on_player_error, "no_wifi": rig.ctl.on_no_wifi,
         "timeout": lambda: rig.after(states.NO_AUDIO)}[how]()
        assert rig.ctl.loading is None and rig.ctl.state == "dial" and rig.ctl.play_state == "ended"
        # the 60 s of the timeout case also run the periodic autosave, which is not the give-up's
        assert [c for c in rig.commands() if c != ("save",)] == [("cancel_play",)] + ([("stop",)] if inflight else [])
        assert len(rig.renderer.posts) > posted  # the Dial shows the load is over
        land(rig, "1969-03-12")
        assert rig.ctl.tape.date.isoformat() == "1969-03-05" and rig.ctl.state == "dial"


class TestStopAndSwitchesGiveUp:
    def test_stop_on_the_dial_during_a_quiet_load_cancels_and_stops_once(self):
        rig = to_dial_running(rig_playing())
        rig.ctl.on_ended()
        rig.commands()
        rig.press("stop")
        assert rig.commands() == [("cancel_play",), ("stop",)]
        assert rig.ctl.play_state == "stop" and rig.ctl.loading is None
        land(rig, "1969-03-12")
        assert rig.ctl.tape.date.isoformat() == "1969-03-05"

    def test_stop_on_playing_cancels_a_quiet_load_and_stops_once(self):
        rig = rig_playing()
        open_menu(rig)
        rig.ctl.on_ended()
        rig.ctl.call_done("play")
        rig.press("month")
        rig.commands()
        rig.press("stop")
        assert rig.commands() == [("cancel_play",), ("stop",)]
        assert rig.ctl.play_state == "stop" and rig.ctl.loading is None
        land(rig, "1969-03-12")  # the dropped load reports playing late
        assert rig.ctl.tape.date.isoformat() == "1969-03-05" and rig.ctl.state != "playing"

    def test_a_switch_of_speaker_gives_up_first(self):
        rig = rig_playing()
        open_menu(rig)
        rig.ctl.on_ended()
        rig.commands()
        rig.ctl.menus.sel["menu"] = ROWS.index("SPEAKER")
        rig.press("select")
        rig.ctl.on_rooms(rig.ctl._search, ["Kitchen"], True)
        rig.ctl.menus.sel["speaker"] = next(i for i, r in enumerate(rig.ctl._level_rows("speaker"))
                                            if r.text == "Kitchen")
        rig.press("select")
        commands = rig.commands()
        names = [c[0] for c in commands]
        assert "switch" in names and names.index("cancel_play") < names.index("switch")
        assert names.index("stop") < names.index("switch")  # the play is still in flight
        assert commands[names.index("switch")][-1] == "ended"  # the player is told the show is not running

    @pytest.mark.parametrize("inflight", [True, False], ids=["play-in-flight", "play-already-done"])
    @pytest.mark.parametrize("row_name,after", [
        ("ARTIST", [("save",), ("artist", ("Phish",))]),
        ("RESTART", [("save",), ("halt",)]),
        ("SHUT DOWN", [("save",), ("halt",)]),
        ("WI-FI", [("save",), ("halt",), ("wifi", "menu")]),
        ("UPDATE", [("update",)]),
    ])
    def test_band_restart_shutdown_wifi_and_update_give_up_first(self, row_name, after, inflight):
        """A quiet tour load runs behind a menu level; choosing the row emits `cancel_play`, then `stop` only when
        the play is on the player, then the row's own commands (and nothing else)."""
        rig = rig_playing()
        rig.ctl.installed, rig.ctl.chosen = ("GratefulDead", "Phish"), ("GratefulDead",)
        if row_name == "UPDATE":  # Select on the row itself runs it: only the menu is open until then
            at_row(open_menu(rig), row_name)
        else:
            open_row(rig, row_name)
        if row_name == "ARTIST":
            rig.ctl.menus.sel["artist"] = next(i for i, r in enumerate(rig.ctl._level_rows("artist"))
                                               if r.text == "Phish")
        elif row_name != "UPDATE":
            rig.ctl.menus.sel["confirm"] = 1  # the confirming row, not CANCEL
            assert rig.ctl.state == "confirm"
        rig.ctl.on_ended()
        if not inflight:
            rig.ctl.call_done("play")
        assert rig.ctl.loading is not None and rig.ctl.loading.quiet
        rig.commands()
        rig.press("select")
        expected = [("cancel_play",)] + ([("stop",)] if inflight else []) + after
        assert rig.commands() == expected
        assert rig.ctl.loading is None and rig.ctl.play_state in ("ended", "stop")
        land(rig, "1969-03-12")  # a late start of the dropped load
        assert rig.ctl.tape.date.isoformat() == "1969-03-05"

    def test_select_on_the_dial_for_the_show_loading_quietly_enters_travel_without_a_second_play(self):
        rig = to_dial_running(rig_playing())
        rig.ctl.on_ended()
        rig.commands()
        rig.go_to("1969-03-12")
        rig.press("select")
        assert rig.ctl.state == "travel"
        assert plays(rig) == []
        land(rig, "1969-03-12")
        assert rig.ctl.state == "playing"

    def test_this_day_select_for_the_show_loading_quietly_is_one_travel_too(self):
        dates = {"1969-05-08": ("GratefulDead",), "1970-05-08": ("GratefulDead",)}
        snap_ = adapters.Snapshot(tuple(dates), dates, {d: 1 for d in dates}, (1969, 1970))
        rig = MenuRig(tour=True).dial(snapshot=snap_)
        rig.start_show("1969-05-08")
        open_row(rig, "THIS DAY")
        rig.ctl.on_ended()
        rig.commands()
        rig.turn("month", 1)
        rig.press("select")
        assert rig.ctl.state == "travel" and plays(rig) == []


class TestVolumeLevel:
    def test_it_opens_only_on_the_jack(self):
        rig = MenuRig().dial()
        rig.ctl.speaker = "Kitchen"
        open_menu(rig)
        rig.ctl.menus.sel["menu"] = ROWS.index("VOLUME")
        rig.press("select")
        assert rig.ctl.state == "menu"
        rig = open_row(MenuRig().dial(), "VOLUME")
        assert rig.ctl.state == "volume"

    def test_a_detent_moves_5_and_a_fast_turn_moves_more_in_both_directions(self):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        rig.commands()
        rig.turn("month", 1)
        rig.turn("month", -1, steps=3)
        rig.turn("month", 1, steps=3)
        assert [c for c in rig.commands() if c[0] == "volume"] == [("volume", 55), ("volume", 40), ("volume", 55)]

    @pytest.mark.parametrize("control", ["month", "day", "year"])
    @pytest.mark.parametrize("direction, steps, level", [(1, 1, 55), (-1, 1, 45), (1, 3, 65), (-1, 3, 35)])
    def test_every_knob_moves_the_level_by_5_per_step(self, control, direction, steps, level):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        rig.commands()
        rig.turn(control, direction, steps=steps)
        assert rig.ctl.volume == level
        assert [c for c in rig.commands() if c[0] == "volume"] == [("volume", level)]

    @pytest.mark.parametrize("key", ["play_pause", "ffwd", "rewind"])
    def test_music_keys_act_as_in_the_menu(self, key):
        def outcome(level):
            rig = rig_playing(tour=False)
            open_row(rig, level)
            rig.ctl.track = 1  # so that a rewind has a track to go back to
            rig.commands()
            rig.press(key)
            rig.after(2.0)  # a skip burst is sent once the taps stop
            return (rig.ctl.state, rig.ctl.play_state, rig.ctl.track, rig.commands())

        volume, artist = outcome("VOLUME"), outcome("ARTIST")
        assert (volume[0], artist[0]) == ("volume", "artist")
        assert volume[1:] == artist[1:]
        assert volume[3] != []

    def test_it_is_clamped_with_no_emit_at_a_clamp(self):
        rig = open_row(MenuRig().dial(volume=100), "VOLUME")
        rig.commands()
        rig.turn("month", 1)
        assert [c for c in rig.commands() if c[0] == "volume"] == []
        rig.ctl.volume = 3
        rig.turn("month", -1)
        assert rig.ctl.volume == 0
        rig.commands()
        rig.turn("month", -1)
        assert [c for c in rig.commands() if c[0] == "volume"] == []

    def test_every_change_redraws(self):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        posted = len(rig.renderer.posts)
        rig.turn("month", 1)
        assert len(rig.renderer.posts) == posted + 1

    @pytest.mark.parametrize("control", ["select", "day", "year", "month"])
    def test_back_keys_save_once_and_return_to_s10(self, control):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        rig.commands()
        rig.press(control)
        assert rig.ctl.state == "menu"
        assert [c for c in rig.commands() if c[0] == "volume_save"] == [("volume_save", 50)]

    def test_stop_saves_and_closes_the_menu(self):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        rig.commands()
        rig.press("stop")
        assert rig.ctl.state == "dial"
        assert [c for c in rig.commands() if c[0] == "volume_save"] == [("volume_save", 50)]

    def test_idle_goes_back_to_s10_with_one_save(self):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        rig.commands()
        rig.after(states.MENU_IDLE + 1)
        assert rig.ctl.state == "menu"
        assert [c for c in rig.commands() if c[0] == "volume_save"] == [("volume_save", 50)]

    def test_the_level_is_seeded_and_held_inside_0_to_100(self):
        assert MenuRig().dial(volume=60).ctl.volume == 60
        assert MenuRig().dial(volume=150).ctl.volume == 100
        assert MenuRig().dial(volume=-4).ctl.volume == 0
        assert MenuRig().dial().ctl.volume == 100

    def test_no_sonos_volume_call_is_made(self):
        rig = open_row(MenuRig().dial(volume=50), "VOLUME")
        rig.turn("month", 1)
        rig.press("select")
        assert {c[0] for c in rig.commands()} <= {"volume", "volume_save", "save", "discover"}


# ---------------------------------------------------------------- app: routing, facts, tour save, volume

from timemachine import sonos  # noqa: E402
from timemachine.ui import app as app_mod  # noqa: E402

from .test_ui_app import (R1Player, SavedPlayer, SavedTape, SavedArchive, facts_app, make_app,  # noqa: E402
                          playing_app, r1, r1_press)
from .ui_fakes import AppClock, RecordingRenderer  # noqa: E402

LIMIT = 10  # seconds a test waits on another thread before it gives up


class JackPlayer(R1Player):
    """The blocking jack player that tells the test when a volume set arrived."""

    def __init__(self):
        super().__init__()
        self.volume_set = threading.Event()

    def _set_property(self, name, value):
        super()._set_property(name, value)
        self.volume_set.set()


class Room(sonos.SonosPlayer):
    """A Sonos room that fails the test on any call that could change its volume."""

    def __init__(self):
        self.calls = []

    def _set_property(self, name, value):
        self.calls.append((name, value))

    def set_volume(self, *args):
        self.calls.append(("set_volume", *args))


def volume_calls(player):
    return [c for c in player.calls if c[0] == "_set_property" and c[1] == "volume"]


def jack_app(tmp_path, player=None, **over):
    app, path = playing_app(tmp_path, player or R1Player(), **over)
    return app, app._adapter.player, path


class TestAppRouting:
    def test_the_three_commands_run_on_ui_menu(self):
        assert {"volume", "volume_save", "tour"} <= set(app_mod.MENU_COMMANDS)

    def test_dispatch_stores_the_level_and_queues_a_bare_volume_item_on_ui_menu(self):
        app = make_app(RecordingRenderer(), AppClock())
        for command in (("volume", 55), ("volume_save", 55), ("tour", True)):
            app.controller._emit(*command, counted=False)
        app._dispatch()
        assert app._volume_want == 55
        assert app.work.empty()
        assert [app.menu_work.get_nowait() for _ in range(3)] == [("volume",), ("volume_save", 55), ("tour", True)]

    def test_the_wanted_and_done_levels_start_empty_so_the_first_turn_is_never_skipped(self, tmp_path):
        app, player, _ = jack_app(tmp_path)
        assert app._volume_want is None and app._volume_done is None
        app.execute(("volume",))
        assert volume_calls(player) == [] and app._volume_done is None  # nothing wanted yet


class TestAppFacts:
    def test_do_facts_posts_the_date_after_it_has_filled_the_facts(self):
        app = facts_app(SavedArchive({"1977-05-08": [SavedTape(place="Barton Hall")]}))
        app._do_facts("1977-05-08")
        assert app._facts["1977-05-08"][0] == "Barton Hall"
        assert app.inbox.get_nowait() == ("facts", "1977-05-08") and app.inbox.empty()

    def test_receive_hands_the_date_to_the_controller(self):
        app = make_app(RecordingRenderer(), AppClock())
        seen = []
        app.controller.on_facts = seen.append
        app._receive(("facts", "1977-05-08"))
        assert seen == ["1977-05-08"]

    def test_a_facts_message_redraws_the_open_list_with_the_venue_and_the_same_row(self):
        rig = open_row(MenuRig(today=datetime.date(2026, 3, 12)).dial(snapshot=TOUR_SNAP), "THIS DAY")
        rig.ctl.menus.sel["thisday"] = 0
        posts = len(rig.renderer.posts)
        app = make_app(RecordingRenderer(), AppClock())
        app.controller = rig.ctl
        app._receive(("facts", "1969-03-12"))
        assert len(rig.renderer.posts) == posts + 1 and rig.ctl.menus.sel["thisday"] == 0

    def test_a_facts_message_off_the_list_posts_nothing(self):
        rig = MenuRig().dial()
        posts = len(rig.renderer.posts)
        app = make_app(RecordingRenderer(), AppClock())
        app.controller = rig.ctl
        app._receive(("facts", "1977-05-08"))
        assert len(rig.renderer.posts) == posts


class TestAppTour:
    def test_tour_is_written_to_the_settings_and_kept_across_a_reload(self, tmp_path):
        path = tmp_path / "ui.json"
        app = make_app(RecordingRenderer(), AppClock(), settings_path=str(path))
        app.execute(("tour", True))
        assert app.settings.tour is True
        assert settings.load(str(path)).tour is True
        app.execute(("tour", False))
        assert settings.load(str(path)).tour is False

    def test_the_toggle_reaches_ui_menu_and_its_work_saves_it(self, tmp_path):
        path = tmp_path / "ui.json"
        app = make_app(RecordingRenderer(), AppClock(), settings_path=str(path))
        rig = open_row(MenuRig(tour=False).dial(), "TOUR MODE")
        app.controller = rig.ctl
        app._dispatch()
        assert app.work.empty() and app.menu_work.get_nowait() == ("tour", True)
        app.execute(("tour", True))
        assert settings.load(str(path)).tour is True


class TestAppVolume:
    def test_the_set_lands_while_ui_player_is_blocked_in_a_play(self, r1):
        r1.player = JackPlayer()
        r1.app.start()
        assert r1.app.ready.wait(LIMIT)
        r1_press(r1.app)
        assert r1.player.entered.wait(LIMIT)  # ui-player is inside play and holds the queue
        with r1.app._ctl:
            r1.app.controller._emit("volume", 55, counted=False)
        assert r1.player.volume_set.wait(LIMIT)  # set by ui-menu; play has not returned
        assert not r1.player.release.is_set()
        assert ("_set_property", "volume", 55) in r1.player.calls
        # `_volume_done` is written by ui-menu after the set returns; test_the_first_turn_sets_the_player_and_
        # updates_the_saved_levels pins it, so this test does not race that next statement.

    def test_the_first_turn_sets_the_player_and_updates_the_saved_levels(self, tmp_path):
        app, player, _ = jack_app(tmp_path)
        app._volume_want = 45
        app.execute(("volume",))
        assert volume_calls(player) == [("_set_property", "volume", 45)]
        assert app._volume_done == 45
        assert app._saved.volume == 45.0 and app._saved.jack_volume == 45.0

    def test_turns_queued_behind_each_other_set_the_player_once_to_the_newest_level(self, tmp_path):
        app, player, _ = jack_app(tmp_path)
        for level in (55, 60, 65):
            app.controller._emit("volume", level, counted=False)
        app._dispatch()
        assert [app.menu_work.get_nowait() for _ in range(3)] == [("volume",)] * 3
        for _ in range(3):
            app.execute(("volume",))
        assert volume_calls(player) == [("_set_property", "volume", 65)]

    def test_the_same_level_again_is_not_set_twice(self, tmp_path):
        app, player, _ = jack_app(tmp_path)
        app._volume_want = 40
        app.execute(("volume",))
        app.execute(("volume",))
        assert len(volume_calls(player)) == 1

    def test_no_adapter_yet_keeps_the_level_for_the_first_play(self):
        app = make_app(RecordingRenderer(), AppClock())
        app._volume_want = 35
        app.execute(("volume",))
        assert app._saved.volume == 35.0 and app._saved.jack_volume == 35.0

    def test_a_sonos_adapter_is_never_asked_for_a_volume(self, tmp_path):
        app, room, _ = jack_app(tmp_path, Room())
        app._volume_want = 45
        app.execute(("volume",))
        assert room.calls == []
        assert app._saved.jack_volume == 45.0  # the save before a switch back keeps the jack's level

    def test_no_set_during_a_swap(self, tmp_path):
        app, player, _ = jack_app(tmp_path)
        app._swapping = True
        app._volume_want = 45
        app.execute(("volume",))
        assert volume_calls(player) == []
        assert app._saved.jack_volume == 45.0

    def test_a_failed_set_is_logged_by_type_and_the_level_is_still_kept(self, tmp_path, caplog):
        class Broken(R1Player):
            def _set_property(self, name, value):
                raise ConnectionError("http://secret-host/key=abc")

        app, _, _ = jack_app(tmp_path, Broken())
        app._volume_want = 45
        with caplog.at_level(logging.WARNING):
            app.execute(("volume",))
        assert "volume not set: ConnectionError" in caplog.text and "secret-host" not in caplog.text
        assert app._saved.jack_volume == 45.0

    def test_a_later_first_play_uses_the_level_that_was_turned_to(self, tmp_path):
        app, player, _ = jack_app(tmp_path)
        app._saved = adapters.SavedState(volume=80.0, jack_volume=80.0)
        app._volume_want = 30
        app.execute(("volume",))
        player.calls.clear()
        app._set_saved_volume()
        assert volume_calls(player) == [("_set_property", "volume", 30.0)]

    def test_the_save_writes_only_the_level(self, tmp_path):
        app, _, path = jack_app(tmp_path)
        path.write_text(json.dumps({"VOLUME": 10, "DATE": "1977-05-08", "extra": [1]}))
        app.execute(("volume_save", 35))
        assert json.loads(path.read_text()) == {"VOLUME": 35, "DATE": "1977-05-08", "extra": [1]}

    def test_a_save_that_fails_is_logged_by_type_and_goes_on(self, tmp_path, caplog):
        app, _, _ = jack_app(tmp_path, state_path=str(tmp_path / "no_such_folder" / "etree_state.json"))
        with caplog.at_level(logging.WARNING):
            app.execute(("volume_save", 35))
        assert "volume not saved: FileNotFoundError" in caplog.text and str(tmp_path) not in caplog.text

    def test_the_do_save_of_a_show_is_unchanged(self, tmp_path):
        app, _, path = jack_app(tmp_path, SavedPlayer({"volume": 33}))
        app.execute(("save",))
        assert json.loads(path.read_text())["VOLUME"] == 33


class TestAppLoaded:
    def seeded(self, tmp_path, content):
        path = tmp_path / "etree_state.json"
        path.write_text(json.dumps(content))
        app = make_app(RecordingRenderer(), AppClock(), state_path=str(path))
        app._saved = adapters.load_saved_state(str(path))
        app._snap = TOUR_SNAP
        app.inbox.put(("loaded", adapters.DateModel(TOUR_SNAP), None, TOUR_SNAP, None))
        app.tick()
        return app

    @pytest.mark.parametrize("saved, shown", [(60, 60), (150, 100), (0, 0), (None, 100)])
    def test_the_saved_level_seeds_the_controller(self, tmp_path, saved, shown):
        app = self.seeded(tmp_path, {"VOLUME": saved, "DATE": "1969-03-05"})
        assert app.controller.volume == shown

    @pytest.mark.parametrize("text", ["NaN", "Infinity", "-Infinity"])
    def test_a_non_finite_saved_level_does_not_raise_and_seeds_full(self, tmp_path, text):
        path = tmp_path / "etree_state.json"
        path.write_text('{"VOLUME": %s, "DATE": "1969-03-05"}' % text)
        app = make_app(RecordingRenderer(), AppClock(), state_path=str(path))
        app._saved = adapters.load_saved_state(str(path))
        app._snap = TOUR_SNAP
        app.inbox.put(("loaded", adapters.DateModel(TOUR_SNAP), None, TOUR_SNAP, None))
        app.tick()
        assert app.controller.volume == 100

    def test_the_row_reads_the_seeded_level(self, tmp_path):
        app = self.seeded(tmp_path, {"VOLUME": 60})
        app.controller.speaker = "This box"
        facts = app.controller._menu_facts()
        assert "Headphone jack: 60" in str(facts)


class TestPickByArtist:
    def tape(self, artist, identifier):
        return types.SimpleNamespace(artist=artist, identifier=identifier)

    def test_a_pick_by_the_artist_index_gets_that_artists_best_tape(self):
        app = make_app(RecordingRenderer(), AppClock())
        tapes = [self.tape("GD", "gd-best"), self.tape("GD", "gd-second"), self.tape("JGB", "jgb-best"),
                 self.tape("JGB", "jgb-second")]
        assert app._pick("1977-12-17", 0, tapes).identifier == "gd-best"
        assert app._pick("1977-12-17", 1, tapes).identifier == "jgb-best"

    def test_a_one_artist_date_plays_its_first_tape(self):
        app = make_app(RecordingRenderer(), AppClock())
        tapes = [self.tape("GD", "best"), self.tape("GD", "other")]
        assert app._pick("1977-05-08", 0, tapes).identifier == "best"


class TestNoSonosVolumeCall:
    def test_the_controller_never_leaves_0_to_100_and_the_room_is_never_called(self, tmp_path):
        app, room, _ = jack_app(tmp_path, Room())
        rig = open_row(MenuRig().dial(volume=95), "VOLUME")
        for direction, steps in ((1, 3), (1, 1), (-1, 40), (-1, 1)):
            rig.turn("month", direction, steps=steps)
        levels = [c[1] for c in rig.commands() if c[0] == "volume"]
        assert levels and all(0 <= n <= 100 for n in levels)
        for n in levels:
            app._volume_want = n
            app.execute(("volume",))
        assert room.calls == []
