"""V2: the new test file is there, the files the spec names changed, and nothing changed that the spec leaves alone.

What the tests cannot say, because they read only the working tree or can be edited with it:
- Sections 3 and 7, R21: outside plans/, only the files in PRODUCT, DOCS and OLDER changed and only NEW_FILES is new. So
  ui/papermoon/, GD.py, updater.py, sonos.py, bin/, the rest of wifi/, test/reference/, tools/ui_demo.py,
  tools/art_pack.py and every other document are as at the base. The one exception is in "Older tests" below.
- Section 3: each file of PRODUCT and DOCS did change, and NO_AUDIO is 60.0. What the change does is V1's.
- Older tests, section 4.8. Compared as syntax trees without docstrings, so comments and layout are free, and so are
  imports. In each file of OLDER only the tests and the parts of the rig that stand there differ. Such a test may have a
  new name in the same place, with the same requirement number if it had one (two of them have "20 s" in their name);
  a rig keeps its name. `Class.method` frees the body of that one method: in test_this_day.py nothing else changes but
  comments. That the new claims are the ones 4.8 names is for the review, not for this check.
  In any older test file, also one that 4.8 does not list, a part may get `look="now"` in a call, `"look": "now"` in a
  dict or in the text of a file, and `sleep=` in a call of a make_app, and nothing else: 4.8 lets a test that needs
  today's look ask for it in its rig. Each such file is printed as a NOTE, to be found in AMENDMENTS.md.
- "No other behaviour changes": every number that states.py, anim.py, app.py, settings.py, paper.py and adapters.py give
  a name at the top is as it was, but NO_AUDIO; new names are free. Every text of states.py and anim.py (a string with a
  capital letter) is still in one of them or in app.py. How these files are built inside is not judged.
- Section 4.6, layout.py: only the values of the six colors and one new rule, `input::placeholder`, differ.
- Section 7: MALLOC_ARENA_MAX is in no changed file of timemachine/ or tools/.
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
import copy
import hashlib
import json
import os
import re
import subprocess
import sys

UI = "timemachine/ui/"
ANIM, STATES, APP, SETTINGS, PAPER, ADAPTERS = (
    f"{UI}{name}.py" for name in ("anim", "states", "app", "settings", "paper", "adapters"))
LAYOUT = "timemachine/wifi/web/layout.py"
NEW_FILES = ("test/test_paper_release.py",)
PRODUCT = (SETTINGS, APP, STATES, PAPER, ADAPTERS, LAYOUT, "tools/ui_look.py")  # section 3
DOCS = ("docs/UI.md", "docs/ARCHITECTURE.md", "docs/CONTEXT.md", "docs/CODEMAP.md", "README.md", "agents/IMPLEMENTATION.md")
OLDER = {  # 4.8: file -> (the tests that may change, the parts of the rig that may change)
    "test/test_paper_engine.py": ((
        "test_r17_the_look_is_paper_only_for_that_exact_text",
        "test_r24_paper_and_back_keeps_every_other_key_in_its_order",
        "test_r24_with_no_file_paper_makes_one_and_now_does_not",
        "test_r24_a_linked_file_stays_a_link",
        "test_r24_a_refused_restart_exits_1_with_the_file_written",
    ), ("MainRun", "START_PROBE")),
    "test/test_ui_app.py": ((
        "test_settings__defaults_for_a_missing_file",
        "test_settings__a_broken_file_gives_the_defaults_and_one_log_line",
        "test_settings__a_wrong_typed_key_gets_its_default_and_the_rest_is_kept",
        "test_settings__a_file_that_cannot_be_read_gives_the_defaults_and_one_log_line_by_type",
        "test_flow__20_s_with_no_audio_shows_couldnt_play_and_select_tries_again",
        "test_flow__a_cancelled_load_stops_the_player_only_if_it_was_in_flight_and_keeps_an_earlier_show_playing",
        "test_flow__a_failed_load_that_never_reached_the_player_keeps_a_paused_earlier_show_paused",
        "test_notices__couldnt_play_is_never_timed_select_retries_stop_and_month_leave_a_knob_opens_the_dial_others_do_nothing",
    ), ()),
    "test/test_show_end.py": ((
        "test_a_load_that_never_starts_gives_couldnt_play_at_20_seconds_and_the_queue_runs",
        "test_a_tour_show_that_never_starts_gives_couldnt_play_and_a_stale_minus_one_does_not_end_it",
    ), ("GdJack",)),
    "test/test_paper_stage.py": ((
        "test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again",
    ), ()),
    "test/test_paper_lists.py": ((
        "test_r14_boot_and_cant_play_reach_the_panel_as_messages_from_the_controller",
    ), ()),
    "test/test_this_day.py": (("TestQuietTour.test_it_gives_up_without_a_word",), ()),
    "test/test_wifi_web.py": (("test_layout__the_colours_equal_the_screens_colours",), ()),
    "test/test_ui_menus.py": ((
        "test_speaker__jack_to_a_room_and_back_keeps_the_tape_the_track_and_the_place_and_saves_each_output",
        "test_speaker__a_room_that_cannot_be_reached_says_so_saves_nothing_and_the_old_one_plays_on",
        "test_speaker__a_room_that_fails_to_load_the_show_is_closed_and_the_old_one_plays_on",
    ), ("SpJack", "sp_world")),  # sp_world makes the app: a `sleep=` there needs a name for its clock
    "test/test_fix_pack.py": (("test_r8_a_switch_from_a_room_to_the_jack_keeps_the_song",), ()),
    "test/test_favorites.py": ((), ("Jack",)),
}
MODIFIED = (*PRODUCT, *DOCS, *OLDER)
OWN_PLAN = "plans/paper-release/"
DESIGN = "plans/paper-engine/"
NUMBERS = (STATES, ANIM, APP, SETTINGS, PAPER, ADAPTERS)
NEW_NUMBERS = {(STATES, "NO_AUDIO"): 60.0}  # 4.4
TEXTS = (STATES, ANIM)
COLORS = ("BLACK", "INK", "MUTE", "FAINT", "OFF", "AMBER")  # 4.6
# The one new rule of 4.6, in the text that `style` makes: no white space, a filled-in value in marks.
PLACEHOLDER = re.compile(r"input::placeholder\{(?:color:«[^»]*\bMUTE\b[^»]*»;opacity:1;?|opacity:1;color:«[^»]*\bMUTE\b[^»]*»;?)\}")
LOOK_IN_TEXT = re.compile(r'"look":\s*"now"')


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


def parts(tree):
    """The file's statements in order, without its imports."""
    return [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]


