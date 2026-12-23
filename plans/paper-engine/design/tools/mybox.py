"""The shows this box knows, read from the app's own lists. Reads only."""

import csv
import glob
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def metadata_dirs(repo):
    """Every place the app may keep its show lists, the one in use first."""
    out = []
    try:
        import timemachine

        out.append(os.path.join(os.path.dirname(os.path.abspath(timemachine.__file__)), "metadata"))
    except Exception:
        pass
    out += glob.glob(os.path.expanduser("~/tm-env/lib/python3*/site-packages/timemachine/metadata"))
    out.append(os.path.join(os.path.expanduser(repo), "timemachine", "metadata"))
    seen, good = set(), []
    for d in out:
        d = os.path.realpath(d)
        if d not in seen and os.path.isdir(d):
            seen.add(d)
            good.append(d)
    return sorted(good, key=lambda d: -len(glob.glob(os.path.join(d, "*_ids", "*.json"))))


def app_showdata(repo):
    """The app's own reading of venues and song titles, so that this sees what the app would show."""
    try:
        from timemachine import showdata

        return showdata
    except Exception:
        sys.path.insert(0, os.path.expanduser(repo))
        from timemachine import showdata

        return showdata


def _set_venues(folder):
    """(artist, date) -> venue line, from the set list file that comes with the app. It wins over the tapes, as in the app."""
    out = {}
    try:
        with open(os.path.join(folder, "set_breaks.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("ievent", "1") in ("1", ""):
                    out.setdefault((r["artist"].replace(" ", ""), r["date"]), ", ".join((r["venue"], r["city"], r["state"])))
    except OSError:
        pass
    return out


def read(repo="~/gizzstream"):
    """{band id: {(month, day, year): dict(venue, tapes, kind, ids)}}, the folder, and what could not be read."""
    trouble = []
    sd = app_showdata(repo)
    folders = [d for d in metadata_dirs(repo) if glob.glob(os.path.join(d, "*_ids"))]
    if not folders:
        return {}, None, ["no show lists found"]
    folder = folders[0]
    known = _set_venues(folder)
    names = {c: n for c, n, _ in json.load(open(os.path.join(HERE, "data", "bands.json")))}
    bands = {}
    for d in sorted(glob.glob(os.path.join(folder, "*_ids"))):
        band = os.path.basename(d)[:-4]
        if band.startswith(("Local_", "Plex_")) or band == "etree":
            continue
        by = {}
        for path in sorted(glob.glob(os.path.join(d, "*.json"))):
            try:
                with open(path) as f:
                    rows = json.load(f)
                for r in rows:
                    date = r.get("date")
                    date = (date[0] if isinstance(date, list) else str(date))[:10]
                    y, m, dd = (int(x) for x in date.split("-"))
                    if 1 <= m <= 12 and 1 <= dd <= 31:
                        by.setdefault(date, []).append(r)
            except Exception as e:
                trouble.append(f"{band}/{os.path.basename(path)}: {type(e).__name__}")
        shows = {}
        for date, rows in by.items():
            y, m, dd = (int(x) for x in date.split("-"))
            line = known.get((band, date), "")
            try:
                if not line and "venue_name" in rows[0]:  # phish.in
                    line = f"{rows[0].get('venue_name') or ''},{rows[0].get('venue_location') or ''}".strip(",")
                if not line:
                    line = sd.place([(r.get("venue"), r.get("coverage")) for r in rows])
                if not line:
                    for r in rows:
                        line = sd.title_place(r.get("title"), sd.title_names(band, names.get(band)), date, r.get("identifier"))
                        if line:
                            break
            except Exception as e:
                trouble.append(f"{band} {date}: {type(e).__name__}")
            shows[(m, dd, y)] = dict(
                venue=line,
                tapes=len(rows),
                ids=[str(r.get("identifier", "")) for r in rows],
                source=[str(r.get("source") or "")[:200] for r in rows[:1]],
            )
        if shows:
            bands[band] = shows
    return bands, folder, trouble


KIND = {"SOUNDBOARD": "sbd", "MATRIX": "matrix", "AUDIENCE": "aud", "FM": "fm", "WEBCAST": "webcast"}


def kind_of(show, repo="~/gizzstream"):
    try:
        k = str(app_showdata(repo).classify(show["ids"][0], show["source"][0]))
        return KIND.get(
            k.upper(),
            {"sbd": "sbd", "mtx": "matrix", "matrix": "matrix", "aud": "aud", "fm": "fm", "webcast": "webcast"}.get(k.lower(), ""),
        )
    except Exception:
        return ""


def titles(folder, repo="~/gizzstream", most=4000):
    """Song titles of the tapes this box has opened: {identifier: [title, ...]}, cleaned the way the app cleans them."""
    sd, out, n = app_showdata(repo), {}, 0
    for path in glob.glob(os.path.join(folder, "[12][0-9][0-9][0-9]", "*", "*.json")):
        if n >= most:
            break
        try:
            with open(path) as f:
                page = json.load(f)
            if "files" in page:
                files = [
                    f
                    for f in page["files"]
                    if f.get("title") and str(f.get("format", "")).startswith(("Flac", "24bit Flac", "Shorten", "VBR MP3", "Ogg"))
                ]
                fmt = files[0]["format"] if files else ""
                got = [f["title"] for f in files if f["format"] == fmt]
            else:
                got = [t.get("title", "") for t in page["data"]["tracks"]]
            got = [sd.clean_track(t, i + 1) for i, t in enumerate(got) if isinstance(t, str)]
            if got:
                out[os.path.basename(path)[:-5]] = got
                n += len(got)
        except Exception:
            continue
    return out


def name_of(band):
    names = {c: n for c, n, _ in json.load(open(os.path.join(HERE, "data", "bands.json")))}
    return names.get(band) or "".join(" " + c if c.isupper() and i else c for i, c in enumerate(band))


def shuffled(bands, seed=None):
    """Every show once, with the bands taking turns so that the biggest does not crowd out the rest."""
    r = random.Random(seed)
    piles = {b: r.sample(sorted(s), len(s)) for b, s in bands.items()}
    while piles:
        for b in r.sample(sorted(piles), len(piles)):
            yield b, piles[b].pop()
            if not piles[b]:
                del piles[b]
