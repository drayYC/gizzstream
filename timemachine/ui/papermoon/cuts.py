"""The paper to cut: ten buildings and fourteen landscapes. Every building stands on the line y, its middle at x, and carries the sign
on its front, so any venue can stand in any country."""

import math

import numpy as np

from .core import H, noise1, Rand, shape, under, W
from .paper import agave, barton, barton_windows, box, oak, pine, poly


def arc(d, ss, x0, y0, x1, y1, a=180, b=360):
    d.pieslice([x0 * ss, y0 * ss, x1 * ss, y1 * ss], a, b, fill=255)


def disc_(d, ss, x, y, r):
    d.ellipse([(x - r) * ss, (y - r) * ss, (x + r) * ss, (y + r) * ss], fill=255)


# ------------------------------------------------------------------ buildings: (outline, windows)
def theatre(d, ss, x, y):
    poly(
        d,
        ss,
        [
            (x - 30, y),
            (x - 30, y - 19),
            (x - 25, y - 19),
            (x - 25, y - 24),
            (x - 13, y - 24),
            (x - 9, y - 30),
            (x + 9, y - 30),
            (x + 13, y - 24),
            (x + 25, y - 24),
            (x + 25, y - 19),
            (x + 30, y - 19),
            (x + 30, y),
        ],
    )
    box(d, ss, x - 1, y - 34, x + 1, y - 29)
    disc_(d, ss, x, y - 34.5, 1.7)


def theatre_w(d, ss, x, y):
    for k in (-2, -1, 0, 1, 2):
        box(d, ss, x + k * 8 - 1.8, y - 20, x + k * 8 + 1.8, y - 13.6)
        disc_(d, ss, x + k * 8, y - 20, 1.8)
    disc_(d, ss, x, y - 26, 1.9)


def arena(d, ss, x, y):
    d.ellipse([(x - 37) * ss, (y - 31) * ss, (x + 37) * ss, (y - 13) * ss], fill=255)
    box(d, ss, x - 37, y - 22, x + 37, y)


def arena_w(d, ss, x, y):
    for k in range(16):
        box(d, ss, x - 32.6 + k * 4.2, y - 20, x - 32.6 + k * 4.2 + 2, y - 14.6)


def stadium(d, ss, x, y):
    poly(d, ss, [(x - 38, y - 26), (x + 38, y - 26), (x + 36, y), (x - 36, y)])
    for k in range(-3, 4):
        box(d, ss, x + k * 11 - 0.5, y - 34, x + k * 11 + 0.5, y - 25)
        poly(d, ss, [(x + k * 11 + 0.5, y - 34), (x + k * 11 + 6, y - 32.4), (x + k * 11 + 0.5, y - 30.8)])


def stadium_w(d, ss, x, y):
    for k in range(9):
        a = x - 33.6 + k * 8
        box(d, ss, a, y - 20, a + 4.2, y - 14)
        d.ellipse([a * ss, (y - 22.4) * ss, (a + 4.2) * ss, (y - 17.8) * ss], fill=255)


def shed(d, ss, x, y):
    """An amphitheatre: a wide swept roof on posts, open at the sides."""
    pts = (
        [(x - 40, y - 19)]
        + [(x + t, y - 31 + 12 * (abs(t) / 40) ** 1.7) for t in range(-36, 37, 6)]
        + [(x + 40, y - 19), (x + 36, y - 17.6)]
    )
    pts += [(x + t, y - 24.4 + 7 * (abs(t) / 36) ** 1.7) for t in range(30, -31, -6)] + [(x - 36, y - 17.6)]
    poly(d, ss, pts)
    for a in (-33, -22, 22, 33):
        box(d, ss, x + a - 1, y - 21, x + a + 1, y)
    box(d, ss, x - 34, y - 4, x + 34, y)


def shed_w(d, ss, x, y):
    for k in range(9):
        disc_(d, ss, x - 18 + k * 4.5, y - 20.5 + 0.5 * abs(k - 4) ** 1.3 * 0.5, 0.95)


