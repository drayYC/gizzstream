"""V2: the new file is there, the files the spec names changed, and nothing changed that the spec leaves alone.

What the tests cannot say, because they read only the working tree or can be edited with it:
- R15: outside plans/, only the files in PRODUCT, DOCS and OLDER changed and only NEW_FILES is new. So GD.py,
  ui/papermoon/, updater.py, sonos.py, the service files, the installer, test/reference/, tools/ and every other
  document are as at the base.
- Each file of PRODUCT and DOCS did change. What the change does is V1's.
- Older tests, as the spec lists them. Compared as syntax trees without docstrings, so comments and layout are free, and
  so are imports. In each file of OLDER only the tests that stand there differ. Such a test may have a new name in the
  same place, with the same requirement number if it had one. That the new claims are the ones the spec names is for the
  review, not for this check.
- "No other behaviour changes": every number that states.py and app.py give a name at the top is as it was, NO_AUDIO
  among them; new names are free. Every text of states.py (a string with a capital letter) is still in it or in app.py.
  How these files are built inside is not judged.
- plans/: every file that the base has there is as it was, but for this feature's own folder, and nothing is new in
  plans/paper-engine/. Other new folders under plans/ are not looked at.
- The release lines: outside plans/, nothing changed or is new in git outside MASON_RELEASES.

The base is the commit in MASON_BASE_REV, which Mason's runner sets. Without it, by hand, it is the merge base of HEAD
with origin/main, or with main in a repo that has no origin/main. The base's files are read from git; today's from the
working tree under the current directory (the repo root). Committed or not makes no difference inside the release lines;
elsewhere a new file counts once it is in git. No network, no file contents printed but the
texts of the box that are gone, else only paths and names.

Default: judge the working tree.
--planted FILE: judge the base's files with FILE's "files" laid over them. An entry is path -> the file's whole text,
or a list of [old, new] replacements in the base's text (each old occurs exactly once), or null for a file that is gone.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import ast
import hashlib
import json
import os
import re
import subprocess
import sys

APP, STATES = "timemachine/ui/app.py", "timemachine/ui/states.py"
NEW_FILES = ("test/test_fix_pack_2.py",)
PRODUCT = (APP, STATES)
DOCS = ("docs/ARCHITECTURE.md", "docs/CODEMAP.md", "docs/UI.md", "agents/IMPLEMENTATION.md")
OLDER = {  # file -> the tests that may change
    "test/test_paper_release.py": ("test_r10_select_on_the_show_playing_leaves_the_load_with_no_limit_until_the_dial",),
    "test/test_box_memory.py": ("test_r11_stop_or_pause_after_a_speaker_change_never_shows_a_silent_show_as_playing",),
    "test/test_show_end.py": (
        "test_a_failing_command_after_a_late_load_still_counts_once",
        "test_the_end_under_the_dial_with_tour_off_is_not_marked_and_play_twice_restarts_the_show",
    ),
}
MODIFIED = (*PRODUCT, *DOCS, *OLDER)
OWN_PLAN = "plans/fix-pack-2/"
DESIGN = "plans/paper-engine/"
NUMBERS = (STATES, APP)


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def git(*args, may_fail=False):
    """git's output as bytes; None for a failure the caller allows."""
    try:
        done = subprocess.run(["git", *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        unevaluable(f"git {' '.join(args)}: {error}")
    if done.returncode:
        if may_fail:
            return None
        unevaluable(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.decode(errors='replace').strip()[:300]}")
    return done.stdout


def names(output):
    return [os.fsdecode(entry) for entry in output.split(b"\0") if entry]


def find_base():
    told = os.environ.get("MASON_BASE_REV", "")
    if told:
        found = git("rev-parse", "--verify", "--quiet", told + "^{commit}", may_fail=True)
        if not found:
            unevaluable("MASON_BASE_REV names no commit of this repo")
        return found.decode().strip()
    for branch in ("refs/remotes/origin/main", "refs/heads/main"):
        if git("rev-parse", "--verify", "--quiet", branch, may_fail=True) is not None:
            found = git("merge-base", "HEAD", branch, may_fail=True)
            if found:
                return found.decode().strip()
    unevaluable("HEAD has no merge base with origin/main or main")


def base_files(base):
    """path -> blob id, for every file of the base."""
    found = {}
    for entry in names(git("ls-tree", "-r", "-z", "--full-tree", base)):
        meta, path = entry.split("\t", 1)
        found[path] = meta.split()[2]
    return found


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Tree:
    """The working tree: which files it has, what each holds."""

    def files(self, folder, untracked=True):
        """Files that are in git, or with `untracked` would be added to it, and are there."""
        more = ("--others", "--exclude-standard") if untracked else ()
        listed = names(git("ls-files", "-z", "--cached", *more, "--", folder))
        return {p for p in listed if os.path.lexists(p) and os.path.basename(p) != ".DS_Store"}

    def read(self, path):
        try:
            if os.path.islink(path):  # git keeps a link as the path it names
                return os.fsencode(os.readlink(path))
            with open(path, "rb") as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as error:
            unevaluable(f"unreadable {path}: {error.strerror}")

    def id(self, path):
        data = self.read(path)
        return None if data is None else blob_id(data)


class Planted(Tree):
    """The base's files with others laid over them."""

    def __init__(self, base, path):
        self.base, self.texts = base, {}
        try:
            with open(path, encoding="utf-8") as f:
                laid = json.load(f)["files"]
        except (OSError, ValueError, KeyError) as error:
            unevaluable(f"unreadable {path}: {error}")
        for name, entry in laid.items():
            if isinstance(entry, list):
                if name not in base:
                    unevaluable(f"{name} is not in the base, so it has nothing to replace")
                text = git("cat-file", "blob", base[name]).decode()
                for old, new in entry:
                    if text.count(old) != 1:
                        unevaluable(f"{name}: a replaced text occurs {text.count(old)} times: {old[:60]!r}")
                    text = text.replace(old, new)
                entry = text
            self.texts[name] = None if entry is None else entry.encode()

    def files(self, folder, untracked=True):
        there = (set(self.base) | set(self.texts)) - {p for p, text in self.texts.items() if text is None}
        return there if folder == "." else {p for p in there if under(p, (folder,))}

    def read(self, path):
        if path in self.texts:
            return self.texts[path]
        return git("cat-file", "blob", self.base[path]) if path in self.base else None

    def id(self, path):
        return self.base.get(path) if path not in self.texts else super().id(path)


def under(path, places):
    """Is the path one of the places, or in one of them? A place that ends in / is a folder; else a file or folder."""
    return any(path == place or path.startswith(place if place.endswith("/") else place + "/") for place in places)


def parse(data):
    """The syntax tree without docstrings; None if there is no file or it does not parse."""
    try:
        tree = ast.parse(data) if data is not None else None
    except (SyntaxError, ValueError):
        return None
    for node in ast.walk(tree) if tree else ():
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
            node.body = node.body[1:]
    return tree


def name_of(node):
    """The name a statement gives to something; else its kind."""
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        return node.name
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return type(node).__name__


def parts(tree):
    """The file's statements in order, without its imports."""
    return [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]


def number_of(test):
    return re.match(r"test_r\d+_|", test)[0]


def test_faults(then, now, tests):
    """What differs between two trees of a test file beyond `tests`. One of `tests` that is gone is looked for under a
    new name: the test that stands in its place, with the same requirement number or, like it, with none."""
    old, new = parts(then), parts(now)
    there = {name_of(n) for n in new}
    # Each free part becomes one mark, the same on both sides, so that its place is compared too.
    marks = [(name_of(n), "" if name_of(n) in tests else ast.dump(n)) for n in old]
    after = []
    for i, node in enumerate(new):
        name = name_of(node)
        mark = (name, "" if name in tests else ast.dump(node))
        if (mark not in marks and i < len(marks) and marks[i][0] in tests and marks[i][0] not in there
                and name.startswith("test_") and number_of(name) == number_of(marks[i][0])):
            mark = marks[i]
        after.append(mark)
    differing = {name for name, _ in set(marks) ^ set(after)}
    return sorted(differing) or ([] if marks == after else ["the order or number of the parts"])


def numbers(tree):
    """name -> value, for every number that the file gives a name at its top."""
    found = {name_of(n): n.value.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)}
    return {name: value for name, value in found.items() if type(value) in (int, float)}


def texts(tree):
    """The strings of the file that have a capital letter, the parts of f-strings too: what the box writes, and names of
    screens. Not docstrings, log lines, the names given to namedtuple, or codes of one or two letters."""
    apart = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func
            log = isinstance(called, ast.Attribute) and isinstance(called.value, ast.Name) and called.value.id in ("log", "logger", "logging")
            if log or isinstance(called, ast.Name) and called.id == "namedtuple":
                apart.update(id(part) for part in ast.walk(node))
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in apart
            and len(n.value) > 2 and any(c.isupper() for c in n.value)}


