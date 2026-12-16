"""Tests for timemachine/updater.py.

Git is real: a bare remote, a work clone to push from, and the box's clone, all in
temporary folders. They are built once per run and copied for each test. `pip`, `sudo`
and `systemctl` are fakes that raise on any command they do not expect, and the real
`subprocess.Popen` refuses them, so a missed fake fails instead of running. Time is
fake: no test waits 30 s or 180 s.

Layout of the remote (the box starts on `main`, at the base commit):
    main          base commit: a.txt, setup.py, requirements.txt, .gitignore (ignores *.log, shows/)
    stable        base + a.txt changed, new.txt, newdir/inner.txt, added.log (ignored name, tracked)
    with-setup    base + setup.py changed
    with-reqs     base + requirements.txt changed
    diverged      not a descendant of the base commit
    x/shared      only a branch named x/shared; there is no `shared`
"""
import ast
import json
import logging
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import types
from collections import namedtuple
from datetime import datetime
from pathlib import Path

import pytest

from timemachine import updater

Updater = updater.Updater  # `main()` tests replace the module's name
ROOT = Path(__file__).resolve().parents[1]
FAKE_PIP = "/venv/bin/pip"
GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
}
STATE_FIELDS = {"state", "from", "to", "time", "message"}


# --- real git, built once ----------------------------------------------------------------


def git(cwd, *args, check=True, env=None):
    """Run the real git in `cwd` with a fixed identity and no user or system config."""
    full = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    full.update(GIT_IDENTITY)
    full.update(env or {})
    done = subprocess.run(["git", *args], cwd=cwd, env=full, capture_output=True, text=True, timeout=30)
    if check and done.returncode != 0:
        raise AssertionError(f"git {args} failed: {done.stderr}")
    return done.stdout.strip()


def commit(repo, files, message, force=False):
    for name, text in files.items():
        path = Path(repo) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", *(["-f"] if force else []), *files)
    git(repo, "commit", "-q", "-m", message)


@pytest.fixture(scope="session")
def template(tmp_path_factory):
    """The three repositories, built once. Tests get a copy."""
    root = tmp_path_factory.mktemp("updater-template")
    remote, work = root / "remote.git", root / "work"
    git(root, "init", "-q", "--bare", "-b", "main", str(remote))
    git(root, "init", "-q", "-b", "main", str(work))
    git(work, "remote", "add", "origin", str(remote))
    commit(work, {"README": "zero\n"}, "zero")
    zero = git(work, "rev-parse", "HEAD")
    base_files = {
        ".gitignore": "*.log\nshows/\n",
        "a.txt": "one\n",
        "setup.py": "setup one\n",
        "requirements.txt": "req one\n",
    }
    commit(work, base_files, "base")
    git(work, "push", "-q", "origin", "main")

    def branch(name, start, files, force=False):
        git(work, "checkout", "-q", "-b", name, start)
        commit(work, files, name, force=force)
        git(work, "push", "-q", "origin", name)

    branch("stable", "main", {"a.txt": "two\n", "new.txt": "new\n", "newdir/inner.txt": "inner\n", "added.log": "log\n"}, force=True)
    branch("with-setup", "main", {"setup.py": "setup two\n"})
    branch("with-reqs", "main", {"requirements.txt": "req two\n"})
    branch("diverged", zero, {"d.txt": "diverged\n"})
    branch("x/shared", "main", {"shared.txt": "shared\n"})
    git(work, "checkout", "-q", "main")
    git(root, "clone", "-q", "--no-hardlinks", "-b", "main", str(remote), str(root / "box"))
    return root


# --- fakes ------------------------------------------------------------------------------

Call = namedtuple("Call", "args timeout popen")


def name_of(call):
    """`git fetch`, `pip install`, `systemctl restart`: the first two words, without sudo and -n.

    The early check is `-l systemctl`."""
    args = [a for a in call.args if a not in ("sudo", "-n")]
    return f"{os.path.basename(args[0])} {args[1]}"


def finished(args, code=0, out="", err=""):
    return subprocess.CompletedProcess(args, code, out, err)


class FakeTime:
    """A clock that only moves when something sleeps. Events fire when their time comes."""

    def __init__(self):
        self.now = 1000.0
        self.events = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds
        for event in [e for e in self.events if e[0] <= self.now]:
            self.events.remove(event)
            event[1]()

    def at(self, delay, action):
        self.events.append((self.now + delay, action))


class FakeSystem:
    """The `run` given to Updater. Git is real; pip, sudo and systemctl are scripted.

    Every call is recorded. A command nobody expects raises. Set `git_hooks[<subcommand>]`
    to a function of the Call to replace one git command; set the handlers to change what
    pip, the restart and `systemctl show` do.
    """

    def __init__(self, world):
        self.world = world
        self.calls = []
        self.git_hooks = {}
        self.pip_handler = lambda call: finished(call.args)
        self.restart_handler = self.new_version_starts
        self.noblock_handler = lambda call: finished(call.args)
        self.rule_handler = lambda call: finished(call.args)  # the early check: sudo -n -l systemctl restart ...
        self.unexpected = []  # the code under test may swallow the AssertionError, so the fixture checks this
        self.show_handler = lambda call: finished(call.args, out=self.service_text())
        self.service = {"ActiveState": "active", "NRestarts": "0", "MainPID": "4242"}

    def service_text(self):
        return "".join(f"{key}={value}\n" for key, value in self.service.items())

    def new_version_starts(self, call):
        """The restart works: the new program writes its mark at once."""
        self.world.write_mark(self.world.head())
        return finished(call.args)

    def __call__(self, args, timeout, **popen):
        call = Call(list(args), timeout, popen)
        self.calls.append(call)
        if args[0] == "git":
            hook = self.git_hooks.get(args[1])
            return hook(call) if hook else updater.run_command(args, timeout, **popen)
        if args[0] == self.world.pip:
            return self.pip_handler(call)
        if args == ["sudo", "-n", "-l", "systemctl", "restart", updater.SERVICE]:
            return self.rule_handler(call)
        if args == ["sudo", "-n", "systemctl", "restart", updater.SERVICE]:
            return self.restart_handler(call)
        if args == ["sudo", "-n", "systemctl", "restart", "--no-block", updater.SERVICE]:
            return self.noblock_handler(call)
        if args[:3] == ["systemctl", "show", updater.SERVICE]:
            return self.show_handler(call)
        self.unexpected.append(args)
        raise AssertionError(f"unexpected command {args}")


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """No user git config, no real sync, and no real sudo, systemctl or pip."""
    for key, value in GIT_IDENTITY.items():
        monkeypatch.setenv(key, value)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "no-home"))
    monkeypatch.setattr(os, "sync", lambda: None)
    real_popen = subprocess.Popen

    class Guarded(real_popen):
        def __init__(self, args, *a, **kw):
            first = os.path.basename(str(args if isinstance(args, str) else args[0]))
            if first in ("sudo", "systemctl", "pip", "pip3"):
                raise AssertionError(f"a test tried to run {first}")
            super().__init__(args, *a, **kw)

    monkeypatch.setattr(subprocess, "Popen", Guarded)


class World:
    """One test's copy of the repositories, with the fakes wired to an Updater factory."""

    def __init__(self, root):
        self.root = root
        self.remote, self.work, self.box = root / "remote.git", root / "work", root / "box"
        self.home = root / "home"
        self.data = self.home / ".gizzstream"
        self.options = self.home / ".timemachine_options.txt"
        self.pip = FAKE_PIP
        self.time = FakeTime()
        self.fake = FakeSystem(self)
        self.base = git(self.box, "rev-parse", "HEAD")
        self.home.mkdir()

    def updater(self, **kwargs):
        args = dict(
            repo=self.box,
            data_dir=self.data,
            options_path=self.options,
            pip=self.pip,
            run=self.fake,
            clock=self.time.clock,
            sleep=self.time.sleep,
        )
        args.update(kwargs)
        return Updater(**args)

    def git(self, *args, **kw):
        return git(self.box, *args, **kw)

    def head(self):
        return self.git("rev-parse", "HEAD")

    def tip(self, branch):
        return git(self.remote, "rev-parse", f"refs/heads/{branch}")

    def option(self, branch):
        self.options.write_text(json.dumps({"UPDATE_BRANCH": branch}))

    def state(self):
        return json.loads((self.data / "update.json").read_text())

    def journal(self):
        path = self.data / "update-in-progress.json"
        return json.loads(path.read_text()) if path.exists() else None

    def write_mark(self, text):
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "healthy").write_text(text)

    def names(self):
        return [name_of(call) for call in self.fake.calls]

    def calls_named(self, name):
        return [call for call in self.fake.calls if name_of(call) == name]

    def snapshot(self):
        """HEAD, git's view and every file's bytes, for the tests that say nothing changed."""
        files = {}
        for path in sorted(self.box.rglob("*")):
            relative = path.relative_to(self.box)
            if relative.parts[0] != ".git" and path.is_file():
                files[str(relative)] = path.read_bytes()
        symbolic = self.git("symbolic-ref", "-q", "HEAD", check=False)
        return {"head": self.head(), "branch": symbolic, "status": self.git("status", "--porcelain", "--ignored"), "files": files}

    def go_offline(self):
        self.git("remote", "set-url", "origin", str(self.root / "gone.git"))


@pytest.fixture
def world(template, tmp_path):
    root = tmp_path / "w"
    shutil.copytree(template, root, symlinks=True)
    for clone in ("box", "work"):  # the copies still point at the template's remote
        git(root / clone, "remote", "set-url", "origin", str(root / "remote.git"))
    made = World(root)
    yield made
    assert made.fake.unexpected == []


def use_main_with(monkeypatch, world):
    """Make `main()` build the updater for this world's repositories."""
    monkeypatch.setattr(updater, "Updater", world.updater)


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    stat = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(stat) and not stat.startswith("Z")


# --- branch_option, import_is_light ------------------------------------------------------


def listed_ref(world):
    return [call.args[-1] for call in world.calls_named("git ls-remote")]


def test_branch_option__config_default(monkeypatch):
    from timemachine import config

    monkeypatch.setattr(config, "os_version", 11)
    assert config.default_options()["UPDATE_BRANCH"] == "stable" == updater.DEFAULT_BRANCH


def test_branch_option__default_is_stable(world):
    result = world.updater().check()
    assert listed_ref(world) == ["refs/heads/stable"]
    assert (result.state, result.remote) == ("available", world.tip("stable"))


def test_branch_option__another_branch(world):
    world.option("with-setup")
    result = world.updater().check()
    assert listed_ref(world) == ["refs/heads/with-setup"]
    assert (result.state, result.remote) == ("available", world.tip("with-setup"))


@pytest.mark.parametrize(
    "text",
    ["", "{", "not json", "[]", "{}", '{"UPDATE_BRANCH": ""}', '{"UPDATE_BRANCH": "  "}', '{"UPDATE_BRANCH": 5}', '{"UPDATE_BRANCH": null}'],
    ids=["empty", "cut-short", "not-json", "list", "no-key", "empty-value", "blank-value", "number", "null"],
)
def test_branch_option__unusable_file_means_stable(world, text):
    world.options.write_text(text)
    world.updater().check()
    assert listed_ref(world) == ["refs/heads/stable"]


def test_branch_option__missing_file_means_stable(world):
    assert not world.options.exists()
    world.updater().check()
    assert listed_ref(world) == ["refs/heads/stable"]


@pytest.mark.parametrize("name", ["a..b", "-x", "--upload-pack=evil", "a b", "x.lock", "a~1", "/lead", "a//b"])
def test_branch_option__bad_name_fails_without_asking_the_remote(world, name):
    world.option(name)
    result = world.updater().check()
    assert result.state == "failed" and name in result.message
    assert listed_ref(world) == []


def run_python(code, *args):
    """A child interpreter with no site packages and no environment, so only the stdlib is around."""
    return subprocess.run(
        [sys.executable, "-I", "-S", "-c", code, *args], capture_output=True, text=True, timeout=10, env={"PATH": "/usr/bin:/bin"}
    )


def test_import_is_light():
    code = (
        "import json, sys, threading\n"
        "before = set(sys.modules)\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "import timemachine.updater\n"
        "print(json.dumps({'new': sorted(set(sys.modules) - before), 'threads': threading.active_count()}))\n"
    )
    done = run_python(code)
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    foreign = [m for m in found["new"] if m.split(".")[0] not in sys.stdlib_module_names and not m.startswith("timemachine")]
    assert foreign == []
    assert [m for m in found["new"] if m.startswith("timemachine")] == ["timemachine", "timemachine.updater"]
    assert found["threads"] == 1


# --- running commands --------------------------------------------------------------------


def test_run_command__returns_output_and_code():
    done = updater.run_command(["sh", "-c", "echo hi; echo oops >&2; exit 3"], 5, capture_output=True, text=True)
    assert (done.returncode, done.stdout, done.stderr) == (3, "hi\n", "oops\n")


def test_run_command__has_no_standard_input():
    started = time.monotonic()
    assert updater.run_command(["cat"], 5).returncode == 0  # would block until the limit if stdin were ours
    assert time.monotonic() - started < 3


GRANDCHILD = (
    "import os, signal, sys, time\n"
    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
    "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
    "time.sleep(60)\n"
)
CHILD = (
    "import os, subprocess, sys, time\n"
    "open(sys.argv[1] + '/child', 'w').write(str(os.getpid()))\n"
    "subprocess.Popen([sys.executable, '-I', '-S', '-c', sys.argv[2], sys.argv[1] + '/grandchild'])\n"
    "time.sleep(60)\n"
)


def test_time_limit_ends_children(tmp_path, monkeypatch):
    """The grandchild ignores SIGTERM and holds the output pipe, so only SIGKILL ends it."""
    monkeypatch.setattr(updater, "KILL_GRACE", 1)
    started = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        updater.run_command([sys.executable, "-I", "-S", "-c", CHILD, str(tmp_path), GRANDCHILD], 2, capture_output=True)
    elapsed = time.monotonic() - started
    pids = [int((tmp_path / name).read_text()) for name in ("child", "grandchild")]
    assert [alive(pid) for pid in pids] == [False, False]
    assert 2.5 < elapsed < 8  # the limit, then the grace the grandchild used up


def test_time_limit_ends_children__refused_signals_end_the_wait_at_once(tmp_path, monkeypatch):
    """sudo may not be signalled: the limit still ends the wait, and the command is left alone."""
    monkeypatch.setattr(updater, "KILL_GRACE", 3)

    def refuse(group, sig):
        raise PermissionError

    monkeypatch.setattr(os, "killpg", refuse)
    started_procs = []
    guarded = subprocess.Popen

    class Tracked(guarded):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            started_procs.append(self)

    monkeypatch.setattr(subprocess, "Popen", Tracked)
    pidfile = tmp_path / "pid"
    started = time.monotonic()
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            updater.run_command(["sh", "-c", f"echo $$ > {pidfile}; exec sleep 30"], 1)
        assert time.monotonic() - started < 2.5
        pid = int(pidfile.read_text())
        assert alive(pid)
    finally:
        for proc in started_procs:  # the code under test left it running on purpose
            proc.kill()
            proc.wait(10)


# --- check -------------------------------------------------------------------------------


def run_check(world, monkeypatch, capsys):
    use_main_with(monkeypatch, world)
    capsys.readouterr()  # the direct calls a test made first
    code = updater.main(["--check"])
    return code, capsys.readouterr().out


def test_check_up_to_date(world, monkeypatch, capsys):
    world.option("main")
    assert world.updater().check().state == "up_to_date"
    code, out = run_check(world, monkeypatch, capsys)
    assert code == 0
    assert out.splitlines() == [f"Up to date at {world.base[:7]}."]
    assert not world.data.exists()


def test_check_available(world, monkeypatch, capsys):
    result = world.updater().check()
    assert (result.state, result.local, result.remote) == ("available", world.base, world.tip("stable"))
    code, out = run_check(world, monkeypatch, capsys)
    assert code == 0
    assert out.splitlines() == [f"Update available: {world.base[:7]} -> {world.tip('stable')[:7]}."]
    assert not world.data.exists()


def test_check_offline(world, monkeypatch, capsys):
    world.go_offline()
    assert world.updater().check().state == "offline"
    code, out = run_check(world, monkeypatch, capsys)
    assert code == 1 and out.count("\n") == 1 and "offline" in out
    assert not world.data.exists()


def test_check_offline__timeout(world):
    def too_slow(call):
        raise subprocess.TimeoutExpired(call.args, call.timeout)

    world.fake.git_hooks["ls-remote"] = too_slow
    result = world.updater().check()
    assert result.state == "offline" and "timed out" in result.message


def test_check_branch_missing(world, monkeypatch, capsys):
    world.option("nowhere")
    result = world.updater().check()
    assert result.state == "failed" and "nowhere" in result.message
    code, out = run_check(world, monkeypatch, capsys)
    assert code == 1 and "nowhere" in out and out.count("\n") == 1
    assert not world.data.exists()


def test_check_exact_branch(world):
    """The remote has x/shared and no `shared`: git's own matching must not find it."""
    world.option("shared")
    result = world.updater().check()
    assert result.state == "failed" and "shared" in result.message


def test_check_exact_branch__only_the_exact_name_is_taken(world):
    other = world.tip("x/shared")
    world.fake.git_hooks["ls-remote"] = lambda call: finished(call.args, out=f"{other}\trefs/heads/x/stable\n")
    assert world.updater().check().state == "failed"
    world.fake.git_hooks["ls-remote"] = lambda call: finished(call.args, out=f"{other}\trefs/heads/x/stable\n{world.base}\trefs/heads/stable\n")
    assert world.updater().check().remote == world.base


# --- apply: an update that works ---------------------------------------------------------


def test_apply_happy_path(world):
    tip = world.tip("stable")
    assert world.updater().apply() == 0
    assert world.head() == tip
    assert world.git("symbolic-ref", "-q", "HEAD", check=False) == ""  # detached
    assert (world.box / "a.txt").read_text() == "two\n"
    assert (world.box / "newdir" / "inner.txt").read_text() == "inner\n"
    state = world.state()
    assert (state["state"], state["from"], state["to"]) == ("done", world.base, tip)
    assert world.journal() is None
    assert len(world.calls_named("systemctl restart")) == 1


