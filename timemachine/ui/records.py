"""Record art: the cached 200x200 still of a show, and the round record drawn from it.

A record is the art cut to a disc, with a sheen that stays put while the art turns, and an optional label.
"""
import math

import numpy as np
from PIL import Image

from timemachine.ui import scenes, theme, viz

REC_C = (136, 34)  # center of the record on Playing
REC_R = 50  # its radius

_art = {}


def art(collection, date=(0, 0, 0), palette=None, scene=None):
    """Record art: a 200x200 still of a scene.

    A show uses its home scene (viz.show_scenes) and its era's colors (theme.show_colors). A band on its own, with
    no date, uses the first scene of the band's list that can be a home, in the band's colors. The result is cached
    by (collection, date, scene), which also fixes the era colors; the palette is not part of the key: asking again
    with another palette returns the first picture. Call clear_art() to start afresh.
    """
    key = (collection, tuple(date), scene)
    if key not in _art:
        if scene is None:
            if any(date):
                scene = viz.show_scenes(collection, date)[0]
            else:
                names = scenes.band_scenes(collection)
                scene = next((n for n in names if n not in scenes.NOT_HOME), names[0])
        _art[key] = viz.texture(scene, collection, date, palette or theme.show_colors(collection, date))
    return _art[key]


def clear_art():
    """Empty the art cache, for a changed palette or to time the first drawing of a show."""
    _art.clear()


def neutral_art():
    """The art of the neutral "TimeMachine" band: the swirl scene in the four neutral colors."""
    return art("TimeMachine", palette=theme.NEUTRAL, scene="swirl")


def record(tex, R, rot=0.0, ring=None, label=True):
    """A record, RGBA, 2R x 2R, turned clockwise by `rot` radians. The art turns; the sheen stays put."""
    n = tex.width
    d = n / 1.3
    im = tex.rotate(-math.degrees(rot), resample=Image.BICUBIC)
    im = im.resize((2 * R, 2 * R), Image.LANCZOS, box=((n - d) / 2, (n - d) / 2, (n + d) / 2, (n + d) / 2))
    yy, xx = np.mgrid[0:2 * R, 0:2 * R]
    x = xx + .5 - R
    y = yy + .5 - R
    dist = np.hypot(x, y)
    r = dist / R
    sheen = np.clip(np.cos(2 * (np.arctan2(y, x) + 0.9)), 0, 1) ** 6 * np.clip(r * 1.2, 0, 1)
    col = np.asarray(im, np.float32) * 0.82 + sheen[..., None] * 70
    col *= np.clip(1.15 - 0.35 * r, 0, 1)[..., None]
    if label:

        def edge(rad):
            """A soft-edged disc of radius rad, as a mask."""
            return np.clip(rad * R - dist + 0.5, 0, 1)[..., None]

        col = col * (1 - edge(0.20)) + np.array(ring or (200, 200, 200), np.float32) * edge(0.20)
        col = col * (1 - edge(0.165)) + np.array((8, 8, 12), np.float32) * edge(0.165)
        col = col * (1 - edge(0.035)) + np.array((230, 230, 230), np.float32) * edge(0.035)
    a = np.clip(R - dist + 0.5, 0, 1) * 255
    # astype cuts toward zero instead of rounding; the parity data was made that way.
    return Image.fromarray(np.dstack([np.clip(col, 0, 255), a]).astype(np.uint8), "RGBA")


def mini_record(collection, rot=0.0, palette=None, scene=None):
    """A 16x16 record without a label, from the band's own art."""
    return record(art(collection, palette=palette, scene=scene), 8, rot, label=False)


def zoomed_record(tex, rot, k, ring):
    """The record between its corner (k = 0) and filling the screen (k = 1), RGB 160x128 on black.

    At k = 1 the art lines up with the show's full-screen scene at t = 0. `ring` is the accent of the label.
    """
    e = k * k * (3 - 2 * k)
    R = REC_R + (viz.FULL_R - REC_R) * e
    cx = REC_C[0] + (79.5 - REC_C[0]) * e
    cy = REC_C[1] + (63.5 - REC_C[1]) * e
    side = 2 * 1.3 * R
    big = tex.rotate(-math.degrees(rot), resample=Image.BICUBIC).resize((round(side), round(side)), Image.BICUBIC)
    im = Image.new("RGB", (viz.W, viz.H), theme.BLACK)
    im.paste(big, (round(cx - side / 2), round(cy - side / 2)))
    yy, xx = np.mgrid[0:viz.H, 0:viz.W]
    # The centre is a pixel index here, not a pixel middle, as in the design.
    x = xx + .5 - cx - .5
    y = yy + .5 - cy - .5
    dist = np.hypot(x, y)
    r = dist / R
    col = np.asarray(im, np.float32)
    sheen = np.clip(np.cos(2 * (np.arctan2(y, x) + 0.9)), 0, 1) ** 6 * np.clip(r * 1.2, 0, 1)
    shaded = (col * 0.82 + sheen[..., None] * 70) * np.clip(1.15 - 0.35 * r, 0, 1)[..., None]
    col = shaded * (1 - e) + col * e  # the lighting fades out as the record opens

    def edge(rad):
        """A soft-edged label disc of radius rad, faded out with the lighting."""
        return np.clip(rad * R - dist + 0.5, 0, 1)[..., None] * (1 - e)

    col = col * (1 - edge(0.20)) + np.array(ring, np.float32) * edge(0.20)
    col = col * (1 - edge(0.165)) + np.array((8, 8, 12), np.float32) * edge(0.165)
    col = col * (1 - edge(0.035)) + np.array((230, 230, 230), np.float32) * edge(0.035)
    col *= np.clip(R * (1 + 0.3 * e) - dist + 0.5, 0, 1)[..., None]  # the disc edge grows faster than the art
    return Image.fromarray(np.clip(col, 0, 255).astype(np.uint8))
