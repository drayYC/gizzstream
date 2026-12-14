"""Text helpers of the redesigned UI: one-line text, fitting, wrapping, chips and track titles.

Every function that measures or draws text passes it through `one_line` first. Pillow's raqm layout
raises on a line break, and archive titles can hold one.
"""
import re
import unicodedata

from timemachine.ui.theme import BLACK, DISPLAY, LABEL

SOURCES = {"sbd": "SOUNDBOARD", "aud": "AUDIENCE", "mtx": "MATRIX", "matrix": "MATRIX", "fm": "FM BROADCAST"}

# Line breaks and control characters: raqm refuses them, and the others draw as empty boxes.
_BREAK_CATEGORIES = frozenset(("Cc", "Zl", "Zp"))

# Every pattern below is anchored, bounded or checked without backtracking over a long run, so a very long
# title is handled in linear time. The audio extension is cut by hand for that reason.
_URL = re.compile(r"(?<!\w)(?:https?://|www\.)[^\s()\[\]{}<>]*", re.IGNORECASE)
_SPACES = re.compile(r"\s+")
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


def fit(d, t, f, w) -> str:
    """Truncate with an ellipsis to fit width w."""
    t = one_line(t)
    if d.textlength(t, font=f) <= w:
        return t
    while t and d.textlength(t + "…", font=f) > w:
        t = t[:-1]
    return t.rstrip(" ,>-") + "…"


def wrap(d, t, f, w, lines) -> list:
    """Word-wrap to at most `lines`; the last line truncates with an ellipsis."""
    out, cur, words = [], "", one_line(t).split()
    for i, x in enumerate(words):
        c = (cur + " " + x).strip()
        if d.textlength(c, font=f) <= w:
            cur = c
        else:
            if len(out) == lines - 1:
                cur = fit(d, cur + " " + " ".join(words[i:]), f, w)
                break
            out.append(cur)
            cur = x
    out.append(cur)
    return [fit(d, line, f, w) for line in out]


def shrink(d, t, sizes, w, face=DISPLAY):
    """First font in `sizes` whose text fits width w (the last one otherwise)."""
    t = one_line(t)
    for s in sizes:
        if d.textlength(t, font=face(s)) <= w:
            return face(s)
    return face(sizes[-1])


def label(d, xy, t, fill, anchor="la", backed=False) -> None:
    """Draw `t` in the label font; `backed` first blacks out a box behind it, from the top of the picture."""
    t = one_line(t)
    if backed:
        b = d.textbbox(xy, t, font=LABEL(), anchor=anchor)
        d.rectangle((b[0] - 5, 0, b[2] + 4, b[3] + 2), fill=BLACK)
    d.text(xy, t, font=LABEL(), fill=fill, anchor=anchor)


def chip(d, x, y, t, bg, fg=BLACK) -> int:
    """Draw a small filled tag at (x, y) and return the x where the next item starts."""
    t = one_line(t)
    w = int(d.textlength(t, font=LABEL()))
    d.rectangle((x, y + 1, x + w + 5, y + 12), fill=bg)
    d.text((x + 3, y), t, font=LABEL(), fill=fg)
    return x + w + 10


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


def _without_urls(t):
    t, removed = _URL.subn("", t)
    if not removed:
        return t
    t = _drop_empty_pairs(_SPACES.sub(" ", t))
    return _SPACES.sub(" ", t).strip(_EDGE)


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


def clean_track(title, n) -> str:
    """GZ-D-015: drop file-name noise and track numbering, name the nameless. n is the 1-based position in the show."""
    t = one_line(title)
    t = _without_urls(t)
    t = _without_extensions(t)
    # The prefix goes before the number rule, because a track number can follow it.
    capitalise = False
    m = _PREFIX.match(t)
    if m:
        t = t[m.end() :]
        capitalise = t == t.lower()
    m = _NUMBER.match(t)
    if m and (m.group(1) or m.group(2).startswith("0") or int(m.group(2)) == n):
        t = m.group(3).strip()
    if capitalise:
        t = t[:1].upper() + t[1:]
    return t if t and t.lower() not in _NAMELESS else f"Track {n}"


def tape_row(identifier) -> tuple:
    """Menu row for a tape: (source, rest of the identifier), e.g. ("SOUNDBOARD", "hicks.4982.sbeok.shnf")."""
    identifier = one_line(identifier)
    toks = identifier.split(".")
    src = next((SOURCES[t.lower()] for t in toks if t.lower() in SOURCES), "RECORDING")
    rest = ".".join(t for t in toks[1:] if t.lower() not in SOURCES)
    return src, rest or identifier