def test_apply_happy_path__each_command_has_its_limit(world):
    world.updater().apply()
    limits = {"git ls-remote": 15, "git fetch": 120, "systemctl restart": 120, "systemctl show": 5, "-l systemctl": 10}
    for call in world.fake.calls:
        name = name_of(call)
        assert call.timeout == limits.get(name, 60), name
        assert isinstance(call.args, list) and call.args[0] != "sh"


def test_apply_happy_path__git_runs_clean(world, monkeypatch):
    """No prompts, no side locks, English, and no repository chosen by the caller's environment."""
    monkeypatch.setenv("GIT_DIR", str(world.root / "elsewhere"))
    monkeypatch.setenv("GIT_WORK_TREE", str(world.root / "elsewhere"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(world.root / "elsewhere" / "index"))
    assert world.updater().apply() == 0
    for call in world.calls_named("git fetch"):
        env = call.popen["env"]
        assert (env["GIT_TERMINAL_PROMPT"], env["GIT_OPTIONAL_LOCKS"], env["LC_ALL"]) == ("0", "0", "C")
        assert not {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"} & set(env)
        assert call.popen["cwd"] == str(world.box)
    fetch = world.calls_named("git fetch")[0].args
    assert "--no-auto-maintenance" in fetch and fetch[-1] == "refs/heads/stable"


def test_apply_happy_path__the_journal_is_written_before_the_files_change(world):
    seen = []

    def checkout(call):
        seen.append((world.journal(), world.head()))
        return updater.run_command(call.args, call.timeout, **call.popen)

    world.fake.git_hooks["checkout"] = checkout
    world.updater().apply()
    tip = world.tip("stable")
    assert seen == [({"from": world.base, "to": tip, "pip": False, "failures": 0}, world.base)]
    checkout_call = world.calls_named("git checkout")[0].args
    assert checkout_call[-3:] == ["--no-overwrite-ignore", "--detach", tip]


def test_apply_happy_path__stale_mark_is_removed_before_the_restart(world):
    world.write_mark(world.tip("stable"))  # left by an earlier run of the same version
    seen = []

    def restart(call):
        seen.append((world.data / "healthy").exists())
        return world.fake.new_version_starts(call)

    world.fake.restart_handler = restart
    assert world.updater().apply() == 0
    assert seen == [False]


def test_apply_happy_path__mark_arrives_late(world):
    def restart(call):
        world.time.at(40, lambda: world.write_mark(world.head()))
        return finished(call.args)

    world.fake.restart_handler = restart
    started = world.time.now
    assert world.updater().apply() == 0
    assert world.time.now - started >= 70  # 40 s for the mark, then 30 s of stay-up


def test_apply_happy_path__service_is_read_for_thirty_seconds(world):
    started = world.time.now
    assert world.updater().apply() == 0
    shows = world.calls_named("systemctl show")
    assert 30 <= len(shows) <= 32
    assert 30 <= world.time.now - started <= 32
    assert shows[0].args[-1] == "--property=ActiveState,NRestarts,MainPID"


def test_apply_happy_path__untracked_and_ignored_files_are_not_edits(world):
    (world.box / "notes.txt").write_text("mine\n")
    (world.box / "shows").mkdir()
    (world.box / "shows" / "list.json").write_text("[1]\n")
    assert world.updater().apply() == 0
    assert (world.box / "notes.txt").read_text() == "mine\n"
    assert (world.box / "shows" / "list.json").read_text() == "[1]\n"


def test_apply_up_to_date(world):
    world.option("main")
    before = world.snapshot()
    assert world.updater().apply() == 0
    assert world.state()["state"] == "up_to_date"
    assert world.snapshot() == before
    assert not {"git fetch", "git checkout", "systemctl restart"} & set(world.names())
    assert world.journal() is None


def test_apply_offline(world):
    world.go_offline()
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert world.state()["state"] == "offline"
    assert world.snapshot() == before
    assert not {"git fetch", "git checkout", "systemctl restart"} & set(world.names())
    assert world.journal() is None


def test_apply_up_to_date__branch_missing_ends_failed(world):
    world.option("nowhere")
    assert world.updater().apply() == 1
    assert world.state()["state"] == "failed" and "nowhere" in world.state()["message"]
    assert "systemctl restart" not in world.names()


# --- states and files --------------------------------------------------------------------


def recorded_states(world, monkeypatch):
    records = []
    real = updater.write_json

    def spy(path, data):
        if os.path.basename(path) == "update.json":
            records.append(dict(data))
        real(path, data)

    monkeypatch.setattr(updater, "write_json", spy)
    return records


@pytest.mark.parametrize(
    "branch, expected",
    [
        ("stable", ["checking", "available", "downloading", "restarting", "done"]),
        ("with-setup", ["checking", "available", "downloading", "installing", "restarting", "done"]),
        ("main", ["checking", "up_to_date"]),
    ],
)
def test_state_sequence(world, monkeypatch, branch, expected):
    records = recorded_states(world, monkeypatch)
    world.option(branch)
    world.updater().apply()
    assert [r["state"] for r in records] == expected
    assert all(set(r) == STATE_FIELDS for r in records)
    assert all(isinstance(r["message"], str) for r in records)
    stamps = [datetime.fromisoformat(r["time"]) for r in records]
    assert stamps == sorted(stamps) and all(s.utcoffset().total_seconds() == 0 for s in stamps)
    assert all("." in r["time"] for r in records)  # microseconds
    if branch != "main":
        assert [(r["from"], r["to"]) for r in records[1:]] == [(world.base, world.tip(branch))] * (len(records) - 1)


def test_state_sequence__failed_ends_the_sequence(world, monkeypatch):
    records = recorded_states(world, monkeypatch)
    (world.box / "a.txt").write_text("mine\n")
    world.updater().apply()
    assert [r["state"] for r in records] == ["checking", "available", "failed"]
    assert all(set(r) == STATE_FIELDS for r in records)


def test_state_file_atomic(tmp_path, monkeypatch):
    path = tmp_path / "update.json"
    updater.write_json(str(path), {"state": "checking"})

    def broken(fd):
        raise OSError("disk went away")

    monkeypatch.setattr(os, "fsync", broken)
    with pytest.raises(OSError):
        updater.write_json(str(path), {"state": "downloading", "padding": "x" * 100000})
    assert json.loads(path.read_text()) == {"state": "checking"}
    assert os.listdir(tmp_path) == ["update.json"]


def test_state_file_atomic__a_failed_rename_leaves_the_old_record(tmp_path, monkeypatch):
    path = tmp_path / "update.json"
    updater.write_json(str(path), {"state": "checking"})

    def broken(source, target):
        raise OSError("no")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError):
        updater.write_json(str(path), {"state": "done"})
    assert json.loads(path.read_text()) == {"state": "checking"}
    assert os.listdir(tmp_path) == ["update.json"]


@pytest.mark.parametrize("branch, pip_runs", [("stable", False), ("with-setup", True), ("with-reqs", True)])
def test_pip_only_when_needed(world, branch, pip_runs):
    seen = []

    def pip(call):
        seen.append((world.head(), world.journal()))
        return finished(call.args)

    world.fake.pip_handler = pip
    world.option(branch)
    assert world.updater().apply() == 0
    pips = world.calls_named("pip install")
    if not pip_runs:
        assert pips == [] and seen == []
        return
    assert [(call.args, call.timeout, call.popen["cwd"]) for call in pips] == [([FAKE_PIP, "install", "-e", "."], 600, str(world.box))]
    tip = world.tip(branch)
    assert seen == [(tip, {"from": world.base, "to": tip, "pip": True, "failures": 0})]  # new files, journal marked
    names = world.names()
    assert names.index("git checkout") < names.index("pip install") < names.index("systemctl restart")


# --- refusals ----------------------------------------------------------------------------


def assert_refused(world, before, calls_absent):
    assert world.state()["state"] == "failed"
    assert world.snapshot() == before
    assert world.journal() is None
    assert not set(calls_absent) & set(world.names())


@pytest.mark.parametrize("how", ["edit", "staged", "deleted"])
def test_refuses_local_edits(world, how):
    target = world.box / "a.txt"
    if how == "deleted":
        target.unlink()
    else:
        target.write_text("mine\n")
    if how == "staged":
        world.git("add", "a.txt")
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert "local edits" in world.state()["message"]
    assert_refused(world, before, ["git fetch", "git checkout", "systemctl restart", "pip install"])


def test_refuses_git_lock(world):
    (world.box / ".git" / "index.lock").write_text("")
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert "index.lock" in world.state()["message"]
    assert_refused(world, before, ["git fetch", "git checkout", "systemctl restart", "pip install"])
    assert (world.box / ".git" / "index.lock").exists()  # not ours to remove


def test_refuses_non_descendant(world):
    world.option("diverged")
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert "does not continue" in world.state()["message"]
    assert_refused(world, before, ["git checkout", "systemctl restart", "pip install"])


@pytest.mark.parametrize("how", ["untracked", "ignored", "file-for-a-folder", "folder"])
def test_refuses_file_in_the_way(world, how):
    if how == "untracked":
        (world.box / "new.txt").write_text("mine\n")
    elif how == "ignored":
        (world.box / "added.log").write_text("mine\n")
    elif how == "file-for-a-folder":
        (world.box / "newdir").write_text("mine\n")
    else:
        (world.box / "new.txt").mkdir()
        (world.box / "new.txt" / "kept").write_text("mine\n")
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert "already here" in world.state()["message"]
    assert_refused(world, before, ["git checkout", "systemctl restart", "pip install"])


# --- the lock ----------------------------------------------------------------------------

HOLDER = (
    "import sys, time\n"
    f"sys.path.insert(0, {str(ROOT)!r})\n"
    "from timemachine import updater\n"
    "lock = updater.UpdateLock(sys.argv[1])\n"
    "assert lock.acquire()\n"
    "print('locked', flush=True)\n"
    "if len(sys.argv) > 2:\n"
    "    updater.run_command(['sh', '-c', 'echo $$ > ' + sys.argv[2] + '; exec sleep 30'], 60)\n"
    "time.sleep(30)\n"
)


def start_holder(world, *extra):
    world.data.mkdir(parents=True)
    holder = subprocess.Popen(
        [sys.executable, "-I", "-c", HOLDER, str(world.data / "update.lock"), *extra],
        stdout=subprocess.PIPE,
        text=True,
    )
    ready, _, _ = select.select([holder.stdout], [], [], 10)
    assert ready and holder.stdout.readline().strip() == "locked"
    return holder


def stop_holder(holder):
    holder.kill()
    holder.wait(10)
    holder.stdout.close()


def test_lock__a_second_apply_changes_nothing(world):
    holder = start_holder(world)
    try:
        before = world.snapshot()
        assert world.updater().apply() == 1
        assert world.snapshot() == before
        assert world.fake.calls == []
        assert sorted(os.listdir(world.data)) == ["update.lock"]  # no state, no journal
    finally:
        stop_holder(holder)
    assert world.updater().apply() == 0  # the lock went with the holder
    assert world.state()["state"] == "done"


def test_lock__a_killed_holder_leaves_no_lock(world):
    holder = start_holder(world)
    stop_holder(holder)
    lock = updater.UpdateLock(str(world.data / "update.lock"))
    assert lock.acquire()
    lock.release()


def test_lock__a_command_the_holder_started_does_not_keep_it(world, tmp_path):
    pidfile = tmp_path / "sleep.pid"
    holder = start_holder(world, str(pidfile))
    try:
        deadline = time.monotonic() + 10
        while not pidfile.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        long_command = int(pidfile.read_text())
        stop_holder(holder)
        assert alive(long_command)  # the command outlives its holder
        lock = updater.UpdateLock(str(world.data / "update.lock"))
        assert lock.acquire()
        lock.release()
    finally:
        os.kill(long_command, signal.SIGKILL)


# --- logging -----------------------------------------------------------------------------


def test_log_has_no_git_text(world, capsys):
    """git's error text can hold an address with a token. Only command names and exit codes are logged."""
    world.git("remote", "set-url", "origin", str(world.root / "SECRETWORD-gone.git"))
    assert world.updater().apply() == 1
    seen = capsys.readouterr()
    stored = "".join(p.read_text() for p in world.data.iterdir())
    assert "SECRETWORD" not in seen.out + seen.err + stored
    assert "git ls-remote: exit code 128" in seen.out


def test_log_has_no_git_text__failed_download(world, capsys):
    text = "fatal: unable to access 'https://user:SECRETWORD@example.invalid/x.git/': Could not resolve host"
    world.fake.git_hooks["fetch"] = lambda call: finished(call.args, 128, "", text)
    assert world.updater().apply() == 1
    seen = capsys.readouterr()
    stored = "".join(p.read_text() for p in world.data.iterdir())
    assert "SECRETWORD" not in seen.out + seen.err + stored
    assert "git fetch: exit code 128" in seen.out
    assert world.state()["state"] == "failed" and "128" in world.state()["message"]


def test_log_has_no_git_text__pip_output_is_left_to_pip(world, capsys):
    """pip writes to our own output: the fake gets no pipe to capture it."""
    world.option("with-setup")
    world.updater().apply()
    pip = world.calls_named("pip install")[0]
    assert "stdout" not in pip.popen and "capture_output" not in pip.popen


# --- a failed update: how it ends depends on how far it got -------------------------------


def detached(world):
    """A box that already took one update sits on a commit, not a branch. Going back leaves it detached."""
    world.git("checkout", "-q", "--detach")
    return world


def lock_is_free(world):
    lock = updater.UpdateLock(str(world.data / "update.lock"))
    if not lock.acquire():
        return False
    lock.release()
    return True


def data_files(world):
    return {path.name: path.read_bytes() for path in sorted(world.data.iterdir())}


class Trace:
    """Records what the folder looks like at each step that matters for the order.

    An event is (name, journal present, notice present, lock free), taken just before the
    step happens: a state or notice write, the flush of the disks, or a restart command.
    """

    def __init__(self, world, monkeypatch):
        self.world, self.events, self.data_at = world, [], {}
        monkeypatch.setattr(os, "sync", lambda: self.add("sync"))
        real_write = updater.write_json

        def write(path, data):
            kind = {"update.json": f"state:{data.get('state')}", "rolled-back": "notice"}.get(os.path.basename(path))
            if kind:
                self.add(kind)
            real_write(path, data)

        monkeypatch.setattr(updater, "write_json", write)
        restart, noblock = world.fake.restart_handler, world.fake.noblock_handler
        world.fake.restart_handler = lambda call: self.around("restart", restart, call)
        world.fake.noblock_handler = lambda call: self.around("restart --no-block", noblock, call)

    def around(self, name, handler, call):
        self.add(name)
        return handler(call)

    def add(self, name):
        world = self.world
        notice = (world.data / "rolled-back").exists()
        self.events.append((name, world.journal() is not None, notice, lock_is_free(world)))
        self.data_at[name] = data_files(world) if world.data.exists() else {}

    def names(self):
        return [event[0] for event in self.events]

    def at(self, name, nth=0):
        return [event for event in self.events if event[0] == name][nth]


def row(name, journal, notice=False, free=False):
    return (name, journal, notice, free)


FORWARD = [row("state:checking", False), row("state:available", False), row("state:downloading", False)]


def never_starts(call):
    """A restart that works, but the new program never gets to its main loop."""
    return finished(call.args)


# --- fetch_fails -------------------------------------------------------------------------


def break_with(how, call):
    if how == "exit":
        return finished(call.args, 128, "", "fatal: could not read from remote")
    if how == "timeout":
        raise subprocess.TimeoutExpired(call.args, call.timeout)
    raise RuntimeError("boom")


@pytest.mark.parametrize("how, expected", [("exit", "exit code 128"), ("timeout", "timed out"), ("unexpected", "unexpected error")])
def test_fetch_fails(world, how, expected):
    """Nothing has moved: `failed`, and no restart, no notice and no journal."""
    world.fake.git_hooks["merge-base" if how == "unexpected" else "fetch"] = lambda call: break_with(how, call)
    before = world.snapshot()
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "failed" and expected in state["message"]
    if how != "unexpected":
        assert "download" in state["message"]
    assert world.snapshot() == before
    assert world.journal() is None and not (world.data / "rolled-back").exists()
    assert not {"systemctl restart", "git checkout", "git read-tree", "pip install"} & set(world.names())
    assert lock_is_free(world)


# --- checkout_fails ----------------------------------------------------------------------


def half_way_checkout(world, how):
    """The checkout rewrites the files, then stops: new files, the old index and HEAD, a stale lock.
    A plain forced checkout leaves the new version's files behind from here."""

    def hook(call):
        done = updater.run_command(call.args, call.timeout, **call.popen)
        if "--no-overwrite-ignore" not in call.args:  # going back uses `checkout -f`, which must run for real
            return done
        world.git("update-ref", "--no-deref", "HEAD", world.base)
        world.git("read-tree", world.base)
        (world.box / ".git" / "index.lock").write_text("")
        return break_with(how, call)

    world.fake.git_hooks["checkout"] = hook


@pytest.mark.parametrize("how, expected", [("exit", "exit code 128"), ("timeout", "timed out"), ("unexpected", "unexpected error")])
def test_checkout_fails(world, monkeypatch, how, expected):
    """
    Sequence: updater -> git checkout (stops half way) -> git read-tree, checkout -f (S8)
              -> flush -> journal removed -> `failed` written. No restart, no notice.
    """
    detached(world)
    half_way_checkout(world, how)
    before = world.snapshot()
    trace = Trace(world, monkeypatch)
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "failed" and expected in state["message"]
    if how != "unexpected":
        assert "checkout" in state["message"]
    assert world.snapshot() == before  # HEAD and every file back, the new version's files gone
    assert not (world.box / "new.txt").exists() and not (world.box / "newdir").exists()
    assert not (world.box / ".git" / "index.lock").exists()
    assert world.journal() is None and not (world.data / "rolled-back").exists()
    assert not {"systemctl restart", "pip install"} & set(world.names())
    # the journal is the last thing that says the files may be mixed: it goes after the flush, before `failed`
    assert trace.events == FORWARD + [row("sync", True), row("state:failed", False)]
    assert lock_is_free(world)


@pytest.mark.parametrize("how", ["exit", "unexpected"])
def test_checkout_fails__going_back_fails_too(world, monkeypatch, how):
    """The lock is free before the `--no-block` restart, and nothing is written after the release."""
    detached(world)
    half_way_checkout(world, "exit")
    world.fake.git_hooks["read-tree"] = lambda call: break_with(how, call)
    trace = Trace(world, monkeypatch)
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "failed" and "checkout failed" in state["message"] and "Going back failed" in state["message"]
    assert world.journal() == {"from": world.base, "to": world.tip("stable"), "pip": False, "failures": 0}
    assert trace.events == FORWARD + [row("state:failed", True), row("restart --no-block", True, free=True)]
    calls = [call.args for call in world.calls_named("systemctl restart")]
    assert calls == [["sudo", "-n", "systemctl", "restart", "--no-block", updater.SERVICE]]
    assert data_files(world) == trace.data_at["restart --no-block"]
    assert not (world.data / "rolled-back").exists()


# --- rollback_on_pip, rollback_on_health_timeout -----------------------------------------


def rolled_back_events(*middle):
    """What a rollback does after the checkout, in order: flush, state, (journal goes), restart, notice."""
    return FORWARD + list(middle) + [row("sync", True), row("state:rolled_back", True), row("restart", False), row("notice", False)]


@pytest.mark.parametrize("how, expected", [("exit", "exit code 1"), ("timeout", "timed out")])
def test_rollback_on_pip(world, monkeypatch, how, expected):
    """
    Sequence: updater -> checkout -> journal (pip) -> pip fails -> read-tree + checkout -f -> pip again
              -> flush -> rolled_back -> journal removed -> restart -> notice
    """
    detached(world)
    world.option("with-setup")
    seen = []

    def pip(call):
        seen.append((world.head(), world.journal()))
        if len(seen) == 1:
            return break_with("timeout", call) if how == "timeout" else finished(call.args, 1)
        return finished(call.args)

    world.fake.pip_handler = pip
    before = world.snapshot()
    trace = Trace(world, monkeypatch)
    assert world.updater().apply() == 1
    tip = world.tip("with-setup")
    assert world.state()["state"] == "rolled_back" and f"The install failed: {expected}." in world.state()["message"]
    assert world.snapshot() == before and world.journal() is None
    assert (world.data / "rolled-back").exists() and lock_is_free(world)
    first, again = world.calls_named("pip install")
    assert again.args == [FAKE_PIP, "install", "--no-build-isolation", "-e", "."]
    assert (again.timeout, again.popen["cwd"]) == (600, str(world.box))
    journal = {"from": world.base, "to": tip, "pip": True, "failures": 0}
    assert seen == [(tip, journal), (world.base, journal)]  # the second run is on the old files, journal still there
    assert trace.events == rolled_back_events(row("state:installing", True))
    assert [call.args for call in world.calls_named("systemctl restart")] == [["sudo", "-n", "systemctl", "restart", updater.SERVICE]]


@pytest.mark.parametrize("branch, pips", [("stable", 0), ("with-setup", 2)])
def test_rollback_on_health_timeout(world, monkeypatch, branch, pips):
    """
    The mark never names the new commit: it names the old one, then `unknown`, then another commit.

    Sequence: updater -> checkout (-> pip) -> restart -> 180 s of waiting -> read-tree + checkout -f
              (-> pip again) -> flush -> rolled_back -> journal removed -> restart -> notice
    """
    detached(world)
    world.option(branch)
    restarted = []

    def restart(call):
        if not restarted:
            restarted.append(world.time.now)
            world.write_mark(world.base)
            world.time.at(60, lambda: world.write_mark("unknown"))
            world.time.at(120, lambda: world.write_mark("0" * 40))
        return finished(call.args)

    world.fake.restart_handler = restart
    before = world.snapshot()
    trace = Trace(world, monkeypatch)
    assert world.updater().apply() == 1
    assert 180 <= world.time.now - restarted[0] < 182
    state = world.state()
    assert state["state"] == "rolled_back" and "did not start within 180 seconds" in state["message"]
    assert world.snapshot() == before and world.journal() is None and (world.data / "rolled-back").exists()
    assert len(world.calls_named("pip install")) == pips  # again only if it had run
    middle = [row("state:installing", True)] if pips else []
    assert trace.events == FORWARD + middle + [row("state:restarting", True), row("restart", True)] + rolled_back_events()[len(FORWARD) :]
    assert lock_is_free(world)


def test_rollback_on_health_timeout__the_restart_itself_fails(world):
    detached(world)
    calls = []

    def restart(call):
        calls.append(call)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(call.args, call.timeout)
        return finished(call.args)

    world.fake.restart_handler = restart
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert world.state()["state"] == "rolled_back" and "The restart failed: timed out." in world.state()["message"]
    assert world.snapshot() == before and world.journal() is None and (world.data / "rolled-back").exists()
    assert len(calls) == 2


def test_rollback_on_health_timeout__only_the_restart_after_going_back_fails(world):
    """The state stays `rolled_back` and says so; the notice is still written."""
    detached(world)
    world.fake.restart_handler = lambda call: finished(call.args, 1)
    before = world.snapshot()
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "rolled_back" and "Restarting the earlier version failed too." in state["message"]
    assert "The restart failed: exit code 1." in state["message"]
    assert world.snapshot() == before and world.journal() is None and (world.data / "rolled-back").exists()


def test_rollback_on_health_timeout__an_unexpected_error_after_the_checkout_rolls_back(world):
    detached(world)
    calls = []

    def restart(call):
        calls.append(call)
        return break_with("unexpected", call) if len(calls) == 1 else finished(call.args)

    world.fake.restart_handler = restart
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert world.state()["state"] == "rolled_back" and "unexpected error" in world.state()["message"]
    assert world.snapshot() == before and world.journal() is None and (world.data / "rolled-back").exists()


def test_apply_happy_path__a_lost_last_record_does_not_undo_a_confirmed_update(world, monkeypatch):
    real = updater.write_json

    def write(path, data):
        if data.get("state") == "done":
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(updater, "write_json", write)
    assert world.updater().apply() == 1
    assert world.head() == world.tip("stable") and world.journal() is None
    assert len(world.calls_named("systemctl restart")) == 1 and not (world.data / "rolled-back").exists()


# --- rollback_on_early_crash, artist_restart_is_not_a_crash ------------------------------


def change_service(world, delay, **change):
    """The restart works and the mark appears; `delay` seconds later the service changes."""

    def restart(call):
        if delay:
            world.time.at(delay, lambda: world.fake.service.update(change))
        else:
            world.fake.service.update(change)
        return world.fake.new_version_starts(call)

    world.fake.restart_handler = restart


@pytest.mark.parametrize(
    "delay, change, text",
    [
        (0, {"ActiveState": "failed"}, "stopped after it started"),
        (10, {"NRestarts": "1"}, "restarted after it started"),
        (7, {"MainPID": "999"}, "restarted after it started"),
        (20, {"ActiveState": "inactive"}, "stopped after it started"),
    ],
    ids=["not-active-at-the-mark", "restart-counted", "new-pid", "stopped-later"],
)
def test_rollback_on_early_crash(world, delay, change, text):
    detached(world)
    change_service(world, delay, **change)
    before = world.snapshot()
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "rolled_back" and text in state["message"]
    assert world.snapshot() == before and world.journal() is None and (world.data / "rolled-back").exists()
    assert len(world.calls_named("systemctl show")) == delay + 1  # one read a second, and it goes back at once


def test_rollback_on_early_crash__no_read_succeeds(world):
    detached(world)
    world.fake.show_handler = lambda call: finished(call.args, 1)
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "rolled_back" and "could not be read" in state["message"]
    assert world.head() == world.base and len(world.calls_named("systemctl show")) >= 30


def test_rollback_on_early_crash__failed_reads_are_tried_again(world):
    start = world.time.now
    good = world.fake.show_handler
    world.fake.show_handler = lambda call: finished(call.args, 1) if world.time.now < start + 5 else good(call)
    assert world.updater().apply() == 0
    assert world.state()["state"] == "done"


def test_rollback_on_early_crash__a_crash_after_failed_reads(world):
    detached(world)
    good = world.fake.show_handler
    world.fake.show_handler = lambda call: finished(call.args, 1) if world.time.now < 1003 else good(call)
    change_service(world, 10, NRestarts="1")
    assert world.updater().apply() == 1
    assert world.state()["state"] == "rolled_back" and world.head() == world.base


def test_rollback_on_early_crash__reading_the_service_raises(world):
    detached(world)
    world.fake.show_handler = lambda call: break_with("unexpected", call)
    assert world.updater().apply() == 1
    assert world.state()["state"] == "rolled_back" and "unexpected error" in world.state()["message"]
    assert world.head() == world.base


@pytest.mark.parametrize("texts", [["same"], ["unknown", "0" * 40]], ids=["rewritten", "other-values"])
def test_artist_restart_is_not_a_crash(world, texts):
    """Choosing an artist replaces the program in place: a rewritten mark, the same MainPID and NRestarts."""
    tip = world.tip("stable")

    def restart(call):
        for number, text in enumerate(texts):
            world.time.at(5 + 7 * number, lambda text=text: world.write_mark(tip if text == "same" else text))
        return world.fake.new_version_starts(call)

    world.fake.restart_handler = restart
    assert world.updater().apply() == 0
    assert world.state()["state"] == "done" and world.head() == tip
    assert len(world.calls_named("systemctl restart")) == 1 and world.journal() is None
    assert not (world.data / "rolled-back").exists()


# --- user_data_kept ----------------------------------------------------------------------

OPTIONS = b'{"UPDATE_BRANCH": "stable", "COLLECTIONS": ["Phish"], "PLEX_SERVERS": []}\n'


@pytest.mark.parametrize("outcome", ["update", "rollback"])
def test_user_data_kept(world, outcome):
    """Show lists (ignored), a stray file (untracked), the options file and the updater's own folder."""
    box = world.box
    (box / "shows").mkdir()
    kept = {
        box / "shows" / "list.json": b"[1, 2]\n",
        box / "debug.log": b"ignored\n",
        box / "notes.txt": b"mine\n",
        world.options: OPTIONS,
        world.data / "extra.txt": b"not the updater's\n",
    }
    world.data.mkdir()
    for path, data in kept.items():
        path.write_bytes(data)
    if outcome == "rollback":
        world.fake.restart_handler = never_starts
    assert world.updater().apply() == (0 if outcome == "update" else 1)
    assert world.state()["state"] == ("done" if outcome == "update" else "rolled_back")
    assert (box / "new.txt").exists() == (outcome == "update")  # the version really moved, or really came back
    assert {path: path.read_bytes() if path.exists() else None for path in kept} == kept


# --- rollback_fails ----------------------------------------------------------------------


@pytest.mark.parametrize("how", ["restore-exit", "restore-unexpected", "pip"])
def test_rollback_fails(world, monkeypatch, how):
    """
    Sequence: updater -> checkout (-> pip) -> restart -> no mark -> going back fails -> `failed` written,
              journal kept -> lock released -> restart --no-block -> nothing more written
    """
    detached(world)
    world.fake.restart_handler = never_starts
    if how == "pip":
        world.option("with-setup")
        runs = []
        world.fake.pip_handler = lambda call: runs.append(call) or finished(call.args, 0 if len(runs) == 1 else 1)
    else:
        world.fake.git_hooks["read-tree"] = lambda call: break_with(how.split("-")[1], call)
    trace = Trace(world, monkeypatch)
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "failed"
    assert "did not start within 180 seconds" in state["message"] and "Going back failed" in state["message"]
    assert world.journal() == {"from": world.base, "to": state["to"], "pip": how == "pip", "failures": 0}
    middle = [row("state:installing", True)] if how == "pip" else []
    end = [row("state:restarting", True), row("restart", True), row("state:failed", True), row("restart --no-block", True, free=True)]
    assert trace.events == FORWARD + middle + end
    calls = [call.args for call in world.calls_named("systemctl restart")]
    assert calls == [["sudo", "-n", "systemctl", "restart", updater.SERVICE], ["sudo", "-n", "systemctl", "restart", "--no-block", updater.SERVICE]]
    assert data_files(world) == trace.data_at["restart --no-block"]  # nothing written after the release
    assert not (world.data / "rolled-back").exists()


# --- recovery: helpers -------------------------------------------------------------------


class Cut(BaseException):
    """The process dies here. Nothing after it runs, and `except Exception` does not catch it."""


def fresh_fake(world):
    """A new process after a cut: the fakes of the first one are gone."""
    world.fake = FakeSystem(world)
    return world.fake


def leave_journal(world, to, pip=False, failures=0):
    world.data.mkdir(parents=True, exist_ok=True)
    updater.write_json(str(world.data / "update-in-progress.json"), {"from": world.base, "to": to, "pip": pip, "failures": failures})


def cut_update(world, how="new", branch="stable", pip=False, failures=0):
    """Leave the box as a power cut would, with real git: the new files are in place and a journal says so.

    `how` is what else is left: nothing, the old index and a stale lock, the new index, a truncated
    file, an empty index, or an index cut short with a HEAD lock. All but "new" have HEAD at the old commit.
    The box must be detached already.
    """
    tip = world.tip(branch)
    git_dir = world.box / ".git"
    world.git("fetch", "-q", "--no-tags", "--refmap=", "origin", f"refs/heads/{branch}")
    world.git("checkout", "-q", "--detach", tip)
    if how != "new":
        world.git("update-ref", "--no-deref", "HEAD", world.base)
    if how == "old-index":
        world.git("read-tree", world.base)
        (git_dir / "index.lock").write_text("")
    elif how == "truncated-file":
        (world.box / "a.txt").write_text("t")
    elif how == "empty-index":
        (git_dir / "index").write_bytes(b"")
    elif how == "short-index":
        index = (git_dir / "index").read_bytes()
        (git_dir / "index").write_bytes(index[: len(index) // 2])
        (git_dir / "HEAD.lock").write_text("")
    leave_journal(world, tip, pip, failures)
    return tip


def assert_gone_back(world, before):
    state = world.state()
    assert state["state"] == "rolled_back" and (state["from"], state["to"]) == (world.base, world.tip("stable"))
    assert world.snapshot() == before  # HEAD and every file back, the new version's files gone
    assert world.journal() is None and (world.data / "rolled-back").exists() and lock_is_free(world)
    assert not (world.box / ".git" / "index.lock").exists() and not (world.box / ".git" / "HEAD.lock").exists()


def inner_recover(world, results):
    """The `--recover` of a start that happens while an update runs: a second Updater, no command allowed."""
    ran = []

    def run(args, timeout, **popen):
        ran.append(args)
        raise AssertionError(f"recovery ran {args}")

    started = time.monotonic()
    code = world.updater(run=run).recover()
    results.append((code, ran, world.journal() is not None, time.monotonic() - started < 1))


# --- recover_nothing_to_do, recover_while_update_runs ------------------------------------


@pytest.mark.parametrize("folder", [False, True], ids=["no-folder", "folder"])
def test_recover_nothing_to_do(world, monkeypatch, folder):
    use_main_with(monkeypatch, world)
    if folder:
        world.data.mkdir()
        (world.data / "healthy").write_text("abc")
    before, files, now = world.snapshot(), data_files(world) if folder else None, world.time.now
    assert updater.main(["--recover"]) == 0
    assert world.fake.calls == [] and world.time.now == now
    assert world.snapshot() == before
    assert world.data.exists() == folder
    if folder:
        assert data_files(world) == files  # not even the lock file


@pytest.mark.parametrize("when", ["update", "rollback", "rollback-before-the-journal-goes"])
def test_recover_while_update_runs(world, monkeypatch, when):
    """The restart of a live update starts the program, whose pre-start `--recover` must neither wait nor touch anything."""
    detached(world)
    results, restarts = [], []
    if when == "update":
        world.fake.restart_handler = lambda call: inner_recover(world, results) or world.fake.new_version_starts(call)
    else:

        def restart(call):
            restarts.append(call)
            if len(restarts) == 2 and when == "rollback":  # the one after going back: the journal is gone
                inner_recover(world, results)
            return finished(call.args)

        world.fake.restart_handler = restart
        if when == "rollback-before-the-journal-goes":
            monkeypatch.setattr(os, "sync", lambda: inner_recover(world, results))
    before = world.snapshot()
    now = world.time.now
    world.updater().apply()
    expected = {"update": True, "rollback": False, "rollback-before-the-journal-goes": True}[when]
    assert results == [(0, [], expected, True)]
    if when == "update":
        assert world.time.now - now >= 30 and world.head() == world.tip("stable")
    else:
        assert world.snapshot() == before and world.state()["state"] == "rolled_back"


def test_recover_while_update_runs__lock_held_by_another_process(world):
    detached(world)
    holder = start_holder(world)
    cut_update(world, "new")
    try:
        before, files = world.snapshot(), data_files(world)
        started = time.monotonic()
        assert world.updater().recover() == 0
        assert time.monotonic() - started < 1
        assert world.fake.calls == [] and world.snapshot() == before and data_files(world) == files
    finally:
        stop_holder(holder)


# --- recover_each_step -------------------------------------------------------------------

STEPS = [
    pytest.param("old-index", False, id="checkout-old-index-and-part-new-files"),
    pytest.param("new-index", False, id="checkout-new-index-and-old-head"),
    pytest.param("truncated-file", False, id="checkout-truncated-file"),
    pytest.param("empty-index", False, id="checkout-empty-index"),
    pytest.param("short-index", False, id="checkout-index-cut-short"),
    pytest.param("new", True, id="pip"),
    pytest.param("new", False, id="restart-or-health-wait-or-stay-up"),
]


@pytest.mark.parametrize("how, pip", STEPS)
def test_recover_each_step(world, how, pip):
    detached(world)
    before = world.snapshot()
    cut_update(world, how, pip=pip)
    assert world.updater().recover() == 0
    assert_gone_back(world, before)
    assert set(world.names()) <= {"git rev-parse", "git read-tree", "git checkout", "pip install"}  # no network, no systemctl
    assert len(world.calls_named("pip install")) == int(pip)
    assert not (world.box / "new.txt").exists()


# --- recover_during_rollback -------------------------------------------------------------

CUT_POINTS = ["after-read-tree", "after-checkout", "pip", "flush", "state", "restart", "notice"]


@pytest.mark.parametrize("point", CUT_POINTS)
def test_recover_during_rollback(world, monkeypatch, point):
    """
    A rollback of a version that never starts, with pip, is cut after each of its steps. The next start
    repairs it, whatever the cut left.

    Sequence: updater -> checkout -> pip -> restart -> no mark -> going back, cut at `point`
              -> (new process) --recover -> the old version, `rolled_back`
    """
    detached(world)
    world.option("with-setup")
    live = {"on": True}

    def die(*_):
        if live["on"]:
            raise Cut

    def real(call):
        return updater.run_command(call.args, call.timeout, **call.popen)

    pips, restarts = [], []
    world.fake.pip_handler = lambda call: pips.append(call) or (die() if point == "pip" and len(pips) == 2 else finished(call.args))
    world.fake.restart_handler = lambda call: restarts.append(call) or (die() if point == "restart" and len(restarts) == 2 else finished(call.args))
    if point == "after-read-tree":
        world.fake.git_hooks["checkout"] = lambda call: die() if "-f" in call.args else real(call)
    if point == "after-checkout":
        world.fake.git_hooks["checkout"] = lambda call: (real(call), die()) if "-f" in call.args else real(call)
    if point == "flush":
        monkeypatch.setattr(os, "sync", die)
    real_write = updater.write_json

    def write(path, data):
        if (point == "state" and data.get("state") == "rolled_back") or (point == "notice" and os.path.basename(path) == "rolled-back"):
            die()
        real_write(path, data)

    monkeypatch.setattr(updater, "write_json", write)
    before = world.snapshot()
    with pytest.raises(Cut):
        world.updater().apply()
    live["on"] = False
    assert (world.journal() is not None) == (point not in ("restart", "notice"))  # the cut really fell where it says
    fresh_fake(world)
    assert world.updater().recover() == 0
    assert world.state()["state"] == "rolled_back" and world.journal() is None
    assert world.snapshot() == before and lock_is_free(world)
    assert not {"systemctl restart", "git fetch"} & set(world.names())
    if point not in ("restart", "notice"):
        assert len(world.calls_named("pip install")) == 1  # the journal says pip had run


RECOVERY_CUT_POINTS = ["after-read-tree", "after-checkout", "pip", "flush", "state"]


@pytest.mark.parametrize("point", RECOVERY_CUT_POINTS)
def test_recover_during_rollback__a_cut_during_recovery(world, monkeypatch, point):
    """A second power cut in the middle of a recovery: the journal must still be there for the next start.

    Sequence: cut update -> --recover, cut at `point` -> (new process) --recover -> the old version
    """
    detached(world)
    before = world.snapshot()
    pip = point == "pip"
    cut_update(world, "new", pip=pip)
    live = {"on": True}

    def die(*_):
        if live["on"]:
            raise Cut

    def real(call):
        return updater.run_command(call.args, call.timeout, **call.popen)

    if point == "after-read-tree":
        world.fake.git_hooks["checkout"] = lambda call: die() if "-f" in call.args else real(call)
    if point == "after-checkout":
        world.fake.git_hooks["checkout"] = lambda call: (real(call), die()) if "-f" in call.args else real(call)
    if point == "pip":
        world.fake.pip_handler = die
    if point == "flush":
        monkeypatch.setattr(os, "sync", die)
    if point == "state":
        real_write = updater.write_json
        monkeypatch.setattr(updater, "write_json", lambda path, data: (real_write(path, data), die()) if data.get("state") == "rolled_back" else real_write(path, data))
    with pytest.raises(Cut):
        world.updater().recover()
    live["on"] = False
    assert world.journal() is not None  # the cut left it for the next start
    fresh_fake(world)
    assert world.updater().recover() == 0
    assert_gone_back(world, before)
    assert len(world.calls_named("pip install")) == int(pip)
    assert not (world.box / "new.txt").exists()


# --- recover_git_locks, recover_removes_new_files, recover_keeps_user_data ---------------


@pytest.mark.parametrize("locks", [["index.lock"], ["HEAD.lock"], ["index.lock", "HEAD.lock"]], ids=["index", "head", "both"])
def test_recover_git_locks(world, locks):
    detached(world)
    before = world.snapshot()
    cut_update(world, "new-index")
    for name in locks:
        (world.box / ".git" / name).write_text("")
    assert world.updater().recover() == 0
    assert_gone_back(world, before)


def test_recover_removes_new_files(world):
    """A plain forced checkout would leave them, and the same update would then be refused."""
    detached(world)
    before = world.snapshot()
    cut_update(world, "old-index")
    assert (world.box / "new.txt").exists() and (world.box / "newdir" / "inner.txt").exists()
    assert world.updater().recover() == 0
    assert_gone_back(world, before)
    assert not (world.box / "new.txt").exists() and not (world.box / "newdir").exists() and not (world.box / "added.log").exists()
    fresh_fake(world)
    assert world.updater().apply() == 0
    assert world.state()["state"] == "done" and world.head() == world.tip("stable")


def test_recover_keeps_user_data(world):
    detached(world)
    box = world.box
    (box / "shows").mkdir()
    world.data.mkdir()
    kept = {
        box / "shows" / "list.json": b"[1, 2]\n",
        box / "debug.log": b"ignored\n",
        box / "notes.txt": b"mine\n",
        world.options: OPTIONS,
        world.data / "extra.txt": b"not the updater's\n",
    }
    for path, data in kept.items():
        path.write_bytes(data)
    cut_update(world, "old-index")
    assert world.updater().recover() == 0
    assert world.state()["state"] == "rolled_back" and not (box / "new.txt").exists()
    assert {path: path.read_bytes() if path.exists() else None for path in kept} == kept


# --- recover_leaves_a_hand_repair --------------------------------------------------------


def test_recover_leaves_a_hand_repair(world):
    """HEAD is neither the old nor the new commit: someone repaired the box. Nothing is rewritten."""
    detached(world)
    world.git("fetch", "-q", "--no-tags", "--refmap=", "origin", "refs/heads/diverged")
    world.git("checkout", "-q", "--detach", world.tip("diverged"))
    leave_journal(world, world.tip("stable"))
    before = world.snapshot()
    assert world.updater().recover() == 0
    assert world.snapshot() == before
    state = world.state()
    assert state["state"] == "failed" and "by hand" in state["message"]
    assert world.journal() is None and not (world.data / "rolled-back").exists()
    assert world.names() == ["git rev-parse"]


FULL = "a" * 40


@pytest.mark.parametrize(
    "text",
    ["", '{"from": "' + FULL, "[]", "null", "{}", '{"from": "abc", "to": "def", "pip": false}', f'{{"from": "{FULL}", "to": "short"}}', f'{{"from": "{FULL}"}}'],
    ids=["empty", "cut-short", "list", "null", "no-fields", "short-ids", "short-to", "no-to"],
)
def test_recover_leaves_a_hand_repair__unreadable_journal(world, text):
    """It names nothing to go back to, so no file changes. Keeping it would block every later update."""
    detached(world)
    cut_update(world, "old-index")
    (world.data / "update-in-progress.json").write_text(text)
    before = world.snapshot()
    assert world.updater().recover() == 0
    assert world.snapshot() == before and world.fake.calls == []
    assert (world.box / ".git" / "index.lock").exists()  # not even a lock was touched
    assert world.state()["state"] == "failed" and "could not be read" in world.state()["message"]
    assert world.journal() is None and not (world.data / "rolled-back").exists()


# --- recover_pip -------------------------------------------------------------------------


@pytest.mark.parametrize("pip", [False, True])
def test_recover_pip(world, pip):
    detached(world)
    seen = []
    world.fake.pip_handler = lambda call: seen.append((world.head(), call)) or finished(call.args)
    cut_update(world, "new", pip=pip)
    assert world.updater().recover() == 0
    pips = world.calls_named("pip install")
    if not pip:
        assert pips == [] and seen == []  # not started, so nothing to put back
        return
    head, call = seen[0]
    assert [c.args for c in pips] == [[FAKE_PIP, "install", "--no-build-isolation", "-e", "."]]
    assert head == world.base and call.popen["cwd"] == str(world.box)  # on the old files
    assert 0 < call.timeout <= 180


# --- recover_gives_up --------------------------------------------------------------------


def test_recover_gives_up(world):
    detached(world)
    tip = cut_update(world, "new", pip=True)
    for failures in (1, 2):
        fresh_fake(world).git_hooks["read-tree"] = lambda call: finished(call.args, 1)
        assert world.updater().recover() == 1
        assert world.journal() == {"from": world.base, "to": tip, "pip": True, "failures": failures}
        assert not (world.data / "update.json").exists() and not (world.data / "rolled-back").exists()
    fresh_fake(world).git_hooks["read-tree"] = lambda call: finished(call.args, 1)
    assert world.updater().recover() == 1  # the third failure
    assert world.journal() is None
    assert world.state()["state"] == "failed" and "three times" in world.state()["message"]
    assert not (world.data / "rolled-back").exists() and lock_is_free(world)
    calls = fresh_fake(world).calls
    assert world.updater().recover() == 0 and calls == []  # the fourth start does nothing


# --- recover_time_limit ------------------------------------------------------------------


def taking(world, names=("rev-parse", "read-tree", "checkout"), seconds=None):
    """Real git and a fake pip that each use `seconds` of fake time, or their whole limit."""

    def spend(call):
        world.time.now += call.timeout if seconds is None else seconds

    def git_hook(call):
        done = updater.run_command(call.args, call.timeout, **call.popen)
        spend(call)
        return done

    for name in names:
        world.fake.git_hooks[name] = git_hook
    world.fake.pip_handler = lambda call: spend(call) or finished(call.args)


def test_recover_time_limit(world):
    """Every command uses its whole limit: git 60 s three times, then pip gets what is left of 240 s."""
    detached(world)
    cut_update(world, "new", pip=True)
    taking(world)
    assert world.updater().recover() == 0
    limits = [call.timeout for call in world.fake.calls]
    assert limits == [60, 60, 60, 60] and sum(limits) <= 240


@pytest.mark.parametrize("slow", ["rev-parse", "read-tree", "checkout"])
def test_recover_time_limit__nothing_starts_after_a_timeout(world, slow):
    detached(world)
    cut_update(world, "new", pip=True)

    def too_slow(call):
        raise subprocess.TimeoutExpired(call.args, call.timeout)

    world.fake.git_hooks[slow] = too_slow
    assert world.updater().recover() == 1
    names = world.names()
    assert names[-1] == f"git {slow}" and "pip install" not in names
    assert world.journal()["failures"] == 1


def test_recover_time_limit__the_total_is_used_up(world):
    detached(world)
    cut_update(world, "new", pip=True)
    taking(world, names=("rev-parse",), seconds=240)
    assert world.updater().recover() == 1
    assert world.names() == ["git rev-parse"]
    assert world.journal()["failures"] == 1


# --- apply_after_a_cut -------------------------------------------------------------------


def test_apply_after_a_cut(world, monkeypatch):
    """
    Sequence: updater -> checking -> journal found -> read-tree + checkout -f -> flush -> rolled_back
              -> notice -> journal removed -> restart. It does not update.
    """
    detached(world)
    before = world.snapshot()
    cut_update(world, "old-index")
    records = recorded_states(world, monkeypatch)
    seen = []
    world.fake.restart_handler = lambda call: seen.append((world.state()["state"], world.journal(), lock_is_free(world))) or finished(call.args)
    assert world.updater().apply() == 1
    assert [r["state"] for r in records] == ["checking", "rolled_back"]
    assert_gone_back(world, before)
    assert seen == [("rolled_back", None, False)]  # the record and the notice come before the restart
    assert [c.args for c in world.calls_named("systemctl restart")] == [["sudo", "-n", "systemctl", "restart", updater.SERVICE]]
    assert not {"git ls-remote", "git fetch", "pip install"} & set(world.names())


def test_apply_after_a_cut__going_back_fails(world, monkeypatch):
    detached(world)
    tip = cut_update(world, "old-index")
    world.fake.git_hooks["read-tree"] = lambda call: finished(call.args, 1)
    trace = Trace(world, monkeypatch)
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "failed" and "Going back failed" in state["message"]
    assert world.journal() == {"from": world.base, "to": tip, "pip": False, "failures": 0}
    assert trace.events == [row("state:checking", True), row("state:failed", True), row("restart --no-block", True, free=True)]
    assert [c.args for c in world.calls_named("systemctl restart")] == [["sudo", "-n", "systemctl", "restart", "--no-block", updater.SERVICE]]
    assert data_files(world) == trace.data_at["restart --no-block"]


@pytest.mark.parametrize("how", ["unreadable", "hand-repair"])
def test_apply_after_a_cut__no_file_changed_no_restart(world, how):
    detached(world)
    cut_update(world, "new")
    if how == "unreadable":
        (world.data / "update-in-progress.json").write_text("{")
    else:
        world.git("fetch", "-q", "--no-tags", "--refmap=", "origin", "refs/heads/diverged")
        world.git("checkout", "-q", "-f", "--detach", world.tip("diverged"))
    before = world.snapshot()
    assert world.updater().apply() == 1
    assert world.state()["state"] == "failed" and world.journal() is None
    assert world.snapshot() == before and not (world.data / "rolled-back").exists()
    assert not {"systemctl restart", "git ls-remote", "git fetch", "git read-tree", "git checkout"} & set(world.names())


# --- rollback_fails: the --recover of that start -----------------------------------------


@pytest.mark.parametrize("repair", ["works", "fails"])
@pytest.mark.parametrize("how", ["restore", "pip"])
def test_rollback_fails__the_recover_of_that_start(world, how, repair):
    """The restart (--no-block) starts the program, whose pre-start `--recover` gets the lock the updater released."""
    detached(world)
    world.fake.restart_handler = never_starts
    if how == "pip":
        world.option("with-setup")
        runs = []
        world.fake.pip_handler = lambda call: runs.append(call) or finished(call.args, 0 if len(runs) == 1 else 1)
    else:
        world.fake.git_hooks["read-tree"] = lambda call: finished(call.args, 1)
    before = world.snapshot()
    result = {}

    def start(call):
        inner = FakeSystem(world)
        if repair == "fails":
            inner.git_hooks["read-tree"] = lambda c: finished(c.args, 1)
        result["code"] = world.updater(run=inner).recover()
        result["pips"] = [c for c in inner.calls if name_of(c) == "pip install"]
        return finished(call.args)

    world.fake.noblock_handler = start
    assert world.updater().apply() == 1
    tip = world.tip("with-setup" if how == "pip" else "stable")
    if repair == "works":
        assert result["code"] == 0 and world.state()["state"] == "rolled_back"
        assert world.snapshot() == before and world.journal() is None and (world.data / "rolled-back").exists()
        assert len(result["pips"]) == (1 if how == "pip" else 0)
    else:
        assert result["code"] == 1 and world.state()["state"] == "failed"
        assert world.journal() == {"from": world.base, "to": tip, "pip": how == "pip", "failures": 1}
        assert not (world.data / "rolled-back").exists()
    assert lock_is_free(world)


# --- import_is_light: recovery with only updater.py in the package -----------------------


def test_import_is_light__recover_needs_only_updater_py(world):
    """The new version may be broken everywhere but in updater.py: `--recover` must still work."""
    detached(world)
    package = world.box / "timemachine"
    package.mkdir()
    (package / "__init__.py").write_text("")
    shutil.copy(ROOT / "timemachine" / "updater.py", package / "updater.py")
    commit(world.box, {"timemachine/__init__.py": "", "timemachine/updater.py": (package / "updater.py").read_text()}, "package")
    old = world.head()
    commit(world.box, {"a.txt": "newer\n", "new.txt": "new\n"}, "newer")
    new = world.head()
    world.git("update-ref", "--no-deref", "HEAD", old)  # a cut: new files, new index, old HEAD
    world.base = old
    leave_journal(world, new)
    code = "import sys; sys.path.insert(0, sys.argv[1]); from timemachine import updater; sys.exit(updater.main(['--recover']))"
    env = {"PATH": os.environ["PATH"], "HOME": str(world.home), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    done = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code, str(world.box)], capture_output=True, text=True, timeout=10, env=env)
    assert done.returncode == 0, done.stderr
    assert sorted(os.listdir(package)) == ["__init__.py", "updater.py"]
    assert world.head() == old and (world.box / "a.txt").read_text() == "one\n" and not (world.box / "new.txt").exists()
    assert world.state()["state"] == "rolled_back" and world.journal() is None


# --- main_modes --------------------------------------------------------------------------


class StubUpdater:
    """Records which method `main` calls and returns that method's number."""

    calls = []

    def check(self):
        self.calls.append("check")
        return updater.Result("available", "a" * 40, "b" * 40, "")

    def apply(self):
        self.calls.append("apply")
        return 11

    def recover(self):
        self.calls.append("recover")
        return 12


@pytest.mark.parametrize("flag, called, code", [("--check", "check", 0), ("--apply", "apply", 11), ("--recover", "recover", 12)])
def test_main_modes(monkeypatch, flag, called, code):
    StubUpdater.calls = []
    monkeypatch.setattr(updater, "Updater", StubUpdater)
    assert updater.main([flag]) == code
    assert StubUpdater.calls == [called]


@pytest.mark.parametrize("argv", [[], ["--check", "--apply"], ["--apply", "--recover"], ["--bogus"]])
def test_main_modes__none_or_two_is_an_error(monkeypatch, capsys, argv):
    StubUpdater.calls = []
    monkeypatch.setattr(updater, "Updater", StubUpdater)
    with pytest.raises(SystemExit) as stop:
        updater.main(argv)
    assert stop.value.code == 2 and StubUpdater.calls == []
    assert "usage" in capsys.readouterr().err


def test_main_modes__real_updater_end_to_end(world, monkeypatch, capsys):
    use_main_with(monkeypatch, world)
    assert updater.main(["--check"]) == 0
    assert "Update available" in capsys.readouterr().out and not world.data.exists()
    world.option("main")
    assert updater.main(["--apply"]) == 0 and world.state()["state"] == "up_to_date"
    assert updater.main(["--recover"]) == 0


def test_main_modes__unexpected_error_ends_in_a_final_state(world, monkeypatch, capsys):
    use_main_with(monkeypatch, world)
    world.fake.git_hooks["fetch"] = lambda call: break_with("unexpected", call)
    assert updater.main(["--apply"]) == 1
    state = world.state()
    assert state["state"] == "failed" and "unexpected error" in state["message"]
    assert "Traceback" in capsys.readouterr().out and lock_is_free(world)


def test_main_modes__the_first_record_cannot_be_written(world, monkeypatch, capsys):
    use_main_with(monkeypatch, world)
    real, seen = updater.write_json, []

    def write(path, data):
        seen.append(data["state"])
        if len(seen) == 1:
            raise OSError("disk full")
        real(path, data)

    monkeypatch.setattr(updater, "write_json", write)
    assert updater.main(["--apply"]) == 1
    assert seen == ["checking", "failed"] and world.state()["state"] == "failed"
    assert "Traceback" in capsys.readouterr().out


def test_main_modes__no_record_can_be_written_at_all(world, monkeypatch, capsys):
    use_main_with(monkeypatch, world)

    def write(path, data):
        raise OSError("read-only disk")

    monkeypatch.setattr(updater, "write_json", write)
    assert updater.main(["--apply"]) == 1  # no escape, and the lock is let go
    assert "Traceback" in capsys.readouterr().out and lock_is_free(world)
    assert world.names() == []  # it never got to run a command


@pytest.mark.parametrize("what", ["no-folder", "no-lock-file"])
def test_main_modes__nothing_can_be_recorded(world, monkeypatch, capsys, what):
    if what == "no-folder":
        world.home.joinpath(".gizzstream").write_text("a file where the folder should be")
    else:
        world.data.mkdir()
        (world.data / "update.lock").mkdir()  # cannot be opened as a file
    use_main_with(monkeypatch, world)
    assert updater.main(["--apply"]) == 1
    assert "Traceback" in capsys.readouterr().out and world.names() == []


# --- health_mark, health_mark_unknown ----------------------------------------------------


def test_health_mark(world):
    assert not world.data.exists()  # the folder is made when it is missing
    assert updater.record_health(repo=world.box, data_dir=world.data) == world.base
    assert (world.data / "healthy").read_text() == world.base
    world.git("checkout", "-q", "--detach", world.tip("stable"))
    assert updater.record_health(repo=world.box, data_dir=world.data) == world.tip("stable")
    assert (world.data / "healthy").read_text() == world.tip("stable")
    assert os.listdir(world.data) == ["healthy"]  # no temp file left


def test_health_mark__is_never_readable_half_written(world, monkeypatch):
    """The mark is renamed into place: a failure while writing leaves the old one whole."""
    updater.record_health(repo=world.box, data_dir=world.data)
    world.git("checkout", "-q", "--detach", world.tip("stable"))

    def broken(source, target):
        raise OSError("cut")

    monkeypatch.setattr(os, "replace", broken)
    assert updater.record_health(repo=world.box, data_dir=world.data) == world.tip("stable")  # no raise
    assert (world.data / "healthy").read_text() == world.base and os.listdir(world.data) == ["healthy"]


def test_health_mark__is_written_through_a_temp_file(world, monkeypatch):
    moves = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda a, b: moves.append((os.path.basename(a), os.path.basename(b))) or real(a, b))
    updater.record_health(repo=world.box, data_dir=world.data)
    assert len(moves) == 1 and moves[0][0].startswith(".tmp-") and moves[0][1] == "healthy"


def test_health_mark_unknown(tmp_path, capsys):
    not_a_clone = tmp_path / "plain"
    not_a_clone.mkdir()
    assert updater.record_health(repo=not_a_clone, data_dir=tmp_path / "data") == "unknown"
    assert (tmp_path / "data" / "healthy").read_text() == "unknown"
    assert "not known" in capsys.readouterr().out


@pytest.mark.parametrize("failure", [OSError("no git"), subprocess.TimeoutExpired(["git"], 60), RuntimeError("boom")])
def test_health_mark_unknown__git_cannot_run(tmp_path, monkeypatch, capsys, failure):
    def run(args, timeout, **popen):
        raise failure

    monkeypatch.setattr(updater, "run_command", run)
    assert updater.record_health(repo=tmp_path, data_dir=tmp_path / "data") == "unknown"
    assert (tmp_path / "data" / "healthy").read_text() == "unknown"
    assert "not known" in capsys.readouterr().out


def test_health_mark_unknown__git_prints_something_else(tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "run_command", lambda args, timeout, **popen: finished(args, 0, "HEAD\n"))
    assert updater.record_health(repo=tmp_path, data_dir=tmp_path / "data") == "unknown"


def test_health_mark__never_raises_without_a_usable_folder(world, capsys):
    blocker = world.root / "a-file"
    blocker.write_text("x")
    assert updater.record_health(repo=world.box, data_dir=blocker / "inner") == world.base
    assert "could not be written" in capsys.readouterr().out
    assert updater.record_health(repo=world.root / "missing", data_dir=blocker / "inner") == "unknown"


def test_health_mark__the_mark_is_what_the_updater_waits_for(world):
    """The updater compares the mark with the commit it moved to, so the text must be just the id."""
    updater.record_health(repo=world.box, data_dir=world.data)
    assert world.updater()._mark() == world.base


# --- rollback_notice_once: the updater half ----------------------------------------------


def test_rollback_notice_once__written_by_the_updater(world):
    detached(world)
    world.fake.restart_handler = never_starts
    assert world.updater().apply() == 1 and world.state()["state"] == "rolled_back"
    assert (world.data / "rolled-back").exists()
    assert updater.take_rollback_notice(world.data) is True
    assert not (world.data / "rolled-back").exists()
    assert updater.take_rollback_notice(world.data) is False


def test_rollback_notice_once__written_by_recover(world):
    detached(world)
    cut_update(world, "new")
    assert world.updater().recover() == 0
    assert (world.data / "rolled-back").exists()
    assert updater.take_rollback_notice(world.data) is True
    assert updater.take_rollback_notice(world.data) is False


def test_rollback_notice_once__nothing_to_take(tmp_path):
    assert updater.take_rollback_notice(tmp_path / "no-folder") is False
    (tmp_path / "data").mkdir()
    assert updater.take_rollback_notice(tmp_path / "data") is False


def test_rollback_notice_once__a_notice_that_cannot_be_deleted_gives_false(tmp_path, capsys):
    (tmp_path / "rolled-back").mkdir()
    (tmp_path / "rolled-back" / "inner").write_text("x")  # remove() fails on a folder
    assert updater.take_rollback_notice(tmp_path) is False
    assert (tmp_path / "rolled-back").exists() and "could not be removed" in capsys.readouterr().out


def test_rollback_notice_once__never_raises(tmp_path, monkeypatch):
    blocker = tmp_path / "a-file"
    blocker.write_text("x")
    assert updater.take_rollback_notice(blocker / "inner") is False

    def broken(path):
        raise PermissionError("no rights")

    monkeypatch.setattr(os, "remove", broken)
    assert updater.take_rollback_notice(tmp_path) is False


# --- follow_update: status_texts and the others ------------------------------------------

CLICK = ["sudo", "-n", "systemctl", "start", "--no-block", "gizzstream-update"]


class Follow:
    """The screen's side: a fake clock, a unit that writes records on a schedule, and what was shown."""

    counter = 0

    def __init__(self, tmp_path, start=None):
        self.data = tmp_path / "data"
        self.data.mkdir()
        self.time = FakeTime()
        self.shown, self.sleeps, self.commands = [], [], []
        self.start = start or (lambda args, timeout: finished(args))

    def record(self, state):
        Follow.counter += 1
        updater.write_json(str(self.data / "update.json"), {"state": state, "from": None, "to": None, "time": f"t{Follow.counter}", "message": ""})

    def unit_writes(self, *steps):
        """steps: (seconds after the start, state)."""
        for delay, state in steps:
            self.time.at(delay, lambda state=state: self.record(state))

    def run(self, args, timeout, **popen):
        self.commands.append((args, timeout))
        return self.start(args, timeout)

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.time.sleep(seconds)

    def follow(self):
        before = os.listdir(self.data)
        result = updater.follow_update(self.shown.append, self.data, self.run, self.time.clock, self.sleep)
        self.elapsed = self.time.now - 1000.0
        assert set(os.listdir(self.data)) <= set(before) | {"update.json"}  # no lock, journal or notice
        return result


def test_status_texts(tmp_path):
    flow = Follow(tmp_path)
    steps = ["checking", "available", "downloading", "installing", "restarting", "done"]
    flow.unit_writes(*[(i + 1, s) for i, s in enumerate(steps)])
    assert flow.follow() == "done"
    # three states share "Updating...": it is shown once. `done` has no text and no wait.
    assert flow.shown == ["Checking...", "Updating...", "Restarting..."]
    assert flow.commands == [(CLICK, 10)] and flow.elapsed < 10


@pytest.mark.parametrize(
    "state, text",
    [("up_to_date", "Up to date"), ("offline", "No network"), ("failed", "Update failed"), ("rolled_back", "Rolled back")],
)
def test_status_texts__a_final_text_stays_five_seconds(tmp_path, state, text):
    flow = Follow(tmp_path)
    flow.unit_writes((1, "checking"), (2, state))
    assert flow.follow() == state
    assert flow.shown == ["Checking...", text]  # `Update failed` goes in one piece: the screen breaks it
    assert flow.sleeps[-1] == 5 and 7 <= flow.elapsed < 8.5


def test_status_texts__unreadable_files_are_tried_again(tmp_path):
    flow = Follow(tmp_path)
    (flow.data / "update.json").write_text("{")
    flow.time.at(1, lambda: (flow.data / "update.json").write_text("[]"))
    flow.time.at(2, lambda: (flow.data / "update.json").write_text('{"state": "unheard-of"}'))
    flow.time.at(3, lambda: flow.record("downloading"))
    flow.time.at(4, lambda: flow.record("up_to_date"))
    assert flow.follow() == "up_to_date"
    assert flow.shown == ["Checking...", "Updating...", "Up to date"]


@pytest.mark.parametrize("old", ["up_to_date", "offline", "failed", "rolled_back", "done"])
def test_status_ignores_old_result(tmp_path, old):
    flow = Follow(tmp_path)
    flow.record(old)
    flow.unit_writes((3, "checking"), (5, "downloading"), (7, "done"))
    assert flow.follow() == "done"
    assert flow.shown == ["Checking...", "Updating..."]  # the old text never showed
    assert flow.elapsed < 10


@pytest.mark.parametrize("old", ["up_to_date", "failed"])
def test_status_ignores_old_result__a_new_result_of_the_same_state_counts(tmp_path, old):
    flow = Follow(tmp_path)
    flow.record(old)
    flow.unit_writes((4, old))
    assert flow.follow() == old
    assert flow.shown[-1] == updater.STATUS_TEXTS[old] and flow.elapsed >= 4


@pytest.mark.parametrize("old", ["checking", "downloading", "installing", "restarting"])
def test_status_ignores_old_result__an_old_record_that_is_not_final_is_followed(tmp_path, old):
    flow = Follow(tmp_path)
    flow.record(old)
    flow.unit_writes((2, "restarting"), (3, "done"))
    assert flow.follow() == "done"
    expected = []
    for text in ["Checking...", updater.STATUS_TEXTS[old], "Restarting..."]:  # the old record shows at the first read
        if not expected or expected[-1] != text:
            expected.append(text)
    assert flow.shown == expected


# --- status_unit_never_starts ------------------------------------------------------------


def raising(error):
    def start(args, timeout):
        raise error

    return start


@pytest.mark.parametrize(
    "start",
    [
        lambda args, timeout: finished(args, 1),
        raising(OSError("no sudo")),
        raising(subprocess.TimeoutExpired(CLICK, 10)),
    ],
    ids=["non-zero", "oserror", "timeout"],
)
def test_status_unit_never_starts(tmp_path, start):
    flow = Follow(tmp_path, start)
    flow.record("done")  # an old result must not hide the failure
    assert flow.follow() == "failed"
    assert flow.shown == ["Checking...", "Update failed"] and flow.sleeps == [5]  # no polling for 30 s


def test_status_unit_never_starts__no_new_record_in_thirty_seconds(tmp_path):
    flow = Follow(tmp_path)
    flow.record("up_to_date")
    assert flow.follow() == "failed"
    assert flow.shown == ["Checking...", "Update failed"] and 35 <= flow.elapsed < 36.5


def test_status_unit_never_starts__no_record_at_all(tmp_path):
    flow = Follow(tmp_path)
    assert flow.follow() == "failed" and 35 <= flow.elapsed < 36.5


def test_status_unit_never_starts__a_record_just_in_time_is_followed(tmp_path):
    flow = Follow(tmp_path)
    flow.record("failed")
    flow.unit_writes((29, "checking"), (31, "up_to_date"))
    assert flow.follow() == "up_to_date" and flow.shown == ["Checking...", "Up to date"]


def test_status_ignores_old_result__a_running_update_that_stays_quiet_is_still_followed(tmp_path):
    """A long step writes no record for a while: the 30 s rule is only for an update that never began."""
    flow = Follow(tmp_path)
    flow.record("installing")
    flow.unit_writes((90, "restarting"), (95, "done"))
    assert flow.follow() == "done"
    assert flow.shown == ["Checking...", "Updating...", "Restarting..."] and flow.elapsed < 100


def test_status_ignores_old_result__a_running_update_that_never_changes_ends_at_200_s(tmp_path):
    flow = Follow(tmp_path)
    flow.record("installing")
    assert flow.follow() is None
    assert flow.shown == ["Checking...", "Updating..."] and 200 <= flow.elapsed < 202


def test_status_ignores_old_result__a_start_that_fails_gives_up_even_with_a_running_record(tmp_path):
    flow = Follow(tmp_path, lambda args, timeout: finished(args, 1))
    flow.record("installing")
    assert flow.follow() == "failed" and flow.shown[-1] == "Update failed"


# --- status_time_limit -------------------------------------------------------------------


def test_status_time_limit(tmp_path):
    flow = Follow(tmp_path)
    states = ["checking", "downloading", "installing"]
    real_sleep = flow.sleep

    def sleep(seconds):
        real_sleep(seconds)
        flow.record(states[len(flow.sleeps) % 3])  # the unit keeps writing, never finishes

    flow.sleep = sleep
    assert flow.follow() is None
    assert 200 <= flow.elapsed < 202 and 5 not in flow.sleeps
    assert "Update failed" not in flow.shown and flow.shown[-1] in ("Checking...", "Updating...")


def test_status_time_limit__a_slow_unit_is_not_a_failure_before_it(tmp_path):
    flow = Follow(tmp_path)
    flow.unit_writes((1, "installing"), (150, "done"))
    flow.record("failed")
    assert flow.follow() == "done" and flow.elapsed < 160


# --- units, install_service, entry_point -------------------------------------------------

TRIXIE = ROOT / "timemachine" / "bin" / "trixie"
UPDATE_UNIT = "gizzstream-update.service"
PROGRAM_UNIT = "timemachine.service"


def unit_text(name):
    return (TRIXIE / name).read_text()


def unit_sections(name):
    """{section: [setting lines]} without comments; each setting also keeps the line before it."""
    sections, current, previous = {}, None, ""
    for line in unit_text(name).splitlines():
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line, [])
        elif line.strip() and not line.startswith("#"):
            current.append((line, previous))
        previous = line
    return sections


