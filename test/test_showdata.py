"""showdata: kind, ranking, stars, venue line and track titles. Pure: no tape, file, config or network."""
import ast
import json
import random
import time
from pathlib import Path

import pytest

from timemachine import showdata as sd

SOURCE = Path(sd.__file__)
TITLES = json.loads((Path(__file__).parent / "fixtures" / "best_tape" / "titles.json").read_text(encoding="utf-8"))


def timed(fn, *args):
    started = time.perf_counter()
    fn(*args)
    return time.perf_counter() - started


# --- the module's own rules ---------------------------------------------------------------------------


def test_imports__only_the_allowed_stdlib_modules():
    imported = set()
    for node in ast.walk(ast.parse(SOURCE.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported == {"math", "re", "unicodedata", "collections"}


def test_regexes__every_pattern_is_compiled_once_at_module_level():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    top_level = {id(n) for stmt in tree.body for n in ast.walk(stmt) if not isinstance(stmt, ast.FunctionDef)}
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "re"
    ]
    assert calls and all(c.func.attr == "compile" and id(c) in top_level for c in calls)


# --- classify -----------------------------------------------------------------------------------------

BOARD_AND_MIC = "SBD / CCM4(U) > 744T"
# (identifier, source, expected kind): the archive.org records the picker was built against.
TABLE = [
    ("kg2022-10-10", "SBD > WAV", sd.SBD),
    ("kglw2022-10-10.bootlegger", "", sd.UNKNOWN),
    ("kglw2022-10-02", "", sd.UNKNOWN),
    (
        "kglw2022-10-02.MC59",
        "Nevaton MC59/W > Sound Devices MixPre-6 II (32/96) (behind soundboard, center, PAS)",
        sd.AUD,
    ),
    ("kglw2022-10-02.R07", "Roland R07", sd.AUD),
    (
        "kglw2022-10-02.schoeps",
        '"Probably Schoeps in a hat down front" - Unknown audience recording > 24/48 WAV by Anonymous',
        sd.AUD,
    ),
    ("kglw2022-10-04.aud.flac24", "Zoom H4n Pro > SanDisk Extreme Plus 32GB SDHC", sd.AUD),
    ("kglw2022-10-05", "2x IEM (in ear monitor) > A10", sd.SBD),
    ("20240413_20240413_1941", "FOB > Taped from in front of the soundboard, about 10 feet high", sd.AUD),
    ("kglw2015-06-19", BOARD_AND_MIC, sd.MATRIX),
    (
        "kglw2015-09-12.sbd-mk41v.flac1644",
        "Schoeps MK41V (LOC, PAS)>KCY>Z-PFA + Soundboard (engineer: Jack)>>Roland R-26>2x24bit/48kHz WAV",
        sd.MATRIX,
    ),
    (
        "kglw2014-10-13.multitrack.flac",
        "Multitrack Soundboard (engineered and recorded by Devin Foley) > Devin mix Wav files + Room mic wav files",
        sd.MATRIX,
    ),
    ("kglw2016-05-06.ck950sbd.matrix.tds.flac24", "SDHC> Macbook Air>Audacity>Fission", sd.MATRIX),
    ("kglw2024-08-23.dank_202408", "Neumann km184 + zoom shotgun matrix 24/48", sd.AUD),
    (
        "kglw2024-08-28.mtx.flac16",
        "Schoeps mk4/mk8 > vms02ib > mp6 & Schoeps mk21 > kc5 > cmc6 > m248 > mp6",
        sd.AUD,
    ),
    ("kglw2024-08-28", "DAUD > FOB", sd.AUD),
    (
        "kglw2024-08-23.mysteryjackofficial",
        "AUD- Source: Chopped/Modded Nakamichi CM700 microphones>mini XLR>...>Tascam DR40X",
        sd.AUD,
    ),
    ("kglw2024-09-01.SBD", "SBD", sd.SBD),
    ("kglw2024-09-01.ToraTapesMX", "AUD+SBD > WAV", sd.MATRIX),
    ("kglw2024-09-01.ToraTapesAUD", "AUD > WAV", sd.AUD),
    ("kglw2024-08-30.bandcampbootlegger", "SBD", sd.SBD),
    ("kglw2024-08-30.YT", "SBD", sd.WEBCAST),
    ("kglw2016-05-23", "AUD > Schoeps CCM4s > Tinybox > Sony PCM-M10 > WAVE (16/48) > Audacity", sd.AUD),
    ("kglw2016-05-23.ccm4.flac16", "Schoeps CCM4s > Tinybox > Sony PCM-M10 > WAVE (16/48)", sd.AUD),
]


@pytest.mark.parametrize("identifier, source, kind", TABLE, ids=[row[0] for row in TABLE])
def test_classify__the_archive_table(identifier, source, kind):
    assert sd.classify(identifier, source) == kind


def test_classify__a_stream_only_item_is_a_soundboard():
    assert sd.classify("gd1977-05-08.sbd.hicks.4982.sbeok.shnf", "", stream_only=True) == sd.SBD
    assert sd.classify("gd1977-05-08.hicks", "", stream_only=True) == sd.SBD
    assert sd.classify("gd1977-05-08.hicks", "") == sd.UNKNOWN


@pytest.mark.parametrize(
    "identifier, source, kind",
    [
        # Where the taper stood is not a board, whatever the words before it.
        ("x", "Taped behind the board", sd.UNKNOWN),
        ("x", "FOB, behind the board", sd.AUD),
        ("x", "in front of the soundboard, row 3", sd.UNKNOWN),
        ("x", "Neumann km184 near the board", sd.AUD),
        ("x", "SDHC > Audacity", sd.UNKNOWN),
        ("x", "Audacity", sd.UNKNOWN),
        ("x", "Audacity 2.4 > AUD", sd.AUD),
        ("x.matrix.flac", "Schoeps mk4 + AKG 414", sd.AUD),
        ("x.audio.flac", "", sd.UNKNOWN),
        ("x.ck950sbd.flac", "", sd.SBD),
        ("x.sbd.flac", "", sd.SBD),
        ("x.aud.flac", "", sd.AUD),
        ("x.fm.flac", "", sd.FM),
        ("x.mtx.flac", "", sd.MATRIX),
        ("x.fmt.flac", "", sd.UNKNOWN),
        ("x.flac", "FM broadcast", sd.FM),
        ("x.flac", "Pre-FM > cassette", sd.FM),
        ("x.flac", "Webcast of the FM broadcast", sd.WEBCAST),
        ("x.youtube.flac", "SBD", sd.WEBCAST),
        ("x.flac", "stream rip", sd.WEBCAST),
        ("x.flac", "Board feed", sd.SBD),
        ("x.flac", "Keyboard", sd.UNKNOWN),
        ("X.SBD.AUD", "", sd.MATRIX),
        ("x", None, sd.UNKNOWN),
        (None, None, sd.UNKNOWN),
    ],
)
def test_classify__edge_rows(identifier, source, kind):
    assert sd.classify(identifier, source) == kind


# --- rank ---------------------------------------------------------------------------------------------


def fact(identifier, kind=sd.AUD, avg=0.0, reviews=0, fav=0, dl=0, lossless=False, points=0.0, playable=True):
    return sd.Facts(identifier, kind, avg, reviews, fav, dl, lossless, points, playable)


def order(facts):
    return [f.identifier for f in sd.rank(facts)]


def test_weighted__a_fixed_prior_of_two_reviews_at_3_and_a_half():
    assert sd.weighted(fact("a")) == 3.5
    assert sd.weighted(fact("a", avg=4.0, reviews=4)) == pytest.approx(23 / 6)
    assert sd.weighted(fact("a", avg=5.0, reviews=1)) == pytest.approx(4.0)
    # A zero average is "no stars", however many reviews: it must not pull the tape down to 0.
    assert sd.weighted(fact("a", avg=0.0, reviews=50)) == 3.5
    assert sd.starred(0, 50) == 0
    assert sd.starred(4.0, 7) == 7
    assert sd.starred(None, None) == 0


def test_rank__a_tape_rating_does_not_depend_on_the_other_tapes_of_the_date():
    lone = fact("a", avg=4.0, reviews=4)
    sd.rank([lone, fact("b", avg=1.0, reviews=9), fact("c", avg=5.0, reviews=9)])
    assert sd.weighted(lone) == pytest.approx(23 / 6)


def test_rank__tiers_then_rating():
    tapes = [
        fact("web", sd.WEBCAST, 5.0, 9),
        fact("aud", sd.AUD, 3.0, 2),
        fact("fm", sd.FM),
        fact("mtx", sd.MATRIX),
        fact("sbd", sd.SBD, 4.0, 4),
    ]
    assert order(tapes) == ["sbd", "mtx", "fm", "aud", "web"]


def test_rank__unknown_and_audience_share_a_tier():
    assert order([fact("b", sd.UNKNOWN, 4.0, 2), fact("a", sd.AUD, 3.0, 2)]) == ["b", "a"]


@pytest.mark.parametrize(
    "lower, promoted",
    [
        pytest.param((5.0, 4), True, id="exactly-1.0-and-4-reviews"),
        pytest.param((5.0, 3), False, id="4.4-is-under-the-bar"),
        pytest.param((4.51, 100), False, id="0.99-over"),
    ],
)
def test_rank__override_against_an_unrated_top_tape(lower, promoted):
    tapes = [fact("a-sbd", sd.SBD), fact("b-aud", sd.AUD, *lower)]
    assert order(tapes) == (["b-aud", "a-sbd"] if promoted else ["a-sbd", "b-aud"])


def test_rank__override_needs_three_starred_reviews_even_with_a_big_gap():
    top = fact("a-sbd", sd.SBD, 1.0, 10)  # weighted 17/12: the bar is 2.42
    assert order([top, fact("b-aud", sd.AUD, 5.0, 2)]) == ["a-sbd", "b-aud"]  # 4.25 but 2 reviews
    assert order([top, fact("b-aud", sd.AUD, 5.0, 3)]) == ["b-aud", "a-sbd"]  # 4.4 and 3 reviews


def test_rank__override_at_exactly_one_star_with_a_rated_top_tape():
    top = fact("a-sbd", sd.SBD, 4.0, 2)  # weighted 3.75
    assert order([top, fact("b-aud", sd.AUD, 5.0, 10)]) == ["b-aud", "a-sbd"]  # 57/12 = 4.75
    assert order([top, fact("b-aud", sd.AUD, 5.0, 9)]) == ["a-sbd", "b-aud"]  # 52/11 = 4.727


def test_rank__a_lower_tier_never_overrides_a_lower_tier():
    # FM > AUD stays strict: the override is only against the top tier.
    assert order([fact("a-fm", sd.FM), fact("b-aud", sd.AUD, 5.0, 40)]) == ["a-fm", "b-aud"]


def test_rank__a_promoted_tape_goes_before_the_top_tier_and_the_rest_keep_their_order():
    tapes = [fact("t", sd.SBD), fact("u", sd.AUD, 5.0, 40), fact("v", sd.FM, 5.0, 40), fact("w", sd.WEBCAST)]
    assert order(tapes) == ["u", "v", "t", "w"]


def test_rank__equal_tapes_tie_by_identifier_in_any_input_order():
    tapes = [fact(i, sd.SBD, 4.0, 3) for i in ("c", "a", "d", "b")]
    for seed in range(10):
        random.Random(seed).shuffle(tapes)
        assert order(tapes) == ["a", "b", "c", "d"]


def test_rank__unplayable_go_last_in_identifier_order_whatever_their_rating():
    tapes = [fact("z", sd.SBD, 5.0, 9, playable=False), fact("y", sd.SBD, playable=False), fact("m", sd.WEBCAST)]
    assert order(tapes) == ["m", "y", "z"]


def test_rank__inside_a_tier_favourites_then_lossless_then_downloads_on_equal_rating():
    tapes = [
        fact("dl", dl=5000),
        fact("lossless", lossless=True, dl=10),
        fact("fav", fav=3, dl=1),
        fact("plain", dl=10),
    ]
    assert order(tapes) == ["fav", "lossless", "dl", "plain"]


def test_rank__rating_beats_favourites_and_points_count_inside_the_tier():
    assert order([fact("b", fav=90, dl=90), fact("a", avg=5.0, reviews=3)]) == ["a", "b"]
    assert order([fact("b", avg=4.0, reviews=4, points=1.0), fact("a", avg=4.0, reviews=4)]) == ["b", "a"]


def test_rank__equal_ratings_reached_by_different_sums_are_one_tie():
    # 3.5 over three reviews weighs exactly like an unrated tape; 4.1 over two like each other.
    tapes = [
        fact("e", avg=3.5, reviews=3),
        fact("a", avg=3.5, reviews=3),
        fact("c"),
        fact("b", avg=3.5, reviews=3),
        fact("d"),
        fact("g", avg=4.1, reviews=2),
        fact("f", avg=4.1, reviews=2),
    ]
    expected = ["f", "g", "a", "b", "c", "d", "e"]
    for seed in range(50):
        random.Random(seed).shuffle(tapes)
        assert order(tapes) == expected


def test_rank__a_pinned_dates_picks():
    pool = [
        fact("kg2022-10-10", sd.SBD),
        fact("kglw2022-10-10.bootlegger", sd.UNKNOWN, 3.5, 2),
    ]
    assert order(pool)[0] == "kg2022-10-10"
    pool = [fact("tape.ccm4", sd.AUD, 4.0, 4), fact("tape", sd.AUD)]
    assert order(pool) == ["tape.ccm4", "tape"]


def test_solo_score():
    assert sd.solo_score(fact("a", sd.SBD)) == 33.5
    assert sd.solo_score(fact("a", sd.WEBCAST, 4.0, 4, points=1.0)) == pytest.approx(23 / 6 + 1)
    assert sd.solo_score(fact("a", sd.SBD, playable=False)) == -1


def test_rank__twenty_thousand_tapes_classify_and_rank_quickly():
    rng = random.Random(20)
    sources = ["", "SBD", "AUD > WAV", "Schoeps CCM4s > Zoom", "SBD + AUD", "FM broadcast", "behind the board"]
    dates = []
    while sum(map(len, dates)) < 20_000:
        n = rng.randint(1, 10)
        dates.append(
            [
                (f"kglw{len(dates)}.{rng.choice(['a', 'sbd', 'aud', 'mtx', 'x'])}{i}", rng.choice(sources))
                for i in range(n)
            ]
        )

    def run():
        for date in dates:
            sd.rank(
                [
                    fact(
                        ident,
                        sd.classify(ident, src),
                        rng.choice([0, 3.5, 4.5, 5]),
                        rng.randint(0, 9),
                        rng.randint(0, 5),
                    )
                    for ident, src in date
                ]
            )

    # A loose bound: this is a few hundred ms on the Mac; the slack is for a loaded machine.
    assert min(timed(run) for _ in range(3)) < 2.0


# --- stars --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "avg, reviews, expected",
    [
        (4.67, 4, 4.5),
        (4.75, 2, 5.0),
        (4.74, 2, 4.5),
        (3.5, 1, 3.5),
        (5.0, 9, 5.0),
        (7.0, 1, 5.0),
        (0.2, 3, 0.0),
        (0.0, 9, None),
        (4.0, 0, None),
        (None, None, None),
    ],
)
def test_stars(avg, reviews, expected):
    assert sd.stars(avg, reviews) == expected