def judge(base, now, releases):
    lost = [p for p in MODIFIED if p not in base]
    if lost:
        unevaluable(f"not in the base: {', '.join(lost)}")
    ids = {p: now.id(p) for p in base}
    changed = {p for p in base if ids[p] != base[p]}
    trees = {p: parse(git("cat-file", "blob", base[p])) for p in (*NUMBERS, *OLDER)}
    if None in trees.values():
        unevaluable("a file of the base is not Python")
    for path, tests in OLDER.items():
        gone = set(tests) - {name_of(n) for n in trees[path].body}
        if gone:
            unevaluable(f"{path} at the base has no {', '.join(sorted(gone))}")
    after = {p: parse(now.read(p)) if p in changed else trees[p] for p in trees}

    # Inside the release lines a new file counts as soon as it is there, elsewhere once it is in git.
    present = now.files(".", untracked=False).union(*(now.files(place) for place in releases))
    new = {p for p in present if p not in base and not p.startswith("plans/")}
    problems = []

    def report(word, paths, message):
        for path in sorted(paths):
            print(f"{word} {path}")
        if paths:
            problems.append(message.format(len(paths)))

    # The missing files come first: before the build the message must begin with them.
    report("MISSING", [p for p in NEW_FILES if now.id(p) is None], f"{{}} of {len(NEW_FILES)} new files are missing")
    report("AS AT THE BASE", [p for p in (*PRODUCT, *DOCS) if p not in changed], "{} files that the spec changes did not change")

    code = {p for p in changed if not p.startswith("plans/")}
    report("OUTSIDE THE RELEASE LINES", [p for p in code | new if not under(p, releases)], "{} files changed outside the release lines")
    report("CHANGED OR GONE", [p for p in code if under(p, releases) and p not in MODIFIED], "{} files changed that must stay as at the base")
    report("NEW", [p for p in new if under(p, releases) and p not in NEW_FILES], "{} new files that the spec does not name")
    report("GONE", [p for p in MODIFIED if ids[p] is None], "{} files are gone")

    kept = [p for p in base if p.startswith("plans/") and not under(p, (OWN_PLAN,))]
    report("PLAN CHANGED OR GONE", [p for p in kept if p in changed], "{} files of other plans changed")
    report("NEW IN THE DESIGN", [p for p in now.files(DESIGN) if p not in base], "{} new files in plans/paper-engine/")

    unread = [p for p, tree in after.items() if tree is None]
    if unread:
        problems.append(f"{', '.join(sorted(unread))} gone or not Python")
    for path, tests in OLDER.items():
        if after[path] and path in changed:
            faults = test_faults(trees[path], after[path], tests)
            if faults:
                problems.append(f"{path} differs in more than the spec names: {', '.join(faults[:8])}")
    for path in NUMBERS:
        if after[path]:
            now_there = numbers(after[path])
            moved = [name for name, value in numbers(trees[path]).items() if now_there.get(name) != value]
            if moved:
                problems.append(f"{path}: {', '.join(moved[:8])} must keep the value of the base")
    if not unread:
        still = texts(after[STATES]) | texts(after[APP])
        report("TEXT GONE", {repr(t) for t in texts(trees[STATES]) - still}, "{} of today's texts are gone")

    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: {len(NEW_FILES)} new files, {len(code)} files of the base changed, all of them as the spec allows")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and not (len(args) == 2 and args[0] == "--planted"):
        unevaluable("usage: v2-only-allowed-files-change.py [--planted FILE]")
    release_lines = [line for line in os.environ.get("MASON_RELEASES", "").split("\n") if line]
    if not release_lines:
        unevaluable("MASON_RELEASES is empty: the runner sets it from the spec's release lines")
    commit = find_base()
    print(f"base {commit[:7]}")
    at_base = base_files(commit)
    sys.exit(judge(at_base, Planted(at_base, args[1]) if args else Tree(), release_lines))
