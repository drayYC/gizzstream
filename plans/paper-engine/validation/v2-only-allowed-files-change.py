"""V2: the 123 new reference pictures are there as delivered, and nothing changed that the spec leaves alone.

What the tests cannot say, because they read only the working tree or can be edited with it:
- R22, ruling 11: under test/reference/ the exact 123 pictures of the design folder are new, byte for byte, and no other.
- Section 7, R26: every file that test/ had at the base is as it was, pictures and pins included, but for
  test/test_artists_fixes.py, which R26 changes. Whether every assertion in that file stays is for the code review.
- Section 7, ruling 1: plans/paper-engine/design/ is as delivered (v2-design-files.json: path -> git blob id, listed on
  the day this plan was written), with no file more or less, and none that .gitignore keeps out of the commit.
- R2: test/fixtures/paper_engine/render_23cd9d8.py has the blob id of 23cd9d8:timemachine/ui/render.py.
- Section 7: the files in OUT_OF_SCOPE and the tracked files of the other plan folders are as at the base. In ui/app.py
  only `main` and `App._load` differ, compared as syntax trees; what changed inside the two is for the code review.
- Section 3: display.py and ui/__init__.py differ in their docstrings only.
- Section 7: no tool of the names in STAY_IN_DESIGN lies under tools/.

The base is the merge base of HEAD with origin/main, or with main in a repo that has no origin/main: the commit Mason's
runner and Close use too. A fixed commit would blame this build for what another build merges into main meanwhile. The
base's files are read from git; today's from the working tree under the current directory (the repo root). Committed or
not makes no difference. No network, no file contents printed, only paths.

Default: judge the working tree.
--planted FILE: judge the base's files with FILE's entries (path -> blob id, the intended additions) laid over them.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import ast
import hashlib
import json
import os
import subprocess
import sys

DESIGN = "plans/paper-engine/design/"
PICTURES = "test/reference/"
NEW_PICTURES = f"{PICTURES}papermoon/"
FIXTURE = "test/fixtures/paper_engine/render_23cd9d8.py"
FIXTURE_ID = "fe5fb5bbac28a7847870e6b92e725f8a3b87af42"  # git rev-parse 23cd9d8:timemachine/ui/render.py
CHANGED_TEST = "test/test_artists_fixes.py"
APP = "timemachine/ui/app.py"
DOCSTRING_ONLY = ("timemachine/ui/display.py", "timemachine/ui/__init__.py")
OUT_OF_SCOPE = (
    *(f"timemachine/ui/{name}.py" for name in ("states", "menus", "screens", "scenes", "records", "overlay", "prebuild")),
    "timemachine/Archivary.py",
    "timemachine/GD.py",  # the player
    "timemachine/sonos.py",
    "timemachine/updater.py",
    "timemachine/connect_network.py",
    "timemachine/wifi",
    "timemachine/bin",  # the installer
)
STAY_IN_DESIGN = ("hands.py", "mybox.py", "boxcheck.py", "fonts.py")
LISTING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "v2-design-files.json")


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


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as error:
        unevaluable(f"unreadable {path}: {error}")


class Tree:
    """The working tree: which files it has, what each holds."""

    def files(self, folder):
        """Files that are in git or would be added to it, and are there."""
        listed = names(git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", folder))
        return {p for p in listed if os.path.lexists(p) and os.path.basename(p) != ".DS_Store"}

    def read(self, path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except (FileNotFoundError, NotADirectoryError):
            return None
        except OSError as error:
            unevaluable(f"unreadable {path}: {error.strerror}")

    def id(self, path):
        data = self.read(path)
        return None if data is None else hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class Planted(Tree):
    """The base's files with others laid over them."""

    def __init__(self, base, added):
        self.ids = {**base, **added}

    def files(self, folder):
        return {p for p in self.ids if p.startswith(folder)}

    def read(self, path):
        return git("cat-file", "blob", self.ids[path]) if path in self.ids else None

    def id(self, path):
        return self.ids.get(path)


def tree_of(data, path, base=False):
    try:
        return ast.parse(data or b"")
    except (SyntaxError, ValueError) as error:
        if base:
            unevaluable(f"{path} at the base does not parse: {error}")
        return None