# --- venue --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "pairs, expected",
    [
        pytest.param(
            [("ExploreAsheville\u200b.\u200bcom Arena", "Asheville, NC")],
            "ExploreAsheville.com Arena, Asheville, NC",
            id="zero-width-and-a-city-that-is-not-a-whole-word",
        ),
        pytest.param(
            [("Brown's Island - Richmond, VA", "Brown's Island - Richmond, VA")],
            "Brown's Island - Richmond, VA",
            id="same-text-in-both",
        ),
        pytest.param(
            [("Great Stage Park, Manchester, TN, USA", "Manchester, TN, Bonnaroo 2015")],
            "Great Stage Park, Manchester, TN",
            id="trailing-usa-and-festival-text",
        ),
        pytest.param(
            [("HI-FI Indy, Indianapolis, IN, USA", "Indianapolis, Indiana, USA")],
            "HI-FI Indy, Indianapolis, IN",
            id="city-is-in-the-venue",
        ),
        pytest.param(
            [
                ("William Randolph Hearst Greek Theatre", "-"),
                ("The William Randolph Hearst Greek Theatre", "Berkeley, CA"),
                ("Greek Theater", "Berkeley, CA"),
            ],
            "William Randolph Hearst Greek Theatre, Berkeley, CA",
            id="the-most-common-venue",
        ),
        pytest.param([("Red Rocks", "-")], "Red Rocks", id="venue-alone"),
        pytest.param([("", "Denver, CO")], "Denver, CO", id="city-alone"),
        pytest.param([("-", None), (None, "")], "", id="nothing-known"),
        pytest.param([], "", id="no-tapes"),
        pytest.param([("A Hall", "X"), ("B Hall", "X")], "A Hall, X", id="tie-goes-to-the-best-tape"),
        pytest.param([("A Hall", "X"), ("B Hall", "Y"), ("b hall", "Y")], "B Hall, Y", id="count-ignores-case"),
    ],
)
def test_place(pairs, expected):
    assert sd.place(pairs) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        (None, ""),
        ("-", ""),
        ("  Red \t Rocks \n", "Red Rocks"),
        ("Red Rocks http://x.org/a?b=1", "Red Rocks"),
        ("www.example.com The Fillmore", "The Fillmore"),
        ("Fillmore, ,;", "Fillmore"),
        ("Denver, CO, USA", "Denver, CO"),
        ("Denver, CO, U.S.A.", "Denver, CO"),
        ("Denver, CO, USA, USA", "Denver, CO"),
        ("a\u200bb\u2060c\ufeffd\u200c", "abcd"),
        ("ExploreAsheville.com Arena", "ExploreAsheville.com Arena"),
        (42, "42"),
    ],
)
def test_clean_place(text, expected):
    assert sd.clean_place(text) == expected


