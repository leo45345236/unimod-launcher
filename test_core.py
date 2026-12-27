import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import core, paths

G = [{"name": "Teardown", "appid": 1167630, "path": "G:/x"}, {"name": "Minecraft", "appid": None, "path": "C:/y"}]

class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.d = Path(self.t.name)
    def tearDown(self): self.t.cleanup()

    def test_project_roundtrip_with_odd_text(self):
        text = 'add "big" {bombs} & calc; ü 💣\nsecond line'
        with mock.patch.object(core, "PROJECTS", self.d):
            a = core.new_project(G, text, self.d); b = core.new_project(G, text, self.d)
            self.assertNotEqual(a, b)
            self.assertIn(text, (a / "REQUEST.md").read_text("utf-8"))
            mine = [m for m in core.load_mods() if m["folder"] == str(a)]
            self.assertEqual(len(mine), 1)
            self.assertEqual(core.status(mine[0])[0], "Not finished yet")

    def test_folder_that_windows_blocks(self):
        """Programs started by an installer may not follow folders that point somewhere else (WinError 448)."""
        for n in ("mods/a", "mods/c", "elsewhere"): (self.d / n).mkdir(parents=True); (self.d / n / "MODLOG.md").write_text("# " + n[-1])
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.d / "mods/b"), str(self.d / "elsewhere")], check=True, capture_output=True)
        code = ("import ctypes, sys; from pathlib import Path; import core, paths; flags = ctypes.c_uint32(1); d = Path(sys.argv[1])\n"
                "paths.DATA, core.PROJECTS = d / 'data', d / 'mods'; before = len(core.load_mods())\n"
                "assert ctypes.windll.kernel32.SetProcessMitigationPolicy(16, ctypes.byref(flags), 4)\n"
                "try: (d / 'mods/b/MODLOG.md').is_file(); print('no rule')\n"
                "except OSError: print(before, len(core.load_mods()))")
        out = subprocess.run([sys.executable, "-c", code, str(self.d)], cwd=Path(core.__file__).parent, capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), "3 2", out.stderr)

    def test_broken_manifest_does_not_crash(self):
        for i, s in enumerate(["{oops", "[]", '{"title":null,"files":"x","play":null}']):
            (self.d / str(i)).mkdir(); (self.d / str(i) / "modapp.json").write_text(s)
        with mock.patch.object(core, "PROJECTS", self.d):
            for m in core.load_mods(): core.status(m)

    def test_status(self):
        f = self.d / "a"; f.write_text("x")
        s = lambda *x: core.status({"files": list(map(str, x))})[0]
        self.assertEqual([s(f), s(f, self.d / "no"), s(self.d / "no"), s()],
                         ["Installed", "Partly missing", "Not installed", "Unknown"])

    def test_play(self):
        with mock.patch("os.startfile", create=True) as sf:
            core.play({"steam": 5}); sf.assert_called_once_with("steam://rungameid/5")
        with self.assertRaises(FileNotFoundError): core.play({"exe": str(self.d / "no.exe")})

    def test_steam_dir(self):
        with mock.patch.object(core.winreg, "OpenKey", side_effect=OSError):
            self.assertEqual(core.steam_dir(), core.STEAM)
        with mock.patch.object(core.winreg, "OpenKey"), mock.patch.object(core.winreg, "QueryValueEx", return_value=(str(self.d), 1)):
            self.assertEqual(core.steam_dir(), self.d)

    def test_added_game(self):
        exe = self.d / "Über Game/game.exe"; exe.parent.mkdir(); exe.write_text("x")
        with mock.patch.object(paths, "DATA", self.d / "data"), mock.patch.object(core, "HOME", self.d):
            core.add_game(exe); core.add_game(exe)
            found = core.find_games(self.d / "no steam")
            self.assertEqual([(g["name"], g["appid"], g["exe"]) for g in found], [("game", None, str(exe))])
            a = json.loads((core.new_project(found, "x", self.d / "mods") / "modapp.json").read_text("utf-8"))
            self.assertEqual(a["play"], [{"label": "Play", "exe": str(exe)}])
            with self.assertRaises(FileNotFoundError): core.add_game(self.d / "no.exe")
            exe.unlink(); self.assertEqual(core.find_games(self.d / "no steam"), [])

    def test_the_modded_game_is_the_one_that_starts(self):
        games = [{"name": "Bodycam", "appid": 1, "path": "G:/b"}, {"name": "GTA", "appid": 2, "path": "G:/g"}]
        folder = core.new_project(games, "x", self.d, target=1)
        a = json.loads((folder / "modapp.json").read_text("utf-8"))
        self.assertEqual((a["appid"], a["target"], a["play"]), (2, "GTA", [{"label": "Play", "steam": 2}]))
        self.assertIn("Change this game: GTA", (folder / "REQUEST.md").read_text("utf-8"))
        self.assertIn("even if they were already there for another mod", (folder / "REQUEST.md").read_text("utf-8"))

unittest.main()
