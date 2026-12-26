"""What someone needs before an AI can make mods for them, and how to get it. Nothing is installed without install()."""
import json, os, re, subprocess, winreg
from dataclasses import dataclass
import core

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MODDER = "rehan-remade/universal-modder"
INSTALLER = {"claude": "https://claude.ai/install.ps1", "grok": "https://x.ai/cli/unified/install.ps1"}
ACCOUNT = {"claude": "Needs a Claude Pro, Max or other paid plan; the free plan is not enough. You sign in in Claude's own window.",
           "grok": "Needs an account for Grok, and has its own usage limits. You sign in in Grok's own window."}
WINGET = {"git": "Git.Git", "python": "Python.Python.3.12", "ffmpeg": "Gyan.FFmpeg"}


@dataclass
class Item:
    key: str
    label: str
    ok: bool
    detail: str          # what it is for
    source: str          # where it comes from
    required: bool = True


def fresh_path():
    """Programs installed since the launcher started are only on the PATH in the registry."""
    now = os.environ.get("PATH", "").split(os.pathsep)
    for root, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                for p in os.path.expandvars(winreg.QueryValueEx(k, "Path")[0]).split(os.pathsep):
                    if p and p not in now:
                        now.append(p)
        except OSError:
            pass
    os.environ["PATH"] = os.pathsep.join(now)


def run(*cmd, timeout=60):
    """(worked, output). Never raises."""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           env=core.clean_env(), creationflags=HIDDEN)
        return r.returncode == 0, (r.stdout or b"").decode("utf-8", "replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def python_folders():
    """Where a python.exe may be: first the PATH, then what Python's installer wrote down (it may not be on the PATH)."""
    found = os.environ.get("PATH", "").split(os.pathsep)
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"Software\Python\PythonCore") as core_key:
                names = [winreg.EnumKey(core_key, i) for i in range(winreg.QueryInfoKey(core_key)[0])]
        except OSError:
            continue
        for name in names:
            try:
                found.append(winreg.QueryValue(root, rf"Software\Python\PythonCore\{name}\InstallPath"))
            except OSError:
                pass
    return list(dict.fromkeys(f.rstrip("\\/") for f in found if f))


def find_python():
    """Look for a real Python 3.10 or newer and make it the one that "python" starts, here and in the AI's window.
    Windows has a python.exe of its own that only opens the Store, and it can come first on the PATH."""
    first = True
    for folder in python_folders():
        exe = os.path.join(folder, "python.exe")
        if not os.path.lexists(exe):
            continue
        ok, text = run(exe, "--version")
        version = re.search(r"Python 3\.(\d+)", text)
        if ok and version and int(version[1]) >= 10:
            if not first or folder not in [p.rstrip("\\/") for p in os.environ.get("PATH", "").split(os.pathsep)]:
                os.environ["PATH"] = os.pathsep.join([folder, os.path.join(folder, "Scripts"), os.environ.get("PATH", "")])
            return True
        first = False
    return False


def signed_in(ai):
    if ai == "claude":
        try:
            return json.loads(run(core.ai_exe(ai), "auth", "status")[1]).get("loggedIn") is True
        except (ValueError, AttributeError):
            return False
    return bool(os.environ.get("XAI_API_KEY") or core._json(core.HOME / ".grok/auth.json"))


def has(key, ai):
    if key == "ai":
        return core.installed(ai)
    if key in ("login", "modder") and not core.installed(ai):
        return False
    if key == "login":
        return signed_in(ai)
    if key == "modder":
        return "universal-modder" in run(core.ai_exe(ai), "plugin", "list")[1]
    if key == "python":
        return find_python()
    return run(key, "-version" if key == "ffmpeg" else "--version")[0]


def check(ai):
    """Takes a few seconds: call it on a worker thread."""
    fresh_path()
    name = core.AIS[ai]
    return [Item(key, label, has(key, ai), detail, source, required) for key, label, detail, source, required in (
        ("git", "Git", "Downloads universal-modder.", "gitforwindows.org, through winget", True),
        ("python", "Python 3.10 or newer", "Runs universal-modder's tools.", "python.org, through winget", True),
        ("ai", name, "The AI that makes your mods.", INSTALLER[ai], True),
        ("login", f"Signed in to {name}", ACCOUNT[ai], f"{name}'s own sign-in", True),
        ("modder", "universal-modder", "Teaches the AI how to mod games. Free and made by its own community.", "github.com/" + MODDER, True),
        ("ffmpeg", "FFmpeg", "Only for videos and sound in mods.", "gyan.dev, through winget", False))]


def needed(items):
    return [i for i in items if i.required and not i.ok]


def install(key, ai):
    """Get one missing thing. Returns (worked, what to tell the user)."""
    name, exe = core.AIS[ai], core.ai_exe(ai)
    if key == "login":
        try:
            subprocess.Popen([exe, *(["auth"] if ai == "claude" else []), "login"], env=core.clean_env(), creationflags=subprocess.CREATE_NEW_CONSOLE)
        except OSError:
            return False, f"Install {name} first."
        return True, "Finish signing in in the window that opened, then press Check again."
    if key == "ai":
        ok, text = run("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                       f"$ErrorActionPreference='Stop'; irm {INSTALLER[ai]} | iex", timeout=900)
    elif key == "modder":
        if ai == "claude":
            run(exe, "plugin", "marketplace", "add", MODDER, timeout=300)        # fails if it is already known, which is fine
            ok, text = run(exe, "plugin", "install", "universal-modder@universal-modder", timeout=300)
        else:
            ok, text = run(exe, "plugin", "install", MODDER, "--trust", timeout=300)
    else:
        ok, text = run("winget", "install", "--id", WINGET[key], "-e", "--source", "winget", "--silent", "--disable-interactivity",
                       "--accept-package-agreements", "--accept-source-agreements", timeout=1200)
    fresh_path()
    if has(key, ai):
        return True, "Installed."
    last = " ".join(text.split())[-300:]
    if key in WINGET and (ok or "already installed" in text):
        return False, "Windows says it is installed, but the launcher can't find it yet. Restart your PC, then open the launcher again." + f"\n\nDetails: {last}"
    return False, "It could not be installed. Try again, and check your internet connection if it keeps failing." + (f"\n\nDetails: {last}" if last else "")