def test_place__never_shows_none():
    assert "None" not in sd.place([(None, None), (None, "-")])


# --- clean_track --------------------------------------------------------------------------------------

# Titles taken from titles.json; the test below proves each is in it.
FROM_FIXTURE = [
    ("01 - Intro.flac", 1, "Intro"),
    ("18_Iron Lung.flac", 18, "Iron Lung"),
    ("34 - Float Along - Fill Your Lungs.flac", 34, "Float Along - Fill Your Lungs"),
    ("Mr. Beat->", 4, "Mr. Beat->"),
    ("Her And I (Slow Jam 2)", 3, "Her And I (Slow Jam 2)"),
    ("O.N.E. >", 5, "O.N.E. >"),
    ("Gaia (Live at Red Rocks '23)", 1, "Gaia (Live at Red Rocks '23)"),
    ("Dear Mr. Fantasy ->", 2, "Dear Mr. Fantasy ->"),
    ("U.S. Blues", 6, "U.S. Blues"),
]
PAIRS = [
    ("gd1977-05-08.mp3", 3, "Track 3"),
    ("kglw2022-10-02d1t03", 3, "Track 3"),
    ("gd1977-05-08d1t02.flac", 3, "Track 3"),
    ("Rattlesnake (sbd)", 2, "Rattlesnake"),
    ("[aud] Robot Stop", 2, "Robot Stop"),
    ("Gamma Knife - AUD", 2, "Gamma Knife"),
    ("Gamma Knife - Soundboard", 2, "Gamma Knife"),
    ("Hot Water [04:32]", 2, "Hot Water"),
    ("Hot Water (1:02:03)", 2, "Hot Water"),
    ("04:32 Hot Water", 2, "Hot Water"),
    ("Hot Water d1t03", 2, "Hot Water"),
    ("t05 Hot Water", 2, "Hot Water"),
    ("s2t04 Hot Water", 2, "Hot Water"),
    ("Rattlesnake (taper: Bob Smith)", 2, "Rattlesnake"),
    ("Rattlesnake [source: Zoom H4n]", 2, "Rattlesnake"),
    ("Rattlesnake (recorded by Jo)", 2, "Rattlesnake"),
    ("Rattlesnake (SBD/AUD matrix)", 2, "Rattlesnake"),
    ("Iron Lung www.example.com", 2, "Iron Lung"),
    ("Iron Lung example.com", 2, "Iron Lung"),
    ("Iron Lung (sbd) [04:32] d1t03.flac", 2, "Iron Lung"),
    ("(sbd)", 4, "Track 4"),
    ("example.com", 4, "Track 4"),
    ("kglw2022-10-02d1t03 [04:32]", 4, "Track 4"),
    ("Dark Star (Part II)", 2, "Dark Star (Part II)"),
    ("Sugar Magnolia (reprise)", 2, "Sugar Magnolia (reprise)"),
    ("Scarlet Begonias > Fire on the Mountain", 2, "Scarlet Begonias > Fire on the Mountain"),
    ("Scarlet Begonias ->", 2, "Scarlet Begonias ->"),
    ("Sugaree (encore)", 2, "Sugaree (encore)"),
    ("Live 1977-05-08", 2, "Live 1977-05-08"),
    ("Blues in 3.5", 2, "Blues in 3.5"),
    ("Awww.yeah", 2, "Awww.yeah"),
]


