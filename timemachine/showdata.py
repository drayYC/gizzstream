"""Pure show data rules: recording kind, ranking, star rounding, venue line and track titles.

Stdlib only and no knowledge of tapes, config or files: callers pass plain values, so the classic UI, the
gizz UI and Sonos share one rule set. Every regex is compiled once at module level and is anchored,
bounded, or checked without backtracking over a long run: archive text can be very long and is untrusted.
"""
import math
import re
import unicodedata
from collections import namedtuple

SBD, MATRIX, AUD, FM, WEBCAST, UNKNOWN = "sbd", "matrix", "aud", "fm", "webcast", "unknown"

KIND_NAMES = {
    SBD: "SOUNDBOARD",
    MATRIX: "MATRIX",
    AUD: "AUDIENCE",
    FM: "FM",
    WEBCAST: "WEBCAST",
    UNKNOWN: "RECORDING",
}
TIER = {SBD: 3, MATRIX: 3, FM: 2, AUD: 1, UNKNOWN: 1, WEBCAST: 0}

# A fixed prior worth two reviews of 3.5 stars: one lone 5-star review cannot win a date by itself.
PRIOR_WEIGHT = 2
PRIOR_STARS = 3.5
# A lower tier beats the top tier only with at least this many stars more and this many starred reviews.
OVERRIDE_STARS = 1.0
OVERRIDE_REVIEWS = 3
# Floats compared in `rank` are rounded to this many digits, so equal ratings reached by different sums
# (3.5 over n reviews vs unrated, rating + points) tie on every machine and in any input order.
RANK_DIGITS = 9

Facts = namedtuple(
    "Facts", "identifier kind avg_rating num_reviews num_favorites downloads lossless points playable"
)

# --- text ---------------------------------------------------------------------------------------------

# Line breaks and control characters: raqm refuses them, and the others draw as empty boxes.
_BREAK_CATEGORIES = frozenset(("Cc", "Zl", "Zp"))


def one_line(t) -> str:
    """The text with each run of line breaks and control characters made one space, and the ends trimmed."""
    if t is None:
        return ""
    t = str(t)
    if t.isascii() and t.isprintable():
        return t.strip()
    chars, in_run = [], False
    for c in t:
        if unicodedata.category(c) in _BREAK_CATEGORIES:
            if not in_run:
                chars.append(" ")
            in_run = True
        else:
            chars.append(c)
            in_run = False
    return "".join(chars).strip()


# --- kind ---------------------------------------------------------------------------------------------

_ID_SPLIT = re.compile(r"[.\-_]")
_WEBCAST_TOKENS = frozenset(("yt", "youtube", "webcast", "livestream"))
_WEBCAST_WORDS = re.compile(r"\b(?:youtube|webcast|livestream|live stream|stream rip|yt)\b")
# "sound board" before "board": the leftmost, longest reading wins.
_BOARD_WORDS = re.compile(r"\b(?:sbd|soundboard|sound board|board|iem|desk|multitrack)\b")
# Text just before a board word that says where the taper stood, not what was recorded.
_STOOD_BEFORE = re.compile(
    r"(?<![a-z])(?:behind|in front of|front of|near|at|beside|next to|close to|left of|right of)\s+(?:the\s+)?$"
)
_STOOD_LOOKBACK = 30
_AUD_WORDS = re.compile(r"\b(?:aud|daud|audience)\b")
# A microphone, or a maker of microphones. Not recorders: those only decide AUD when first in the chain.
_MIC_WORDS = re.compile(
    r"\b(?:mics?|microphones?|schoeps|neumann|akg|nevaton|nakamichi|sennheiser|dpa|rode|audio[- ]technica|"
    r"oktava|josephson|beyerdynamic|shure|church audio|sound professionals|"
    r"ca-?\d{2}|(?:ccm|cmc|mk|km|sp-?cmc)\s?\d+\w*|mc\d+)\b"
)
_RECORDER_WORDS = re.compile(r"\b(?:zoom|tascam|roland|sony|olympus|marantz|edirol|fostex)\b")
_TAPER_POSITIONS = re.compile(r"\b(?:fob|dfc|pas|taped from)\b")
_FM_WORDS = re.compile(r"\b(?:pre-?fm|fm|broadcast)\b")
_CHAIN_SPLIT = re.compile(r"[>+]")


def _board_in(s) -> bool:
    """True when `s` names a board that is the recording's source, not the taper's position."""
    for m in _BOARD_WORDS.finditer(s):
        if not _STOOD_BEFORE.search(s, max(0, m.start() - _STOOD_LOOKBACK), m.start()):
            return True
    return False