def settings(name, section):
    return [line for line, _ in unit_sections(name)[section]]


def test_units__program_unit_gains_exactly_the_recover_step_and_the_longer_start_limit():
    assert settings(PROGRAM_UNIT, "[Service]") == [
        "Type=simple",
        "User=__USER__",
        "WorkingDirectory=__HOME__",
        "AmbientCapabilities=CAP_NET_BIND_SERVICE",
        "Environment=PYTHONUNBUFFERED=1",
        "ExecStartPre=-__VENV__/bin/gizzstream-update --recover",
        "TimeoutStartSec=300",
        "ExecStart=__VENV__/bin/timemachine",
        "Restart=on-failure",
        "RestartSec=5",
    ]
    assert settings(PROGRAM_UNIT, "[Unit]") == [
        "Description=Live Music Time Machine (gizzstream)",
        "Wants=network-online.target",
        "After=network-online.target sound.target",
    ]
    assert settings(PROGRAM_UNIT, "[Install]") == ["WantedBy=multi-user.target"]


def test_units__each_new_setting_has_a_comment_that_says_why():
    for line, previous in unit_sections(PROGRAM_UNIT)["[Service]"]:
        if line.startswith(("ExecStartPre=", "TimeoutStartSec=", "AmbientCapabilities=")):
            assert previous.startswith("#"), line
    text = unit_text(PROGRAM_UNIT)
    assert "-__VENV__/bin/gizzstream-update --recover" in text  # the "-" lets a failed recovery still start the program


