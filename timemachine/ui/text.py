"""Text helpers of the redesigned UI: one-line text, fitting, wrapping, chips and track titles.

Every function that measures or draws text passes it through `one_line` first. Pillow's raqm layout
raises on a line break, and archive titles can hold one.
"""
from timemachine.showdata import KIND_NAMES, classify, clean_track, one_line  # noqa: F401 (clean_track is re-exported)
from timemachine.ui.theme import BLACK, DISPLAY, LABEL

# Identifier tokens that name the source: `tape_row` leaves them out of the text after the kind.
_SOURCE_TOKENS = frozenset(("sbd", "aud", "mtx", "matrix", "fm"))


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


def tape_row(identifier, kind=None) -> tuple:
    """Menu row for a tape: (kind name, rest of the identifier), e.g. ("SOUNDBOARD", "hicks.4982.sbeok.shnf").

    `kind` is the tape's kind from the archive; without it the kind is read from the identifier alone.
    """
    identifier = one_line(identifier)
    toks = identifier.split(".")
    rest = ".".join(t for t in toks[1:] if t.lower() not in _SOURCE_TOKENS)
    return KIND_NAMES[kind or classify(identifier)], rest or identifier