def classify(identifier, source="", stream_only=False) -> str:
    """The recording kind. Checks run in order and the first match wins.

    Identifier tokens split on . - _ . Only the board word `sbd` may sit inside a token (`ck950sbd`); the others
    (`aud`, `fm`, `matrix`...) must be a whole token, or `audio` would read as an audience tape. Words in the
    source text match on word boundaries, so `Audacity` is not `aud`.
    """
    toks = _ID_SPLIT.split(str(identifier or "").casefold())
    src = str(source or "").casefold()
    sbd_tok = any("sbd" in t for t in toks)
    if not _WEBCAST_TOKENS.isdisjoint(toks) or _WEBCAST_WORDS.search(src):
        return WEBCAST
    board = _board_in(src)
    mic = _MIC_WORDS.search(src) or _AUD_WORDS.search(src)
    if (board and mic) or (sbd_tok and not {"mtx", "matrix", "aud"}.isdisjoint(toks)):
        return MATRIX
    if board:
        return SBD
    if (
        mic
        or _TAPER_POSITIONS.search(src)
        or _RECORDER_WORDS.search(_CHAIN_SPLIT.split(src, 1)[0])
    ):
        return AUD
    if _FM_WORDS.search(src):
        return FM
    if sbd_tok:
        return SBD
    for word, kind in (("mtx", MATRIX), ("matrix", MATRIX), ("aud", AUD), ("fm", FM)):
        if word in toks:
            return kind
    return SBD if stream_only else UNKNOWN


# --- rank ---------------------------------------------------------------------------------------------


def starred(avg_rating, num_reviews) -> int:
    """Reviews that carry stars: archive.org gives an average of 0 when no review has any."""
    return max(0, int(num_reviews or 0)) if (avg_rating or 0) > 0 else 0


def weighted(f) -> float:
    """The tape's own rating pulled toward the fixed prior; unrated is the prior itself."""
    n = starred(f.avg_rating, f.num_reviews)
    return (n * (f.avg_rating if n else 0.0) + PRIOR_WEIGHT * PRIOR_STARS) / (n + PRIOR_WEIGHT)


def _r(x) -> float:
    return round(x, RANK_DIGITS)


def _key(f):
    """Best first when ascending: rating plus points, favourites, lossless, downloads, then identifier."""
    return (
        -_r(_r(weighted(f)) + f.points),
        -_r(math.log1p(max(0, f.num_favorites or 0))),
        not f.lossless,
        -_r(math.log1p(max(0, f.downloads or 0))),
        f.identifier,
    )


def rank(facts) -> list:
    """The facts best first. The same facts in any order give the same list.

    Unplayable go last in identifier order. A lower tier can pass the top tier only with the override.
    """
    items = sorted(facts, key=lambda f: f.identifier)
    live = [f for f in items if f.playable]
    dead = [f for f in items if not f.playable]
    top = [f for f in live if TIER[f.kind] == 3]
    lower = [f for f in live if TIER[f.kind] != 3]
    promoted = []
    if top:
        bar = _r(max(_r(weighted(f)) for f in top) + OVERRIDE_STARS)
        promoted = [
            f for f in lower if starred(f.avg_rating, f.num_reviews) >= OVERRIDE_REVIEWS and _r(weighted(f)) >= bar
        ]
        lower = [f for f in lower if f not in promoted]
    return (
        sorted(promoted, key=_key)
        + sorted(top, key=_key)
        + sorted(lower, key=lambda f: (-TIER[f.kind],) + _key(f))
        + dead
    )


def solo_score(f) -> float:
    """One tape's number, without its date: tier, rating, points. -1 when not playable."""
    if not f.playable:
        return -1
    return 10 * TIER[f.kind] + weighted(f) + f.points


def stars(avg_rating, num_reviews):
    """The average rounded to the nearest half star, 0 to 5; None when no review carries stars."""
    if not starred(avg_rating, num_reviews):
        return None
    return min(5.0, max(0.0, math.floor(avg_rating * 2 + 0.5) / 2))


# --- venue --------------------------------------------------------------------------------------------

_ZERO_WIDTH = frozenset("\u200b\u200c\u200d\u2060\ufeff")
_PLACE_URL = re.compile(r"(?:https?://|www\.)\S*", re.IGNORECASE)
_SPACES = re.compile(r"\s+")
_PLACE_EDGE = " ,;:|/\\-\u2013\u2014_"
_USA = re.compile(r",\s*(?:usa|u\.s\.a\.?)$", re.IGNORECASE)


