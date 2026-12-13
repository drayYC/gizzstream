"""Make the golden data for the UI engine's parity tests.

Run from the repo root:

    ~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py

It runs the design reference (plans/ui-engine/design/gizz_viz.py and gizz_ui.py) and writes
test/fixtures/ui_engine_golden.npz.xz. It imports nothing from timemachine, so the package cannot grade
itself, and it never imports render_all, which writes pictures on import. No bytecode is written into the
design folder. Running it again gives the same arrays (and the same bytes).

File layout: one LZMA stream holding an .npz with no pickled objects, so
    np.load(io.BytesIO(lzma.decompress(raw)), allow_pickle=False)
reads it. Names below use "<show>" in {gd, osees} for GratefulDead (5, 8, 1977) and Osees (6, 2, 2019),
"<scene>" for the nine scene names, and "<tag>" for a time: t0 is 0, t1 is 1.0, t7p3 is 7.3,
t1234p5 is 1234.5.

    meta               uint8 array holding one JSON text (json.loads(bytes(a).decode())), see below
    frame__<scene>__<show>__<tag>
                       uint8 (128, 160) index frame at t of a FRESH scene (full-screen Geom, track 0),
                       tag in t0, t1, t7p3.  54 arrays. Scenes kaleido and nonagon are stored plain. The
                       other seven are stored as differences (uint8, wrapping) along each row, then along
                       each column; read back with
                       np.cumsum(np.cumsum(a, axis=-2, dtype=np.uint8), axis=-1, dtype=np.uint8).
    lut565__<show>__<style>, lut888__<show>__<style>
                       Palette tables, uint16 (16, 256) and uint8 (16, 256, 3), built from the show's
                       band palette. style: smooth, bands72 (plateau 0.72), bands78 (plateau 0.78),
                       sunburst6 (bands of [c0, c3, c1, c3, c2, c3], plateau 0.7), glow.
    texture__<show>    uint8 (200, 200, 3) texture() of the show's home scene, t = 0
    record50__<show>   uint8 (100, 100, 4) record(art, 50, rot=0.4, ring=accent)
    record16ring__gd   uint8 (32, 32, 4) record(art, 16, ring=accent)
    mini_record__gd    uint8 (16, 16, 4) mini_record("GratefulDead")
    playing__<show>    uint8 (128, 160, 3) playing(show, 0.4): the input of the to_panel cases
    to_panel__<show>__x0y0, to_panel__<show>__x3y1
                       uint8 (128, 160, 3) to_panel(playing, 0, 0) and to_panel(playing, x0=3, y0=1)
    curve__<size>__<tag>
                       float64 (120, 2) Trails._curve(t) of a fresh GratefulDead trails scene;
                       size is full (Geom()) or sq200 (Geom.square(200)); tag in t0, t7p3, t1234p5.

meta JSON (all keys are always present):
    versions   {"python", "numpy", "pillow"}: version strings used to make the file
    shows      {<show>: {"collection": str, "date": [m, d, y], "scenes": [home scene first, ...]}}
    bands      {<name>: [screen name, accent [r, g, b], palette [[r, g, b] * 4]]} for the eight known
               bands, Osees, LittleFeat and TheStringCheeseIncident, from gizz_ui.band()
    show_scenes {<name>: {"<m>-<d>-<y>": [scene names]}} for the same eleven names, three dates each
    digests    SHA-256 hex strings of bytes, keys "<scene>|<show>" unless noted. Frames are uint8 arrays in
               C order; panel bytes are what to_panel_bytes returns; float arrays are float32 C order.
                 frame200_t7p3      (200, 200) frame at t = 7.3, Geom.square(200), fresh scene
                 panel90_t7p3, panel270_t7p3
                                    to_panel_bytes(scene, frame(7.3), rotation) of a fresh full scene
                 rgb_y1x3_t7p3      to_rgb(scene, frame(7.3), y0=1, x0=3), bytes of the uint8 array
                 track3_t7p3        frame at t = 7.3 of a fresh full scene made with track=3
                 trails_seq_a       {"trails|<show>": [3 digests]}: one kept scene called at 0, 1.0, 7.3
                 trails_seq_b       {"trails|<show>": [6 digests]}: one kept scene called at 7.3, 7.35,
                                    7.4, 7.6, 2.0, 30.0
                 smooth_rgb_t1      {"tunnel|<show>", "swirl|<show>"}: smooth_rgb(scene, frame(1.0))
                 fog_t1             the same two keys: fog(scene, smooth_rgb(...)); the swirl value equals
                                    its smooth_rgb value because fog() passes it through
                 fog_table          {"<size>|<show>"}: the Tunnel.fog table, size full or sq200
                 rgb_to_panel_y1x3  {"<show>"}: rgb_to_panel(playing, y0=1, x0=3), uint8
                 neutral_art        one string: bytes of neutral_art() as an RGB image
"""
import sys