def test_units__update_unit_is_a_oneshot_without_install_part_or_tie_to_the_program():
    sections = unit_sections(UPDATE_UNIT)
    assert set(sections) == {"[Unit]", "[Service]"}  # no [Install]: it is never enabled
    assert settings(UPDATE_UNIT, "[Service]") == [
        "Type=oneshot",
        "User=__USER__",
        "WorkingDirectory=__HOME__",
        "Environment=PYTHONUNBUFFERED=1",
        "ExecStart=__VENV__/bin/gizzstream-update --apply",
    ]
    for line in settings(UPDATE_UNIT, "[Unit]"):
        assert line.startswith("Description="), line  # no Requires, BindsTo, PartOf, After, Wants on the program
    assert "timemachine.service" not in "\n".join(line for lines in sections.values() for line, _ in lines)
    assert "StartLimit" not in unit_text(UPDATE_UNIT)


def test_units__only_the_three_known_placeholders_are_used():
    for name in (PROGRAM_UNIT, UPDATE_UNIT):
        assert set(re.findall(r"__[A-Z]+__", unit_text(name))) <= {"__USER__", "__HOME__", "__VENV__"}


def test_units__the_installer_script_stays_executable():
    assert os.access(TRIXIE / "install_service.sh", os.X_OK)


# What the installer asks sudo to do for the rule, in this order, before it touches the units.
RULE_STEPS = [
    "tee /etc/sudoers.d/gizzstream.new",
    "chmod 0440 /etc/sudoers.d/gizzstream.new",
    "visudo -cf /etc/sudoers.d/gizzstream.new",
    "mv -f /etc/sudoers.d/gizzstream.new /etc/sudoers.d/gizzstream",
]
POLKIT_DIR = "/etc/polkit-1/rules.d"
DNSMASQ_DIR = "/etc/NetworkManager/dnsmasq-shared.d"
DNSMASQ_BASE_CHECK = "dpkg -s dnsmasq-base"
APT_INSTALL = "apt-get install -y dnsmasq-base"
# Then the Wi-Fi setup files: each folder made, the file written under a dotted name, then renamed.
WIFI_STEPS = [
    f"mkdir -p {POLKIT_DIR}",
    f"tee {POLKIT_DIR}/.50-gizzstream.rules.new",
    f"chmod 0644 {POLKIT_DIR}/.50-gizzstream.rules.new",
    f"mv -f {POLKIT_DIR}/.50-gizzstream.rules.new {POLKIT_DIR}/50-gizzstream.rules",
    f"mkdir -p {DNSMASQ_DIR}",
    f"tee {DNSMASQ_DIR}/.gizzstream.conf.new",
    f"chmod 0644 {DNSMASQ_DIR}/.gizzstream.conf.new",
    f"mv -f {DNSMASQ_DIR}/.gizzstream.conf.new {DNSMASQ_DIR}/gizzstream.conf",
]
UNIT_STEPS = [
    "tee /etc/systemd/system/timemachine.service",
    "tee /etc/systemd/system/gizzstream-update.service",
    "systemctl daemon-reload",
    "systemctl enable timemachine.service",
]
FAKE_REGISTRY = ["global", "country GB: DFS-UNSET", "\t(2402 - 2482 @ 40), (N/A, 20)", "\t(5170 - 5250 @ 80), (N/A, 20)", "\t(5250 - 5330 @ 80), (N/A, 20)"]