def clean_place(text) -> str:
    """A venue or city as one tidy line; empty when it holds nothing but `-`, None or noise."""
    if text is None:
        return ""
    t = str(text)
    if not (t.isascii() and t.isprintable()):
        t = "".join(" " if unicodedata.category(c) == "Cc" else c for c in t if c not in _ZERO_WIDTH)
    t = _SPACES.sub(" ", _PLACE_URL.sub(" ", t))
    t = t.strip(_PLACE_EDGE).lstrip(".").strip(_PLACE_EDGE)
    for _ in range(2):
        t = _USA.sub("", t).rstrip(_PLACE_EDGE)
    return t


def _group_key(s) -> str:
    k = s.casefold()
    return k[4:] if k.startswith("the ") else k


def _most_common(values) -> str:
    """The most common cleaned text by case-folded key without a leading `the `; ties to the earliest."""
    count, first = {}, {}
    for i, v in enumerate(values):
        if v:
            k = _group_key(v)
            count[k] = count.get(k, 0) + 1
            first.setdefault(k, (i, v))
    if not count:
        return ""
    best = min(count, key=lambda k: (-count[k], first[k][0]))
    return first[best][1]


def _has_word(haystack, needle) -> bool:
    """Whole-word containment, case-folded. By hand: a pattern built from archive text is a backtracking risk."""
    h, n = haystack.casefold(), needle.casefold()
    if not n:
        return False
    start = h.find(n)
    while start != -1:
        end = start + len(n)
        if (start == 0 or not h[start - 1].isalnum()) and (end == len(h) or not h[end].isalnum()):
            return True
        start = h.find(n, start + 1)
    return False


def place(pairs) -> str:
    """The venue line of a date from (venue, city) pairs, best tape first: `Venue, City`.

    The city is left out when the venue already holds it whole, or holds its first comma part as a word.
    """
    cleaned = [(clean_place(v), clean_place(c)) for v, c in pairs]
    venue = _most_common([v for v, _ in cleaned])
    city = _most_common([c for _, c in cleaned])
    if city and venue and (_has_word(venue, city) or _has_word(venue, city.split(",", 1)[0].strip())):
        city = ""
    return ", ".join(p for p in (venue, city) if p)


# --- venue from an item title ---------------------------------------------------------------------------

_SQUARE_NOTE = re.compile(r"\[[^\[\]]*\]")
_ROUND_GROUP = re.compile(r"\([^()]*\)")
_CAMEL_BREAK = re.compile(r"(?<=[a-z])(?=[A-Z])")
_LETTER_RUN = re.compile(r"[^\W\d_]+")
# Every date pattern has bounded quantifiers and digit guards on both sides, so a long digit run costs one pass.
_DATE_YEAR_FIRST = re.compile(r"(?<!\d)(?:19|20)\d\d[-/.](?:\d{1,2}|xx)(?:[-/.](?:\d{1,2}|xx))?(?!\d)", re.IGNORECASE)
_DATE_SPACED = re.compile(r"(?<!\d)(?:19|20)\d\d \d\d \d\d(?!\d)")
_DATE_YEAR_LAST = re.compile(r"(?<!\d)\d{1,2}[-/.]\d{1,2}[-/.](?:\d{4}|\d{2})(?!\d)")
_DATE_COMPACT = re.compile(r"(?<!\d)(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])(?!\d)")
_APOSTROPHE_YEAR = re.compile(r"(?<![\w'\u2019])['\u2019]\d\d(?!\d)")
_BARE_YEAR = re.compile(r"(?<!\d)(?:19\d\d|20\d\d|2100)(?!\d)")
_DAY_SUFFIX = re.compile(r"(?:st|nd|rd|th)$", re.IGNORECASE)

_NOTE_WORDS = frozenset(("sbd", "aud", "matrix", "fm", "bit", "khz", "set", "disc", "source"))
_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
    "december",
)
_MONTH_SHORT = frozenset(("jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"))
_WEEKDAYS = frozenset(("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"))
_FUZZY_MONTH_MIN = 5  # shorter words sit within two edits of too many ordinary words
_FILLER = frozenset(("live", "at", "in", "from", "on", "@"))
_SESSION = frozenset(("session", "sessions"))
_THE = frozenset(("the", "thee"))
_TITLE_EDGE = "-\u2013\u2014:,|/@. "
_NO_VENUE = frozenset(("unknown venue", "unknown"))


