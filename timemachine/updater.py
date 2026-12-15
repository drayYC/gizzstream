"""Moves the box to the tip of its update branch.

Standard library only, and nothing else from this package. Git replaces the files of this
package while this module runs, and going back after a power cut has to work even when the
rest of the package no longer imports. Every import therefore sits at the top of the file.
"""
import argparse
import contextlib
import datetime
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from collections import namedtuple

DEFAULT_BRANCH = "stable"
SERVICE = "timemachine.service"
FINAL_STATES = ("up_to_date", "offline", "failed", "rolled_back", "done")
# sudo -n never waits for a password. These lines must match the rule that install_service.sh
# writes, letter for letter.
RESTART = ["sudo", "-n", "systemctl", "restart", SERVICE]
NEEDS_RULE = "This box may not restart itself without a password. Run timemachine/bin/trixie/install_service.sh once."

# Seconds a command has to end after SIGTERM, and again after SIGKILL.
KILL_GRACE = 5

# Time limits in seconds. The download is kept short enough that a check and a download
# together stay inside what the screen waits for. A slow pip install is not a failure.
LS_REMOTE_LIMIT = 15
FETCH_LIMIT = 120
GIT_LIMIT = 60
PIP_LIMIT = 600
RESTART_LIMIT = 120
SHOW_LIMIT = 5
# Recovery runs before every start of the program and systemd gives that step 300 s, so it has
# its own, smaller limits: 240 s in all, and at most 180 s of that for pip.
RECOVER_LIMIT = 240
RECOVER_PIP_LIMIT = 180

# How far an update got. It decides how a failure ends: nothing has moved before the journal;
# between the journal and the end of the checkout the files may be half changed but the running
# program is still the old one; after the checkout the new version may already be running.
NOTHING_MOVED, JOURNAL_WRITTEN, CHECKED_OUT, CONFIRMED = range(4)

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMIT = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")

Result = namedtuple("Result", "state local remote message")
Outcome = namedtuple("Outcome", "code out how")  # code is None when the command did not finish


def log(message):
    print(message, flush=True)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")


# --- running commands ------------------------------------------------------------------


def run_command(args, timeout, **popen):
    """Like subprocess.run, but the time limit ends the command's whole process group.

    A plain subprocess.run leaves git's helpers and any grandchild running after the limit,
    and they could still be writing when going back starts.
    """
    if popen.pop("capture_output", False):
        popen["stdout"] = subprocess.PIPE
        popen["stderr"] = subprocess.PIPE
    popen.setdefault("stdin", subprocess.DEVNULL)
    proc = subprocess.Popen(args, start_new_session=True, **popen)
    try:
        out, err = proc.communicate(timeout=timeout)
    except BaseException as error:
        _end_group(proc)
        for pipe in (proc.stdout, proc.stderr):
            if pipe:
                pipe.close()
        if isinstance(error, subprocess.TimeoutExpired):
            raise subprocess.TimeoutExpired(args, timeout) from None
        raise
    return subprocess.CompletedProcess(args, proc.returncode, out, err)


def _end_group(proc):
    """SIGTERM, then SIGKILL, to the group the command started. Returns when it is gone."""
    group = proc.pid  # the command is the leader of its own session
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(group, sig)
        except ProcessLookupError:
            pass
        except PermissionError:
            # sudo runs as root and may not be signalled. Nothing is lost by not waiting:
            # systemd, not systemctl, does the restart.
            return
        if _group_gone(proc, group):
            return


def _group_gone(proc, group):
    end = time.monotonic() + KILL_GRACE
    while True:
        proc.poll()  # a dead leader stays visible to killpg until it is reaped
        try:
            os.killpg(group, 0)
        except ProcessLookupError:
            return True
        except PermissionError:
            return False
        if time.monotonic() >= end:
            return False
        time.sleep(0.02)


def git_env():
    """The environment for git: no prompts, no side locks, English, and no repository from outside."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", LC_ALL="C")
    return env


def label(args):
    """The command's name for the log: at most two words, never an address or a path."""
    if args[0] == "sudo":
        # -n only says "never ask for a password"; the log names the command it guards
        words = [a for a in args[1:] if a != "-n"]
    else:
        words = [os.path.basename(args[0])] + list(args[1:2])
    return " ".join(words[:2])


