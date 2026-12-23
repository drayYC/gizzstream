"""pytest plugin: refuses, before it happens, a delete, rename or write outside this run's temporary folder.

Covers the pytest process, threads included, not programs a test starts (those inherit the temporary HOME).
Refusals are also logged, as the code under test may swallow the error.
"""
import os
import sys

ROOT = os.path.realpath(os.environ["ONLY_TEMP_ROOT"])
LOG = os.path.join(ROOT, "outside.log")
# event: positions of the paths, position of each path's dir_fd (None: it has none)
EVENTS = {"os.remove": ((0, 1),), "os.rmdir": ((0, 1),), "os.rename": ((0, 2), (1, 3)), "shutil.rmtree": ((0, 1),),
          "os.mkdir": ((0, 2),), "os.symlink": ((1, 2),), "os.link": ((1, 3),), "os.truncate": ((0, None),),
          "os.chmod": ((0, 2),), "shutil.move": ((0, None), (1, None)), "open": ((0, None),)}
WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
for name in ("HOME", "TMPDIR"):
    assert os.path.realpath(os.environ[name]).startswith(ROOT + os.sep), name


def outside(path):
    if isinstance(path, int) or path is None:
        return False
    path = os.path.abspath(os.fsdecode(path))
    # The parent is resolved, not the last part: removing a link removes the link itself.
    real = os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))
    return not (real + os.sep).startswith(ROOT + os.sep) and not real.startswith("/dev/")


def guard(event, args):
    if event not in EVENTS:
        return
    if event == "open" and not (isinstance(args[2], int) and args[2] & WRITES):
        return
    for at, fd_at in EVENTS[event]:
        # With a folder descriptor the path is relative to it: shutil.rmtree, already judged by its own event.
        if fd_at is not None and len(args) > fd_at and isinstance(args[fd_at], int) and args[fd_at] >= 0:
            continue
        if outside(args[at]):
            with_test = os.environ.get("PYTEST_CURRENT_TEST", "outside a test")
            fd = os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
            os.write(fd, f"{event} {args[at]!r} during {with_test}\n".encode())
            os.close(fd)
            raise PermissionError(f"outside the temporary folder: {event} {args[at]!r}")


sys.addaudithook(guard)


def pytest_collection_modifyitems(config, items):
    """ONLY_TEMP_SHARD=i/n keeps every n-th test, from the i-th (0-based): together the parts are the whole file."""
    shard = os.environ.get("ONLY_TEMP_SHARD")
    if shard:
        i, n = map(int, shard.split("/"))
        items[:] = items[i::n]
