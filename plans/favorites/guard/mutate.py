"""Break one safety rule per throwaway copy of the repo; the named tests must fail there, by assertion, for that rule."""
import os, shutil, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); repo = os.getcwd()
CASES = {
 "links not refused": ("if not stat.S_ISDIR(found.st_mode) or not direct:", "if False:", "r18"),
 "unlisted deleted at start": ("                    self._log_unlisted()\n", "                    [shutil.rmtree(f) for f in self._folders() if os.path.basename(f) not in self._named()]\n", "r17"),
 "broken index deleted": ('os.rename(path, f"{path}.broken-{number}")', "os.remove(path)", "r17"),
 "held ignored": (" and e.key not in self._held", "", "r19"),
}
with tempfile.TemporaryDirectory(prefix="gizz-mutants-") as top:
    started = []
    for n, (name, (old, new, k)) in enumerate(CASES.items()):
        copy = os.path.join(top, str(n)); os.makedirs(copy + "/plans/favorites")
        for part in ("timemachine", "test", "plans/favorites/validation"):
            shutil.copytree(os.path.join(repo, part), os.path.join(copy, part), ignore=shutil.ignore_patterns("__pycache__", "results"))
        path = copy + "/timemachine/favorites.py"; text = open(path).read()
        assert text.count(old) == 1, (name, text.count(old))
        open(path, "w").write(text.replace(old, new))
        started.append((name, subprocess.Popen([sys.executable, here + "/run_tests.py", "-k", k, "test/test_favorites.py"], cwd=copy, stdout=subprocess.PIPE, text=True)))
    for name, p in started:
        out = p.communicate()[0]
        print("==", name, "->", "CAUGHT" if p.returncode else "NOT CAUGHT")
        print("\n".join(l[:170] for l in out.splitlines() if l.startswith(("FAILED", "ERROR", "test/")) or "REFUSED" in l or "outside" in l and "during" in l))