class Install:
    """Runs the real install_service.sh with a fake `sudo` as the only one on PATH.

    PATH holds one folder: symlinks to the few tools the script needs (`sed`, `dirname`, `cat`,
    `head`), fake `dpkg` and `iw`, and the fake `sudo`. The real `sudo`, `systemctl` and `apt-get`
    cannot be found, and the fake writes only below the test's folder. Nothing is inherited from
    the environment but what is passed.
    """

    # The rule goes into $FAKE_SUDOERS, the Wi-Fi files into $FAKE_POLKIT and $FAKE_DNSMASQ, the
    # units into $FAKE_ETC. $FAKE_FAIL names a call (its start, as sudo got it) that exits 1
    # without doing anything. The few tools the fake itself needs are called by full path, so the
    # script's own PATH stays its few tools and sudo. $FAKE_EVENTS gets every sudo, dpkg and iw call
    # in order.
    FAKE_SUDO = """#!/bin/bash
echo "$*" >> "$FAKE_LOG"
echo "sudo $*" >> "$FAKE_EVENTS"
if [ -n "$FAKE_FAIL" ] && [[ "$*" == "$FAKE_FAIL"* ]]; then
    echo "fake sudo: failing: $*" >&2
    exit 1
fi
case "$*" in
    "tee /etc/systemd/system/timemachine.service" | "tee /etc/systemd/system/gizzstream-update.service")
        cat > "$FAKE_ETC/${2##*/}" ;;
    "tee /etc/sudoers.d/gizzstream.new") cat > "$FAKE_SUDOERS/gizzstream.new" ;;
    "chmod 0440 /etc/sudoers.d/gizzstream.new") /bin/chmod 0440 "$FAKE_SUDOERS/gizzstream.new" ;;
    "visudo -cf /etc/sudoers.d/gizzstream.new") /bin/cp -f "$FAKE_SUDOERS/gizzstream.new" "$FAKE_CHECKED" ;;
    "mv -f /etc/sudoers.d/gizzstream.new /etc/sudoers.d/gizzstream") /bin/mv -f "$FAKE_SUDOERS/gizzstream.new" "$FAKE_SUDOERS/gizzstream" ;;
    "rm -f /etc/sudoers.d/gizzstream.new") /bin/rm -f "$FAKE_SUDOERS/gizzstream.new" ;;
    "mkdir -p /etc/polkit-1/rules.d") /bin/mkdir -p "$FAKE_POLKIT" ;;
    "tee /etc/polkit-1/rules.d/.50-gizzstream.rules.new") cat > "$FAKE_POLKIT/.50-gizzstream.rules.new" ;;
    "chmod 0644 /etc/polkit-1/rules.d/.50-gizzstream.rules.new") /bin/chmod 0644 "$FAKE_POLKIT/.50-gizzstream.rules.new" ;;
    "mv -f /etc/polkit-1/rules.d/.50-gizzstream.rules.new /etc/polkit-1/rules.d/50-gizzstream.rules") /bin/mv -f "$FAKE_POLKIT/.50-gizzstream.rules.new" "$FAKE_POLKIT/50-gizzstream.rules" ;;
    "mkdir -p /etc/NetworkManager/dnsmasq-shared.d") /bin/mkdir -p "$FAKE_DNSMASQ" ;;
    "tee /etc/NetworkManager/dnsmasq-shared.d/.gizzstream.conf.new") cat > "$FAKE_DNSMASQ/.gizzstream.conf.new" ;;
    "chmod 0644 /etc/NetworkManager/dnsmasq-shared.d/.gizzstream.conf.new") /bin/chmod 0644 "$FAKE_DNSMASQ/.gizzstream.conf.new" ;;
    "mv -f /etc/NetworkManager/dnsmasq-shared.d/.gizzstream.conf.new /etc/NetworkManager/dnsmasq-shared.d/gizzstream.conf") /bin/mv -f "$FAKE_DNSMASQ/.gizzstream.conf.new" "$FAKE_DNSMASQ/gizzstream.conf" ;;
    "rm -f /etc/polkit-1/rules.d/.50-gizzstream.rules.new /etc/NetworkManager/dnsmasq-shared.d/.gizzstream.conf.new")
        /bin/rm -f "$FAKE_POLKIT/.50-gizzstream.rules.new" "$FAKE_DNSMASQ/.gizzstream.conf.new" ;;
    "apt-get install -y dnsmasq-base") ;;
    "systemctl daemon-reload" | "systemctl enable timemachine.service") ;;
    *) echo "fake sudo: unexpected: $*" >&2; exit 97 ;;
esac
"""

    # `dpkg -s` fails when $FAKE_DPKG_MISSING is set; `iw reg get` prints the registry text and
    # exits with $FAKE_IW_EXIT. Both note the call in $FAKE_EVENTS.
    FAKE_DPKG = """#!/bin/bash
echo "dpkg $*" >> "$FAKE_EVENTS"
[ -z "$FAKE_DPKG_MISSING" ]
"""
    FAKE_IW = """#!/bin/bash
echo "iw $*" >> "$FAKE_EVENTS"
while IFS= read -r line; do echo "$line"; done < "$FAKE_REGISTRY"
exit "$FAKE_IW_EXIT"
"""

    def __init__(self, tmp_path, venv_name="venv", home_name="home"):
        self.tools = tmp_path / "tools"
        self.etc = tmp_path / "etc"
        self.sudoers = tmp_path / "sudoers.d"
        self.polkit = tmp_path / "polkit"  # made by the fake's `mkdir -p`, not here
        self.dnsmasq = tmp_path / "dnsmasq"
        self.checked = tmp_path / "checked-by-visudo"
        self.log = tmp_path / "sudo.log"
        self.events = tmp_path / "events.log"
        self.registry = tmp_path / "registry.txt"
        self.registry.write_text("\n".join(FAKE_REGISTRY) + "\n")
        self.home = tmp_path / home_name
        self.venv = tmp_path / venv_name
        for folder in (self.tools, self.etc, self.sudoers, self.home, self.venv / "bin"):
            folder.mkdir(parents=True)
        for tool in ("sed", "dirname", "cat", "head"):
            (self.tools / tool).symlink_to(shutil.which(tool))
        for name, text in (("sudo", self.FAKE_SUDO), ("dpkg", self.FAKE_DPKG), ("iw", self.FAKE_IW)):
            (self.tools / name).write_text(text)
            (self.tools / name).chmod(0o755)

    def remove_tool(self, name):
        (self.tools / name).unlink()

    def make_commands(self, *names):
        for name in names:
            (self.venv / "bin" / name).write_text("#!/bin/sh\n")
            (self.venv / "bin" / name).chmod(0o755)

    def run(self, virtual_env="default", user="tester", fail="", dpkg_missing=False, iw_exit=0):
        env = {
            "PATH": str(self.tools),
            "HOME": str(self.home),
            "USER": user,
            "FAKE_LOG": str(self.log),
            "FAKE_EVENTS": str(self.events),
            "FAKE_ETC": str(self.etc),
            "FAKE_SUDOERS": str(self.sudoers),
            "FAKE_POLKIT": str(self.polkit),
            "FAKE_DNSMASQ": str(self.dnsmasq),
            "FAKE_CHECKED": str(self.checked),
            "FAKE_FAIL": fail,
            "FAKE_DPKG_MISSING": "1" if dpkg_missing else "",
            "FAKE_IW_EXIT": str(iw_exit),
            "FAKE_REGISTRY": str(self.registry),
        }
        if virtual_env == "default":
            virtual_env = str(self.venv)
        if virtual_env is not None:
            env["VIRTUAL_ENV"] = virtual_env
        assert shutil.which("sudo", path=env["PATH"]) == str(self.tools / "sudo")
        return subprocess.run(["/bin/bash", str(TRIXIE / "install_service.sh")], env=env, capture_output=True, text=True, timeout=10)

    def sudo_calls(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def event_calls(self):
        return self.events.read_text().splitlines() if self.events.exists() else []


def test_install_service__installs_both_units_filled_in_and_enables_only_the_program(tmp_path):
    install = Install(tmp_path)
    install.make_commands("timemachine", "gizzstream-update")
    done = install.run()
    assert done.returncode == 0, done.stderr
    assert install.sudo_calls() == RULE_STEPS + WIFI_STEPS + UNIT_STEPS
    assert sorted(path.name for path in install.etc.iterdir()) == [UPDATE_UNIT, PROGRAM_UNIT]
    for name in (PROGRAM_UNIT, UPDATE_UNIT):
        expected = unit_text(name).replace("__USER__", "tester").replace("__HOME__", str(install.home)).replace("__VENV__", str(install.venv))
        assert (install.etc / name).read_text() == expected
        assert not re.search(r"__(USER|HOME|VENV)__", (install.etc / name).read_text())
    assert f"ExecStart={install.venv}/bin/gizzstream-update --apply" in (install.etc / UPDATE_UNIT).read_text()
    assert f"ExecStartPre=-{install.venv}/bin/gizzstream-update --recover" in (install.etc / PROGRAM_UNIT).read_text()
    assert "Enabled" in done.stdout


def test_install_service__no_placeholder_is_left_when_paths_have_spaces_and_dots(tmp_path):
    install = Install(tmp_path, venv_name="my venv (1).env", home_name="home dir.x")
    install.make_commands("timemachine", "gizzstream-update")
    done = install.run()
    assert done.returncode == 0, done.stderr
    for name in (PROGRAM_UNIT, UPDATE_UNIT):
        text = (install.etc / name).read_text()
        assert not re.search(r"__[A-Z]+__", text)
        assert f"WorkingDirectory={install.home}\n" in text
    assert f"ExecStart={install.venv}/bin/gizzstream-update --apply\n" in (install.etc / UPDATE_UNIT).read_text()


def test_install_service__refuses_when_gizzstream_update_is_missing(tmp_path):
    install = Install(tmp_path)
    install.make_commands("timemachine")
    done = install.run()
    assert done.returncode == 1
    assert f"{install.venv}/bin/gizzstream-update not found" in done.stdout
    assert "pip install -e ." in done.stdout
    assert install.sudo_calls() == [] and list(install.etc.iterdir()) == []


def test_install_service__refuses_when_timemachine_is_missing(tmp_path):
    install = Install(tmp_path)
    install.make_commands("gizzstream-update")
    done = install.run()
    assert done.returncode == 1 and f"{install.venv}/bin/timemachine not found" in done.stdout
    assert install.sudo_calls() == []


def test_install_service__refuses_without_a_venv(tmp_path):
    install = Install(tmp_path)
    done = install.run(virtual_env=None)
    assert done.returncode == 1 and "Activate your venv first" in done.stdout
    assert install.sudo_calls() == []


# --- the sudo rule: text, order, refusals, names --------------------------------------------

RULE_LINES = [
    "tester ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block gizzstream-update",
    "tester ALL=(root) NOPASSWD: /usr/bin/systemctl restart timemachine.service",
    "tester ALL=(root) NOPASSWD: /usr/bin/systemctl restart --no-block timemachine.service",
    'tester ALL=(root) NOPASSWD: /usr/sbin/poweroff ""',
    'tester ALL=(root) NOPASSWD: /usr/sbin/reboot ""',
]


def installed(tmp_path, **run_arguments):
    """An installer run on an empty box. Returns the Install and the finished process."""
    install = Install(tmp_path)
    install.make_commands("timemachine", "gizzstream-update")
    return install, install.run(**run_arguments)


def test_sudo_rule_text(tmp_path):
    install, done = installed(tmp_path)
    assert done.returncode == 0, done.stderr
    path = install.sudoers / "gizzstream"
    text = path.read_text()
    lines = text.splitlines()
    assert text.endswith("\n") and len(lines) == 6  # one comment, then the five
    assert lines[0].startswith("# ") and lines[1:] == RULE_LINES
    for never in ("*", "Defaults", "Cmnd_Alias", "ALL=(ALL)"):
        assert never not in text
    assert path.stat().st_mode & 0o777 == 0o440


def test_sudo_rule_install_order(tmp_path):
    """
    Sequence: script -> sudo tee (temporary name) -> chmod 0440 -> visudo -cf -> mv -f onto the real name
              -> dpkg -s dnsmasq-base -> polkit file -> dnsmasq file -> iw reg get
              -> units -> daemon-reload -> enable. Nothing is moved before visudo has read the file.
    """
    install, done = installed(tmp_path)
    assert done.returncode == 0, done.stderr
    expected = RULE_STEPS + WIFI_STEPS + UNIT_STEPS
    assert install.sudo_calls() == expected
    assert install.event_calls() == (
        [f"sudo {call}" for call in RULE_STEPS]
        + [DNSMASQ_BASE_CHECK]
        + [f"sudo {call}" for call in WIFI_STEPS]
        + ["iw reg get"]
        + [f"sudo {call}" for call in UNIT_STEPS]
    )
    final = install.sudoers / "gizzstream"
    assert install.checked.read_text() == final.read_text()  # visudo saw what was moved
    assert [p.name for p in install.sudoers.iterdir()] == ["gizzstream"]  # no temporary file is left
    install.log.unlink()
    again = install.run()
    assert again.returncode == 0 and install.sudo_calls() == expected  # a second run gives the same
    assert [p.name for p in install.sudoers.iterdir()] == ["gizzstream"] and final.read_text().splitlines()[1:] == RULE_LINES


@pytest.mark.parametrize("step", ["tee", "chmod", "visudo", "mv"])
def test_sudo_rule_refused(tmp_path, step):
    """A failing step removes the temporary file, says so in one line, and leaves the old rule and the units alone."""
    install = Install(tmp_path)
    install.make_commands("timemachine", "gizzstream-update")
    (install.sudoers / "gizzstream").write_text("# the rule from an earlier run\n")
    position = next(i for i, call in enumerate(RULE_STEPS) if call.startswith(step))
    done = install.run(fail=RULE_STEPS[position])
    assert done.returncode == 1
    assert done.stdout.splitlines() == ["The sudo rule was not installed and nothing else was changed."]
    assert install.sudo_calls() == RULE_STEPS[: position + 1] + ["rm -f /etc/sudoers.d/gizzstream.new"]  # nothing after
    assert [p.name for p in install.sudoers.iterdir()] == ["gizzstream"]
    assert (install.sudoers / "gizzstream").read_text() == "# the rule from an earlier run\n"
    assert list(install.etc.iterdir()) == []  # no unit was written


@pytest.mark.parametrize("user", ["tester", "pi_2-x"])
def test_sudo_rule_user_names(tmp_path, user):
    install, done = installed(tmp_path, user=user)
    assert done.returncode == 0, done.stderr
    lines = (install.sudoers / "gizzstream").read_text().splitlines()
    assert lines[1:] == [line.replace("tester", user, 1) for line in RULE_LINES]


@pytest.mark.parametrize(
    "user",
    ["", "root", "a ALL=(ALL) NOPASSWD: ALL", "Pi", "a,b", "%admin", "#1000", "x\nALL ALL=(ALL) ALL", "café", "-x", "1abc"],
)
def test_sudo_rule_user_names__refused_before_any_sudo(tmp_path, user):
    install, done = installed(tmp_path, user=user)
    assert done.returncode == 1 and "not allowed in the sudo rule" in done.stdout
    assert install.sudo_calls() == []
    assert list(install.sudoers.iterdir()) == [] and list(install.etc.iterdir()) == []


# --- the Wi-Fi setup files: package check, polkit rule, dnsmasq file, `iw`, refusals ----------

POLKIT_ACTIONS = [
    "org.freedesktop.NetworkManager.network-control",
    "org.freedesktop.NetworkManager.settings.modify.system",
    "org.freedesktop.NetworkManager.wifi.share.open",
    "org.freedesktop.NetworkManager.wifi.scan",
    "org.freedesktop.NetworkManager.enable-disable-wifi",
]
WIFI_MESSAGE = "The Wi-Fi setup files were not installed and the units were not changed."


def test_install_service__the_script_is_valid_bash():
    done = subprocess.run(["/bin/bash", "-n", str(TRIXIE / "install_service.sh")], capture_output=True, text=True, timeout=10)
    assert done.returncode == 0, done.stderr


def test_install_service__the_header_says_to_run_it_once_on_every_box_after_this_release():
    header = "\n".join(line for line in (TRIXIE / "install_service.sh").read_text().splitlines()[:20] if line.startswith("#"))
    assert "once on every" in header and "Wi-Fi" in header


def test_install_service__wifi_files_are_written_under_dotted_names_then_renamed(tmp_path):
    install, done = installed(tmp_path)
    assert done.returncode == 0, done.stderr
    for call in install.sudo_calls():
        if call.startswith(("tee ", "chmod ")) and (POLKIT_DIR in call or DNSMASQ_DIR in call):
            assert Path(call.split()[-1]).name.startswith("."), call  # polkit and dnsmasq ignore dot names
    assert sorted(p.name for p in install.polkit.iterdir()) == ["50-gizzstream.rules"]
    assert sorted(p.name for p in install.dnsmasq.iterdir()) == ["gizzstream.conf"]  # no temporary file is left
    assert (install.polkit / "50-gizzstream.rules").stat().st_mode & 0o777 == 0o644
    assert (install.dnsmasq / "gizzstream.conf").stat().st_mode & 0o777 == 0o644


@pytest.mark.parametrize("user", ["tester", "pi_2-x"])
def test_polkit_rule__names_the_user_and_exactly_the_five_actions(tmp_path, user):
    install, done = installed(tmp_path, user=user)
    assert done.returncode == 0, done.stderr
    text = (install.polkit / "50-gizzstream.rules").read_text()
    assert re.findall(r'"(org\.freedesktop\.[^"]*)"', text) == POLKIT_ACTIONS  # each with its full prefix
    assert re.findall(r'subject\.user == "([^"]*)"', text) == [user]
    assert "*" not in text and "$" not in text  # no wildcard, nothing left unexpanded
    assert text.startswith("//") and text.endswith("});\n")


def test_dnsmasq_file__answers_every_name_with_the_box(tmp_path):
    install, done = installed(tmp_path)
    assert done.returncode == 0, done.stderr
    assert (install.dnsmasq / "gizzstream.conf").read_text() == "address=/#/10.42.0.1\n"


def test_install_service__apt_get_runs_only_when_dpkg_says_the_package_is_missing(tmp_path):
    install, done = installed(tmp_path)
    assert done.returncode == 0 and APT_INSTALL not in install.sudo_calls()
    assert "dnsmasq-base is already installed" in done.stdout

    missing = tmp_path / "missing"
    missing.mkdir()
    install, done = installed(missing, dpkg_missing=True)
    assert done.returncode == 0, done.stderr
    assert install.sudo_calls() == RULE_STEPS + [APT_INSTALL] + WIFI_STEPS + UNIT_STEPS  # before any Wi-Fi file
    assert "Installed dnsmasq-base" in done.stdout


def test_install_service__a_failed_package_install_says_so_and_changes_nothing_more(tmp_path):
    install, done = installed(tmp_path, dpkg_missing=True, fail=APT_INSTALL)
    assert done.returncode == 1
    assert done.stdout.splitlines()[-1].startswith("dnsmasq-base is not installed and could not be installed.")
    assert "apt-get install dnsmasq-base" in done.stdout
    assert install.sudo_calls() == RULE_STEPS + [APT_INSTALL]
    assert not install.polkit.exists() and not install.dnsmasq.exists() and list(install.etc.iterdir()) == []


@pytest.mark.parametrize("step", WIFI_STEPS)
def test_install_service__a_refused_wifi_write_prints_the_plain_message_and_writes_no_unit(tmp_path, step):
    install, done = installed(tmp_path, fail=step)
    position = WIFI_STEPS.index(step)
    assert done.returncode == 1
    assert done.stdout.splitlines()[-1] == WIFI_MESSAGE
    cleanup = f"rm -f {POLKIT_DIR}/.50-gizzstream.rules.new {DNSMASQ_DIR}/.gizzstream.conf.new"
    assert install.sudo_calls() == RULE_STEPS + WIFI_STEPS[: position + 1] + [cleanup]  # nothing after
    for folder in (install.polkit, install.dnsmasq):
        assert not folder.exists() or not [p for p in folder.iterdir() if p.name.startswith(".")]  # the temp is removed
    assert list(install.etc.iterdir()) == []  # no unit was written
    assert "iw" not in " ".join(install.event_calls()).replace("sudo", "")


def test_install_service__prints_the_first_three_lines_of_the_wifi_country(tmp_path):
    install, done = installed(tmp_path)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    assert lines[lines.index("global") :][:3] == FAKE_REGISTRY[:3]
    assert FAKE_REGISTRY[3] not in done.stdout  # head -3


@pytest.mark.parametrize("breakage", ["iw exits 1", "no iw", "no head"])
def test_install_service__iw_or_head_failing_never_stops_the_install(tmp_path, breakage):
    install = Install(tmp_path)
    install.make_commands("timemachine", "gizzstream-update")
    if breakage == "no iw":
        install.remove_tool("iw")
    if breakage == "no head":
        install.remove_tool("head")
    done = install.run(iw_exit=1 if breakage == "iw exits 1" else 0)
    assert done.returncode == 0, done.stderr
    assert install.sudo_calls() == RULE_STEPS + WIFI_STEPS + UNIT_STEPS  # the units are still written
    assert (install.etc / PROGRAM_UNIT).exists() and "Enabled" in done.stdout
    if breakage == "no iw":
        assert "iw not found" in done.stdout


# --- the sudo rule against the program's own commands ----------------------------------------


def sudo_command_lines(path, names):
    """Each command the file runs with sudo, as words after `sudo` and `-n`: list literals such as
    ["sudo", "-n", "systemctl", ...] and the strings given to os.system. `names` resolves constants."""
    tree = ast.parse(Path(path).read_text())
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.List) and node.elts and isinstance(node.elts[0], ast.Constant) and node.elts[0].value == "sudo":
            words = [e.value if isinstance(e, ast.Constant) else names[e.id] for e in node.elts]
            found.append([w for w in words[1:] if w != "-n"])
        elif isinstance(node, ast.Call) and ast.unparse(node.func) == "os.system":
            arg = node.args[0] if node.args else None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("sudo "):
                found.append(arg.value.split()[1:])
    return found


