"""V2: the two new files are there, and nothing changed that the spec leaves alone.

What the tests cannot say, because they read only the working tree or can be edited with it:
- Sections 3 and 7, R34: outside plans/, only the files in MODIFIED and NEW_FILES changed or are new, and what lies under
  docs/ and agents/. So ui/papermoon/, tools/, test/reference/, wifi/, updater.py, favorites.py, settings.py, render.py,
  push.py, screens.py and every other older test are as at the base. A file under docs/ or agents/ that 4.12 does not
  name gives a NOTE only.
- Section 4.12: in test/test_paper_stage.py only the five tests in MAY_CHANGE differ. One of them may have a new name with
  the same requirement number, in the same place. Imports are free. Compared as syntax trees without docstrings, so
  comments and layout are free too.
- Section 7, "Any change of today's texts, rows, timers": in ui/menus.py MAIN (15 rows) is as it was and main_rows takes
  the same arguments; every number that menus.py, states.py and anim.py give a name at the top is as it was; every text
  of those three files (a string with a capital letter) is still in one of them or in app.py. How states.py, anim.py,
  menus.py, paper.py and app.py are built inside is not judged: helpers are free there.
- plans/: every file that the base has there is as it was, but for this feature's own folder, and nothing is new in
  plans/paper-engine/. Other new folders under plans/ are not looked at.
- The release lines: outside plans/, nothing changed or is new in git outside MASON_RELEASES.

The base is the merge base of HEAD with origin/main, or with main in a repo that has no origin/main: the commit Mason's
runner and Close use too. The base's files are read from git; today's from the working tree under the current directory
(the repo root). Committed or not makes no difference inside the release lines; elsewhere a new file counts once it is
in git. No network, no file contents printed but the texts of the box that are gone, else only paths and names.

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

UI = "timemachine/ui/"
STAGE = "test/test_paper_stage.py"
MENUS, STATES, ANIM, APP = (f"{UI}{name}.py" for name in ("menus", "states", "anim", "app"))
NEW_FILES = (f"{UI}paper_lists.py", "test/test_paper_lists.py")
MODIFIED = (ANIM, MENUS, STATES, f"{UI}paper.py", APP, STAGE)  # section 3
DOCS = ("docs/", "agents/")
DOCS_NAMED = ("docs/UI.md", "docs/ARCHITECTURE.md", "docs/CONTEXT.md", "docs/CODEMAP.md", "agents/IMPLEMENTATION.md")  # 4.12
OWN_PLAN = "plans/paper-lists/"
DESIGN = "plans/paper-engine/"
MAY_CHANGE = (  # the five tests of 4.12
    "test_r2_every_screen_of_the_paper_look_is_shown_and_counted_under_todays_name",
    "test_r1_both_looks_post_the_same_requests",
    "test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again",
    "test_r13_no_wifi_over_a_flight_and_back_lands_on_the_show",
    "test_r19_a_save_asked_from_a_menu_is_todays_notice_and_from_a_screen_left_is_none",
)
TODAY = (MENUS, STATES, ANIM)  # the files that hold today's texts and timers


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


def outline(tree):
    """The file's statements in order as (name, dump), without its imports."""
    return [(name_of(n), ast.dump(n)) for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]


def number_of(test):
    return re.match(r"test_r\d+_|", test)[0]


def stage_faults(then, now):
    """What differs in test_paper_stage.py beyond the five tests. A test of the five that is gone is looked for under a
    new name: the test that stands in its place, with the same requirement number."""
    then, now = outline(then), outline(now)
    known, there = {name for name, _ in then}, {name for name, _ in now}
    # Each of the five becomes one mark, the same on both sides, so that its place is compared too.
    marks = [(name, "") if name in MAY_CHANGE else (name, dump) for name, dump in then]
    after = []
    for i, (name, dump) in enumerate(now):
        if name in MAY_CHANGE:
            after.append((name, ""))
        elif (name not in known and i < len(marks) and marks[i][0] in MAY_CHANGE and marks[i][0] not in there
                and number_of(name) and number_of(name) == number_of(marks[i][0])):
            after.append(marks[i])
        else:
            after.append((name, dump))
    gone = {name for name, dump in marks if (name, dump) not in after}
    new = {name for name, dump in after if (name, dump) not in marks}
    return sorted(gone | new) or ([] if marks == after else ["the order or number of the parts"])


