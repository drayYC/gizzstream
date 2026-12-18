"""The new UI's settings, kept in `~/.gizzstream/ui.json`: a JSON object of a few keys and the per-band overrides.

A missing or broken file means the defaults and one log line, and a key of the wrong type gets its default, so a
hand-edited file never stops the box. The band overrides are checked field by field before they reach drawing
code, because a bad scene name or colour would otherwise fail inside a frame.

Imports only `scenes` (for the scene names), `theme`, `overlay` (for the `art` switch) and the standard library.
"""
import copy
import dataclasses
import json
import logging
import math
import os
import tempfile

from timemachine.ui import overlay, scenes, theme

logger = logging.getLogger(__name__)

FOLDER = ".gizzstream"
FILE = "ui.json"
BAND_FIELDS = ("name", "accent", "palette", "scenes", "years", "eras", "cues")
# Limits keep a hand-edited file cheap to check and to scan for every track title.
MAX_ERAS = 32
MAX_CUES = 64
MAX_CUE_WORDS = 32
SETTING_KEYS = ("visuals", "ambient_delay_s", "fps_cap", "seen_dial_hint", "brightness", "tour", "art", "bands")


@dataclasses.dataclass
class Settings:
    """What the app reads at start. `bands` is already checked."""

    visuals: bool = True
    ambient_delay_s: float = 45
    fps_cap: int = 20
    seen_dial_hint: bool = False
    brightness: float = 0.65
    tour: bool = False
    art: bool = True  # the band's stencils and sprite parades over ambient scenes
    bands: dict = dataclasses.field(default_factory=dict)
    # The file as loaded, and the checked values it gave: `save` keeps whatever the owner wrote and writes only a
    # key that is new or that the app has changed since.
    file: dict = dataclasses.field(default_factory=dict, repr=False, compare=False)
    loaded: dict = dataclasses.field(default_factory=dict, repr=False, compare=False)


def default_path():
    """`~/.gizzstream/ui.json`, with the home folder read when called so a test can move it."""
    return os.path.join(os.path.expanduser("~"), FOLDER, FILE)


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_color(value):
    return isinstance(value, (list, tuple)) and len(value) == 3 and all(_is_int(c) and 0 <= c <= 255 for c in value)


def _checked_field(field, value):
    """The value of one band field in its stored form, or None when it is not valid."""
    if field == "name":
        return value if isinstance(value, str) and value else None
    if field == "accent":
        return [int(c) for c in value] if _is_color(value) else None
    if field == "palette":
        ok = isinstance(value, (list, tuple)) and len(value) == 4 and all(_is_color(c) for c in value)
        return [[int(c) for c in color] for color in value] if ok else None
    if field == "scenes":
        ok = isinstance(value, (list, tuple)) and len(value) > 0 and all(
            isinstance(n, str) and n in scenes.SCENES for n in value)
        return list(value) if ok else None
    if field == "years":
        ok = isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_int(y) for y in value)
        return [int(y) for y in value] if ok else None
    if field == "eras":
        return _checked_eras(value)
    if field == "cues":
        return _checked_cues(value)
    return None


def _is_list(value):
    return isinstance(value, (list, tuple))


def _checked_eras(value):
    """Rows of [year, four colors] in year order, or None when the count, a year or a color is wrong."""
    if not _is_list(value) or not 1 <= len(value) <= MAX_ERAS:
        return None
    rows = {}
    for row in value:
        if not (_is_list(row) and len(row) == 2 and _is_int(row[0]) and 1 <= row[0] <= 9999 and row[0] not in rows):
            return None
        colors = _checked_field("palette", row[1])
        if colors is None:
            return None
        rows[row[0]] = colors
    return [[year, rows[year]] for year in sorted(rows)]


def _checked_cues(value):
    """Rows of [words, scene] with the words cleaned as a title is, or None when any row is wrong."""
    if not _is_list(value) or not 1 <= len(value) <= MAX_CUES:
        return None
    rows = []
    for row in value:
        if not (_is_list(row) and len(row) == 2 and _is_list(row[0]) and 1 <= len(row[0]) <= MAX_CUE_WORDS
                and isinstance(row[1], str) and row[1] in scenes.SCENES):
            return None
        words = [scenes.cue_words(w) if isinstance(w, str) else "" for w in row[0]]
        # A word with no letter or digit would clean to nothing and never match.
        if not all(words):
            return None
        rows.append([words, row[1]])
    return rows


