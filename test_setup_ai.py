import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import core, setup_ai

READY = {"auth status": (0, '{"loggedIn": true}'), "plugin list": (0, "universal-modder"), "git": (0, "git version 2"),
         "python": (0, "Python 3.12.1"), "ffmpeg": (0, "ffmpeg version 8")}


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name)
        (self.d / "python.exe").touch()
        self.answers, self.ran, self.there = dict(READY), [], True
        def run(cmd, **k):
            line = " ".join(map(str, cmd)); self.ran.append(line)
            code, out = next((a for part, a in self.answers.items() if part in line), (0, ""))
            if code is None: raise FileNotFoundError(line)
            return subprocess.CompletedProcess(cmd, code, out.encode(), b"")
        for target, name, value in ((setup_ai.subprocess, "run", run), (core, "installed", lambda ai: self.there), (core, "ai_exe", lambda ai: ai),
                                    (core, "HOME", self.d), (setup_ai, "fresh_path", lambda: None), (setup_ai, "python_folders", lambda: [str(self.d)])):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)

    def missing(self, ai="claude"): return [i.key for i in setup_ai.check(ai) if not i.ok]

    def test_all_there(self):
        self.assertEqual(self.missing(), [])
        self.assertFalse(any("install" in line or "add" in line for line in self.ran))       # looking installs nothing

    def test_what_is_missing(self):
        self.answers["auth status"] = (1, '{"loggedIn": false}'); self.assertEqual(self.missing(), ["login"])
        self.answers["plugin list"] = (0, "[]"); self.answers["ffmpeg"] = (None, "")
        self.assertEqual(self.missing(), ["login", "modder", "ffmpeg"])
        self.assertEqual([i.key for i in setup_ai.needed(setup_ai.check("claude"))], ["login", "modder"])   # ffmpeg is optional
        self.there = False; self.assertEqual(self.missing(), ["ai", "login", "modder", "ffmpeg"])

    def test_old_python_and_the_store_stub(self):
        for answer in ((0, "Python 3.8.1"), (9009, "Python was not found")):
            self.answers["python"] = answer; self.assertEqual(self.missing(), ["python"])

    def test_grok_login(self):
        with mock.patch.dict(setup_ai.os.environ, {"XAI_API_KEY": ""}):
            self.assertEqual(self.missing("grok"), ["login"])
            (self.d / ".grok").mkdir(); (self.d / ".grok/auth.json").write_text(json.dumps({"x": {}}))
            self.assertEqual(self.missing("grok"), [])

    def test_install(self):
        self.assertTrue(setup_ai.install("modder", "claude")[0])
        self.assertIn("claude plugin install universal-modder@universal-modder", self.ran)
        self.assertTrue(setup_ai.install("modder", "grok")[0])
        self.assertIn("grok plugin install rehan-remade/universal-modder --trust", self.ran)

    def test_install_that_fails(self):
        self.answers["git"] = (None, "")
        self.answers = {"winget": (1, "0x80072ee7 no connection"), **self.answers}
        ok, text = setup_ai.install("git", "claude"); self.assertFalse(ok); self.assertIn("internet", text)
        self.answers["winget"] = (None, ""); self.assertFalse(setup_ai.install("git", "claude")[0])

    def test_said_ok_but_still_missing(self):
        self.answers["git"] = (None, "")
        self.answers = {"winget": (0, "done"), **self.answers}
        ok, text = setup_ai.install("git", "claude"); self.assertFalse(ok); self.assertIn("Restart", text)
        self.answers["winget"] = (1, "Found an existing package already installed. No available upgrade found.")
        ok, text = setup_ai.install("git", "claude"); self.assertFalse(ok); self.assertNotIn("internet", text)


class FindPython(unittest.TestCase):
    """With real programs: where.exe stands in for the Store's python.exe, which is no Python either."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.stub = Path(t.name)
        shutil.copy(r"C:\Windows\System32\where.exe", self.stub / "python.exe")
        self.real = sys.base_prefix
        p = mock.patch.dict(setup_ai.os.environ, {"PATH": os.environ["PATH"]}); p.start(); self.addCleanup(p.stop)

    def look(self, *path, known=()):
        os.environ["PATH"] = os.pathsep.join(map(str, path))
        with mock.patch.object(setup_ai.winreg, "OpenKey", side_effect=OSError):
            folders = setup_ai.python_folders() + list(known)
        with mock.patch.object(setup_ai, "python_folders", lambda: folders):
            return setup_ai.find_python()

    def first(self): return str(Path(shutil.which("python")).parent).lower()

    def test_the_store_one_comes_first(self):
        self.assertTrue(self.look(self.stub, self.real)); self.assertEqual(self.first(), self.real.lower())
        before = os.environ["PATH"]; self.assertTrue(setup_ai.find_python()); self.assertEqual(os.environ["PATH"], before)

    def test_not_on_the_path(self):
        self.assertTrue(self.look(self.stub, known=[self.real])); self.assertEqual(self.first(), self.real.lower())
        self.assertTrue(self.look(known=[self.real])); self.assertEqual(self.first(), self.real.lower())

    def test_only_the_store_one(self): self.assertFalse(self.look(self.stub))

    def test_registry(self): self.assertTrue(setup_ai.python_folders())


class PowerShell(unittest.TestCase):
    def test_works_when_started_from_powershell_7(self):
        with mock.patch.dict(setup_ai.os.environ, {"PSModulePath": r"C:\no\such\folder"}):
            ok, text = setup_ai.run("powershell", "-NoProfile", "-Command", "(Get-Command Get-FileHash).Name")
        self.assertTrue(ok, text); self.assertIn("Get-FileHash", text)


unittest.main()
