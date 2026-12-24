"""V2: the two new files are there, and nothing changed that the spec leaves alone.

What the tests cannot say, because they read only the working tree or can be edited with it:
- Section 7: every file that test/ and plans/ had at the base is as it was, and tools/papermoon/, tools/ui_demo.py,
  tools/ui_look.py and the modules in OUT_OF_SCOPE too. No file is new under test/reference/, tools/papermoon/,
  timemachine/ui/papermoon/ or plans/paper-engine/. Folders under plans/ that the base does not have are not looked at.
- R29: timemachine/ui/papermoon/ is the delivered code with the lines of ALLOWED_LINES in test/test_paper_engine.py.
  R29 expects no new line there, but the brief's fork table allows it as a last way out. So that one table may grow,
  and nothing else in that file may change; a papermoon line may differ only if the table lists it. V2 then passes and
  prints a NOTE, for the review and REPORT.md.
- Sections 3 and 4.8: in ui/screens.py only the fields `kind` and `saved` of ShowView are new, in ui/anim.py only the
  field `about` of Static. In ui/states.py only `kind` and `saved` of Tape are new, and only the methods in PARTS
  differ. In ui/app.py `_Poster`, `main` and HEALTH_SCENES are as they were (4.1, R2). These are compared as syntax
  trees without docstrings and without the import from dataclasses, so comments, layout and docstrings are free.
- The release lines: outside plans/, no file of the base changed and none was added in git outside MASON_RELEASES.

Not judged: what changed inside App, render.py and push.py, which the tests and the review look at. Another base file of
timemachine/ui/ that section 3 does not name gives a NOTE only.

The base is the merge base of HEAD with origin/main, or with main in a repo that has no origin/main: the commit Mason's
runner and Close use too. The base's files are read from git; today's from the working tree under the current directory
(the repo root). Committed or not makes no difference. No network, no file contents printed, only paths and names.

Default: judge the working tree.
--planted FILE: judge the base's files with FILE's "files" laid over them. An entry is path -> the file's whole text,
or a list of [old, new] replacements in the base's text (each old occurs exactly once), or null for a file that is gone.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import ast
import hashlib
import json
import os
import subprocess
import sys

NEW_FILES = ("timemachine/ui/paper.py", "test/test_paper_stage.py")
UI = "timemachine/ui/"
PAPERMOON = f"{UI}papermoon/"
DELIVERED = "plans/paper-engine/design/papermoon/"
PIN_TEST = "test/test_paper_engine.py"
PIN_NAME = "ALLOWED_LINES"
NOTHING_NEW = ("test/reference/", "tools/papermoon/", PAPERMOON, "plans/paper-engine/")
OUT_OF_SCOPE = (
    *(f"{UI}{name}.py" for name in ("menus", "scenes", "records", "overlay", "settings")),
    "tools/papermoon/", "tools/ui_demo.py", "tools/ui_look.py",
)
# file: ({class: its new fields}, methods whose inside may differ)
PARTS = {
    f"{UI}screens.py": ({"ShowView": ("kind", "saved")}, ()),
    f"{UI}anim.py": ({"Static": ("about",)}, ()),
    f"{UI}states.py": ({"Tape": ("kind", "saved")},
                       ("Controller._view", "Controller.on_switched", "Controller.on_fav_saved", "Controller.show_notice")),
}
APP = f"{UI}app.py"
APP_KEEPS = ("_Poster", "main", "HEALTH_SCENES")
NAMED_IN_SPEC = (*PARTS, APP, f"{UI}render.py", f"{UI}push.py", f"{UI}__init__.py")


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
        return there if folder == "." else {p for p in there if p.startswith(folder)}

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
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id
    return type(node).__name__


def outline(tree, fields, methods):
    """The file as a list of (name, dump), a class by its parts, without what may differ. A method that may differ
    leaves its name, so that it must still be there."""
    parts = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "dataclasses":
            continue
        if not isinstance(node, ast.ClassDef):
            parts.append((name_of(node), ast.dump(node)))
            continue
        inside, node.body = node.body, []
        parts.append((node.name, ast.dump(node)))
        for part in inside:
            name = f"{node.name}.{name_of(part)}"
            if isinstance(part, ast.AnnAssign) and name_of(part) in fields.get(node.name, ()):
                continue
            parts.append((name, "" if name in methods else ast.dump(part)))
    return parts


def different(then, now):
    """The names of the parts that are not the same in both, or moved."""
    gone = [name for name, dump in then if (name, dump) not in now]
    new = [name for name, dump in now if (name, dump) not in then]
    return sorted(set(gone + new)) or ([] if then == now else ["the order of the parts"])


def pin_table(data):
    """(the bytes before ALLOWED_LINES, the table, the bytes after it); None if it is not there in that form."""
    try:
        for node in ast.parse(data or b"").body:
            if isinstance(node, ast.Assign) and name_of(node) == PIN_NAME:
                lines, table = data.split(b"\n"), ast.literal_eval(node.value)
                if all(isinstance(old, bytes) and isinstance(new, bytes) for edits in table.values() for old, new in edits.items()):
                    return lines[:node.lineno - 1], table, lines[node.end_lineno:]
    except (SyntaxError, ValueError, AttributeError):
        pass
    return None


def as_listed(delivered, edits):
    """The delivered module with its listed lines replaced; None if a listed line is not there exactly once."""
    lines = delivered.split(b"\n")
    for old, new in edits.items():
        if lines.count(old) != 1 or b"\n" in new:
            return None
        lines[lines.index(old)] = new
    return b"\n".join(lines)


def judge(base, now, releases):
    def then(path):
        return git("cat-file", "blob", base[path])

    lost = [p for p in (*OUT_OF_SCOPE, *PARTS, APP, PIN_TEST, PAPERMOON, DELIVERED) if not any(under(q, (p,)) for q in base)]
    if lost:
        unevaluable(f"not in the base: {', '.join(lost)}")
    pin_then = pin_table(then(PIN_TEST))
    if pin_then is None:
        unevaluable(f"{PIN_TEST} at the base has no {PIN_NAME}")

    ids = {p: now.id(p) for p in base}
    changed = {p for p in base if ids[p] != base[p]}
    problems = []

    def report(word, paths, message):
        for path in sorted(paths):
            print(f"{word} {path}")
        if paths:
            problems.append(message.format(len(paths)))

    # The missing files come first: before the build the message must begin with them.
    report("MISSING", [p for p in NEW_FILES if now.id(p) is None], "{} of 2 new files are missing")

    kept = [p for p in base if p != PIN_TEST and under(p, ("test/", "plans/", *OUT_OF_SCOPE))]
    report("CHANGED OR GONE", [p for p in kept if p in changed], "{} files changed that must stay as at the base")
    report("NEW", [p for folder in NOTHING_NEW for p in now.files(folder) if p not in base], "{} new files where none may be")

    # R29 and the fork table. A table that does not read counts as the base's, so that each fault is told once.
    pin_now = pin_table(now.read(PIN_TEST))
    if pin_now is None or (pin_now[0], pin_now[2]) != (pin_then[0], pin_then[2]):
        problems.append(f"{PIN_TEST} differs outside {PIN_NAME}")
    table = (pin_now or pin_then)[1]
    modules = [p for p in base if p.startswith(PAPERMOON)]
    wrong = []
    for path in modules:
        name = path[len(PAPERMOON):]
        listed = as_listed(then(DELIVERED + name), table.get(name, {})) if DELIVERED + name in base else None
        if listed is None or blob_id(listed) != ids[path]:
            wrong.append(path)
        elif path in changed:
            print(f"NOTE {path} has lines replaced as {PIN_NAME} lists (fork table; R29 expected none): name them in REPORT.md")
    report("NOT AS DELIVERED", wrong, "{} papermoon files are not the delivered code with the lines of ALLOWED_LINES")
    unknown = sorted(name for name in table if PAPERMOON + name not in base)
    if unknown:
        problems.append(f"{PIN_NAME} names {', '.join(unknown)}, not a delivered file")

    for path, (fields, methods) in PARTS.items():
        if path in changed:
            tree = parse(now.read(path))
            if tree is None:
                problems.append(f"{path} is gone or does not parse")
                continue
            names_now = different(outline(parse(then(path)), fields, methods), outline(tree, fields, methods))
            if names_now:
                problems.append(f"{path} differs in more than the spec's parts: {', '.join(names_now[:8])}")
    if APP in changed:
        tree = parse(now.read(APP))
        before = {name_of(n): ast.dump(n) for n in parse(then(APP)).body}
        after = {name_of(n): ast.dump(n) for n in tree.body} if tree else {}
        moved = [name for name in APP_KEEPS if before.get(name) != after.get(name)]
        if moved:
            problems.append(f"{APP}: {', '.join(moved)} must stay as at the base")

    free = ("plans/", *releases)
    outside = [p for p in changed if not under(p, free)]
    outside += [p for p in now.files(".", untracked=False) if p not in base and not under(p, free)]
    report("OUTSIDE THE RELEASE LINES", outside, "{} files changed outside the release lines")
    for path in sorted(changed):
        if path.startswith(UI) and path not in NAMED_IN_SPEC and not under(path, (PAPERMOON, *OUT_OF_SCOPE)):
            print(f"NOTE {path} changed; section 3 of the spec does not name it")

    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: 2 new files, {len(kept)} files as at the base, {len(modules)} papermoon files as delivered")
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