def validate_bands(bands, known=None):
    """The part of a `bands` mapping that is valid, as a new mapping. Anything else is dropped with one log line.

    A band is a non-empty string and, when `known` (the collections of the archive) is given, one of them; an
    unknown band is accepted when `known` is None, because the overrides also describe bands the tables lack.
    A field is dropped as a whole: `accent` and each palette color are 3 ints from 0 to 255, `palette` has 4
    colors, `scenes` are names in the scene table, `years` is 2 ints, `name` is a non-empty string. `eras` is 1 to
    32 rows of [year 1 to 9999, 4 colors] with no year twice, stored in year order; `cues` is 1 to 64 rows of
    [1 to 32 words, scene name], the words stored as `scenes.cue_words` makes them. One bad row drops the field.
    """
    if not isinstance(bands, dict):
        logger.warning("ui.json: bands is not an object; no overrides")
        return {}
    checked = {}
    for collection, entry in bands.items():
        if not isinstance(collection, str) or not collection or (known is not None and collection not in known):
            logger.warning("ui.json: bands entry %r is not a known collection; dropped", str(collection)[:40])
            continue
        if not isinstance(entry, dict):
            logger.warning("ui.json: bands entry for %s is not an object; dropped", collection)
            continue
        good = {}
        for field, value in entry.items():
            result = _checked_field(field, value) if field in BAND_FIELDS else None
            if result is None:
                logger.warning("ui.json: bands field %s.%s is not valid; dropped", collection, str(field)[:20])
            else:
                good[field] = result
        if good:
            checked[collection] = good
    return checked


def load(path=None, known=None):
    """Settings from `path` (default `~/.gizzstream/ui.json`). Defaults, and one log line, for a file that is
    missing or not a JSON object; a key of the wrong type keeps its default."""
    path = path or default_path()
    result = Settings()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        logger.info("No ui.json; using the defaults")
        return result
    except (OSError, ValueError) as e:
        logger.warning("ui.json could not be read (%s); using the defaults", type(e).__name__)
        return result
    if not isinstance(data, dict):
        logger.warning("ui.json is not a JSON object; using the defaults")
        return result
    checks = {"visuals": lambda v: isinstance(v, bool), "tour": lambda v: isinstance(v, bool),
              "art": lambda v: isinstance(v, bool),
              "seen_dial_hint": lambda v: isinstance(v, bool),
              "ambient_delay_s": _is_number, "brightness": _is_number, "fps_cap": _is_int}
    for key, ok in checks.items():
        if key not in data:
            continue
        if ok(data[key]):
            setattr(result, key, data[key])
        else:
            logger.warning("ui.json: %s has the wrong type; using the default", key)
    if "bands" in data:
        result.bands = validate_bands(data["bands"], known)
    result.file = data
    result.loaded = copy.deepcopy({key: getattr(result, key) for key in SETTING_KEYS})
    return result


def apply(settings):
    """Hand the checked band overrides to the theme (an empty mapping means the built-in values) and the `art`
    switch to the overlay."""
    theme.set_overrides(settings.bands or None)
    overlay.set_enabled(settings.art)


def _keep_broken(path):
    """Rename a file that exists but is not a JSON object to `ui.json.broken` (an older copy is replaced), so the
    save that follows does not lose what the owner wrote. A missing or readable file is left alone. A rename that
    fails logs the error type and goes on. Returns False when the file exists but cannot be read (e.g. permission
    denied): it may be good, so the save must not replace it; one line with the error type is logged."""
    try:
        with open(path, encoding="utf-8") as f:
            broken = not isinstance(json.load(f), dict)
    except ValueError:
        broken = True
    except FileNotFoundError:
        return True
    except OSError as e:
        logger.warning("ui.json could not be read, so it is not replaced (%s, code %s)", type(e).__name__, e.errno)
        return False
    if not broken:
        return True
    try:
        os.replace(path, path + ".broken")
    except OSError as e:
        logger.warning("ui.json could not be kept as ui.json.broken (%s, code %s)", type(e).__name__, e.errno)
    return True


def save(settings, path=None):
    """Write the settings to a temp file in the folder, then `os.replace` it, so a reader never sees half a file.
    Returns False, with a log line of the error type, when it cannot write: a full disk must not stop the box.

    The file is rewritten as it was loaded (unknown keys, a bad band entry, a wrong-typed value stay as the owner
    wrote them); only a key that differs from what `load` read takes the new value. Settings that were not read from
    a file (none, or a broken one) are written whole, and a broken file is first kept as `ui.json.broken`."""
    path = str(path or default_path())
    if not _keep_broken(path):
        return False
    out = dict(settings.file)
    for key in SETTING_KEYS:
        value = getattr(settings, key)
        if key == "art":
            # The app never adds `art` by itself: a new, broken or art-less file stays without it unless it changed,
            # and an owner's own `art` line is already in `out`.
            if value != settings.loaded.get(key, True):
                out[key] = value
        elif key not in settings.loaded or value != settings.loaded[key]:
            out[key] = value
    folder = os.path.dirname(path)
    temp = None
    try:
        os.makedirs(folder, exist_ok=True)
        fd, temp = tempfile.mkstemp(dir=folder, prefix=FILE + ".")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1)
            f.write("\n")
        os.replace(temp, path)
        return True
    except OSError as e:
        logger.warning("ui.json could not be saved (%s, code %s)", type(e).__name__, e.errno)
        if temp is not None and os.path.exists(temp):
            os.unlink(temp)
        return False