def empty_methods(tree, free):
    """Empties the body of each `Class.method` in `free`, so that the rest of its class is still compared. Returns those found."""
    found = {f"{c.name}.{name_of(m)}": m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body}
    for name in found.keys() & set(free):
        found[name].body = []
    return found.keys() & set(free)


def number_of(test):
    return re.match(r"test_r\d+_|", test)[0]


class Asked(ast.NodeTransformer):
    """Takes out what 4.8 lets any older test add, and counts it: today's look asked for, and `sleep=` of a make_app."""

    def __init__(self):
        self.counts = {"look": 0, "sleep": 0}

    def visit_Call(self, node):
        called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        kept = []
        for word in node.keywords:
            if word.arg == "look" and isinstance(word.value, ast.Constant) and word.value.value == "now":
                self.counts["look"] += 1
            elif word.arg == "sleep" and called.endswith("make_app"):
                self.counts["sleep"] += 1
            else:
                kept.append(word)
        node.keywords = kept
        return self.generic_visit(node)

    def visit_Dict(self, node):
        pairs = []
        for key, value in zip(node.keys, node.values):
            if (isinstance(key, ast.Constant) and key.value == "look"
                    and isinstance(value, ast.Constant) and value.value == "now"):
                self.counts["look"] += 1
            else:
                pairs.append((key, value))
        node.keys, node.values = [k for k, _ in pairs], [v for _, v in pairs]
        return self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and LOOK_IN_TEXT.search(node.value):
            self.counts["look"] += len(LOOK_IN_TEXT.findall(node.value))
            text = re.sub(LOOK_IN_TEXT.pattern + r",?\s*", "", node.value)
            node.value = re.sub(r",\s*}", "}", text)
        return node


def only_asks(then, now):
    """Is the only difference between two parts that the second asks for today's look, or gives a `sleep=`, more often?"""
    before, after = Asked(), Asked()
    if ast.dump(before.visit(copy.deepcopy(then))) != ast.dump(after.visit(copy.deepcopy(now))):
        return False
    more = [after.counts[k] - before.counts[k] for k in before.counts]
    return min(more) >= 0 and max(more) > 0


def test_faults(then, now, tests=(), rigs=()):
    """(what differs between two trees of a test file beyond `tests` and `rigs`, the parts that only ask as 4.8 allows).
    One of `tests` that is gone is looked for under a new name: the test that stands in its place, with the same
    requirement number or, like it, with none."""
    free = (*tests, *rigs)
    for tree in (then, now):
        empty_methods(tree, tests)
    old, new = parts(then), parts(now)
    known, there = {name_of(n) for n in old}, {name_of(n) for n in new}
    # Each free part becomes one mark, the same on both sides, so that its place is compared too.
    marks = [(name_of(n), "" if name_of(n) in free else ast.dump(n)) for n in old]
    after, asked = [], []
    for i, node in enumerate(new):
        name = name_of(node)
        mark = (name, "" if name in free else ast.dump(node))
        if mark not in marks:
            if name in known:
                if any(name_of(n) == name and only_asks(n, node) for n in old):
                    asked.append(name)
                    mark = next(m for m, n in zip(marks, old) if name_of(n) == name and only_asks(n, node))
            elif (i < len(marks) and marks[i][0] in tests and marks[i][0] not in there
                    and name.startswith("test_") and number_of(name) == number_of(marks[i][0])):
                mark = marks[i]
        after.append(mark)
    gone = {name for name, dump in marks if (name, dump) not in after}
    added = {name for name, dump in after if (name, dump) not in marks}
    faults = sorted(gone | added) or ([] if marks == after else ["the order or number of the parts"])
    return faults, asked