@pytest.mark.parametrize("title, n, expected", FROM_FIXTURE + PAIRS)
def test_clean_track__pinned_pairs(title, n, expected):
    assert sd.clean_track(title, n) == expected


def test_clean_track__enough_pinned_pairs_and_the_fixture_ones_are_real():
    assert len(FROM_FIXTURE) + len(PAIRS) >= 20
    real = {t for titles in TITLES.values() for t in titles}
    assert [t for t, _, _ in FROM_FIXTURE if t not in real] == []


def test_clean_track__fixture_holds_enough_tapes():
    assert len(TITLES) >= 40
    assert sum(i.startswith("gd") for i in TITLES) >= 10


def test_clean_track__nothing_in_titles_json_comes_out_unclean():
    bad = {}
    for identifier, titles in TITLES.items():
        for n, title in enumerate(titles, 1):
            out = sd.clean_track(title, n)
            if (
                not out.strip()
                or "http" in out.lower()
                or "www." in out.lower()
                or out.lower().endswith((".mp3", ".flac", ".ogg", ".shn", ".wav"))
                or sd._BARE_CODE.fullmatch(out)
            ):
                bad[(identifier, title)] = out
    assert bad == {}


def test_clean_track__a_bare_file_code_is_not_a_title_but_a_number_stays():
    assert sd.clean_track("03.mp3", 7) == "03"
    assert sd.clean_track("12 Foo", 12) == "Foo"
    assert sd.clean_track("12 Foo", 13) == "12 Foo"