sys.dont_write_bytecode = True  # before the imports: nothing may be written into the design folder

import hashlib
import io
import json
import lzma
import os
import platform
import zipfile

import numpy as np
import PIL

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DESIGN = os.path.join(ROOT, "plans", "ui-engine", "design")
OUT = os.path.join(ROOT, "test", "fixtures", "ui_engine_golden.npz.xz")
sys.path.insert(0, DESIGN)

import gizz_ui as ui  # noqa: E402  (the reference; imports gizz_viz)
import gizz_viz as viz  # noqa: E402

SHOWS = {
    "gd": {"collection": "GratefulDead", "date": (5, 8, 1977)},
    "osees": {"collection": "Osees", "date": (6, 2, 2019)},
}
SCENES = list(viz.SCENES)
TIMES = {"t0": 0.0, "t1": 1.0, "t7p3": 7.3}
CURVE_TIMES = {"t0": 0.0, "t7p3": 7.3, "t1234p5": 1234.5}
SEQ_A = [0, 1.0, 7.3]
SEQ_B = [7.3, 7.35, 7.4, 7.6, 2.0, 30.0]
BAND_NAMES = list(ui.BANDS) + ["Osees", "LittleFeat", "TheStringCheeseIncident"]
SCENE_DATES = [(5, 8, 1977), (0, 0, 0), (9, 14, 2024)]
# The two 3, 1 offsets: x first for ui.to_panel, y first for viz.rgb_to_panel.
X0, Y0 = 3, 1

PLAYING_SHOWS = {
    "gd": dict(collection="GratefulDead", date=(5, 8, 1977), venue="Barton Hall, Cornell University, Ithaca, NY",
               track="Playing in the Band > Uncle John's Band > Morning Dew", n=12, N=22, frac=.3, sbd=True, tapes=9),
    "osees": dict(collection="Osees", date=(6, 2, 2019), venue="Levitation, Austin, TX", track="Set Break", n=9, N=16,
                  frac=.5),
}


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def colors_of(show):
    return ui.band(SHOWS[show]["collection"])[2]


def fresh(name, show, geom=None, track=0):
    s = SHOWS[show]
    return viz.make_scene(name, s["collection"], s["date"], colors_of(show), track, geom)


PLAIN_FRAMES = ("kaleido", "nonagon")  # their frames do not shrink as differences


def diff_frame(a):
    """Differences along each row, then along each column (uint8, wrapping); first row and column kept."""
    r = a.copy()
    r[..., 1:] = a[..., 1:] - a[..., :-1]
    c = r.copy()
    c[1:] = r[1:] - r[:-1]
    return c


def lut_styles(colors):
    c = colors
    return {
        "smooth": viz.Palette.smooth(c),
        "bands72": viz.Palette.bands(c),
        "bands78": viz.Palette.bands(c, plateau=0.78),
        "sunburst6": viz.Palette.bands([c[0], c[3], c[1], c[3], c[2], c[3]], plateau=0.7),
        "glow": viz.Palette.glow(c),
    }


def pil_array(im):
    return np.asarray(im).copy()


def add_arrays(arrays, digests):
    for show, s in SHOWS.items():
        for name in SCENES:
            for tag, t in TIMES.items():
                frame = fresh(name, show).frame(t).copy()
                arrays[f"frame__{name}__{show}__{tag}"] = frame if name in PLAIN_FRAMES else diff_frame(frame)

    for show in SHOWS:
        for style, pal in lut_styles(colors_of(show)).items():
            arrays[f"lut565__{show}__{style}"] = pal.lut565.copy()
            arrays[f"lut888__{show}__{style}"] = pal.lut888.copy()

    for show, s in SHOWS.items():
        acc = ui.band(s["collection"])[1]
        tex_name = viz.show_scenes(s["collection"], s["date"])[0]
        arrays[f"texture__{show}"] = pil_array(viz.texture(tex_name, s["collection"], s["date"], colors_of(show)))
        art = ui.art(s["collection"], s["date"])
        arrays[f"record50__{show}"] = pil_array(ui.record(art, 50, 0.4, ring=acc))
        play = ui.playing(PLAYING_SHOWS[show], 0.4)
        arrays[f"playing__{show}"] = pil_array(play)
        arrays[f"to_panel__{show}__x0y0"] = pil_array(ui.to_panel(play))
        arrays[f"to_panel__{show}__x3y1"] = pil_array(ui.to_panel(play, X0, Y0))
        digests["rgb_to_panel_y1x3"][show] = digest(viz.rgb_to_panel(np.asarray(play), Y0, X0))
    gd_acc = ui.band("GratefulDead")[1]
    arrays["record16ring__gd"] = pil_array(ui.record(ui.art("GratefulDead", SHOWS["gd"]["date"]), 16, ring=gd_acc))
    arrays["mini_record__gd"] = pil_array(ui.mini_record("GratefulDead"))
    digests["neutral_art"] = digest(pil_array(ui.neutral_art().convert("RGB")))

    for size, geom in (("full", viz.Geom), ("sq200", lambda: viz.Geom.square(200))):
        for tag, t in CURVE_TIMES.items():
            sc = fresh("trails", "gd", geom())
            arrays[f"curve__{size}__{tag}"] = np.array(sc._curve(t), dtype=np.float64)


