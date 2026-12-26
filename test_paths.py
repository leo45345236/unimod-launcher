import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import core, paths

try:
    import move_my_data          # only on the author's PC
except ImportError:
    move_my_data = None


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve() / "Jörg Test"; self.d.mkdir()
        p = mock.patch.object(paths, "DATA", self.d / "data"); p.start(); self.addCleanup(p.stop)

    def test_settings_keep_other_keys(self):
        self.assertEqual(paths.settings(), {})
        paths.save_settings(ai="grok"); paths.save_settings(vault="X")
        self.assertEqual(paths.settings(), {"ai": "grok", "vault": "X"})

    def test_broken_settings(self):
        paths.DATA.mkdir()
        for s in ("{oops", "[]", ""):
            (paths.DATA / "settings.json").write_text(s); self.assertEqual(paths.settings(), {})

    def test_place_can_be_chosen(self):
        env = {**os.environ, "UNIMOD_DATA": str(self.d), "PYTHONIOENCODING": "utf-8"}
        out = subprocess.run([sys.executable, "-c", "import paths; print(paths.DATA)"], env=env, capture_output=True,
                             cwd=Path(__file__).parent).stdout.decode("utf-8").strip()
        self.assertEqual(out, str(self.d))

    def test_home_is_only_searched_when_asked(self):
        (self.d / "home/proj").mkdir(parents=True); (self.d / "home/proj/MODLOG.md").write_text("# MODLOG: Hi")
        with mock.patch.object(core, "HOME", self.d / "home"), mock.patch.object(core, "PROJECTS", self.d / "mods"):
            self.assertEqual(core.load_mods(), [])
            paths.save_settings(scan_home=True)
            self.assertEqual([m["title"] for m in core.load_mods()], ["Hi"])

    @unittest.skipUnless(move_my_data, "author's PC only")
    def test_move(self):
        src, dst = self.d / "old", self.d / "new"
        backup = src / "chats/a-1/backup"; backup.mkdir(parents=True)
        info = str(src / "chats/a-1/mod.json")
        (backup / "index.json").write_text(json.dumps({"time": 1, "saved": {info: ["0", [1, 2]], "G:/x": ["1", [1, 2]]},
                                                       "absent": [info], "seen": None}))
        (src / "mods.json").write_text("[]"); (src / "settings.json").write_text('{"ai": "grok"}')
        move_my_data.move(src, dst)
        index = json.loads((dst / "chats/a-1/backup/index.json").read_text("utf-8"))
        new = str(dst / "chats/a-1/mod.json")
        self.assertEqual(set(index["saved"]), {new, "G:/x"}); self.assertEqual(index["absent"], [new])
        self.assertTrue((dst / "mods.json").is_file() and (dst / "settings.json").is_file())
        self.assertTrue((src / "mods.json").is_file() and (backup / "index.json").is_file())
        with self.assertRaises(FileExistsError): move_my_data.move(src, dst)


unittest.main()
