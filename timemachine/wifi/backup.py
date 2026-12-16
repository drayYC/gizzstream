"""The backup of the networks the box joined: a small JSON file that survives a damaged NetworkManager profile folder.

The file holds Wi-Fi passwords, so the file is 0600 (its folder is 0700 only when this module creates it), replaced
whole (temp file, fsync, rename, folder fsync), and no error or log line here carries a value from it.
"""

import json
import logging
import os
import tempfile
from collections import namedtuple

from timemachine.wifi.nm import Saved, valid_ssid

logger = logging.getLogger(__name__)

PATH = os.path.join(os.path.expanduser("~"), ".gizzstream", "wifi-backup.json")
MAX = 5
VERSION = 1
SECURITIES = ("wpa-psk", "sae", "none")
PASSWORD_LENGTHS = range(8, 65)  # 8 to 63 characters, or the 64 hex digits of a raw key

Entry = namedtuple("Entry", "ssid password hidden security joined")


def _entry(raw):
    """An Entry from one decoded JSON item, or None when the item breaks the schema."""
    if not isinstance(raw, dict):
        return None
    ssid, password, hidden = raw.get("ssid"), raw.get("password"), raw.get("hidden")
    security, joined = raw.get("security"), raw.get("joined")
    if not valid_ssid(ssid) or security not in SECURITIES or not isinstance(hidden, bool):
        return None
    if isinstance(joined, bool) or not isinstance(joined, int) or joined < 0:
        return None
    if security == "none":
        password_ok = password is None
    else:
        password_ok = (isinstance(password, str) and len(password) in PASSWORD_LENGTHS
                       and not any(ord(c) < 32 or ord(c) == 127 for c in password))
    return Entry(ssid, password, hidden, security, joined) if password_ok else None


def load(path):
    """The saved networks, newest first. A missing, unreadable or invalid file is no backup; bad entries are dropped."""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as e:
        if not isinstance(e, FileNotFoundError):
            logger.warning("wifi backup unreadable: %s", type(e).__name__)
        return ()
    items = data.get("networks") if isinstance(data, dict) and data.get("version") == VERSION else None
    if not isinstance(items, list):
        logger.warning("wifi backup has an unknown layout")
        return ()
    entries, seen = [], set()
    for item in items:
        entry = _entry(item)
        if entry is not None and entry.ssid not in seen:
            seen.add(entry.ssid)
            entries.append(entry)
    return tuple(entries[:MAX])


def write(path, entries):
    """Replaces the file with `entries` (at most MAX, in the given order) so a reader sees the old or the new, whole."""
    folder = os.path.dirname(path)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    body = {"version": VERSION, "networks": [e._asdict() for e in entries[:MAX]]}
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".wifi-backup-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(body, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise
    folder_fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(folder_fd)
    finally:
        os.close(folder_fd)


def remember(path, saved, now):
    """Puts `saved` first in the backup, stamped `now`. True when the file was written.

    Nothing is written when the network is already first with the same password, hidden flag and security."""
    new = _entry({**saved._asdict(), "joined": int(now)})
    if new is None:
        logger.warning("wifi backup skipped a network it cannot restore")
        return False
    entries = load(path)
    if entries and Saved(*entries[0][:4]) == saved:
        return False
    write(path, (new,) + tuple(e for e in entries if e.ssid != saved.ssid))
    return True
