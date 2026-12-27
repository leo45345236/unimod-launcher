"""Makes the installer: python build.py [version]. Stops when a test fails or something personal would be shipped."""
import hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYTHON = HERE / "build/venv/Scripts/python.exe"
ISCC = next((p for p in (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Inno Setup 6/ISCC.exe",
                         Path("C:/Program Files (x86)/Inno Setup 6/ISCC.exe")) if p.is_file()), "ISCC.exe")
APP = HERE / "dist/Unimod Launcher"
SHIPPED = ("agent.py", "app.pyw", "community.py", "community_view.py", "core.py", "github.py", "github_view.py", "help_text.py", "icons.py", "library.py", "package.py", "owner_view.py", "paths.py", "picture.py", "review.py", "setup_ai.py", "share.py", "share_window.py", "switch.py", "tray.py",
           "updates.py", "version.py", "views.py", "guide/guide.md", "guide/index.html", "README.md", "LICENSE.md", "CHANGELOG.md", "THIRD_PARTY.md")


def personal():
    """Words that must not be in the release: this PC's user name and home folder."""
    return [Path.home().name, str(Path.home()), Path.home().as_posix()]


def leaks(files):
    found = []
    for f in files:
        data = Path(f).read_bytes().lower()
        found += [f"{f}: {w}" for w in personal() if w.lower().encode() in data or w.lower().encode("utf-16-le") in data]
    return found


def run(*cmd, **k):
    print(">", Path(str(cmd[0])).name, *map(str, cmd[1:3]), flush=True)
    subprocess.run(list(map(str, cmd)), check=True, cwd=HERE, **k)


def main(number):
    if bad := leaks(HERE / f for f in SHIPPED):
        sys.exit("Personal data in the source:\n" + "\n".join(bad))
    work = HERE / "build/work"
    work.mkdir(parents=True, exist_ok=True)
    numbers = ", ".join(number.split(".") + ["0"])
    texts = {"CompanyName": "leo45345236", "FileDescription": "Unimod Launcher", "FileVersion": number, "ProductName": "Unimod Launcher",
             "ProductVersion": number, "LegalCopyright": "(c) 2026 leo45345236"}
    (work / "version.txt").write_text(f"VSVersionInfo(ffi=FixedFileInfo(filevers=({numbers}), prodvers=({numbers})), kids=[StringFileInfo(["
        "StringTable('040904B0', [" + ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in texts.items()) + "])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])", "utf-8")
    tests = subprocess.Popen([sys.executable, str(HERE / "run_tests.py")], cwd=HERE)
    run(PYTHON, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--windowed", "--name", "Unimod Launcher", "--icon", HERE / "icon.ico",
        "--version-file", work / "version.txt", "--collect-data", "customtkinter", "--add-data", f"{HERE / 'icon.ico'};.",
        "--add-data", f"{HERE / 'guide/guide.md'};guide", "--add-data", f"{HERE / 'LICENSE.md'};.", "--add-data", f"{HERE / 'THIRD_PARTY.md'};.",
        "--distpath", HERE / "dist", "--workpath", work, "--specpath", work, HERE / "app.pyw")
    if tests.wait():
        sys.exit("A test failed.")
    if bad := leaks(f for f in APP.rglob("*") if f.is_file()):
        sys.exit("Personal data in the app:\n" + "\n".join(bad))
    with tempfile.TemporaryDirectory() as t:            # does the finished program start?
        note = Path(t) / "ok.txt"
        run(APP / "Unimod Launcher.exe", "--self-test", note, env={**os.environ, "UNIMOD_DATA": t + "/data"}, timeout=60)
        if not note.is_file() or note.read_text("utf-8") != "ok":
            sys.exit("The finished program does not start: " + (note.read_text("utf-8") if note.is_file() else "no answer"))
    run(ISCC, "/Q", f"/DAppVersion={number}", HERE / "installer.iss")
    setup = HERE / f"dist/UnimodLauncher-Setup-{number}.exe"
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    setup.with_suffix(".sha256.txt").write_text(f"{digest}  {setup.name}\n", "utf-8")
    print(f"{setup}\n{setup.stat().st_size / 1e6:.1f} MB\nSHA-256 {digest}")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    import version
    main(sys.argv[1] if len(sys.argv) > 1 else version.VERSION)