# --- files -----------------------------------------------------------------------------


def default_data_dir():
    return os.path.join(os.path.expanduser("~"), ".gizzstream")


def read_branch(options_path):
    """The UPDATE_BRANCH option. The options file is read here, not through `config`, which
    loads third-party packages and runs sudo commands."""
    try:
        with open(options_path, encoding="utf-8") as f:
            value = json.load(f).get("UPDATE_BRANCH")
    except (OSError, ValueError, AttributeError):
        return DEFAULT_BRANCH
    if isinstance(value, str) and value.strip():
        return value.strip()
    return DEFAULT_BRANCH


def write_json(path, data):
    write_file(path, json.dumps(data))


def write_file(path, text):
    """Write to a temp file in the same folder, flush it to disk, then rename it over `path`,
    so that a reader never sees half of it."""
    folder = os.path.dirname(path)
    fd, temp = tempfile.mkstemp(dir=folder, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(temp)
        raise


def sync_folder(folder):
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class UpdateLock:
    """A kernel lock on a file: it ends with the process that holds it, however it dies."""

    def __init__(self, path):
        self.path = path
        self.fd = None

    def acquire(self):
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)  # not inherited by children
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return False
        self.fd = fd
        return True

    def release(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


# --- the updater -----------------------------------------------------------------------


class StepFailed(Exception):
    """A step failed. The message is the plain sentence that goes into update.json."""


class Updater:
    def __init__(
        self,
        repo=None,
        data_dir=None,
        options_path=None,
        pip=None,
        run=run_command,
        clock=time.monotonic,
        sleep=time.sleep,
        health_wait=180,
        stay_up=30,
    ):
        home = os.path.expanduser("~")
        self.repo = str(repo or REPO)
        self.data_dir = str(data_dir or default_data_dir())
        self.options_path = str(options_path or os.path.join(home, ".timemachine_options.txt"))
        self.pip = str(pip or os.path.join(sys.prefix, "bin", "pip"))
        self.run = run
        self.clock = clock
        self.sleep = sleep
        self.health_wait = health_wait
        self.stay_up = stay_up
        self.state_path = os.path.join(self.data_dir, "update.json")
        self.journal_path = os.path.join(self.data_dir, "update-in-progress.json")
        self.health_path = os.path.join(self.data_dir, "healthy")
        self.lock = UpdateLock(os.path.join(self.data_dir, "update.lock"))
        self.branch = DEFAULT_BRANCH
        self.local = None  # the commit the box is on
        self.to = None  # the commit it is moving to
        self.stage = NOTHING_MOVED
        self.pip_started = False
        self.notice_path = os.path.join(self.data_dir, "rolled-back")
        self.cut = None  # the journal of an update that was cut off, while it is being undone
        self.recovery_ends = None  # when the time for a recovery is used up; None outside one
        self.out_of_time = False

    # -- commands

    def _exec(self, args, timeout, **popen):
        if self.recovery_ends is not None:
            timeout = min(timeout, self.recovery_ends - self.clock())
            if self.out_of_time or timeout <= 0:
                log(f"{label(args)}: not run, out of time")
                return Outcome(None, "", "out of time")
        try:
            done = self.run(args, timeout, **popen)
        except subprocess.TimeoutExpired:
            outcome = Outcome(None, "", "timed out")
        except OSError:
            outcome = Outcome(None, "", "could not be run")
        else:
            code = done.returncode
            outcome = Outcome(code, done.stdout or "", "" if code == 0 else f"exit code {code}")
        log(f"{label(args)}: {outcome.how or 'ok'}")  # never the command's own text
        if self.recovery_ends is not None and outcome.how == "timed out":
            self.out_of_time = True  # ending it took time too: start nothing else
        return outcome

    def _git(self, args, timeout):
        return self._exec(
            ["git"] + args,
            timeout,
            cwd=self.repo,
            env=git_env(),
            capture_output=True,
            encoding="utf-8",
            errors="surrogateescape",
        )

    @staticmethod
    def _must(outcome, step):
        if outcome.code != 0:
            raise StepFailed(f"{step} failed: {outcome.how}.")
        return outcome

    # -- check

    def check(self):
        """Compare this box with the remote branch. Writes nothing."""
        self.branch = read_branch(self.options_path)
        head = self._git(["rev-parse", "HEAD"], GIT_LIMIT)
        local = head.out.strip()
        if head.code != 0 or not COMMIT.fullmatch(local):
            return Result("failed", None, None, f"Reading the installed version failed: {head.how or 'no commit'}.")
        branch = self.branch
        valid = not branch.startswith("-") and self._git(["check-ref-format", f"refs/heads/{branch}"], GIT_LIMIT).code == 0
        if not valid:
            return Result("failed", local, None, f"The update branch name {branch!r} is not valid.")
        ref = f"refs/heads/{branch}"
        listing = self._git(["ls-remote", "origin", ref], LS_REMOTE_LIMIT)
        if listing.code != 0:
            return Result("offline", local, None, f"Could not reach the remote: {listing.how}.")
        remote = None
        for line in listing.out.splitlines():
            commit, _, name = line.partition("\t")
            if name == ref and COMMIT.fullmatch(commit):  # a short name also matches x/<name>
                remote = commit
        if remote is None:
            return Result("failed", local, None, f"The branch {branch} does not exist on the remote.")
        if remote == local:
            return Result("up_to_date", local, remote, "Already up to date.")
        return Result("available", local, remote, "An update is available.")

    # -- apply

    def apply(self):
        """Move to the tip of the branch. Returns 0 only for up_to_date and done."""
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            if not self.lock.acquire():
                log("Another update or recovery is running.")
                return 1
        except Exception:
            # Nothing can be recorded without the folder and the lock, and a record written
            # without the lock could overwrite the progress of an update that is running.
            log(traceback.format_exc())
            return 1
        try:
            return self._apply()
        except Exception:
            # Only the last record of a failed update can get here: its own write failed.
            log(traceback.format_exc())
            self._best_effort(lambda: self._state("failed", "The update stopped on an unexpected error."))
            return 1
        finally:
            self.lock.release()

    def _apply(self):
        self.stage, self.pip_started = NOTHING_MOVED, False
        try:
            self._state("checking")
            if os.path.exists(self.journal_path):
                return self._after_a_cut()
            result = self.check()
            self.local, self.to = result.local, result.remote
            if result.state != "available":
                self._state(result.state, result.message)
                return 0 if result.state == "up_to_date" else 1
            self._state("available")
            self._require_restart_rule()
            self._require_fit_tree()
            self._state("downloading")
            self._download()
            self._require_safe_move()
            needs_pip = self._install_files_changed()
            self.stage = JOURNAL_WRITTEN  # set first: a journal that was half written still has to go
            self._write_journal(pip=False)
            self._must(self._git(["checkout", "--no-overwrite-ignore", "--detach", self.to], GIT_LIMIT), "The checkout")
            self.stage = CHECKED_OUT
            if needs_pip:
                self._write_journal(pip=True)
                self.pip_started = True
                self._state("installing")
                self._must(self._exec([self.pip, "install", "-e", "."], PIP_LIMIT, cwd=self.repo), "The install")
            self._state("restarting")
            with contextlib.suppress(FileNotFoundError):
                os.remove(self.health_path)
            self._must(self._exec(RESTART, RESTART_LIMIT), "The restart")
            self._wait_for_mark()
            self._stay_up()
            os.sync()
            self._remove_journal()
            self.stage = CONFIRMED
            self._state("done")
            return 0
        except StepFailed as stop:
            return self._end_failed(str(stop))
        except Exception:
            log(traceback.format_exc())
            return self._end_failed("The update stopped on an unexpected error.")

    def _require_restart_rule(self):
        """Fail before anything moves when the box has no password-free entry for the restart.

        A pass does not prove the installed rule: sudo -l also succeeds after a recent password
        or for any other password-free entry. It catches a box that never had the installer run.
        A restart that fails later is still handled as before.
        """
        asked = self._exec(["sudo", "-n", "-l", "systemctl", "restart", SERVICE], START_LIMIT)
        if asked.code != 0:
            raise StepFailed(NEEDS_RULE)

    def _after_a_cut(self):
        """An earlier update was cut off while the program kept running. Go back, then restart so
        that the restored version runs. A journal that changed no file leads to no restart."""
        try:
            changed = self._undo_cut()
        except Exception as error:
            log(traceback.format_exc())
            if os.path.exists(self.journal_path):
                why = str(error) if isinstance(error, StepFailed) else "the files could not be put back"
                return self._leave_for_recovery("An earlier update was cut off.", why)
            changed = True  # only the last step failed: the files are back
        if changed and self._exec(RESTART, RESTART_LIMIT).code != 0:
            self._best_effort(lambda: self._state("rolled_back", "An earlier update was cut off and undone. Restarting failed."))
        return 1

    # -- a failed update

    def _end_failed(self, reason):
        """End an update that went wrong, by how far it got. Always returns the exit code 1."""
        if self.stage == NOTHING_MOVED:
            self._state("failed", reason)
            return 1
        if self.stage == CONFIRMED:
            log("The update is in place, but its last record could not be written.")
            return 1
        try:
            self.restore(self.local, self.to)
            self.reinstall()
        except Exception as error:
            log(traceback.format_exc())
            return self._leave_for_recovery(reason, str(error) if isinstance(error, StepFailed) else "the files could not be put back")
        try:
            return self._finish_going_back(reason)
        except Exception:
            log(traceback.format_exc())
            return self._leave_for_recovery(reason, "the going back could not be finished")

    def _finish_going_back(self, reason):
        """The files are back. Make that durable, then end the update the way its stage says."""
        os.sync()  # before the journal goes: it is the only thing that says the files may be mixed
        if self.stage == JOURNAL_WRITTEN:
            # The program still running is the old version, and its files are back.
            self._remove_journal()
            self._state("failed", reason)
            return 1
        self._state("rolled_back", reason)
        self._remove_journal()
        if self._exec(RESTART, RESTART_LIMIT).code != 0:
            self._best_effort(lambda: self._state("rolled_back", f"{reason} Restarting the earlier version failed too."))
        # After the restart returns, so that the failing version cannot use the notice up.
        self._best_effort(self._write_notice)
        return 1

    # -- recovery

    def recover(self):
        """Finish going back after an update was cut off. Exit code 0 when there is nothing to do.

        With no journal it runs no command and writes nothing, not even the folder: every normal
        start of the program passes through here.
        """
        if not os.path.exists(self.journal_path):
            return 0
        try:
            if not self.lock.acquire():
                log("An update is running and restarts the program itself.")
                return 0
            try:
                return self._recover() if os.path.exists(self.journal_path) else 0  # it may have just ended
            finally:
                self.lock.release()
        except Exception:
            log(traceback.format_exc())
            return 1

    def _recover(self):
        try:
            self._undo_cut()
            return 0
        except Exception:
            log(traceback.format_exc())
            return self._count_failure()

    def _undo_cut(self):
        """Go back after a cut. Needs the lock. Returns True if files were put back and False if
        none were touched. Raises when going back fails; the journal then stays."""
        self.recovery_ends, self.out_of_time = self.clock() + RECOVER_LIMIT, False
        try:
            self.cut = self._read_journal()
            if self.cut is None:
                # It names nothing to go back to, and keeping it would block every later update.
                self._leave_alone("The note about the unfinished update could not be read, so no file was changed.")
                return False
            self.local, self.to, self.pip_started = self.cut["from"], self.cut["to"], self.cut["pip"]
            head = self._git(["rev-parse", "HEAD"], GIT_LIMIT)
            if head.code == 0 and head.out.strip() not in (self.local, self.to):
                self._leave_alone("The files were changed by hand after an update was cut off, so they were left as they are.")
                return False
            self.restore(self.local, self.to)
            self.reinstall()
            os.sync()
            self._state("rolled_back", "An update was cut off and the earlier version was put back.")
            self._best_effort(self._write_notice)
            self._remove_journal()
            return True
        finally:
            self.recovery_ends = None

    def _read_journal(self):
        """The journal as a dict, or None when it names no two full commits."""
        try:
            with open(self.journal_path, encoding="utf-8") as f:
                data = json.load(f)
            commits = [data.get("from"), data.get("to")]
        except (OSError, ValueError, AttributeError):
            return None
        if not all(isinstance(c, str) and COMMIT.fullmatch(c) for c in commits):
            return None
        failures = data.get("failures")
        return {"from": commits[0], "to": commits[1], "pip": data.get("pip") is True, "failures": failures if type(failures) is int else 0}

    def _leave_alone(self, message):
        self._best_effort(lambda: self._state("failed", message))
        self._remove_journal()

    def _count_failure(self):
        """Going back failed at this start. After the third, stop trying so that no start is slowed for ever."""
        if self.cut is None:
            return 1
        failures = self.cut["failures"] + 1
        if failures >= 3:
            self._best_effort(lambda: self._state("failed", "Going back after a cut-off update failed three times, so it was given up."))
            self._best_effort(self._remove_journal)
        else:
            self._best_effort(lambda: self._write_journal(self.cut["pip"], failures))
        return 1

    def _leave_for_recovery(self, reason, why):
        """Going back failed. Free the lock, then restart so that the recovery of that start tries
        again: with the lock still held it would do nothing. Nothing is written after the release,
        because whoever holds the lock is the only writer."""
        self._best_effort(lambda: self._state("failed", f"{reason} Going back failed: {why.rstrip('.')}."))
        self.lock.release()
        # --no-block: a waiting restart would last as long as the recovery it starts.
        self._best_effort(lambda: self._exec(["sudo", "-n", "systemctl", "restart", "--no-block", SERVICE], RESTART_LIMIT))
        return 1

    @staticmethod
    def _best_effort(action):
        try:
            action()
        except Exception:
            log(traceback.format_exc())

    def restore(self, origin, target):
        """Put the files back to `origin` from whatever a move to `target` left behind.

        Only tracked files are rewritten and git clean is never run, so ignored and untracked
        files stay. It gives the same result however often it runs.
        """
        for name in ("index.lock", "HEAD.lock"):  # ours: apply refused to start with an index.lock
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(self.repo, ".git", name))
        # Rebuilds git's index whatever state it was in, and makes git see the files the new
        # version added as its own, so that the next step deletes them.
        self._must(self._git(["read-tree", target], GIT_LIMIT), "Resetting git's index")
        self._must(self._git(["checkout", "-f", "--detach", origin], GIT_LIMIT), "Restoring the files")

    def reinstall(self):
        """Run pip again for the earlier version, if the update had started it. Offline, so no build tools are downloaded."""
        if self.pip_started:
            install = [self.pip, "install", "--no-build-isolation", "-e", "."]
            limit = PIP_LIMIT if self.recovery_ends is None else RECOVER_PIP_LIMIT
            self._must(self._exec(install, limit, cwd=self.repo), "The install of the earlier version")

    def _write_notice(self):
        write_json(self.notice_path, {"from": self.local, "to": self.to, "time": now()})

    def _state(self, state, message=""):
        record = {"state": state, "from": self.local, "to": self.to, "time": now(), "message": message}
        write_json(self.state_path, record)
        log(f"State: {state}" + (f". {message}" if message else ""))

    def _write_journal(self, pip, failures=0):
        write_json(self.journal_path, {"from": self.local, "to": self.to, "pip": pip, "failures": failures})
        sync_folder(self.data_dir)

    def _remove_journal(self):
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.journal_path)
        sync_folder(self.data_dir)

    def _require_fit_tree(self):
        if os.path.exists(os.path.join(self.repo, ".git", "index.lock")):
            raise StepFailed("Refused: git is in use here (index.lock exists).")
        status = self._must(self._git(["status", "--porcelain", "--untracked-files=no"], GIT_LIMIT), "Reading the file status")
        if status.out.strip():
            raise StepFailed("Refused: tracked files have local edits.")

    def _download(self):
        fetch = ["fetch", "--no-tags", "--no-auto-maintenance", "--refmap=", "origin", f"refs/heads/{self.branch}"]
        self._must(self._git(fetch, FETCH_LIMIT), "The download")
        tip = self._must(self._git(["rev-parse", "--verify", "FETCH_HEAD^{commit}"], GIT_LIMIT), "Reading the download")
        if not COMMIT.fullmatch(tip.out.strip()):
            raise StepFailed("Reading the download failed: no commit.")
        self.to = tip.out.strip()

    def _require_safe_move(self):
        """Refuse a move that cannot be undone: going back deletes the files the new version adds."""
        ancestor = self._git(["merge-base", "--is-ancestor", self.local, self.to], GIT_LIMIT)
        if ancestor.code == 1:
            raise StepFailed("Refused: the new version does not continue from this one.")
        self._must(ancestor, "Comparing the versions")
        added = self._git(["diff", "--name-only", "--diff-filter=A", "--no-renames", "-z", self.local, self.to], GIT_LIMIT)
        self._must(added, "Listing the new files")
        for name in filter(None, added.out.split("\0")):
            if self._in_the_way(name):
                raise StepFailed(f"Refused: {name} is already here and the new version adds it.")

    def _in_the_way(self, name):
        parts = name.split("/")
        for end in range(1, len(parts)):  # a file where a folder is needed
            folder = os.path.join(self.repo, *parts[:end])
            if os.path.lexists(folder) and (os.path.islink(folder) or not os.path.isdir(folder)):
                return True
        return os.path.lexists(os.path.join(self.repo, name))

    def _install_files_changed(self):
        diff = ["diff", "--name-only", self.local, self.to, "--", "setup.py", "requirements.txt"]
        return bool(self._must(self._git(diff, GIT_LIMIT), "Comparing the install files").out.strip())

    # -- health

    def _mark(self):
        try:
            with open(self.health_path, encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return None

    def _wait_for_mark(self):
        deadline = self.clock() + self.health_wait
        while self._mark() != self.to:
            if self.clock() >= deadline:
                raise StepFailed(f"The new version did not start within {self.health_wait} seconds.")
            self.sleep(1)

    def _service_state(self):
        shown = self._exec(
            ["systemctl", "show", SERVICE, "--property=ActiveState,NRestarts,MainPID"],
            SHOW_LIMIT,
            capture_output=True,
            text=True,
        )
        if shown.code != 0:
            return None
        values = dict(line.split("=", 1) for line in shown.out.splitlines() if "=" in line)
        keys = ("ActiveState", "NRestarts", "MainPID")
        return {key: values[key] for key in keys} if all(key in values for key in keys) else None

    def _stay_up(self):
        """After the mark, the program must stay up. Choosing an artist replaces the process in
        place and rewrites the mark but keeps the pid, so only systemd's numbers show a crash."""
        end = self.clock() + self.stay_up
        first = None
        while True:
            now_values = self._service_state()
            if now_values is not None:
                if now_values["ActiveState"] != "active":
                    raise StepFailed("The new version stopped after it started.")
                if first is None:
                    first = now_values
                elif now_values != first:
                    raise StepFailed("The new version restarted after it started.")
            if self.clock() >= end:
                break
            self.sleep(1)
        if first is None:
            raise StepFailed("The state of the new version could not be read.")


# --- in the program: the health mark, the notice, the status screen ---------------------


def record_health(repo=None, data_dir=None):
    """Write the commit the program runs to `healthy`, or `unknown`. Never raises: it runs in the
    program's start, where the data folder may not exist yet and git may not work."""
    mark = "unknown"
    try:
        done = run_command(
            ["git", "rev-parse", "HEAD"],
            GIT_LIMIT,
            cwd=str(repo or REPO),
            env=git_env(),
            capture_output=True,
            encoding="utf-8",
            errors="surrogateescape",
        )
        if done.returncode == 0 and COMMIT.fullmatch(done.stdout.strip()):
            mark = done.stdout.strip()
        else:
            log(f"The running version is not known: git rev-parse exit code {done.returncode}.")
    except Exception as error:
        log(f"The running version is not known: git rev-parse {type(error).__name__}.")
    try:
        folder = str(data_dir or default_data_dir())
        os.makedirs(folder, exist_ok=True)
        write_file(os.path.join(folder, "healthy"), mark)
    except Exception as error:
        log(f"The health mark could not be written: {type(error).__name__}.")
    return mark


def take_rollback_notice(data_dir=None):
    """True if the notice was there and is now gone, so it shows once. Never raises. A notice
    that cannot be deleted gives False: showing it at every start would be worse than not
    showing it once."""
    try:
        os.remove(os.path.join(str(data_dir or default_data_dir()), "rolled-back"))
        return True
    except FileNotFoundError:
        return False
    except Exception as error:
        log(f"The rollback notice could not be removed: {type(error).__name__}.")
        return False


STATUS_TEXTS = {
    "checking": "Checking...",
    "available": "Updating...",
    "downloading": "Updating...",
    "installing": "Updating...",
    "restarting": "Restarting...",
    "up_to_date": "Up to date",
    "offline": "No network",
    "failed": "Update failed",
    "rolled_back": "Rolled back",
    "done": None,
}
START_LIMIT = 10
NO_NEW_RECORD = 30  # seconds the unit has to write a record
FOLLOW_LIMIT = 200
FINAL_TEXT_SECONDS = 5


def _read_record(path):
    """The progress record, or None when it is missing, unreadable or not one of ours."""
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) and record.get("state") in STATUS_TEXTS else None


