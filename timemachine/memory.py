"""Limits the C library's memory pools.

glibc gives each few threads a pool of its own and returns the memory late or never, which a box with 1 GB cannot
spare (GZ-D-069). Standard library only: this is loaded before everything else.
"""
import ctypes
import os

M_ARENA_MAX = -8  # from glibc's malloc.h
POOLS = 2


def limit_pools() -> str:
    """Asks the C library for at most two pools and returns what happened, for the log. Never raises."""
    try:
        # The owner's own setting wins. The C library reads an empty value as not set.
        if os.environ.get("MALLOC_ARENA_MAX"):
            return "left as the environment sets them"
        # None is the program's own C library, whatever its file is called.
        mallopt = getattr(ctypes.CDLL(None), "mallopt", None)
        if mallopt is None:  # macOS
            return "not limited: no mallopt here"
        if mallopt(M_ARENA_MAX, POOLS) == 0:  # mallopt's way of saying no
            return "not limited: refused"
        return f"limited to {POOLS}"
    except Exception as e:  # a saving of memory must not keep the box from starting
        return f"not limited: {type(e).__name__}"
