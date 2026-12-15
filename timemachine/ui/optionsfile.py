"""The one way the new UI writes the options file: every key kept, written by temp file, `fsync` and rename.

Standard library only and nothing from `timemachine`, so `tools/ui_switch.py` can load it by file path when the
package itself cannot import.
"""
import json
import os
import stat
import tempfile


def _read(target):
    """The file's options as a dict: {} when it is missing, ValueError when it is not a JSON object."""
    try:
        with open(target) as f:
            options = json.load(f)
    except FileNotFoundError:
        return {}
    except ValueError:
        raise ValueError("the options file is not JSON") from None
    if not isinstance(options, dict):
        raise ValueError("the options file is not a JSON object")
    return options


def update_options(path, changes):
    """Sets the keys of `changes` in the options file and returns the whole dict written.

    Every other key keeps its value and type, so a login value the app does not know stays as it is. The write
    goes through a temp file in the folder of the real file (a symlink keeps its link; `/tmp` can be another
    filesystem), with the old file mode, flushed to disk before the rename, so a power cut leaves the old file or
    the new one and the service never reads half a file. A missing file starts as `{}` and is created at 0o600,
    since it can hold logins. A file that is not a JSON object raises ValueError and nothing is written. Values
    are never logged or printed.
    """
    target = os.path.realpath(path)
    options = _read(target)
    options.update(changes)
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode)
    except FileNotFoundError:
        mode = 0o600
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".options-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(options, indent=1))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temp, mode)
        os.replace(temp, target)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise
    return options