def without_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
            node.body = node.body[1:]
    return ast.dump(tree)


def without_main_and_load(tree):
    """The dump with the bodies of `main` and `App._load` emptied; None if one of them is gone."""
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main"]
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "App":
            found += [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "_load"]
    if len(found) != 2:
        return None
    for node in found:
        node.body = []
    return ast.dump(tree)


def same_but(change, path, base, now):
    """Is the file, seen through `change`, what it was at the base?"""
    then = change(tree_of(git("cat-file", "blob", base[path]), path, base=True))
    if then is None:
        unevaluable(f"{path} at the base has no main or no App._load")
    tree = tree_of(now.read(path), path)
    return tree is not None and change(tree) == then


def judge(base, now, design):
    pictures = {f"{NEW_PICTURES}{p[len(DESIGN + 'reference/'):]}": blob for p, blob in design.items()
                if p.startswith(f"{DESIGN}reference/") and p.endswith(".png")}
    if len(pictures) != 123:
        unevaluable(f"{LISTING} names {len(pictures)} pictures, not 123")
    kept = [p for p in base if p.startswith("test/") and p != CHANGED_TEST and p not in pictures]
    kept += [p for p in base if any(p == o or p.startswith(o + "/") for o in OUT_OF_SCOPE)]
    kept += [p for p in base if p.startswith("plans/") and not p.startswith("plans/paper-engine/")]
    lost = [o for o in (*OUT_OF_SCOPE, APP, *DOCSTRING_ONLY) if not any(p == o or p.startswith(o + "/") for p in base)]
    if lost:
        unevaluable(f"not in the base: {', '.join(lost)}")

    problems = []

    def report(word, paths, message):
        for path in sorted(paths):
            print(f"{word} {path}")
        if paths:
            problems.append(message.format(len(paths)))

    # Missing pictures come first: before the build the message must begin with them.
    ids = {p: now.id(p) for p in pictures}
    report("MISSING", [p for p in pictures if ids[p] is None], "{} of 123 new pictures are missing")
    report("NOT AS DELIVERED", [p for p in pictures if ids[p] not in (None, pictures[p])], "{} new pictures are not the design's")
    report("NEW", [p for p in now.files(PICTURES) if p not in base and p not in pictures], "{} new files under test/reference/ beside the 123")
    report("CHANGED OR GONE", [p for p in kept if now.id(p) != base[p]], "{} files changed that must stay as at the base")
    report("GONE", [p for p in (CHANGED_TEST,) if now.id(p) is None], "{} test file is gone")

    there = now.files(DESIGN)
    report("DESIGN CHANGED OR GONE", [p for p in design if now.id(p) != design[p]], "{} design files are not as delivered")
    report("DESIGN IGNORED BY GIT", [p for p in design if p not in there and now.id(p) is not None], "{} design files are ignored by git")
    report("DESIGN NEW", [p for p in there if p not in design], "{} files in the design folder that were not delivered")

    if now.id(FIXTURE) != FIXTURE_ID:
        problems.append(f"{FIXTURE} is missing or is not render.py of 23cd9d8")
    if not same_but(without_main_and_load, APP, base, now):
        problems.append(f"{APP} differs outside main and App._load")
    for path in DOCSTRING_ONLY:
        if not same_but(without_docstrings, path, base, now):
            problems.append(f"{path} differs in more than its docstrings")
    report("NOT FOR tools/", [p for p in now.files("tools/") if p not in base and os.path.basename(p) in STAY_IN_DESIGN],
           "{} tools that stay in the design folder")

    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: 123 new pictures as delivered, {len(kept)} files as at the base, {len(design)} design files as delivered")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and not (len(args) == 2 and args[0] == "--planted"):
        unevaluable("usage: v2-only-allowed-files-change.py [--planted FILE]")
    commit = find_base()
    print(f"base {commit[:7]}")
    at_base = base_files(commit)
    tree_now = Planted(at_base, read_json(args[1])) if args else Tree()
    sys.exit(judge(at_base, tree_now, read_json(LISTING)))
