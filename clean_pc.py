"""For the clean PC test: shows what is missing, then presses each Install button that needs no sign-in."""
import sys
import setup_ai

bad = []
for ai in ("claude", "grok"):
    print(ai, "before:", {i.key: i.ok for i in setup_ai.check(ai)}, flush=True)
    for key in ("git", "python", "ai", "modder"):
        if setup_ai.has(key, ai):
            continue
        ok, text = setup_ai.install(key, ai)
        print(ai, key, "installed" if ok else "FAILED", "" if ok else text, flush=True)
        if not ok:
            bad.append(f"{ai} {key}")
    print(ai, "after:", {i.key: i.ok for i in setup_ai.check(ai)}, flush=True)
sys.exit("Failed: " + ", ".join(bad) if bad else 0)