def _is_recording_note(inner) -> bool:
    """A bracket body that describes the tape (source, format, remaster, date) and not a place."""
    for w in _LETTER_RUN.findall(inner.casefold()):
        if w.startswith("remaster") or w in _NOTE_WORDS or (w.endswith("s") and w[:-1] in _NOTE_WORDS):
            return True
    flat = " ".join(inner.split())
    return _strip_dates(flat) != flat


def _edits_within(a, b, limit) -> bool:
    """Whether the edit distance of two short words is at most `limit`; longer gaps in length fail at once."""
    if abs(len(a) - len(b)) > limit:
        return False
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        new = [i]
        for j, cb in enumerate(b, 1):
            new.append(min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (ca != cb)))
        row = new
    return row[-1] <= limit


def _core(token) -> str:
    return token.strip(_TITLE_EDGE + "()'\u2019").casefold()


def _is_month(token) -> bool:
    w = _core(token)
    if w in _MONTHS or w in _MONTH_SHORT:
        return True
    return len(w) >= _FUZZY_MONTH_MIN and w.isalpha() and any(
        len(m) >= _FUZZY_MONTH_MIN and _edits_within(w, m, 2) for m in _MONTHS
    )


def _is_day(token) -> bool:
    w = _DAY_SUFFIX.sub("", _core(token))
    return w.isdigit() and len(w) <= 2 and 1 <= int(w) <= 31


def _is_year(token) -> bool:
    w = _core(token)
    if not w.isdigit():
        return False
    if len(w) == 4:
        return 1900 <= int(w) <= 2100
    return len(w) == 2 and token.lstrip(_TITLE_EDGE)[:1] in ("'", "\u2019")


def _strip_dates(text) -> str:
    """The text without dates: numeric forms, month words with a day or year beside them, `'25`, bare years."""
    for pattern in (_DATE_YEAR_FIRST, _DATE_SPACED, _DATE_YEAR_LAST, _DATE_COMPACT):
        text = pattern.sub(" ", text)
    tokens = text.split()
    drop = [False] * len(tokens)
    months = {}  # the fuzzy match is the costly step, and a long text repeats its words
    for i, tok in enumerate(tokens):
        before = i > 0 and _is_day(tokens[i - 1])
        after = i + 1 < len(tokens) and (_is_day(tokens[i + 1]) or _is_year(tokens[i + 1]))
        if not (before or after or (i > 0 and _is_year(tokens[i - 1]))):
            continue
        if tok not in months:
            months[tok] = _is_month(tok)
        if not months[tok]:
            continue
        drop[i] = True
        if before:
            drop[i - 1] = True
        if i + 1 < len(tokens) and (_is_day(tokens[i + 1]) or _is_year(tokens[i + 1])):
            drop[i + 1] = True
            if _is_day(tokens[i + 1]) and i + 2 < len(tokens) and _is_year(tokens[i + 2]):
                drop[i + 2] = True
        first = i - 1 if before else i
        if first > 0 and _core(tokens[first - 1]) in _WEEKDAYS:
            drop[first - 1] = True
    text = " ".join(t for t, d in zip(tokens, drop) if not d)
    return " ".join(_BARE_YEAR.sub(" ", _APOSTROPHE_YEAR.sub(" ", text)).split())


def _name_key(token) -> str:
    return "".join(c for c in token.casefold().replace("&", "and") if c.isalnum())


def _drop_names(tokens, names) -> list:
    """The tokens without any run of whole words that spells one of `names`; a `The` or `Thee` before it goes too."""
    keys = set()
    for n in names:
        k = _name_key(n)
        if k:
            keys.add(k)
            if k.endswith("band") and len(k) > 4:
                keys.add(k[:-4])  # "Allman Brothers" for "Allman Brothers Band"
    ordered = sorted(keys, key=len, reverse=True)
    token_keys = [_name_key(t) for t in tokens]
    out, i = [], 0
    while i < len(tokens):
        end = 0
        for name in ordered:
            acc, j = "", i
            while j < len(tokens) and token_keys[j] and len(acc) < len(name) and name.startswith(acc):
                acc += token_keys[j]
                j += 1
            if acc == name:
                end = j
                break
        if end:
            if out and _core(out[-1]) in _THE:
                out.pop()
            i = end
        else:
            out.append(tokens[i])
            i += 1
    return out