def _last_line(text):
    """The last non-empty line of a command's error text, cut to 200 characters. Never more:
    the text of a failed command can hold an address."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1][:200] if lines else ""


def follow_update(show, data_dir=None, run=run_command, clock=time.monotonic, sleep=time.sleep):
    """Start the update unit and show its progress. Returns the final state, or None when it
    was still going after 200 s. Runs in the program's process: it takes no lock and writes no file."""
    path = os.path.join(str(data_dir or default_data_dir()), "update.json")
    old = _read_record(path)
    begin = clock()
    shown = []

    def say(text):
        if text is not None and (not shown or shown[-1] != text):
            shown.append(text)
            show(text)

    def hold(text):
        say(text)
        sleep(FINAL_TEXT_SECONDS)

    say(STATUS_TEXTS["checking"])
    why = None
    try:
        started = run(
            ["sudo", "-n", "systemctl", "start", "--no-block", "gizzstream-update"],
            START_LIMIT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
        )
        if started.returncode != 0:
            why = _last_line(started.stderr) or f"exit code {started.returncode}"
    except subprocess.TimeoutExpired:
        why = "timed out"
    except OSError:
        why = "could not be run"
    if why is not None:
        log(f"Could not start the update: {why}")
        hold(STATUS_TEXTS["failed"])
        return "failed"
    waiting_since = clock()
    changed = False
    running = old is not None and old["state"] not in FINAL_STATES  # an update already going has no 30 s rule
    while True:
        record = _read_record(path)
        if record is not None and record != old:
            changed = True
        if record is not None and (changed or running):
            state = record["state"]
            if state in FINAL_STATES:
                if STATUS_TEXTS[state] is not None:
                    hold(STATUS_TEXTS[state])
                return state
            say(STATUS_TEXTS[state])
        if not changed and not running and clock() - waiting_since >= NO_NEW_RECORD:
            hold(STATUS_TEXTS["failed"])
            return "failed"
        if clock() - begin >= FOLLOW_LIMIT:
            return None
        sleep(1)


# --- command line ----------------------------------------------------------------------


def describe(result):
    short = lambda commit: commit[:7] if commit else "none"  # noqa: E731
    if result.state == "up_to_date":
        return f"Up to date at {short(result.local)}."
    if result.state == "available":
        return f"Update available: {short(result.local)} -> {short(result.remote)}."
    return f"Could not check ({result.state}): {result.message}"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="gizzstream-update", description="Update this box.")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true", help="say whether an update is available")
    modes.add_argument("--apply", action="store_true", help="update now")
    modes.add_argument("--recover", action="store_true", help="finish going back after an update was cut off")
    args = parser.parse_args(argv)
    updater = Updater()
    if args.check:
        with contextlib.redirect_stdout(sys.stderr):  # the step log is not the answer
            result = updater.check()
        print(describe(result))
        return 0 if result.state in ("up_to_date", "available") else 1
    if args.recover:
        return updater.recover()
    return updater.apply()