def rule_line_for(words):
    """What the rule must say for a command: full path, the same arguments, `""` when there are none."""
    program, arguments = words[0], words[1:]
    if program == "systemctl":
        return " ".join(["/usr/bin/systemctl"] + arguments)
    return f"/usr/sbin/{program} " + (" ".join(arguments) if arguments else '""')


def test_sudo_rule_matches_the_code(tmp_path):
    install, done = installed(tmp_path)
    assert done.returncode == 0, done.stderr
    in_rule = {line.split("NOPASSWD: ", 1)[1] for line in (install.sudoers / "gizzstream").read_text().splitlines()[1:]}
    commands = sudo_command_lines(updater.__file__, {"SERVICE": updater.SERVICE})
    # `sudo -n -l <command>` only asks whether the command is allowed
    asked = [c[1:] for c in commands if c[0] == "-l"]
    run = [c for c in commands if c[0] != "-l"]
    # the 78 rpm switch has no button connected and is not in the rule
    live = [c for c in sudo_command_lines(ROOT / "timemachine" / "livemusic.py", {}) if c != ["service", "timemachine", "restart"]]
    needed = {rule_line_for(c) for c in run + live}
    assert needed == in_rule
    assert len(run) == 3 and len(live) == 2  # the update's start and two restarts; poweroff and reboot
    assert [rule_line_for(c) for c in asked] == ["/usr/bin/systemctl restart timemachine.service"]