def title_names(artist_id, name=None, performers=()) -> list:
    """The names an artist goes by in item titles: the id, the id split at its capitals, the list name, performers."""
    names = [artist_id, _CAMEL_BREAK.sub(" ", artist_id)]
    if name:
        names.append(name)
    return names + list(performers)


def title_place(title, names, iso_date, identifier) -> str:
    """The venue line an archive.org item title carries, else "".

    The title loses its bracketed notes, the artist `names`, dates in any common form and filler words (`Live at`,
    `on`), and `clean_place` tidies what is left. Round brackets stay unless they describe the recording, so
    `(Reading, PA)` is kept. A result that is empty, only digits, the `identifier` or `Unknown (Venue)` is no venue.
    """
    if not title:
        return ""
    text = " ".join(unicodedata.normalize("NFKC", str(title)).split())
    if text.casefold() == str(identifier).casefold() or (" " not in text and any(c.isdigit() for c in text)):
        return ""  # a file code or the identifier again, not a sentence that names a place
    text = _SQUARE_NOTE.sub(" ", text)
    text = _ROUND_GROUP.sub(lambda m: " " if _is_recording_note(m.group()[1:-1]) else m.group(), text)
    # A date written without separators is the tape's own: `20250912`, `250912`.
    own = set()
    if len(iso_date) == 10:
        own = {iso_date[:4] + iso_date[5:7] + iso_date[8:10], iso_date[2:4] + iso_date[5:7] + iso_date[8:10]}
    tokens = [t for t in _drop_names(text.split(), names) if _core(t) not in own and _core(t) not in _SESSION]
    tokens = _strip_dates(" ".join(tokens)).split()
    tokens = [t for i, t in enumerate(tokens) if i == 0 or t.strip(_TITLE_EDGE) or tokens[i - 1].strip(_TITLE_EDGE)]
    lo, hi = 0, len(tokens)
    while lo < hi and (_core(tokens[lo]) in _FILLER or not tokens[lo].strip(_TITLE_EDGE)):
        lo += 1
    while hi > lo and (_core(tokens[hi - 1]) in _FILLER or not tokens[hi - 1].strip(_TITLE_EDGE)):
        hi -= 1
    line = clean_place(" ".join(tokens[lo:hi]).strip(_TITLE_EDGE))
    if not any(c.isalpha() for c in line) or line.casefold() in (str(identifier).casefold(), *_NO_VENUE):
        return ""
    return line


# --- track titles -------------------------------------------------------------------------------------

_URL = re.compile(r"(?<!\w)(?:https?://|www\.)[^\s()\[\]{}<>]*", re.IGNORECASE)
_OPENERS = {")": "(", "]": "[", "}": "{"}
_EDGE = " -_,;:|"
_EXTENSIONS = (".mp3", ".flac", ".ogg", ".shn", ".wav")
# A file-name prefix: a name glued to a date, an optional disc token, a track token, then separators or the end.
# With separators in the date the name may hold digits; a date without separators needs a name of letters only.
_PREFIX = re.compile(
    r"""(?:
            [A-Za-z][A-Za-z0-9_&'-]*(?:[0-9]{4}|[0-9]{2})([-_.])[0-9]{2}\1[0-9]{2}
          | [A-Za-z]+(?:[0-9]{8}|[0-9]{6})
        )
        (?:[ds][0-9]{1,2})?t[0-9]{1,3}
        (?:[ .\-_)]+|$)""",
    re.IGNORECASE | re.VERBOSE,
)
_NUMBER = re.compile(r"^(?:(d\d+t\d+)|(\d{1,3}))[\s.\-_)]+(\S.*)$", re.IGNORECASE)
_NAMELESS = ("audio track", "track", "untitled")
# A title that is only a file code or an identifier: name, date, optional disc/track token, optional extension.
_BARE_CODE = re.compile(
    r"[a-z]{2,5}_*\d{2,4}[-.]\d{2}[-.]\d{2}(?:d\d+t\d+|s\d+t\d+|t\d+)?(?:\.(?:mp3|flac|ogg|shn|wav))?",
    re.IGNORECASE,
)
_TRACK_CODE = re.compile(r"(?:[ds]\d{1,2})?t\d{1,3}", re.IGNORECASE)
_DURATION = re.compile(r"[(\[]?\d{1,2}(?::\d{2}){1,2}[)\]]?")
_DASHES = frozenset(("-", "\u2013", "\u2014"))
_SOURCE_WORDS = frozenset(("sbd", "aud", "mtx", "matrix", "fm", "soundboard", "audience"))
_NOTE_SPLIT = re.compile(r"[\s,/+&>-]+")
_NOTE_LEAD = ("taper:", "source:", "recorded by")
# Groups with no nesting. Linear: the body class excludes every opener, so a scan never restarts inside one.
_GROUP = re.compile(r"\([^()\[\]]*\)|\[[^()\[\]]*\]")
_DOMAIN = re.compile(r"[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)+", re.IGNORECASE)
_TLDS = frozenset(("com", "org", "net", "edu", "gov", "info", "io", "us", "uk", "tv"))
_DOMAIN_MAX = 100


