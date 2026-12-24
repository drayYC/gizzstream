"""Type at 160x128: four cuts of two typefaces, set by cap height in panel pixels and drawn 8x, so letters sit where they belong."""

import functools
import math
import os
import re
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .core import blur, dim, FONTS, over, place, Shelf, shift, window

# ------------------------------------------------------------------ type
_fonts = Shelf(72)


def font(file, size):
    return _fonts.get((file, size), lambda: ImageFont.truetype(os.path.join(FONTS, file), size))


_probe = ImageDraw.Draw(Image.new("L", (4, 4)))


def tw(t, f, track=0):
    return _probe.textlength(t, font=f) + track * max(0, len(t) - 1)


# ------------------------------------------------------------------ letters the fonts have
HAVE = (
    {chr(c) for c in range(32, 127)}
    | {chr(c) for c in range(0xA1, 0x100) if c not in (0xAD, 0xAF)}
    | set("\u0152\u0153\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026")
)
SWAP = {
    "\u2192": ">",
    "\u21d2": ">",
    "\u00a0": " ",
    "\u2009": " ",
    "\u202f": " ",
    "\u3000": " ",
    "\u0142": "l",
    "\u0141": "L",
    "\u0111": "d",
    "\u0110": "D",
    "\u2212": "-",
    "\u2010": "-",
    "\u2011": "-",
    "\u2032": "'",
    "\u2033": '"',
    "\u201a": ",",
    "\u2116": "No.",
    "\u2122": "",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\t": " ",
    "\n": " ",
}


@functools.lru_cache(maxsize=4096)
def plain(t):
    """The text in letters that the fonts have. An accent they lack is dropped, a script they lack is left out: no empty boxes on the panel."""
    if all(c in HAVE for c in t):
        return t
    out = []
    for c in t:
        if c in HAVE:
            out.append(c)
        elif c in SWAP:
            out.append(SWAP[c])
        else:
            out += [x for x in unicodedata.normalize("NFKD", c) if x in HAVE]
    return re.sub(r"  +", " ", "".join(out)).strip()


# ------------------------------------------------------------------ evenly spaced type
class Face:
    """A typeface set by cap height in panel pixels. Drawn 8x and averaged down, so letters sit where they belong
    (Pillow's hinted text snaps every letter to a whole pixel and small words come out gappy)."""

    def __init__(self, file):
        self.file = file
        f = font(file, 1000)
        self.unit = -f.getbbox("H", anchor="ls")[1] / 1000
        self.masks, self.wide = Shelf(240), {}

    def big(self, cap, ss):
        return font(self.file, max(1, int(round(cap / self.unit * ss))))

    def width(self, t, cap, track=0.0):
        t = plain(t)
        key = ("w", t, cap)
        if key not in self.wide:
            if len(self.wide) > 4000:
                self.wide.clear()
            self.wide[key] = tw(t, self.big(cap, 8)) / 8
        w = self.wide.get(key)  # another thread may have cleared the table meanwhile
        return (tw(t, self.big(cap, 8)) / 8 if w is None else w) + track * max(0, len(t) - 1)

    def mask(self, t, cap, fx=0.0, track=0.0):
        """(mask, left, top): coverage of the line with its origin at (fx, 0) baseline."""
        t = plain(t)
        fx = round(fx * 4) / 4
        return self.masks.get((t, cap, fx, track), lambda: self._mask(t, cap, fx, track))

    def _mask(self, t, cap, fx, track):
        ss = 8 if cap < 22 else 4
        f = self.big(cap, ss)
        up, down = int(cap * 1.5) + 3, int(cap * 0.6) + 3
        w = int(self.width(t, cap, track)) + int(cap) + 6
        pad = 4
        im = Image.new("L", ((w + pad) * ss, (up + down) * ss), 0)
        d = ImageDraw.Draw(im)
        x = (pad + fx) * ss
        if track:
            for i, ch in enumerate(t):
                x1 = x + tw(t[: i + 1], f) - tw(ch, f) + track * ss * i
                d.text((x1, up * ss), ch, font=f, fill=255, anchor="ls")
        else:
            d.text((x, up * ss), t, font=f, fill=255, anchor="ls")
        m = np.asarray(im.resize((w + pad, up + down), Image.BOX), np.float32) / 255
        return m, -pad, -up