def test_one_line():
    assert sd.one_line(None) == ""
    assert sd.one_line("  a\r\n\tb ") == "a b"
    assert sd.one_line("plain") == "plain"


# --- time bound ---------------------------------------------------------------------------------------


def run_of(unit, head="", tail=""):
    """`head`, then `unit` repeated, then `tail`: always exactly 50,000 characters."""
    size = 50_000 - len(head) - len(tail)
    return head + (unit * (size // len(unit) + 1))[:size] + tail


# Shapes that make a careless pattern backtrack: long runs, many tokens, nesting, and runs that almost match.
ADVERSARIAL = {
    "letters": run_of("a"),
    "digits": run_of("1"),
    "hyphens": run_of("-"),
    "spaces": run_of(" "),
    "open-round": run_of("("),
    "open-square": run_of("["),
    "close-round": run_of(")"),
    "round-pairs": run_of("()"),
    "letter-then-hyphens": run_of("-", head="x"),
    "digit-then-separators": run_of(" -", head="1"),
    "words": run_of("ab "),
    "numbered-words": run_of("12 "),
    "zero-words": run_of("0 "),
    "hyphen-words": run_of("a-"),
    "dotted-digits": run_of("1."),
    "dotted-words": run_of("a.b."),
    "repeated-www": run_of("www."),
    "repeated-http": run_of("http://"),
    "repeated-mp3": run_of(".mp3"),
    "repeated-mp3-then-letter": run_of(".mp3", tail="x"),
    "mixed-extensions": run_of(".flac.WAV.ogg.Shn.mp3"),
    "brackets-and-url": run_of("(http://x)"),
    "notes": run_of("(sbd) "),
    "open-then-note": run_of("(", tail="sbd)"),
    "durations": run_of("[04:32] "),
    "codes": run_of("d1t1 "),
    "dash-source": run_of("- aud "),
    "board-words": run_of("board "),
    "stood-before": run_of("behind the "),
    "mic-words": run_of("mic"),
    "prefix-repeated": run_of("gd1977-05-08t01 "),
    "breaks": run_of("a\r\n"),
    "zero-width": run_of("\u200b"),
    "domain": run_of("a.", tail="com"),
    # every word distinct and each next to a day token, so no repeat can be cached or skipped
    "unique-words-by-days": ("".join(f"w{i:05d} {i % 28 + 1} " for i in range(9_000)))[:50_000],
}


@pytest.mark.parametrize(
    "fn",
    [
        lambda t: sd.clean_track(t, 7),
        sd.clean_place,
        sd.classify,
        lambda t: sd.classify("x", t),
        lambda t: sd.title_place(t, ("Osees", "Allman Brothers Band", "Gov't Mule"), "2013-02-16", "abc"),
    ],
    ids=["clean_track", "clean_place", "classify-identifier", "classify-source", "title_place"],
)
def test_adversarial_text__each_set_finishes_in_a_second(fn):
    assert all(len(text) == 50_000 for text in ADVERSARIAL.values())

    def run():
        for text in ADVERSARIAL.values():
            assert isinstance(fn(text), str)

    assert min(timed(run) for _ in range(3)) < 1.0  # best of three: one stall on a loaded machine is not a regex blow-up