def stage(d, ss, x, y):
    for s in (-1, 1):
        box(d, ss, x + s * 30 - 1.4, y - 24, x + s * 30 + 1.4, y)
        for k in range(3):
            box(d, ss, x + s * 23.5 - 3, y - 12 + k * 4.2, x + s * 23.5 + 3, y - 8.4 + k * 4.2)
    poly(d, ss, [(x - 35, y - 23.5), (x - 31, y - 29), (x + 31, y - 29), (x + 35, y - 23.5)])
    box(d, ss, x - 30, y - 3, x + 30, y)
    for a, b, h in ((x - 46, 7, 11), (x - 57, 5.5, 8)):
        poly(d, ss, [(a - b, y), (a - b, y - h * 0.45), (a, y - h), (a + b, y - h * 0.45), (a + b, y)])


def stage_w(d, ss, x, y):
    for k in range(9):
        disc_(d, ss, x - 22 + k * 5.5, y - 21, 1.15)


def college(d, ss, x, y):
    barton(d, ss, x, y)


def college_w(d, ss, x, y):
    barton_windows(d, ss, x, y)


def club(d, ss, x, y):
    """A small brick room in a row of shops."""
    box(d, ss, x - 34, y - 17, x - 13, y)
    box(d, ss, x - 15, y - 25, x + 17, y)
    box(d, ss, x - 17, y - 27, x + 19, y - 24)
    box(d, ss, x + 15, y - 20, x + 35, y)
    box(d, ss, x + 24, y - 24, x + 28, y - 19)
    poly(d, ss, [(x - 35, y - 17), (x - 23.5, y - 22), (x - 12, y - 17)])


def club_w(d, ss, x, y):
    for a, b in ((-9.5, 21.5), (-1.3, 21.5), (7, 21.5)):
        box(d, ss, x + a, y - b, x + a + 4.6, y - b + 6)
    box(d, ss, x + 21, y - 17, x + 25, y - 13.5)
    disc_(d, ss, x - 23.5, y - 15.6, 1.5)


def studio(d, ss, x, y):
    box(d, ss, x - 26, y - 15, x + 12, y)
    poly(d, ss, [(x + 20, y), (x + 23.2, y - 40), (x + 24.8, y - 40), (x + 28, y)])
    disc_(d, ss, x + 24, y - 41, 1.5)
    for k in range(5):
        w = 4.6 - k * 0.8
        box(d, ss, x + 24 - w, y - 5 - k * 7, x + 24 + w, y - 4.1 - k * 7)


def studio_w(d, ss, x, y):
    for k in range(4):
        box(d, ss, x - 22 + k * 8, y - 13, x - 17.4 + k * 8, y - 9.6)


def road(d, ss, x, y):
    pass  # only the sign, on its posts


def road_w(d, ss, x, y):
    pass


def sphere(d, ss, x, y):
    """The round one in the desert."""
    disc_(d, ss, x, y - 9, 25)
    box(d, ss, x - 31, y - 3.4, x + 31, y)


def sphere_w(d, ss, x, y):
    """Its skin is all lamps: rows that bend round it."""
    for k in range(7):
        dy = -21.5 + k * 3.3
        half = math.sqrt(25 * 25 - dy * dy) - 1.4
        for j in range(-5, 6):
            a = math.radians(j * 15.5)
            disc_(d, ss, x + half * math.sin(a), y - 9 + dy - 1.6 * math.cos(a) * (0.5 - k / 7), 0.55 + 0.35 * math.cos(a))


BUILDINGS = dict(
    sphere=(sphere, sphere_w, 30),
    theatre=(theatre, theatre_w, 29),
    arena=(arena, arena_w, 36),
    stadium=(stadium, stadium_w, 36),
    shed=(shed, shed_w, 34),
    stage=(stage, stage_w, 30),
    college=(college, college_w, 36),
    club=(club, club_w, 34),
    studio=(studio, studio_w, 26),
    road=(road, road_w, 0),
)


# ------------------------------------------------------------------ landscapes: (far sheet, trees on the front sheet, lit dots)
def _hills(rng, y, amp, p):
    return under(y + amp * noise1(rng, np.arange(W, dtype=np.float32), 3, p))


def _none():
    return np.zeros((H, W), np.float32)


