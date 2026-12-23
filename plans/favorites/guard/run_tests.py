"""Run test files side by side, each in a pytest process with its own temporary HOME and TMPDIR.

usage: run_tests.py [-j N] [-k EXPR] test/test_a.py [test/test_b.py::test_x ...]   (from the repo root)
A target can end in @N (test/test_a.py@4): its tests are split over N processes, every test run once.
-j is how many run at once (3; use 1 for files with tight time limits). Exit 0 only if every process passed and
nothing was refused by only_temp.py or no_network.py.
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PYTHON = "/Users/drayensor/.venvs/gizzstream/bin/python"
args, jobs, extra = sys.argv[1:], 3, []
while args and args[0] in ("-j", "-k"):
    if args[0] == "-j":
        jobs = int(args[1])
    else:
        extra = ["-k", args[1]]
    args = args[2:]
if not args or any("test_archivary" in a for a in args):
    sys.exit(__doc__)
targets = []
for a in args:
    name, _, n = a.partition("@")
    targets += [(name, f"{i}/{n}") for i in range(int(n))] if n else [(name, "")]
read = lambda p: open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""
bad = 0
with tempfile.TemporaryDirectory(prefix="gizz-tests-") as top:
    waiting, running = list(enumerate(targets)), []
    while waiting or running:
        while waiting and len(running) < jobs:
            n, (target, shard) = waiting.pop(0)
            root = os.path.join(top, str(n))
            for name in ("home", "tmp"):
                os.makedirs(os.path.join(root, name))
            env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "LC_CTYPE") if k in os.environ}
            env.update(HOME=os.path.join(root, "home"), TMPDIR=os.path.join(root, "tmp"), ONLY_TEMP_ROOT=root, ONLY_TEMP_SHARD=shard,
                       PYTHONDONTWRITEBYTECODE="1", GIT_ALLOW_PROTOCOL="file",
                       V1_NETWORK_LOG=os.path.join(root, "network.log"),
                       PYTHONPATH=os.pathsep.join((HERE, os.path.abspath("plans/favorites/validation"))))
            out = open(os.path.join(root, "out.txt"), "w")
            running.append((f"{target} {shard}".strip(), root, time.monotonic(), subprocess.Popen(
                [PYTHON, "-m", "pytest", "-q", target, *extra, "-p", "no:cacheprovider", "-p", "only_temp",
                 "-p", "no_network"], env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out)))
        for item in list(running):
            target, root, began, process = item
            if process.poll() is None:
                continue
            running.remove(item)
            text = read(os.path.join(root, "out.txt"))
            refused = read(os.path.join(root, "outside.log")) + read(os.path.join(root, "network.log"))
            print(f"{target}: exit {process.returncode}, {time.monotonic() - began:.0f} s, "
                  f"{(text.strip().splitlines() or ['no output'])[-1]}")
            if process.returncode or refused:
                bad = 1
                print(text[-6000:])
                print("REFUSED:\n" + refused if refused else "nothing refused")
        time.sleep(0.1)
sys.exit(bad)
