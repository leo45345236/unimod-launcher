"""For the clean PC test: shows what is missing, then presses each Install button that needs no sign-in."""
import os, shutil, sys, tempfile
import setup_ai

# Act like a new Windows: no Python except a python.exe that isn't one (like the Store's), as the first on the PATH.
stub = tempfile.mkdtemp()
shutil.copy(r"C:\Windows\System32\where.exe", os.path.join(stub, "python.exe"))
hidden = {f.lower() for f in setup_ai.python_folders()}
os.environ["PATH"] = os.pathsep.join([stub] + [p for p in os.environ["PATH"].split(os.pathsep) if not os.path.lexists(os.path.join(p, "python.exe"))])
real_folders = setup_ai.python_folders
setup_ai.python_folders = lambda: [f for f in real_folders() if f.lower() not in hidden or f == stub]

bad = []
for ai in ("claude", "grok"):
    print(ai, "before:", {i.key: i.ok for i in setup_ai.check(ai)}, flush=True)
    for key in ("git", "python", "ai", "modder", "ffmpeg"):
        if setup_ai.has(key, ai):
            continue
        ok, text = setup_ai.install(key, ai)
        print(ai, key, "installed" if ok else "FAILED", "" if ok else text, flush=True)
        if not ok:
            bad.append(f"{ai} {key}")
    print(ai, "after:", {i.key: i.ok for i in setup_ai.check(ai)}, flush=True)
print("python that starts:", shutil.which("python"), flush=True)
sys.exit("Failed: " + ", ".join(bad) if bad else 0)