# --- the updater asks for the rule, and never for a password ---------------------------------


def sudo_calls_of(world):
    return [call.args for call in world.fake.calls if call.args[0] == "sudo"]


def assert_never_asks(calls):
    assert calls and all(args[:2] == ["sudo", "-n"] for args in calls), calls


def test_sudo_never_asks__every_sudo_in_the_source_has_n():
    commands = [
        node
        for node in ast.walk(ast.parse(Path(updater.__file__).read_text()))
        if isinstance(node, ast.List) and node.elts and isinstance(node.elts[0], ast.Constant) and node.elts[0].value == "sudo"
    ]
    assert len(commands) == 4  # the early check, the start, the restart, the restart that does not wait
    for node in commands:
        assert isinstance(node.elts[1], ast.Constant) and node.elts[1].value == "-n", ast.unparse(node)


def test_sudo_never_asks__an_update(world):
    assert world.updater().apply() == 0
    assert_never_asks(sudo_calls_of(world))
    assert len(sudo_calls_of(world)) == 2  # the early check and the restart


def test_sudo_never_asks__after_a_cut(world):
    detached(world)
    cut_update(world, "old-index")
    assert world.updater().apply() == 1
    assert_never_asks(sudo_calls_of(world))


def test_sudo_never_asks__going_back_after_a_failed_install(world):
    detached(world)
    world.option("with-setup")
    runs = []
    world.fake.pip_handler = lambda call: runs.append(call) or finished(call.args, 1 if len(runs) == 1 else 0)
    assert world.updater().apply() == 1 and world.state()["state"] == "rolled_back"
    calls = sudo_calls_of(world)
    assert_never_asks(calls)
    assert [args[2:] for args in calls] == [["-l", "systemctl", "restart", updater.SERVICE], ["systemctl", "restart", updater.SERVICE]]


def test_sudo_never_asks__when_going_back_fails(world):
    detached(world)
    half_way_checkout(world, "exit")
    world.fake.git_hooks["read-tree"] = lambda call: break_with("exit", call)
    assert world.updater().apply() == 1
    assert_never_asks(sudo_calls_of(world))
    assert sudo_calls_of(world)[-1][2:4] == ["systemctl", "restart"] and "--no-block" in sudo_calls_of(world)[-1]


def test_sudo_never_asks__the_menu_start(tmp_path):
    flow = Follow(tmp_path)
    flow.unit_writes((1, "checking"), (2, "up_to_date"))
    assert flow.follow() == "up_to_date"
    assert_never_asks([args for args, _ in flow.commands])


def test_missing_rule_stops_early(world):
    world.fake.rule_handler = lambda call: finished(call.args, 1)
    before = world.snapshot()
    assert world.updater().apply() == 1
    state = world.state()
    assert state["state"] == "failed"
    assert state["message"] == "This box may not restart itself without a password. Run timemachine/bin/trixie/install_service.sh once."
    assert world.snapshot() == before and world.journal() is None and not (world.data / "rolled-back").exists()
    assert not {"git fetch", "git checkout", "git read-tree", "pip install", "systemctl restart"} & set(world.names())
    assert world.names()[-1] == "-l systemctl" and lock_is_free(world)


@pytest.mark.parametrize("how", ["timeout", "oserror"])
def test_missing_rule_stops_early__a_check_that_cannot_run_counts_as_missing(world, how):
    def asked(call):
        raise subprocess.TimeoutExpired(call.args, call.timeout) if how == "timeout" else OSError("no sudo")

    world.fake.rule_handler = asked
    assert world.updater().apply() == 1 and world.state()["state"] == "failed"
    assert not {"git fetch", "git checkout", "pip install", "systemctl restart"} & set(world.names())


def test_missing_rule_stops_early__the_check_comes_before_every_other_step(world):
    assert world.updater().apply() == 0
    names = world.names()
    assert names.count("-l systemctl") == 1
    assert names.index("-l systemctl") < names.index("git fetch") < names.index("git checkout") < names.index("systemctl restart")
    assert world.calls_named("-l systemctl")[0].args == ["sudo", "-n", "-l", "systemctl", "restart", updater.SERVICE]


def test_early_check_only_when_needed__not_when_up_to_date(world):
    world.option("main")
    world.fake.rule_handler = lambda call: finished(call.args, 1)
    assert world.updater().apply() == 0 and world.state()["state"] == "up_to_date"
    assert "-l systemctl" not in world.names()


def test_early_check_only_when_needed__not_on_the_way_back(world):
    """An update that was cut off is always undone, whatever the box's sudo says."""
    detached(world)
    before = world.snapshot()
    cut_update(world, "old-index")
    world.fake.rule_handler = lambda call: finished(call.args, 1)
    assert world.updater().apply() == 1
    assert_gone_back(world, before)
    assert "-l systemctl" not in world.names()
    assert [c.args for c in world.calls_named("systemctl restart")] == [["sudo", "-n", "systemctl", "restart", updater.SERVICE]]


def test_start_failure_is_logged__the_last_line_of_the_error_text(tmp_path, capsys):
    error = "sudo: a terminal is required\nsudo: a password is required\n\n"
    flow = Follow(tmp_path, lambda args, timeout: finished(args, 1, err=error))
    assert flow.follow() == "failed"
    assert flow.shown == ["Checking...", "Update failed"] and flow.sleeps == [5]
    assert capsys.readouterr().out == "Could not start the update: sudo: a password is required\n"


def test_start_failure_is_logged__at_most_200_characters(tmp_path, capsys):
    flow = Follow(tmp_path, lambda args, timeout: finished(args, 1, err="first\n" + "x" * 300 + "\n"))
    assert flow.follow() == "failed"
    assert capsys.readouterr().out == "Could not start the update: " + "x" * 200 + "\n"


@pytest.mark.parametrize(
    "start, said",
    [
        (raising(subprocess.TimeoutExpired(CLICK, 10)), "timed out"),
        (raising(OSError("no sudo")), "could not be run"),
        (lambda args, timeout: finished(args, 3), "exit code 3"),  # nothing on stderr to quote
    ],
    ids=["timeout", "oserror", "no-text"],
)
def test_start_failure_is_logged__timeout_missing_program_and_silence(tmp_path, capsys, start, said):
    flow = Follow(tmp_path, start)
    assert flow.follow() == "failed" and flow.shown == ["Checking...", "Update failed"]
    assert capsys.readouterr().out == f"Could not start the update: {said}\n"


def test_start_failure_is_logged__the_start_gets_a_pipe_for_the_error_text(tmp_path):
    seen = {}

    class Spy(Follow):
        def run(self, args, timeout, **popen):
            seen.update(popen)
            return super().run(args, timeout)

    flow = Spy(tmp_path, lambda args, timeout: finished(args, 1))
    flow.follow()
    assert seen["stderr"] == subprocess.PIPE and seen["stdout"] == subprocess.DEVNULL


def setup_arguments():
    """The literal arguments of the `setup(...)` call, read from the source without running it."""
    tree = ast.parse((ROOT / "setup.py").read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "setup"]
    assert len(calls) == 1
    return {kw.arg: ast.literal_eval(kw.value) for kw in calls[0].keywords if kw.arg in ("entry_points", "scripts")}


def test_entry_point():
    arguments = setup_arguments()
    scripts = arguments["entry_points"]["console_scripts"]
    assert scripts.count("gizzstream-update=timemachine.updater:main") == 1
    assert [s for s in scripts if s.startswith("gizzstream-update")] == ["gizzstream-update=timemachine.updater:main"]
    assert callable(updater.main)
    assert not [s for s in arguments["scripts"] if "gizzstream-update" in s or "trixie" in s]


# --- the classic app (livemusic.py) --------------------------------------------------------
# livemusic.py runs the program when it is imported, so its functions are lifted out of the
# source with `ast` and run on fakes. Only the screen, the player, the events, the clock and
# the updater's `follow_update` arguments are fakes; a name a function should not use is not
# given, so using it fails the test.

LIVEMUSIC = ROOT / "timemachine" / "livemusic.py"
APP_TEXTS = ["Checking...", "Updating...", "Restarting...", "Up to date", "No network", "Update failed", "Rolled back"]
APP_LOGGER = logging.getLogger("livemusic-test")


def lift(names, space=None, **fakes):
    """The named top-level functions of livemusic.py, defined in a namespace that holds only `fakes`."""
    tree = ast.parse(LIVEMUSIC.read_text())
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert sorted(node.name for node in found) == sorted(names)
    space = {} if space is None else space
    space.update(fakes)
    exec(compile(ast.Module(body=found, type_ignores=[]), str(LIVEMUSIC), "exec"), space)
    return space