def value_of(tree, name):
    """The literal that the file gives `name` at its top; None if there is none."""
    for node in tree.body:
        if name_of(node) == name and isinstance(node, ast.Assign):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    return None


def arguments_of(tree, name):
    for node in tree.body:
        if name_of(node) == name and isinstance(node, ast.FunctionDef):
            return ast.dump(node.args)
    return None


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
    def then(path):
        return git("cat-file", "blob", base[path])

    lost = [p for p in MODIFIED if p not in base]
    if lost:
        unevaluable(f"not in the base: {', '.join(lost)}")
    trees = {p: parse(then(p)) for p in (*TODAY, APP, STAGE)}
    main_rows = value_of(trees[MENUS], "MAIN") if trees[MENUS] else None
    if None in trees.values() or not main_rows or not arguments_of(trees[MENUS], "main_rows"):
        unevaluable("the base's files do not have the parts this check compares")
    gone = [t for t in MAY_CHANGE if t not in {name_of(n) for n in trees[STAGE].body}]
    if gone:
        unevaluable(f"{STAGE} at the base has no {', '.join(gone)}")

    ids = {p: now.id(p) for p in base}
    changed = {p for p in base if ids[p] != base[p]}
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

    code = {p for p in changed if not p.startswith("plans/")}
    report("OUTSIDE THE RELEASE LINES", [p for p in code | new if not under(p, releases)], "{} files changed outside the release lines")
    inside = {p for p in code | new if under(p, releases)}
    report("CHANGED OR GONE", [p for p in inside - new if p not in MODIFIED and not under(p, DOCS)],
           "{} files changed that must stay as at the base")
    report("NEW", [p for p in inside & new if p not in NEW_FILES and not under(p, DOCS)], "{} new files that the spec does not name")
    report("GONE", [p for p in inside - new if (p in MODIFIED or under(p, DOCS)) and ids[p] is None], "{} files are gone")
    for path in sorted(inside):
        if under(path, DOCS) and path not in DOCS_NAMED:
            print(f"NOTE {path} changed or is new; 4.12 of the spec does not name it")

    kept = [p for p in base if p.startswith("plans/") and not under(p, (OWN_PLAN,))]
    report("PLAN CHANGED OR GONE", [p for p in kept if p in changed], "{} files of other plans changed")
    report("NEW IN THE DESIGN", [p for p in now.files(DESIGN) if p not in base], "{} new files in plans/paper-engine/")

    after = {p: parse(now.read(p)) if p in changed else trees[p] for p in trees}
    unread = [p for p, tree in after.items() if tree is None]
    if unread:
        problems.append(f"{', '.join(unread)} gone or not Python")
    if after[STAGE]:
        faults = stage_faults(trees[STAGE], after[STAGE])
        if faults:
            problems.append(f"{STAGE} differs in more than the five tests of 4.12: {', '.join(faults[:8])}")
    if after[MENUS]:
        if value_of(after[MENUS], "MAIN") != main_rows:
            problems.append(f"{MENUS}: MAIN is not today's {len(main_rows)} rows")
        if arguments_of(after[MENUS], "main_rows") != arguments_of(trees[MENUS], "main_rows"):
            problems.append(f"{MENUS}: main_rows does not take the same arguments")
    for path in TODAY:
        if after[path]:
            now_there = numbers(after[path])
            moved = [name for name, value in numbers(trees[path]).items() if now_there.get(name) != value]
            if moved:
                problems.append(f"{path}: {', '.join(moved[:8])} must keep the value of the base")
    if not unread:
        still = set().union(*(texts(after[p]) for p in (*TODAY, APP)))
        report("TEXT GONE", {repr(t) for p in TODAY for t in texts(trees[p]) - still}, "{} of today's texts are gone")

    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: {len(NEW_FILES)} new files, {len(code)} files of the base changed, all of them named in the spec")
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