def line_mask(t, face, cap, x, y, anchor="l", track=0.0):
    """Full-field mask of a line of text, baseline y, x by anchor l, m or r."""
    if anchor != "l":
        w = face.width(t, cap, track)
        x -= w / 2 if anchor == "m" else w
    ix = math.floor(x)
    m, ox, oy = face.mask(t, cap, x - ix, track)
    return place(m, ix + ox, int(round(y)) + oy)


PROBE = None  # a list, while a check wants to know every line of text that is set


def line_box(t, face, cap, x, y, anchor="l", track=0.0):
    """A line of text as a small mask and the place of its top left corner."""
    if PROBE is not None:
        PROBE.append((t, face, cap, x, y, anchor, track))
    if anchor != "l":
        w = face.width(t, cap, track)
        x -= w / 2 if anchor == "m" else w
    ix = math.floor(x)
    m, ox, oy = face.mask(t, cap, x - ix, track)
    return m, ix + ox, int(round(y)) + oy


def lay(img, m, x0, y0, color, dark=0.0, soft=2.0, dy=1):
    """A small mask laid on img with a soft shadow under it. Only the pixels it can touch are worked out."""
    s, m = window(m, x0, y0, int(soft * 3) + abs(dy) + 1 if dark else 0)
    if s is None:
        return img
    if dark:
        sh = blur(np.clip(shift(m, 0, dy) * 1.4, 0, 1), soft)
        dim(img[s], 1 - np.clip(sh * dark * 1.5, 0, dark))
    over(img[s], color, m)
    return img


def put(img, t, face, cap, x, y, color, anchor="l", track=0.0, alpha=1.0, shadow=0.0, soft=2.0, dy=1):
    """Set a line of text on img; `shadow` darkens softly under it first."""
    if not t or alpha <= 0:
        return img
    m, x0, y0 = line_box(t, face, cap, x, y, anchor, track)
    s, m = window(m, x0, y0, int(soft * 3) + abs(dy) + 1 if shadow else 0)
    if s is None:
        return img
    if shadow:
        sh = blur(np.clip(shift(m, 0, dy) * 1.4, 0, 1), soft)
        dim(img[s], 1 - np.clip(sh * shadow * 1.5, 0, shadow) * alpha)
    over(img[s], color, m * alpha)
    return img


def fit_to(t, face, cap, w, track=0.0):
    if face.width(t, cap, track) <= w:
        return t
    while t and face.width(t + "…", cap, track) > w:
        t = t[:-1]
    return t.rstrip(" ,>-/") + "…"


def flow_lines(t, face, cap, w, n):
    """Wrap to at most n even lines. (lines, whole): whole is False when something had to be cut."""
    words, out, cur = t.split(), [], ""
    for i, x in enumerate(words):
        c = (cur + " " + x).strip()
        if not cur or face.width(c, cap) <= w:
            cur = c
        elif len(out) == n - 1:
            return out + [fit_to(cur + " " + " ".join(words[i:]), face, cap, w)], False
        else:
            out.append(cur)
            cur = x
    out.append(cur)
    whole = all(face.width(s, cap) <= w for s in out)
    out = [fit_to(s, face, cap, w) for s in out]
    if whole and len(out) == 2:
        best = min((max(face.width(" ".join(words[:k]), cap), face.width(" ".join(words[k:]), cap)), k) for k in range(1, len(words)))
        if best[0] <= w:
            out = [" ".join(words[: best[1]]), " ".join(words[best[1] :])]
    return out, whole


def best_fit(t, face, caps, w, n=2):
    """The largest cap height at which t fits whole in n lines: (cap, lines)."""
    for c in caps:
        lines, whole = flow_lines(t, face, c, w, n)
        if whole:
            return c, lines
    return caps[-1], flow_lines(t, face, caps[-1], w, n)[0]


CUT = Face("PaperMoonCut-Black.ttf")
SONG = Face("PaperMoonCut-Regular.ttf")
TEXT = Face("SofiaSansCondensed-Bold.ttf")
BOLD = Face("SofiaSansCondensed-850.ttf")
AMBER = (255, 190, 40)
INK = np.asarray((255, 243, 222), np.float32)
MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