def function_node(name):
    return next(n for n in ast.parse(LIVEMUSIC.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == name)


class AppScreen:
    """The classic screen: records what is drawn and what is put back."""

    def __init__(self, events):
        self.image = types.SimpleNamespace(tobytes=lambda: b"before", frombytes=lambda data: events.append(("frombytes", data)))
        self.wake_up = lambda: events.append("wake_up")
        self.show_text = lambda text, **kwargs: events.append(("show_text", text, kwargs))
        self.show_experience = lambda **kwargs: events.append(("show_experience", kwargs))
        self.refresh = lambda **kwargs: events.append(("refresh", kwargs))


def test_loop_other_exits_unchanged__the_file_compiles():
    compile(LIVEMUSIC.read_text(), str(LIVEMUSIC), "exec")


# status_text_fits


@pytest.mark.parametrize("text", APP_TEXTS)
def test_status_text_fits(screen, monkeypatch, text):
    from timemachine import controls

    drawn = []
    real_show_text = screen.show_text

    def spy(text, **kwargs):
        font = kwargs.get("font") or screen.font
        drawn.append((text, kwargs, [controls._getfontsize(font, line)[0] for line in text.split("\n")]))
        return real_show_text(text, **kwargs)

    monkeypatch.setattr(screen, "show_text", spy)
    lift(["show_update_status"], TMB=types.SimpleNamespace(scr=screen))["show_update_status"](text)
    [(shown, kwargs, widths)] = drawn
    assert kwargs == {"clear": True, "force": True}
    assert screen.width == 160 and max(widths) <= screen.width, widths
    assert shown.replace("\n", " ") == text
    assert (shown == "Update\nfailed") == (text == "Update failed")


def test_status_text_fits__update_failed_on_one_line_is_too_wide(screen):
    from timemachine import controls

    assert controls._getfontsize(screen.font, "Update failed")[0] > screen.width


def test_status_text_fits__the_screen_is_woken_before_it_is_drawn_on():
    events = []
    lift(["show_update_status"], TMB=types.SimpleNamespace(scr=AppScreen(events)))["show_update_status"]("Up to date")
    assert events == ["wake_up", ("show_text", "Up to date", {"clear": True, "force": True})]


# menu_update


class MenuApp:
    """run_month_menu, with the real `follow_update` on a fake clock and a fake unit."""

    def __init__(self, tmp_path, final=None, selection="Update code", update_names=True, follow_error=None):
        self.events = events = []
        self.flow = flow = Follow(tmp_path)
        flow.start = lambda args, timeout: (flow.record(final or "installing"), finished(args))[1]  # None: never ends
        self.current = {"PLAY_STATE": 4}
        self.os_calls = []

        def set_current(current):
            self.current = dict(current)

        def follow(show):
            if follow_error:
                raise follow_error
            return updater.follow_update(show, flow.data, flow.run, flow.time.clock, flow.sleep)

        player = types.SimpleNamespace(pause=lambda: events.append("pause"), play=lambda wait: events.append(("play", wait)))
        reader = types.SimpleNamespace(date=None, set_date=lambda date: events.append(("set_date", date)))
        self.state = types.SimpleNamespace(player=player, date_reader=reader, get_current=lambda: dict(self.current), set=set_current)
        self.free_event = threading.Event()
        self.free_event.set()
        names = ["run_month_menu"] + (["run_update_screen", "show_update_status"] if update_names else [])
        self.space = lift(
            names,
            TMB=types.SimpleNamespace(scr=AppScreen(events), y=types.SimpleNamespace(steps=0)),
            updater=types.SimpleNamespace(follow_update=follow),
            config=types.SimpleNamespace(PLAYING=4, PAUSED=2),
            free_event=self.free_event,
            playstate_event=threading.Event(),
            _select_with_year_knob=lambda title, options: selection,
            logger=APP_LOGGER,
            datetime=__import__("datetime"),
            sleep=lambda seconds: None,
            os=types.SimpleNamespace(system=self.os_calls.append),
            MENU_ACTIVE=True,
            MENU_SUPPRESS_UNTIL=None,
        )

    def run(self):
        self.space["run_month_menu"](self.state)
        return self

    def texts(self):
        return [e[1] for e in self.events if isinstance(e, tuple) and e[0] == "show_text"]


MENU_RESULTS = {  # final state -> (what is drawn, unused: the menu no longer resumes)
    "up_to_date": (["Checking...", "Up to date"], True),
    "offline": (["Checking...", "No network"], True),
    "failed": (["Checking...", "Update\nfailed"], True),
    "rolled_back": (["Checking...", "Rolled back"], False),
    "done": (["Checking..."], False),
    None: (["Checking...", "Updating..."], False),  # still going after 200 s: a restart is coming
}


@pytest.mark.parametrize("final", list(MENU_RESULTS), ids=str)
def test_menu_update(tmp_path, final):
    app = MenuApp(tmp_path, final).run()
    texts, _ = MENU_RESULTS[final]
    assert app.flow.commands == [(CLICK, 10)]
    assert app.texts() == texts
    assert app.events[-2:] == [("frombytes", b"before"), ("refresh", {"force": True})]  # the previous screen, always
    assert ("play", False) not in app.events and "pause" not in app.events  # the menu never touches the music
    assert app.current["PLAY_STATE"] == 4
    assert app.space["MENU_ACTIVE"] is False and app.free_event.is_set()
    assert app.os_calls == []


def test_menu_update__an_error_in_the_status_screen_still_closes_the_menu(tmp_path):
    app = MenuApp(tmp_path, follow_error=RuntimeError("boom")).run()
    assert app.flow.commands == []
    assert app.events[-2:] == [("frombytes", b"before"), ("refresh", {"force": True})]
    assert ("play", False) not in app.events  # the menu never touches the music
    assert app.space["MENU_ACTIVE"] is False and app.free_event.is_set()


def test_menu_update__cancel_needs_no_new_name_and_does_not_resume_the_music(tmp_path):
    app = MenuApp(tmp_path, selection="Cancel", update_names=False).run()
    assert ("play", False) not in app.events and "pause" not in app.events
    assert app.events[-2:] == [("frombytes", b"before"), ("refresh", {"force": True})]
    assert app.flow.commands == [] and app.os_calls == []


def test_menu_update__shutdown_needs_no_new_name_and_leaves_music_and_screen(tmp_path):
    app = MenuApp(tmp_path, selection="Shutdown", update_names=False).run()
    assert app.os_calls == ["sudo poweroff"]
    assert ("play", False) not in app.events and not any(e[0] == "frombytes" for e in app.events if isinstance(e, tuple))


def test_menu_update__nothing_in_the_program_starts_the_upstream_service():
    assert "service update" not in LIVEMUSIC.read_text()


# stop_hold


class HoldApp:
    """stop_button_longpress with the real button_handler and twist_knob, and a real date reader.

    The hold itself is lifted without its thread, as the other button tests do. Presses go through
    the real `button_handler` (which starts a thread unless a menu is open) and turns through the
    real `twist_knob`. `free_event` is held for the whole hold, as the real wrapper holds it.
    """

    def __init__(self, menu_active=False, held=True, during=None, update_error=None, set_date_error=None):
        from timemachine import controls

        self.events = events = []
        self.sleeps, self.started, self.pressed = [], [], []
        archive = types.SimpleNamespace(
            year_list=lambda: [1965, 1995],
            dates=["1977-05-08"],
            tape_dates={"1977-05-08": [types.SimpleNamespace(artist="A"), types.SimpleNamespace(artist="B")]},
        )
        knob = lambda steps: types.SimpleNamespace(steps=steps, is_active=True, threshold_steps=(0, 40))  # noqa: E731
        self.reader = reader = controls.date_knob_reader(knob(12), knob(5), knob(8), archive)  # 1977-05-08
        reader.shownum = 1
        self.before = self.snapshot()
        real_set_date = reader.set_date

        def set_date(*args):
            events.append(("set_date", args))
            if set_date_error:
                raise set_date_error
            real_set_date(*args)

        reader.set_date = set_date
        self.tmb = types.SimpleNamespace(
            scr=AppScreen(events),
            stop_event=threading.Event(),
            y_knob_event=threading.Event(),
            knob_event=threading.Event(),
            twist_knob=lambda *args: events.append("TMB.twist_knob"),
        )
        self.flag_at_restore = []
        self.tmb.scr.image.frombytes = lambda data: (events.append(("frombytes", data)), self.flag_at_restore.append(self.space["MENU_ACTIVE"]))
        self.free_event = threading.Event()
        self.button = types.SimpleNamespace(is_held=held)
        self.state = types.SimpleNamespace(date_reader=reader)  # no player: a hold must not touch the music
        self.flag_during = None

        def update():
            events.append("update")
            self.flag_during = self.space["MENU_ACTIVE"]
            if during:
                during(self)
            if update_error:
                raise update_error
            return "done"

        self.space = {}
        lift(
            ["stop_button_longpress"],
            space=self.space,
            button_handler=lambda func: func,
            MENU_ACTIVE=menu_active,
            TMB=self.tmb,
            logger=APP_LOGGER,
            sleep=self.sleeps.append,
            run_update_screen=update,
        )
        self.hold = self.space["stop_button_longpress"]
        started = self.started

        class Recorded(threading.Thread):
            def start(self):
                started.append(self)
                super().start()

        lift(
            ["button_handler", "twist_knob"],
            space=self.space,
            threading=types.SimpleNamespace(Thread=Recorded),
            RotaryEncoder=object,  # only in an annotation
            stagedate_event=threading.Event(),
            controls=controls,
            free_event=self.free_event,
            logger=APP_LOGGER,
            TMB=self.tmb,
        )

        def pressed(button):
            self.pressed.append(button)

        self.press = self.space["button_handler"](pressed)

    def snapshot(self):
        r = self.reader
        return (r.date, r.shownum, r.y.steps, r.m.steps, r.d.steps)

    def run(self):
        self.free_event.clear()  # the real wrapper holds it for the whole hold
        try:
            self.hold(self.button, self.state)
        finally:
            self.free_event.set()
            for thread in self.started:
                thread.join(10)
        return self

    def turn(self, knob, label):
        knob.steps += 3  # the physical knob moves whatever the program does
        self.space["twist_knob"](knob, label, self.reader)


def busy_hold(app):
    for _ in range(5):
        app.press(app.button)
    app.turn(app.reader.y, "year")
    app.turn(app.reader.m, "month")
    app.turn(app.reader.d, "day")


@pytest.mark.parametrize("menu_active", [False, True])
def test_stop_hold(menu_active):
    app = HoldApp(menu_active=menu_active).run()
    assert app.sleeps == [5]  # the 5 s prompt only: no 25 s wait
    assert app.events == [
        ("show_experience", {"text": "Hold 5s to Update\nCode and Restart", "force": True}),
        "update",
        ("set_date", (app.before[0], 1)),
        ("frombytes", b"before"),
        ("refresh", {"force": True}),
    ]
    assert app.tmb.stop_event.is_set()
    assert app.flag_during is True
    assert app.flag_at_restore == [True]  # the flag goes last, after the screen is back
    assert app.space["MENU_ACTIVE"] is menu_active  # not simply False
    assert app.snapshot() == app.before


def test_stop_hold__released_before_five_seconds_does_nothing():
    app = HoldApp(held=False).run()
    assert app.sleeps == [5]
    assert app.events == [("show_experience", {"text": "Hold 5s to Update\nCode and Restart", "force": True})]
    assert app.flag_during is None and app.space["MENU_ACTIVE"] is False
    assert not app.tmb.stop_event.is_set() and app.snapshot() == app.before


def test_stop_hold__presses_and_turns_during_the_update_do_nothing_then_or_later():
    app = HoldApp(during=busy_hold).run()
    assert app.started == []  # no press waited for the end of the hold
    assert app.pressed == []
    assert "TMB.twist_knob" not in app.events
    assert app.snapshot() == app.before  # date, show and the three knobs
    assert app.tmb.knob_event.is_set() and app.tmb.y_knob_event.is_set()


def test_stop_hold__a_press_and_a_turn_afterwards_work():
    app = HoldApp(during=busy_hold).run()
    app.press(app.button)
    for thread in app.started:
        thread.join(10)
    assert app.pressed == [app.button]
    app.turn(app.reader.d, "day")
    assert app.events[-1] == "TMB.twist_knob"


@pytest.mark.parametrize("menu_active", [False, True])
@pytest.mark.parametrize("what", ["update", "set_date"])
def test_stop_hold__after_an_error_the_screen_and_the_flag_are_back(menu_active, what):
    boom = RuntimeError("boom")
    app = HoldApp(menu_active=menu_active, during=busy_hold, **{"update_error" if what == "update" else "set_date_error": boom})
    with pytest.raises(RuntimeError):
        app.run()
    assert app.space["MENU_ACTIVE"] is menu_active
    assert ("refresh", {"force": True}) in app.events or what == "set_date"  # a failed set_date stops the restore, not the flag
    assert app.pressed == [] and app.started == []


def test_stop_hold__the_music_is_not_touched_and_no_command_is_run():
    app = HoldApp().run()  # the state has no player and the lifted code has no `os`: using either raises
    assert "service update" not in LIVEMUSIC.read_text()
    assert "update" in app.events


# health_mark_before_loop, rollback_notice_once (the program's half), loop_other_exits_unchanged (debug)


class MainApp:
    """main(), lifted, with every part around it a recorder."""

    def __init__(self, notice=False, debug=0, take=None, run=None):
        self.events = events = []
        self.exit_called = False
        space = lift(
            ["main"],
            set_logger_debug=lambda: events.append("debug-logging"),
            load_saved_state=lambda state: events.append("load-state"),
            state=object(),
            config=types.SimpleNamespace(optd={"AUTO_UPDATE_ARCHIVE": False}, UPDATE_COLLECTIONS=False),
            updater=types.SimpleNamespace(
                take_rollback_notice=take or (lambda: (events.append("take-notice"), notice)[1]),
                record_health=lambda: events.append("mark"),
            ),
            show_update_status=lambda text: events.append(("show", text)),
            sleep=lambda seconds: events.append(("sleep", seconds)),
            eloop=types.SimpleNamespace(start=lambda: events.append("loop-thread"), run=lambda: events.append("loop-run")),
            run_event_loop=lambda run: (events.append("guarded"), run()),
            sys=types.SimpleNamespace(exit=lambda: events.append("sys.exit")),
        )
        self.main = space["main"]
        self.parms = types.SimpleNamespace(verbose=False, debug=debug)

    def run(self):
        self.main(self.parms)
        return self.events


def test_health_mark_before_loop():
    assert MainApp().run() == ["load-state", "take-notice", "mark", "guarded", "loop-run", "sys.exit"]


def test_health_mark_before_loop__debug_mode_too():
    assert MainApp(debug=1).run() == ["debug-logging", "load-state", "take-notice", "mark", "loop-thread"]


def test_health_mark_before_loop__the_order_in_main_by_ast():
    body = function_node("main").body
    shapes = [ast.unparse(node.test if isinstance(node, ast.If) else node) for node in body]
    notice = shapes.index("updater.take_rollback_notice()")
    mark = shapes.index("updater.record_health()")  # a statement of its own, not inside the debug branch
    assert notice < mark == shapes.index("parms.debug") - 1 == len(body) - 2
    assert "run_event_loop" in ast.unparse(body[-1]) and "eloop.start()" in ast.unparse(body[-1])


def test_rollback_notice_once__the_program_shows_it_for_five_seconds_before_the_mark():
    assert MainApp(notice=True).run() == [
        "load-state",
        "take-notice",
        ("show", "Rolled back"),
        ("sleep", 5),
        "mark",
        "guarded",
        "loop-run",
        "sys.exit",
    ]


def test_rollback_notice_once__it_is_shown_in_debug_mode_too():
    events = MainApp(notice=True, debug=1).run()
    assert events.index(("sleep", 5)) < events.index("mark") < events.index("loop-thread")


def test_rollback_notice_once__two_starts_show_it_once(tmp_path):
    (tmp_path / "rolled-back").write_text("")
    shown = []

    def start():
        events = MainApp(take=lambda: updater.take_rollback_notice(tmp_path)).run()
        shown.append(("show", "Rolled back") in events)

    start()
    start()
    assert shown == [True, False] and not (tmp_path / "rolled-back").exists()


# loop_error_exits, loop_other_exits_unchanged


class LoopApp:
    """run_event_loop, lifted, with a fake `os._exit` that records instead of exiting."""

    def __init__(self, log_error=None, flush_error=None):
        self.events = events = []

        def exception(message):
            events.append(("log", traceback.format_exc()))
            if log_error:
                raise log_error

        def shutdown():
            events.append("flush")
            if flush_error:
                raise flush_error

        self.run_event_loop = lift(
            ["run_event_loop"],
            logger=types.SimpleNamespace(exception=exception),
            logging=types.SimpleNamespace(shutdown=shutdown),
            os=types.SimpleNamespace(_exit=lambda code: events.append(("exit", code))),
        )["run_event_loop"]

    def kinds(self):
        return [e if isinstance(e, str) else e[0] for e in self.events]


def raising(error):
    def run():
        raise error

    return run


@pytest.mark.parametrize("error", [RuntimeError("boom"), KeyError("key"), TypeError("type"), OSError("io")], ids=lambda e: type(e).__name__)
def test_loop_error_exits(error):
    app = LoopApp()
    app.run_event_loop(raising(error))
    assert app.kinds() == ["log", "flush", "exit"]  # logged with its traceback, flushed, then gone
    assert type(error).__name__ in app.events[0][1] and "Traceback" in app.events[0][1]
    assert app.events[-1] == ("exit", 1)


@pytest.mark.parametrize("failing", ["log_error", "flush_error"])
def test_loop_error_exits__a_failure_while_logging_cannot_prevent_the_exit(failing):
    app = LoopApp(**{failing: OSError("disk full")})
    with pytest.raises(OSError):
        app.run_event_loop(raising(RuntimeError("boom")))
    assert app.events[-1] == ("exit", 1)


def test_loop_error_exits__the_exit_sits_in_a_finally():
    tries = [n for n in ast.walk(function_node("run_event_loop")) if isinstance(n, ast.Try)]
    exits = [t for t in tries if any(isinstance(c, ast.Call) and ast.unparse(c.func) == "os._exit" for s in t.finalbody for c in ast.walk(s))]
    assert len(exits) == 1
    assert not any(isinstance(c, ast.Call) and ast.unparse(c.func) == "os._exit" for s in exits[0].body for c in ast.walk(s))


def test_loop_other_exits_unchanged():
    app = LoopApp()
    assert app.run_event_loop(lambda: None) is None
    assert app.events == []


@pytest.mark.parametrize("error", [KeyboardInterrupt(), SystemExit(0), SystemExit(3)], ids=repr)
def test_loop_other_exits_unchanged__interrupt_and_exit_pass_through(error):
    app = LoopApp()
    with pytest.raises(type(error)) as caught:
        app.run_event_loop(raising(error))
    assert caught.value is error
    assert app.events == []


def test_loop_other_exits_unchanged__debug_mode_starts_the_thread_and_does_not_guard():
    events = MainApp(debug=1).run()
    assert "loop-thread" in events and "guarded" not in events and "sys.exit" not in events


def test_loop_other_exits_unchanged__event_loop_has_no_key_error_handler():
    node = function_node("event_loop")
    names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
    assert "KeyError" not in names and "key_error_count" not in names
    handlers = [h for n in ast.walk(node) if isinstance(n, ast.Try) for h in n.handlers]
    kinds = [h.type and ast.unparse(h.type) for h in handlers]
    assert "KeyboardInterrupt" in kinds and "KeyError" not in kinds


# loop_exit_does_not_wait

CHILD_LOOP = (
    "import ast, logging, os, sys, threading\n"
    "path = sys.argv[1]\n"
    "tree = ast.parse(open(path).read())\n"
    "node = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'run_event_loop']\n"
    "assert len(node) == 1\n"
    "logging.basicConfig()\n"
    "space = {'logging': logging, 'os': os, 'sys': sys, 'logger': logging.getLogger('child')}\n"
    "exec(compile(ast.Module(body=node, type_ignores=[]), path, 'exec'), space)\n"
    "stay = threading.Event()\n"
    "worker = threading.Thread(target=lambda: stay.wait(60))\n"  # non-daemon, like Archivary_Updater
    "worker.start()\n"
    "print('worker alive', worker.is_alive(), 'daemon', worker.daemon, flush=True)\n"
    "def run():\n"
    "    raise RuntimeError('boom')\n"
    "space['run_event_loop'](run)\n"
    "print('returned', flush=True)\n"
)


def test_loop_exit_does_not_wait():
    started = time.monotonic()
    done = subprocess.run([sys.executable, "-I", "-c", CHILD_LOOP, str(LIVEMUSIC)], capture_output=True, text=True, timeout=10)
    assert done.returncode == 1, (done.stdout, done.stderr)
    assert "worker alive True daemon False" in done.stdout and "returned" not in done.stdout
    assert "RuntimeError: boom" in done.stderr
    assert time.monotonic() - started < 10