def style(node):
    """The text of an f-string without white space, each filled-in value as its source between marks."""
    if not isinstance(node, ast.JoinedStr):
        return None
    text = "".join(p.value if isinstance(p, ast.Constant) else f"«{ast.unparse(p.value)}»" for p in node.values)
    return re.sub(r"\s", "", text)


def layout_faults(then, now):
    """What differs in layout.py beyond the values of COLORS and the one new rule of 4.6."""
    old, new = ({name_of(n): n for n in tree.body} for tree in (then, now))
    if [name_of(n) for n in then.body] != [name_of(n) for n in now.body]:
        return ["its parts or their order"]
    faults = [name for name in old if name not in (*COLORS, "STYLE") and ast.dump(old[name]) != ast.dump(new[name])]
    text, rules = style(new["STYLE"].value) or "", style(old["STYLE"].value)
    if not PLACEHOLDER.search(text):
        faults.append("STYLE without the rule input::placeholder")
    if PLACEHOLDER.sub("", text, count=1) != rules:
        faults.append("STYLE in more than that rule")
    return faults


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
    unlisted = [p for p in changed if re.fullmatch(r"test/test_[^/]*\.py", p) and p not in OLDER and ids[p] is not None]
    trees = {p: parse(git("cat-file", "blob", base[p])) for p in {*NUMBERS, LAYOUT, *OLDER, *unlisted}}
    if None in trees.values():
        unevaluable("a file of the base is not Python")
    for path, (tests, rigs) in OLDER.items():
        gone = {*tests, *rigs} - {name_of(n) for n in trees[path].body} - empty_methods(trees[path], tests)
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

    # The missing file comes first: before the build the message must begin with it.
    report("MISSING", [p for p in NEW_FILES if now.id(p) is None], f"{{}} of {len(NEW_FILES)} new files are missing")
    report("AS AT THE BASE", [p for p in (*PRODUCT, *DOCS) if p not in changed], "{} files of section 3 did not change")

    differing, asking = {}, set()
    for path in (*OLDER, *unlisted):
        if after[path] and path in changed:
            faults, asked = test_faults(trees[path], after[path], *OLDER.get(path, ()))
            if faults:
                differing[path] = faults
            elif asked:
                asking.add(path)
                print(f"NOTE {path}: {', '.join(asked)} now asks for today's look or gives sleep=; AMENDMENTS.md names it")

    code = {p for p in changed if not p.startswith("plans/")}
    allowed = {*MODIFIED, *asking}
    report("OUTSIDE THE RELEASE LINES", [p for p in code | new if not under(p, releases)], "{} files changed outside the release lines")
    report("CHANGED OR GONE", [p for p in code if under(p, releases) and p not in allowed], "{} files changed that must stay as at the base")
    report("NEW", [p for p in new if under(p, releases) and p not in NEW_FILES], "{} new files that the spec does not name")
    report("GONE", [p for p in MODIFIED if ids[p] is None], "{} files are gone")

    kept = [p for p in base if p.startswith("plans/") and not under(p, (OWN_PLAN,))]
    report("PLAN CHANGED OR GONE", [p for p in kept if p in changed], "{} files of other plans changed")
    report("NEW IN THE DESIGN", [p for p in now.files(DESIGN) if p not in base], "{} new files in plans/paper-engine/")

    unread = [p for p, tree in after.items() if tree is None]
    if unread:
        problems.append(f"{', '.join(sorted(unread))} gone or not Python")
    for path, faults in differing.items():
        if path in OLDER:  # another one is among CHANGED OR GONE
            problems.append(f"{path} differs in more than 4.8 names: {', '.join(faults[:8])}")
    if after[LAYOUT] and LAYOUT in changed:
        faults = layout_faults(trees[LAYOUT], after[LAYOUT])
        if faults:
            problems.append(f"{LAYOUT} differs in more than 4.6 names: {', '.join(faults[:8])}")
    for path in NUMBERS:
        if after[path]:
            now_there = numbers(after[path])
            moved = [name for name, value in numbers(trees[path]).items()
                     if (path, name) not in NEW_NUMBERS and now_there.get(name) != value]
            if moved:
                problems.append(f"{path}: {', '.join(moved[:8])} must keep the value of the base")
            for (place, name), value in NEW_NUMBERS.items():
                if place == path and now_there.get(name) != value:
                    problems.append(f"{path}: {name} is not {value}")
    if not unread:
        still = set().union(*(texts(after[p]) for p in (*TEXTS, APP)))
        report("TEXT GONE", {repr(t) for p in TEXTS for t in texts(trees[p]) - still}, "{} of today's texts are gone")
    program = [p for p in code | new if under(p, ("timemachine/", "tools/")) and b"MALLOC_ARENA_MAX" in (now.read(p) or b"")]
    report("MALLOC_ARENA_MAX", program, "{} files name MALLOC_ARENA_MAX")

    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: {len(NEW_FILES)} new file, {len(code)} files of the base changed, all of them as the spec allows")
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
