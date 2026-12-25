"""V2: the three new files are there, and nothing changed that the spec leaves alone.

What the tests cannot say, because they read only the working tree or can be edited with it:
- Sections 3 and 7, R30: outside plans/, only the files in MODIFIED (five documents among them) and NEW_FILES changed or
  are new. So ui/papermoon/, ui/art/, overlay.py, viz.py, render.py, push.py, prebuild.py, menus.py, screens.py,
  test/reference/, every other tool, every other older test (test_paper_lists.py too) and every other document are as at
  the base.
- Section 4.10, in the two older test files that may change. Compared as syntax trees without docstrings, so comments
  and layout are free, and so are imports:
  test_paper_stage.py: only the three helpers and the six tests of 4.10 differ. One of the six may have a new name with
  the same requirement number, in the same place; the helpers keep their names. That the new claims of these tests are
  the ones 4.10 names is for the review, not for this check.
  test_art_packs.py: in the two tests of 4.10 the call of the sheet may get `"--look", "now"`; nothing else differs.
- Section 7, "Any change of today's scenes, steps, melts or delays": in ui/scenes.py everything at the top of the file but
  band_scenes and cue_for is as it was (new parts are free); every number that states.py, anim.py, app.py and settings.py
  give a name at the top is as it was; every text of states.py and anim.py (a string with a capital letter) is still in
  one of them or in app.py. How states.py, anim.py, paper.py, app.py, settings.py and art_pack.py are built inside is not
  judged.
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
STAGE, PACKS = (f"test/test_{name}.py" for name in ("paper_stage", "art_packs"))
ANIM, STATES, APP, SCENES, SETTINGS = (f"{UI}{name}.py" for name in ("anim", "states", "app", "scenes", "settings"))
NEW_FILES = (f"{UI}paper_art.py", "test/test_paper_scenes.py", "test/test_paper_scenes_long.py")
MODIFIED = (ANIM, STATES, f"{UI}paper.py", APP, SCENES, SETTINGS, "tools/art_pack.py", STAGE, PACKS,  # section 3
            "docs/UI.md", "docs/ARCHITECTURE.md", "docs/CONTEXT.md", "docs/CODEMAP.md", "agents/IMPLEMENTATION.md")
OWN_PLAN = "plans/paper-scenes/"
DESIGN = "plans/paper-engine/"
STAGE_HELPERS = ("open_rose", "rose_on", "rose_on_panel")  # 4.10
STAGE_TESTS = (  # 4.10
    "test_r20_closing_for_another_show_keeps_the_rose_until_that_stage_is_made",
    "test_r20_each_control_closes_the_rose_in_the_next_round_and_does_its_work",
    "test_r20_the_rose_opens_after_the_delay_and_not_before_and_never_with_visuals_off",
    "test_r20_with_no_rose_to_show_playing_goes_on_on_the_panel",
    "test_r20_a_rose_too_slow_is_turned_off_by_the_guard_and_playing_stays",
    "test_r20_none_of_todays_scenes_is_made",
)
SHEET_TESTS = (  # 4.10
    "test_r12_sheet_first_tile_is_the_stencil_over_its_scene",
    "test_r12_sheet_band_without_a_pack_is_one_row_of_bare_scenes",
)
SCENES_FREE = ("band_scenes", "cue_for")  # 4.8
NUMBERS = (STATES, ANIM, APP, SETTINGS)
TEXTS = (STATES, ANIM)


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


def test_faults(then, now, tests=(), helpers=()):
    """What differs between two outlines of a test file beyond `tests` and `helpers`. One of `tests` that is gone is
    looked for under a new name: the test that stands in its place, with the same requirement number."""
    free = (*tests, *helpers)
    known, there = {name for name, _ in then}, {name for name, _ in now}
    # Each free part becomes one mark, the same on both sides, so that its place is compared too.
    marks = [(name, "") if name in free else (name, dump) for name, dump in then]
    after = []
    for i, (name, dump) in enumerate(now):
        if name in free:
            after.append((name, ""))
        elif (name not in known and i < len(marks) and marks[i][0] in tests and marks[i][0] not in there
                and number_of(name) and number_of(name) == number_of(marks[i][0])):
            after.append(marks[i])
        else:
            after.append((name, dump))
    gone = {name for name, dump in marks if (name, dump) not in after}
    new = {name for name, dump in after if (name, dump) not in marks}
    return sorted(gone | new) or ([] if marks == after else ["the order or number of the parts"])


def without_look(tree):
    """The outline of test_art_packs.py with `"--look", "now"` taken out of each `....main(["sheet", ...])` in
    SHEET_TESTS, once a call. Changes the tree it is given."""
    for part in tree.body:
        for node in ast.walk(part) if name_of(part) in SHEET_TESTS else ():
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "main"
                    and node.args and isinstance(node.args[0], ast.List)):
                continue
            words = node.args[0].elts
            values = [w.value if isinstance(w, ast.Constant) else None for w in words]
            for i in range(1, len(words) - 1):
                if values[0] == "sheet" and values[i:i + 2] == ["--look", "now"]:
                    del words[i:i + 2]
                    break
    return outline(tree)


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
    trees = {p: parse(git("cat-file", "blob", base[p])) for p in (*NUMBERS, SCENES, STAGE, PACKS)}
    if None in trees.values():
        unevaluable("a file of the base is not Python")
    for path, parts in ((STAGE, (*STAGE_HELPERS, *STAGE_TESTS)), (PACKS, SHEET_TESTS), (SCENES, SCENES_FREE)):
        gone = set(parts) - {name_of(n) for n in trees[path].body}
        if gone:
            unevaluable(f"{path} at the base has no {', '.join(sorted(gone))}")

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
    report("CHANGED OR GONE", [p for p in code if under(p, releases) and p not in MODIFIED], "{} files changed that must stay as at the base")
    report("NEW", [p for p in new if under(p, releases) and p not in NEW_FILES], "{} new files that the spec does not name")
    report("GONE", [p for p in MODIFIED if ids[p] is None], "{} files are gone")

    kept = [p for p in base if p.startswith("plans/") and not under(p, (OWN_PLAN,))]
    report("PLAN CHANGED OR GONE", [p for p in kept if p in changed], "{} files of other plans changed")
    report("NEW IN THE DESIGN", [p for p in now.files(DESIGN) if p not in base], "{} new files in plans/paper-engine/")

    after = {p: parse(now.read(p)) if p in changed else trees[p] for p in trees}
    unread = [p for p, tree in after.items() if tree is None]
    if unread:
        problems.append(f"{', '.join(unread)} gone or not Python")

    def differs(path, faults):
        if faults:
            problems.append(f"{path} differs in more than 4.10 names: {', '.join(faults[:8])}")

    if after[STAGE]:
        differs(STAGE, test_faults(outline(trees[STAGE]), outline(after[STAGE]), STAGE_TESTS, STAGE_HELPERS))
    if after[PACKS]:
        differs(PACKS, test_faults(outline(trees[PACKS]), without_look(after[PACKS])))
    if after[SCENES]:
        there = outline(after[SCENES])
        moved = [name for name, dump in outline(trees[SCENES]) if name not in SCENES_FREE and (name, dump) not in there]
        if moved:
            problems.append(f"{SCENES}: {', '.join(moved[:8])} must stay as at the base")
        lacking = [name for name in SCENES_FREE if name not in {n for n, _ in there}]
        if lacking:
            problems.append(f"{SCENES} has no {', '.join(lacking)}")
    for path in NUMBERS:
        if after[path]:
            now_there = numbers(after[path])
            moved = [name for name, value in numbers(trees[path]).items() if now_there.get(name) != value]
            if moved:
                problems.append(f"{path}: {', '.join(moved[:8])} must keep the value of the base")
    if not unread:
        still = set().union(*(texts(after[p]) for p in (*TEXTS, APP)))
        report("TEXT GONE", {repr(t) for p in TEXTS for t in texts(trees[p]) - still}, "{} of today's texts are gone")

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
