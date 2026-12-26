import json, os, shutil, tempfile, unittest
from pathlib import Path
from unittest import mock
import agent, core, paths, switch


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve(); self.game = self.d / "Spiel ö"; self.game.mkdir()
        self.bin = []
        def recycle(p): self.bin.append(sorted(f.name for f in Path(p).rglob("*") if f.is_file())); shutil.rmtree(p)
        for target, name, value in ((paths, "DATA", self.d / "data"), (switch, "recycle", recycle),
                                    (core, "find_games", lambda: [{"name": "G", "appid": 1, "path": str(self.game)}])):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)
        self.a, self.b = self.make("a"), self.make("b"); self.mods = [self.a, self.b]
        self.loader = self.game / "loader.dll"

    def make(self, name, originals=None):
        folder = self.d / "projects" / name; folder.mkdir(parents=True)
        (folder / "cache.bin").write_text("cache"); (self.game / "loader.dll").write_text("loader")
        (self.game / f"{name}.dll").write_text(f"mod {name}")
        return {"title": name, "folder": str(folder), "games": ["G"], "originals": originals or {}, "play": [], "changes": [],
                "files": [str(self.game / "loader.dll"), str(self.game / f"{name}.dll"), str(folder / "cache.bin")]}

    def files(self): return {p.name: p.read_text() for p in self.game.rglob("*") if p.is_file()}

    def changed(self):
        (self.game / "data.pak").write_text("modded"); backup = self.d / "projects/a/data.bak"; backup.write_text("original")
        self.a["files"].append(str(self.game / "data.pak")); self.a["originals"] = {str(self.game / "data.pak"): str(backup)}

    def test_off_and_on_again(self):
        self.changed(); before = self.files(); stamp = os.stat(self.game / "a.dll").st_mtime_ns
        switch.disable(self.a, self.mods)
        self.assertEqual(self.files(), {"loader.dll": "loader", "b.dll": "mod b", "data.pak": "original"})
        self.assertTrue(switch.is_disabled(self.a)); self.assertEqual(core.status(self.a)[0], "Disabled")
        self.assertTrue((self.d / "projects/a/cache.bin").exists())
        switch.enable(self.a, self.mods)
        self.assertEqual(self.files(), before); self.assertFalse(switch.is_disabled(self.a))
        self.assertEqual(os.stat(self.game / "a.dll").st_mtime_ns, stamp)

    def test_shared_loader_in_any_order(self):
        for first, second in ((self.a, self.b), (self.b, self.a)):
            before = self.files()
            switch.disable(self.a, self.mods); self.assertIn("loader.dll", self.files())
            switch.disable(self.b, self.mods); self.assertEqual(self.files(), {})
            switch.enable(first, self.mods); self.assertIn("loader.dll", self.files())
            switch.enable(second, self.mods); self.assertEqual(self.files(), before)

    def test_deleting_leaves_the_loader_for_a_mod_that_is_off(self):
        switch.disable(self.a, self.mods); switch.disable(self.b, self.mods)
        switch.delete(self.b, self.mods); switch.enable(self.a, [self.a])
        self.assertEqual(self.files(), {"loader.dll": "loader", "a.dll": "mod a"})

    def test_blocked(self):
        self.changed()
        Path(self.a["originals"][str(self.game / "data.pak")]).unlink()
        with self.assertRaisesRegex(switch.Blocked, "data.pak"): switch.disable(self.a, self.mods)
        del self.a["originals"]
        with self.assertRaises(switch.Unknown): switch.disable(self.a, self.mods)
        with self.assertRaises(switch.Unknown): switch.disable({**self.b, "files": []}, self.mods)
        self.assertIn("a.dll", self.files())
        gone = {**self.b, "files": ["Q:/nowhere/x.dll"]}
        with self.assertRaisesRegex(switch.Blocked, "Q:"): switch.disable(gone, [gone])
        whole = {**self.b, "files": [str(self.game)]}
        with self.assertRaises(switch.Blocked): switch.disable(whole, [whole])
        own = {**self.b, "files": [self.b["files"][2]]}
        with self.assertRaisesRegex(switch.Blocked, "own folder"): switch.disable(own, [own])

    def test_locked_file_changes_nothing(self):
        self.changed(); before = self.files(); real = os.remove
        def locked(p):
            if Path(p).name == "a.dll": raise PermissionError("in use")
            real(p)
        with mock.patch.object(switch.os, "remove", locked), self.assertRaisesRegex(switch.Blocked, "a.dll"):
            switch.disable(self.a, [self.a])
        self.assertEqual(self.files(), before); self.assertFalse(switch.is_disabled(self.a))

    def test_crash_at_every_step(self):
        self.changed(); on = self.files()
        class Crash(BaseException): pass
        def crash_at(n, late):
            count = []
            def wrap(real):
                def step(*a, **k):
                    count.append(1)
                    if len(count) == n and not late: raise Crash()
                    result = real(*a, **k)
                    if len(count) == n: raise Crash()
                    return result
                return step
            return wrap
        def run(action, start, end):
            steps = 0
            for late in (False, True):
                for n in range(1, 99):
                    wrap = crash_at(n, late)
                    with mock.patch.object(switch, "put", wrap(switch.put)), mock.patch.object(switch, "write", wrap(switch.write)), \
                         mock.patch.object(switch.os, "remove", wrap(os.remove)), mock.patch.object(switch.shutil, "rmtree", wrap(shutil.rmtree)):
                        try: action(self.a, [self.a]); crashed = False
                        except Crash: crashed = True
                    switch.recover(); off = switch.is_disabled(self.a)
                    self.assertEqual(self.files(), OFF if off else on, (action.__name__, n, late))
                    if off != start: (switch.enable if off else switch.disable)(self.a, [self.a])
                    if not crashed: break
                    steps += 1
            return steps
        switch.disable(self.a, [self.a]); OFF = self.files(); switch.enable(self.a, [self.a])
        self.assertGreater(run(switch.disable, False, True), 10)
        switch.disable(self.a, [self.a])
        self.assertGreater(run(switch.enable, True, False), 6)

    def test_delete_without_the_drive(self):
        gone = {**self.b, "files": ["Q:/nowhere/x.dll"]}
        with self.assertRaisesRegex(switch.Blocked, "Q:"): switch.delete(gone, [gone])

    def test_something_else_is_in_the_way(self):
        self.changed(); switch.disable(self.a, self.mods); (self.game / "a.dll").write_text("other")
        with self.assertRaisesRegex(switch.Blocked, "a.dll"): switch.enable(self.a, self.mods)
        (self.game / "a.dll").unlink(); (self.game / "data.pak").write_text("game update")
        with self.assertRaisesRegex(switch.Blocked, "data.pak"): switch.enable(self.a, self.mods)
        self.assertEqual(self.files()["data.pak"], "game update"); self.assertTrue(switch.is_disabled(self.a))

    def test_new_logs_and_caches_are_no_problem(self):
        for n in ("out.log", "cache/x.dat"):
            p = self.game / n; p.parent.mkdir(exist_ok=True); p.write_text("old"); self.a["files"].append(str(p))
        switch.disable(self.a, self.mods); self.assertNotIn("out.log", self.files())
        (self.game / "out.log").write_text("new"); switch.enable(self.a, self.mods)
        self.assertEqual({k: v for k, v in self.files().items() if k in ("out.log", "x.dat", "a.dll")}, {"out.log": "new", "x.dat": "old", "a.dll": "mod a"})

    def test_shared_loader_folder(self):
        loader = self.game / "Loader"; loader.mkdir(); (loader / "core.dll").write_text("core")
        for m in self.mods: m["files"].append(str(loader))
        switch.disable(self.a, self.mods); self.assertIn("core.dll", self.files())
        switch.disable(self.b, self.mods); self.assertNotIn("core.dll", self.files())
        switch.enable(self.a, self.mods); self.assertIn("core.dll", self.files())

    def test_delete(self):
        switch.delete(self.a, self.mods)
        self.assertEqual(self.files(), {"loader.dll": "loader", "b.dll": "mod b"})
        self.assertIn("a.dll", self.bin[0]); self.assertTrue(Path(self.a["folder"]).is_dir())
        (paths.DATA / "mods.json").write_text(json.dumps(self.mods))
        with mock.patch.object(core, "PROJECTS", self.d / "none"):
            self.assertEqual([m["title"] for m in core.load_mods()], ["b"])
        switch.delete(self.b, self.mods, project=True); self.assertFalse(Path(self.b["folder"]).exists())

    def test_project_folder_with_a_game_in_it_is_never_deleted(self):
        self.a["folder"] = str(self.d)
        with self.assertRaises(switch.Blocked): switch.delete(self.a, self.mods, project=True)
        self.assertIn("a.dll", self.files())

    def test_running_game(self):
        self.assertFalse(switch.game_running(self.a))
        with mock.patch.object(switch, "programs", lambda: [str(self.game / "bin/G.exe").upper()]):
            self.assertTrue(switch.game_running(self.a))
            with self.assertRaisesRegex(switch.Blocked, "running"): switch.disable(self.a, self.mods)

    def test_no_ai_job_while_off(self):
        c = agent.Chat({**self.a, "summary": "", "how": "", "date": ""}); switch.disable(self.a, self.mods)
        with self.assertRaisesRegex(RuntimeError, "Enable"): c.start("x")
        with self.assertRaisesRegex(RuntimeError, "Enable"): c.undo()


unittest.main()