def land(kind, rng):
    """(far, trees, dots) masks. The left of the far sheet stays low, because the date stands there."""
    x = np.arange(W, dtype=np.float32)
    if kind == "city":
        r = Rand(1995 + rng.i(0, 50))
        tw = [(k * 8.6 - 4 + r.u(-2, 2), r.u(6, 11), r.u(5, 22)) for k in range(20)]
        low = lambda a, h: h * (0.62 if a < 82 else 1)
        far = np.maximum(
            under(np.full(W, 82, np.float32)), shape(lambda d, ss: [box(d, ss, a, 82 - low(a, h), a + w, 84) for a, w, h in tw])
        )
        dots = _none()
        for a, w, h in tw:
            for yy in range(int(83 - low(a, h)) + 2, 82, 3):
                for xx in range(int(a) + 2, int(a + w) - 1, 2):
                    if r.u() < 0.42 and 0 <= xx < W and far[yy, xx] > 0.9:
                        dots[yy, xx] = r.u(0.35, 1)
        return far, _none(), dots
    if kind == "newyork":
        r = Rand(1626)
        tw = [(k * 7.4 - 4 + r.u(-1.5, 1.5), r.u(5.5, 9.5), r.u(8, 22)) for k in range(23)]
        low = lambda a, h: h * (0.50 if a < 84 else 1.1)

        def spire(d, ss, a, top, k):  # a tower stepped back four times, with a mast
            for w, h in ((7.2, 0.46), (5.4, 0.68), (3.8, 0.84), (2.0, 0.93)):
                box(d, ss, a - w * k, 84 - (84 - top) * h, a + w * k, 84)
            poly(d, ss, [(a - 1.1 * k, 84 - (84 - top) * 0.92), (a, top), (a + 1.1 * k, 84 - (84 - top) * 0.92)])

        def crown(d, ss, a, top, k):  # and one with a pointed crown
            box(d, ss, a - 4.4 * k, 84 - (84 - top) * 0.7, a + 4.4 * k, 84)
            poly(
                d,
                ss,
                [
                    (a - 4.4 * k, 84 - (84 - top) * 0.7),
                    (a - 2.6 * k, 84 - (84 - top) * 0.84),
                    (a, top),
                    (a + 2.6 * k, 84 - (84 - top) * 0.84),
                    (a + 4.4 * k, 84 - (84 - top) * 0.7),
                ],
            )

        far = np.maximum(
            under(np.full(W, 83, np.float32)),
            shape(
                lambda d, ss: [box(d, ss, a, 83 - low(a, h), a + w, 84) for a, w, h in tw]
                + [spire(d, ss, 152, 33, 1.0), crown(d, ss, 84.5, 62, 0.8)]
            ),
        )
        dots = _none()
        for yy in range(48, 82, 3):
            for xx in range(0, W, 2):
                if r.u() < 0.30 and far[yy, xx] > 0.95 and far[yy - 1, xx] > 0.95:
                    dots[yy, xx] = r.u(0.35, 1)
        return far, _none(), dots
    if kind == "bay":  # hills over the water, and the bridge coming towards you
        x_ = x
        hill = under(np.minimum(80 - 5.5 * np.exp(-(((x_ - 26) / 19) ** 2)) - 3 * np.exp(-(((x_ - 6) / 9) ** 2)), 82))
        q = [(-2, 82.0), (20, 79.5), (66, 68.0), (84, 74.6), (102, 75.4), (122, 70.0), (140, 57.5), (153, 41.5), (170, 56)]

        def cable(t):
            return float(np.interp(t, [a for a, _ in q], [b for _, b in q]))

        cx = np.linspace(-2, 170, 87)
        cy = np.convolve(np.pad([cable(t) for t in cx], 3, mode="edge"), np.ones(7) / 7, "valid")
        for a, b in ((66, 68.0), (153, 41.5)):  # the cable passes over the top of each tower
            k = np.exp(-(((cx - a) / 5) ** 2))
            cy = cy * (1 - k) + k * np.array([b + abs(t - a) * (0.30 if a < 100 else 1.0) for t in cx])

        def bridge(d, ss):
            d.line([(a * ss, b * ss) for a, b in zip(cx, cy)], fill=255, width=int(1.0 * ss))
            poly(d, ss, [(-2, 81.2), (170, 77.0), (170, 79.4), (-2, 82.2)])
            for t in list(np.arange(24, 62, 4.6)) + list(np.arange(71, 148, 5.2)):
                yy = float(np.interp(t, cx, cy))
                d.line([(t * ss, yy * ss), (t * ss, (80.6 - t * 0.018) * ss)], fill=150, width=max(1, int(0.5 * ss)))
            for a, top, w, k in ((66, 67, 1.9, 0.5), (153, 40, 4.4, 1.0)):
                for s_ in (-1, 1):
                    box(d, ss, a + s_ * w - 0.9 * k - 0.25, top, a + s_ * w + 0.9 * k + 0.25, 84)
                for f in (0.04, 0.22, 0.42, 0.64):
                    yy = top + (80 - top) * f
                    box(d, ss, a - w, yy, a + w, yy + 2.2 * k + 0.3)

        return (
            np.maximum(hill, shape(bridge)),
            shape(lambda d, ss: [oak(d, ss, Rand(4), 3, 97, 17, 17), pine(d, ss, 16, 96, 15, 8), oak(d, ss, Rand(8), 160, 99, 17, 15)]),
            None,
        )
    if kind == "redrocks":

        def rocks(d, ss):
            poly(d, ss, [(-4, 84), (-4, 76), (16, 74), (34, 78), (46, 84)])
            poly(d, ss, [(58, 85), (71, 71), (84, 58), (91, 56), (97, 60), (104, 85)])
            poly(d, ss, [(118, 85), (131, 62), (142, 44), (151, 34), (160, 31), (170, 33), (170, 85)])

        far = np.maximum(under(np.full(W, 83, np.float32)), shape(rocks))
        for a, b, c, e in (
            (66, 80, 93, 61),
            (72, 82, 98, 65),
            (126, 78, 160, 38),
            (132, 82, 166, 44),
            (140, 84, 170, 52),
        ):  # the beds of the stone, tilted
            far = far * (1 - 0.55 * shape(lambda d, ss: d.line([(a * ss, b * ss), (c * ss, e * ss)], fill=255, width=int(0.8 * ss))))
        return (
            far,
            shape(lambda d, ss: [pine(d, ss, *p) for p in [(4, 97, 20, 9), (12, 96, 14, 7), (77, 96, 12, 6), (157, 98, 25, 12)]]),
            None,
        )
    if kind == "egypt":
        far = np.maximum(
            under(82.5 + 0.8 * noise1(rng, x, 2, 40)),
            shape(
                lambda d, ss: [
                    poly(d, ss, p)
                    for p in ([(38, 84), (57, 71), (76, 84)], [(56, 84), (83, 62), (110, 84)], [(94, 84), (137, 42), (180, 84)])
                ]
            ),
        )

        def sphinx_palm(d, ss, a, b, h, lean):
            d.line([(a * ss, b * ss), ((a + lean) * ss, (b - h) * ss)], fill=255, width=int(max(1.2, h * 0.06) * ss))
            for k in range(7):
                q = math.radians(k * 30)
                for t in range(1, 7):
                    u = t / 6
                    disc_(
                        d,
                        ss,
                        a + lean - math.cos(q) * h * 0.34 * u,
                        b - h - math.sin(q) * h * 0.16 * u + h * 0.24 * u * u,
                        h * 0.05 * (1.25 - u),
                    )

        return (
            far,
            shape(
                lambda d, ss: [sphinx_palm(d, ss, 8, 97, 22, 3), sphinx_palm(d, ss, 19, 96, 14, -2), sphinx_palm(d, ss, 156, 98, 27, -3)]
            ),
            None,
        )
    if kind == "rockies":
        pts = [
            (-6, 90),
            (12, 77),
            (24, 83),
            (42, 74),
            (58, 82),
            (72, 75),
            (88, 62),
            (98, 68),
            (112, 54),
            (126, 66),
            (138, 58),
            (152, 70),
            (168, 60),
            (168, 100),
            (-6, 100),
        ]
        far = shape(lambda d, ss: poly(d, ss, [(a, b + rng.u(-2, 2)) if 0 < a < 160 else (a, b) for a, b in pts]))
        trees = shape(
            lambda d, ss: [pine(d, ss, *p) for p in [(4, 97, 22, 10), (13, 96, 15, 7), (21, 96, 19, 9), (76, 96, 13, 7), (157, 98, 30, 13)]]
        )
        return far, trees, None
    if kind == "desert":
        far = np.maximum(
            under(np.full(W, 82, np.float32)),
            shape(
                lambda d, ss: [
                    poly(d, ss, p)
                    for p in (
                        [(8, 84), (12, 76), (34, 76), (38, 84)],
                        [(52, 84), (55, 78.5), (63, 78.5), (66, 84)],
                        [(84, 84), (89, 66), (112, 66), (117, 84)],
                        [(132, 84), (136, 60), (150, 60), (155, 84)],
                    )
                ]
            ),
        )

        def cactus(d, ss, a, b, h):
            for q in ((0, h, 0), (-1, h * 0.62, h * 0.30), (1, h * 0.74, h * 0.42)):
                s, top, foot = q
                box(d, ss, a + s * h * 0.22 - h * 0.055, b - top, a + s * h * 0.22 + h * 0.055, b - foot)
                disc_(d, ss, a + s * h * 0.22, b - top, h * 0.058)
                if s:
                    box(d, ss, min(a, a + s * h * 0.22), b - foot - h * 0.05, max(a, a + s * h * 0.22), b - foot + h * 0.06)

        trees = shape(
            lambda d, ss: [cactus(d, ss, 14, 96, 20), cactus(d, ss, 76, 96, 12), cactus(d, ss, 156, 97, 26), agave(d, ss, 36, 95, 7)]
        )
        return far, trees, None
    if kind == "coast":
        far = np.maximum(
            under(np.full(W, 80, np.float32)), shape(lambda d, ss: poly(d, ss, [(96, 82), (118, 73), (142, 69), (170, 66), (170, 84)]))
        )

        def palm(d, ss, a, b, h, lean):
            top = (a + lean, b - h)
            d.line(
                [(a * ss, b * ss), ((a + lean * 0.25) * ss, (b - h * 0.5) * ss), (top[0] * ss, top[1] * ss)],
                fill=255,
                width=int(max(1.3, h * 0.055) * ss),
            )
            for k in range(7):
                q = math.radians(k * 30 - 0)
                for t in range(1, 7):
                    u = t / 6
                    disc_(
                        d,
                        ss,
                        top[0] - math.cos(q) * h * 0.36 * u,
                        top[1] - math.sin(q) * h * 0.17 * u + h * 0.24 * u * u,
                        h * 0.05 * (1.25 - u),
                    )

        trees = shape(
            lambda d, ss: [palm(d, ss, 8, 97, 24, 3), palm(d, ss, 19, 96, 16, -2), palm(d, ss, 77, 96, 13, 2), palm(d, ss, 155, 98, 32, -4)]
        )
        dots = _none()
        for k in range(26):  # the lamp on the water
            yy = 82 + rng.i(0, 7)
            dots[yy, 70 + rng.i(0, 24)] = rng.u(0.3, 0.9)
        return far, trees, dots
    if kind == "plains":
        far = np.maximum(
            _hills(rng, 80, 1.4, 70),
            shape(
                lambda d, ss: [
                    box(d, ss, 60, 70, 65, 82),
                    arc(d, ss, 60, 67, 65, 73),
                    box(d, ss, 66.4, 72, 70.6, 82),
                    arc(d, ss, 66.4, 69.6, 70.6, 74),
                    poly(d, ss, [(50, 82), (50, 76), (54.5, 72.6), (59, 76), (59, 82)]),
                ]
            ),
        )

        def mill(d, ss, a, b, h):
            poly(d, ss, [(a - h * 0.13, b), (a - 0.4, b - h * 0.8), (a + 0.4, b - h * 0.8), (a + h * 0.13, b)])
            for k in range(8):
                q = k * math.pi / 4 + 0.3
                d.line(
                    [(a * ss, (b - h * 0.82) * ss), ((a + math.cos(q) * h * 0.19) * ss, (b - h * 0.82 + math.sin(q) * h * 0.19) * ss)],
                    fill=255,
                    width=int(1.1 * ss),
                )

        trees = shape(lambda d, ss: [mill(d, ss, 14, 96, 22), oak(d, ss, Rand(5), 77, 96, 12, 13), oak(d, ss, Rand(9), 160, 98, 22, 18)])
        return far, trees, None
    if kind == "oldtown":
        r = Rand(700 + rng.i(0, 40))
        roofs, a = [], -4.0
        while a < 166:
            w, h = r.u(7, 12), r.u(3, 8)
            roofs.append((a, w, h if a > 82 else h * 0.7))
            a += w
        far = np.maximum(
            under(np.full(W, 82, np.float32)),
            shape(
                lambda d, ss: [
                    poly(d, ss, [(a, 83), (a, 82 - h), (a + w / 2, 82 - h - w * 0.42), (a + w, 82 - h), (a + w, 83)]) for a, w, h in roofs
                ]
                + [poly(d, ss, [(52.5, 82), (52.5, 72), (55.5, 62), (58.5, 72), (58.5, 82)])]
            ),
        )
        dots = _none()
        for a, w, h in roofs:
            for xx in range(int(a) + 2, int(a + w) - 1, 3):
                if r.u() < 0.5 and 0 <= xx < W:
                    dots[80, xx] = r.u(0.4, 1)
        return far, shape(lambda d, ss: [pine(d, ss, 5, 97, 20, 7), pine(d, ss, 12, 96, 15, 6), pine(d, ss, 158, 98, 30, 9)]), dots
    if kind == "oaks":
        r = Rand(31)
        return (
            _hills(rng, 77, 2.4, 60),
            shape(
                lambda d, ss: [
                    oak(d, ss, r, 3, 97, 26, 26),
                    oak(d, ss, r, 22, 96, 17, 18),
                    oak(d, ss, r, 74, 96, 13, 15),
                    oak(d, ss, r, 160, 98, 26, 18),
                ]
            ),
            None,
        )
    if kind == "road":

        def wires(d, ss):
            y = 87
            poles = [(47, 15), (64, 18.5), (87, 23), (153, 30)]
            for a, h in poles:
                box(d, ss, a - 0.55, y - h, a + 0.55, y)
                for f, q in ((0.95, 0.19), (0.84, 0.14)):
                    box(d, ss, a - h * q, y - h * f, a + h * q, y - h * f + 0.9)
            for (a0, h0), (a1, h1) in zip([(24, 12)] + poles, poles + [(181, 37)]):
                for q in (-0.17, 0.17):
                    p0, p1 = (a0 + h0 * q, y - h0 * 0.95), (a1 + h1 * q, y - h1 * 0.95)
                    d.line(
                        [
                            (
                                (p0[0] + (p1[0] - p0[0]) * k / 10) * ss,
                                (p0[1] + (p1[1] - p0[1]) * k / 10 + 2.6 * (1 - (k / 5 - 1) ** 2)) * ss,
                            )
                            for k in range(11)
                        ],
                        fill=200,
                        width=max(1, int(0.55 * ss)),
                    )

        return (
            np.maximum(_hills(rng, 79, 2.2, 60), shape(wires)),
            shape(
                lambda d, ss: [
                    pine(d, ss, 5, 97, 28, 13),
                    pine(d, ss, 16, 96, 20, 10),
                    pine(d, ss, 27, 95, 13, 7),
                    pine(d, ss, 156, 98, 28, 12),
                ]
            ),
            None,
        )
    if kind == "hills":  # a hall whose town the tape doesn't give
        r = Rand(12)
        return (
            _hills(rng, 76, 3.4, 46),
            shape(lambda d, ss: [oak(d, ss, r, 6, 97, 18, 17), pine(d, ss, 21, 96, 14, 7), oak(d, ss, r, 160, 98, 20, 15)]),
            None,
        )
    return (
        _hills(rng, 76, 3.2, 40),
        shape(lambda d, ss: [pine(d, ss, *p) for p in [(4, 97, 23, 12), (14, 96, 17, 9), (76, 96, 15, 8), (158, 99, 40, 17)]]),
        None,
    )
