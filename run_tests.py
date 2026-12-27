"""Run every test file in its own process, all at the same time."""
import re, subprocess, sys
from pathlib import Path

sys.stdout.reconfigure(errors="replace")
here = Path(__file__).resolve().parent
jobs = []
for t in sorted(here.glob("test_*.py")):
    # the window tests mostly wait, so each one gets its own process
    parts = ["T." + n for n in re.findall(r"def (test_\w+)", t.read_text("utf-8"))] if t.name == "test_views.py" else [None]
    jobs += [[str(t)] + ([p] if p else []) for p in parts]
runs = [(" ".join([Path(j[0]).name] + j[1:]), subprocess.Popen([sys.executable, *j], cwd=here, stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
        for j in jobs]
bad = []
for name, run in runs:
    text = run.communicate()[0].decode("utf-8", "replace")
    print(name, "ok" if not run.returncode else "FAILED", next((l for l in text.splitlines() if l.startswith("Ran ")), ""))
    if run.returncode:
        bad.append(name)
        print(text)
print("FAILED: " + ", ".join(bad) if bad else "All test files passed.")
sys.exit(bool(bad))