def add_digests(digests):
    for show in SHOWS:
        for name in SCENES:
            key = f"{name}|{show}"
            digests["frame200_t7p3"][key] = digest(fresh(name, show, viz.Geom.square(200)).frame(7.3))
            sc = fresh(name, show)
            idx = sc.frame(7.3).copy()
            digests["panel90_t7p3"][key] = hashlib.sha256(viz.to_panel_bytes(sc, idx, 90)).hexdigest()
            digests["panel270_t7p3"][key] = hashlib.sha256(viz.to_panel_bytes(sc, idx, 270)).hexdigest()
            digests["rgb_y1x3_t7p3"][key] = digest(viz.to_rgb(sc, idx, Y0, X0))
            digests["track3_t7p3"][key] = digest(fresh(name, show, track=3).frame(7.3))

        for name in ("tunnel", "swirl"):
            sc = fresh(name, show)
            rgb = viz.smooth_rgb(sc, sc.frame(1.0))
            digests["smooth_rgb_t1"][f"{name}|{show}"] = digest(rgb.astype(np.float32))
            digests["fog_t1"][f"{name}|{show}"] = digest(viz.fog(sc, rgb).astype(np.float32))
        for size, geom in (("full", None), ("sq200", viz.Geom.square(200))):
            digests["fog_table"][f"{size}|{show}"] = digest(fresh("tunnel", show, geom).fog.astype(np.float32))

        for label, times in (("trails_seq_a", SEQ_A), ("trails_seq_b", SEQ_B)):
            sc = fresh("trails", show)  # one kept scene: Trails depends on the calls before
            digests[label][f"trails|{show}"] = [digest(sc.frame(t)) for t in times]


def empty_digests():
    digests = {k: {} for k in (
        "frame200_t7p3", "panel90_t7p3", "panel270_t7p3", "rgb_y1x3_t7p3", "track3_t7p3", "trails_seq_a",
        "trails_seq_b", "smooth_rgb_t1", "fog_t1", "fog_table", "rgb_to_panel_y1x3")}
    return digests


def build():
    digests = empty_digests()
    arrays = {}
    add_arrays(arrays, digests)
    add_digests(digests)
    meta = {
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "pillow": PIL.__version__},
        "shows": {k: {"collection": s["collection"], "date": list(s["date"]),
                      "scenes": viz.show_scenes(s["collection"], s["date"])} for k, s in SHOWS.items()},
        "bands": {n: [ui.band(n)[0], list(ui.band(n)[1]), [list(c) for c in ui.band(n)[2]]] for n in BAND_NAMES},
        "show_scenes": {n: {"%d-%d-%d" % d: viz.show_scenes(n, d) for d in SCENE_DATES} for n in BAND_NAMES},
        "digests": digests,
    }
    arrays["meta"] = np.frombuffer(json.dumps(meta, sort_keys=True).encode(), np.uint8).copy()
    return arrays


def npz_bytes(arrays):
    """An uncompressed .npz written with fixed zip dates, so the same arrays give the same bytes."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for key in sorted(arrays):
            item = io.BytesIO()
            np.save(item, arrays[key], allow_pickle=False)
            info = zipfile.ZipInfo(key + ".npy", date_time=(1980, 1, 1, 0, 0, 0))
            z.writestr(info, item.getvalue())
    return buf.getvalue()


def main():
    raw = lzma.compress(npz_bytes(build()), format=lzma.FORMAT_XZ, preset=9 | lzma.PRESET_EXTREME)
    with open(OUT, "wb") as f:
        f.write(raw)
    print("wrote %s: %d bytes" % (OUT, len(raw)))


if __name__ == "__main__":
    main()
