"""The guard itself: refuses outside, allows inside. Touches only a file made for this check."""
import os, subprocess, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__))
with tempfile.TemporaryDirectory() as top:
    root = os.path.join(top, "run"); os.makedirs(root + "/home"); os.makedirs(root + "/tmp")
    victim = os.path.join(top, "victim"); os.mkdir(victim); open(victim + "/f", "w").close()
    code = """
import os, shutil, sys
sys.path.insert(0, %r); import only_temp
v = %r
def refused(f, *a):
    try: f(*a)
    except PermissionError as e: return 'outside the temporary' in str(e)
    return False
print([refused(os.remove, v + '/f'), refused(shutil.rmtree, v), refused(os.rename, v, v + '2'),
       refused(open, v + '/f', 'w'), refused(os.mkdir, v + '/x')])
d = os.environ['HOME'] + '/a/b'; os.makedirs(d); open(d + '/f', 'w').close(); shutil.rmtree(os.path.dirname(d))
print(os.listdir(os.environ['HOME']))
""" % (here, victim)
    r = subprocess.run([sys.executable, "-c", code], env={"HOME": root + "/home", "TMPDIR": root + "/tmp", "ONLY_TEMP_ROOT": root}, capture_output=True, text=True)
    print(r.stdout, r.stderr, os.listdir(victim))