def _drop_empty_pairs(t):
    """Remove bracket pairs that hold nothing, nested ones too, in one pass. `t` has single spaces only."""
    out = []
    for c in t:
        opener = _OPENERS.get(c)
        if opener is not None:
            j = len(out) - 1 if out and out[-1] == " " else len(out)
            if j and out[j - 1] == opener:
                del out[j - 1 :]
                continue
        out.append(c)
    return "".join(out)


def _tidy(t):
    """Single spaces, no empty bracket pairs, no separators at the ends."""
    return _drop_empty_pairs(_SPACES.sub(" ", t)).strip(_EDGE) if t else t


def _without_urls(t):
    t, removed = _URL.subn("", t)
    return _tidy(t) if removed else t


def _is_note(group) -> bool:
    """A bracket group that is a taper or source note, a duration or a code, not part of the song's name."""
    body = group[1:-1].strip().casefold()
    if not body:
        return False
    if body.startswith(_NOTE_LEAD) or _DURATION.fullmatch(body) or _TRACK_CODE.fullmatch(body):
        return True
    return all(w in _SOURCE_WORDS for w in _NOTE_SPLIT.split(body) if w)


def _without_notes(t):
    t, removed = _GROUP.subn(lambda m: " " if _is_note(m.group()) else m.group(), t)
    return _tidy(t) if removed else t


def _without_extensions(t):
    """Cut every trailing audio extension. Done by hand: a repeated-group pattern backtracks badly on `.mp3.mp3...x`."""
    end = len(t)
    while True:
        for e in _EXTENSIONS:
            if t[max(end - len(e), 0) : end].lower() == e:
                end -= len(e)
                break
        else:
            break
    return t if end == len(t) else t[:end].strip(_EDGE)


def _is_website(word) -> bool:
    return (
        len(word) <= _DOMAIN_MAX
        and _DOMAIN.fullmatch(word) is not None
        and word.rsplit(".", 1)[1].lower() in _TLDS
    )


def _without_edge_codes(t):
    """Drop disc/track codes and durations at the front, and those, websites and ` - <source word>` at the end."""
    words = t.split(" ")
    lo, hi = 0, len(words)
    while hi - lo > 1 and (_TRACK_CODE.fullmatch(words[lo]) or _DURATION.fullmatch(words[lo])):
        lo += 1
    while hi - lo > 0:
        w = words[hi - 1]
        if _TRACK_CODE.fullmatch(w) or _DURATION.fullmatch(w) or w in _DASHES or _is_website(w):
            hi -= 1
        elif w.casefold() in _SOURCE_WORDS and hi - lo > 2 and words[hi - 2] in _DASHES:
            hi -= 2
        else:
            break
    return " ".join(words[lo:hi]).strip(_EDGE) if (lo, hi) != (0, len(words)) else t


def clean_track(title, n) -> str:
    """Drop file-name noise, numbering and notes from a track title; nameless ones become `Track n`.

    n is the 1-based position in the show. Bracketed parts that name the song (`(Part II)`) and segue marks
    (`>`, `->`) stay.
    """
    t = one_line(title)
    if _BARE_CODE.fullmatch(t):
        return f"Track {n}"
    t = _without_urls(t)
    t = _without_notes(t)
    t = _without_extensions(t)
    # The prefix goes before the number rule, because a track number can follow it.
    capitalise = False
    m = _PREFIX.match(t)
    if m:
        t = t[m.end() :]
        capitalise = t == t.lower()
    t = _without_edge_codes(t)
    m = _NUMBER.match(t)
    if m and (m.group(1) or m.group(2).startswith("0") or int(m.group(2)) == n):
        t = m.group(3).strip()
    t = _without_edge_codes(t)
    if capitalise:
        t = t[:1].upper() + t[1:]
    nameless = not t or t.lower() in _NAMELESS or _BARE_CODE.fullmatch(t) or not any(c.isalnum() for c in t)
    return f"Track {n}" if nameless else t
