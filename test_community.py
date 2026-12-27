import hashlib, io, json, os, runpy, shutil, struct, tempfile, time, unittest, zipfile
from pathlib import Path
from unittest import mock
import community, community_view, core, package, paths, review, share, switch, updates
from test_package import INFO, dll, files


def program(machine=0x8664):
    head = bytearray(200); head[:2] = b"MZ"; struct.pack_into("<I", head, 0x3C, 64); head[64:68] = b"PE\0\0"; struct.pack_into("<H", head, 68, machine); return bytes(head)


def loader_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for n, d in (("MelonLoader/", ""), ("MelonLoader/net6/MelonLoader.dll", "loader"), ("MelonLoader/net6/x.dll", "part"), ("version.dll", "proxy")): z.writestr(n, d)
    return out.getvalue()


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name).resolve(); self.game = self.d / "Spiel ö"; self.game.mkdir(); (self.game / "G.exe").write_bytes(program())
        self.web, self.asked, self.loader = {}, [], loader_zip(); address = "https://loader/x64.zip"; self.web[address] = self.loader
        def get(url, most):
            self.asked.append(url)
            if url not in self.web: raise community.Offline("This isn't online (any more).")
            return self.web[url]
        for target, name, value in ((paths, "DATA", self.d / "data"), (core, "PROJECTS", self.d / "mods"), (core, "HOME", self.d), (community, "get", get), (community, "BASE", "https://list/"),
                                    (core, "find_games", lambda: [{"name": "G", "appid": 5, "path": str(self.game)}]), (share, "file_version", lambda p: "0.7.3.0"), (switch, "recycle", shutil.rmtree),
                                    (community, "LOADERS", {**community.LOADERS, "MelonLoader": ("0.7.3", {64: (address, hashlib.sha256(self.loader).hexdigest())})})):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)

    def online(self, version=1, content=b"", pulled=(), **more):
        data = package.build({**INFO, "version": version}, files(**{"game/Mods/Jump.dll": dll(content), **more})); info = package.read(data)[1]
        entry = {**{k: info[k] for k in ("id", "title", "summary", "how", "version", "license", "game", "loader")}, "owner": "anna", "approved": "2027-01-02", "sha256": hashlib.sha256(data).hexdigest(), "files": ["Mods/Jump.dll"], "hints": []}
        self.web["https://list/index.json"] = json.dumps({"format": 1, "mods": [entry], "pulled": list(pulled)}).encode(); self.web[f"https://list/mods/jump/{version}.zip"] = data; return entry

    def inside(self): return {p.relative_to(self.game).as_posix(): p.read_bytes() for p in self.game.rglob("*") if p.is_file() and p.name != "G.exe"}
    def install(self, entry): return community.install(entry, community.download(entry), core.load_mods())
    def update(self, entry): return community.update(entry, community.download(entry), core.load_mods())
    def mod(self): return core.load_mods()[0]
    def own_loader(self):
        for p, d in (("MelonLoader/net6/MelonLoader.dll", b"mine"), ("version.dll", b"mine")): (self.game / p).parent.mkdir(parents=True, exist_ok=True); (self.game / p).write_bytes(d)
    def nothing_left(self): self.assertEqual(core.load_mods(), []); self.assertEqual([p for p in (self.d / "data/disabled").glob("*")] if (self.d / "data/disabled").exists() else [], [])

    def test_list(self):
        entry = self.online(pulled=[{"id": "bad", "version": 3}]); self.assertEqual(community.fetch(), ([entry], {"bad": 3}))
        found = json.loads(self.web["https://list/index.json"]); found["mods"] += [{**entry, "id": "../../x"}, {**entry, "sha256": "0"}, {**entry, "game": 5}, {**entry, "files": [5]}, 5, None]
        self.web["https://list/index.json"] = json.dumps(found).encode(); self.assertEqual(len(community.fetch()[0]), 1)
        for text in (b"", b"[]", b"{}", b'{"format": 2}', b'{"format": 1, "mods": 5, "pulled": []}', b'{"format": 1, "mods": [], "pulled": [5]}'):
            self.web["https://list/index.json"] = text; self.assertRaises(community.Offline, community.fetch)

    def test_picture(self):
        import picture; from PIL import Image
        Image.new("RGB", (64, 36), "red").save(self.d / "a.png"); jpg = picture.prepare(self.d / "a.png"); sha = hashlib.sha256(jpg).hexdigest(); entry = {**self.online(**{package.PICTURE: jpg}), "picture": sha}
        self.assertRaises(community.Offline, community.picture_of, entry); url = "https://list/mods/jump/1.jpg"; self.web[url] = b"other"; self.assertIsNone(community.picture_of(entry)); self.web[url] = jpg; self.assertEqual(community.picture_of(entry).size, (64, 36))
        n = len(self.asked); self.assertIsNotNone(community.picture_of(entry)); self.assertEqual(len(self.asked), n)            # kept
        for bad in (None, 5, "../../x", "a" * 63): self.assertIsNone(community.picture_of({**entry, "picture": bad}))
        self.install(entry); self.assertNotIn("picture.jpg", {Path(p).name for p in self.inside()})

    def test_wrong_file(self):
        entry = self.online(); self.web["https://list/mods/jump/1.zip"] += b"x"; self.assertRaises(package.Bad, community.download, entry)
        entry = self.online(); other = self.online(2); self.web["https://list/mods/jump/1.zip"] = self.web["https://list/mods/jump/2.zip"]; self.assertRaises(package.Bad, community.download, {**entry, "sha256": other["sha256"]})

    def test_install_with_loader(self):
        self.install(self.online()); self.assertEqual(set(self.inside()), {"Mods/Jump.dll", "MelonLoader/net6/MelonLoader.dll", "MelonLoader/net6/x.dll", "version.dll"})
        m = self.mod(); self.assertEqual((core.status(m)[0], m["community"]["owner"], m["target"]), ("Installed", "anna", "G")); self.assertTrue((core.expand(m["folder"]) / "source/Jump.cs").is_file())
        switch.disable(m, core.load_mods()); self.assertEqual(self.inside(), {}); switch.enable(m, core.load_mods()); self.assertEqual(len(self.inside()), 4)
        with self.assertRaises(switch.Blocked): self.install(self.online())
        switch.delete(m, core.load_mods()); self.assertEqual(self.inside(), {}); self.assertEqual(core.load_mods(), [])
        self.install(self.online()); self.assertEqual(len(self.inside()), 4); self.assertEqual(len(core.load_mods()), 1)        # and back again after deleting
        with mock.patch("switch.recycle", lambda p: switch.shutil.rmtree(p)): switch.delete(self.mod(), core.load_mods(), project=True)
        self.assertEqual(core.load_mods(), []); self.install(self.online()); self.assertEqual(len(core.load_mods()), 1)            # also when its folder went too

    def test_loader_that_was_there(self):
        self.own_loader(); self.install(self.online()); self.assertNotIn("https://loader/x64.zip", self.asked); self.assertEqual(self.inside()["version.dll"], b"mine")
        switch.disable(self.mod(), core.load_mods()); self.assertEqual(set(self.inside()), {"MelonLoader/net6/MelonLoader.dll", "version.dll"}); switch.enable(self.mod(), core.load_mods()); self.assertEqual(len(self.inside()), 3)

    def test_other_mod_that_brought_the_loader(self):
        self.own_loader(); mine = self.d / "mods/mine"; mine.mkdir(parents=True); (self.game / "Mods").mkdir(); (self.game / "Mods/Mine.dll").write_bytes(b"m")
        (mine / "modapp.json").write_text(json.dumps({"title": "Mine", "games": ["G"], "originals": {}, "files": [str(self.game / x) for x in ("MelonLoader", "version.dll", "Mods/Mine.dll")]}))
        self.install(self.online()); get = lambda title: next(m for m in core.load_mods() if m["title"] == title)
        switch.disable(get("Mine"), core.load_mods()); self.assertEqual(set(self.inside()), {"MelonLoader/net6/MelonLoader.dll", "version.dll", "Mods/Jump.dll"})     # still needed
        switch.disable(get("Jump"), core.load_mods()); switch.enable(get("Mine"), core.load_mods()); switch.disable(get("Mine"), core.load_mods()); self.assertEqual(self.inside(), {})
        switch.enable(get("Jump"), core.load_mods()); self.assertEqual(set(self.inside()), {"MelonLoader/net6/MelonLoader.dll", "version.dll", "Mods/Jump.dll"})       # brings it back

    def test_never_over_other_files(self):
        (self.game / "Mods").mkdir(); (self.game / "Mods/Jump.dll").write_bytes(b"other"); before = self.inside()
        with self.assertRaises(switch.Blocked) as e: self.install(self.online())
        self.assertIn("Jump.dll is already in the game", str(e.exception)); self.assertEqual(self.inside(), before); self.nothing_left()
        (self.game / "Mods/Jump.dll").unlink(); (self.game / "version.dll").write_bytes(b"other"); self.assertRaises(switch.Blocked, self.install, self.online()); self.assertEqual(self.inside(), {"version.dll": b"other"}); self.nothing_left()

    def test_failure_halfway(self):
        entry, real = self.online(), switch.put
        def put(src, dst):
            if str(dst).endswith("version.dll"): raise PermissionError("locked")
            real(src, dst)
        with mock.patch.object(switch, "put", put): self.assertRaises(switch.Blocked, self.install, entry)
        self.assertEqual(self.inside(), {}); self.nothing_left()

    def test_when_it_cannot_work(self):
        entry = self.online()
        def no(text, e=entry):
            with self.assertRaises(switch.Blocked) as x: self.install(e)
            self.assertIn(text, str(x.exception)); self.nothing_left()
        with mock.patch.object(core, "find_games", lambda: []): no("isn't installed")
        with mock.patch.object(switch, "programs", lambda: [str(self.game / "G.exe")]): no("running")
        with mock.patch.object(community, "LOADERS", {**community.LOADERS, "MelonLoader": ("0.6.1", {})}): no("can only add version 0.6.1")
        self.web["https://loader/x64.zip"] = b"evil"; no("not the known file"); (self.game / "G.exe").write_bytes(b"MZ"); no("can't tell which mod loader")
        (self.game / "BepInEx/core").mkdir(parents=True); (self.game / "BepInEx/core/BepInEx.dll").write_bytes(b"x"); no("already has BepInEx")
        self.assertEqual(set(self.inside()), {"BepInEx/core/BepInEx.dll"})

    def test_old_loader_is_mentioned(self):
        self.own_loader()
        with mock.patch.object(share, "file_version", lambda p: "0.6.0.0"): self.assertIn("older version 0.6.0.0", community.plan(self.online())["note"])

    def test_update(self):
        self.install(self.online()); self.assertRaises(switch.Blocked, self.update, self.online(1))
        self.update(self.online(2, b"new", **{"game/Mods/extra.txt": b"hi"})); self.assertEqual(self.inside()["Mods/Jump.dll"], dll(b"new")); self.assertEqual(len(self.inside()), 5)
        m = self.mod(); self.assertEqual((m["community"]["version"], core.status(m)[0]), (2, "Installed")); self.assertTrue((core.expand(m["folder"]) / "source-version-1/Jump.cs").is_file())
        self.update(self.online(3, b"3")); self.assertNotIn("Mods/extra.txt", self.inside()); switch.disable(self.mod(), core.load_mods()); self.assertEqual(self.inside(), {})
        self.update(self.online(4, b"4")); self.assertEqual(self.inside(), {}); self.assertTrue(switch.is_disabled(self.mod())); switch.enable(self.mod(), core.load_mods()); self.assertEqual(self.inside()["Mods/Jump.dll"], dll(b"4"))

    def test_update_that_fails(self):
        self.install(self.online()); before = self.inside(); (self.game / "Mods/extra.txt").write_bytes(b"someone else's")
        with self.assertRaises(switch.Blocked) as e: self.update(self.online(2, b"new", **{"game/Mods/extra.txt": b"hi"}))
        self.assertIn("still have the old version", str(e.exception)); self.assertEqual(self.inside(), {**before, "Mods/extra.txt": b"someone else's"})
        m = self.mod(); self.assertEqual((m["community"]["version"], core.status(m)[0]), (1, "Installed")); self.assertTrue((core.expand(m["folder"]) / "source/Jump.cs").is_file())

    def test_pulled(self):
        self.online(pulled=[{"id": "a", "version": 3, "by_author": True}, {"id": "b", "version": 2, "by_author": False}]); self.assertEqual(community.fetch()[1], {"b": 2})
        self.install(self.online()); self.assertEqual(len(community.pulled_mods(core.load_mods(), {"jump": 1})), 1); self.assertEqual(community.pulled_mods(core.load_mods(), {"jump": 0, "x": 9}), [])

    def test_tab(self):
        paths.save_settings(tutorial_done=True, upload_asked=True, check_updates=False); entry = self.online(); app = runpy.run_path("app.pyw", run_name="test")["App"](); app.geometry("+-4000+0"); app.attributes("-alpha", 0); self.addCleanup(app.destroy)
        def turn(s=.7):
            end = time.time() + s
            while time.time() < end: app.update(); time.sleep(.02)
        def until(true):
            end = time.time() + 20
            while not true() and time.time() < end: turn(.05)
            turn(.3)
        def texts(w): return [c.cget("text") for c in w.winfo_children() if hasattr(c, "cget") and "text" in getattr(c, "_text", "x" ) + "text" and isinstance(c, (community_view.ctk.CTkLabel, community_view.ctk.CTkButton))] + [t for c in w.winfo_children() for t in texts(c)]
        turn(); self.assertEqual(self.asked, [])                                    # nothing is loaded before someone looks
        page = app.community; page.first(); turn(); self.assertIn("Install", texts(page.list)); self.assertIn("Jump", texts(page.list))
        page.find.insert(0, "nothing like it"); page.show(); self.assertIn("No mods match.", texts(page.list)); page.find.delete(0, "end")
        with mock.patch.object(community_view.InstallWindow, "lift", lambda w, *a: w.attributes("-alpha", 0)), mock.patch.object(review.Review, "run", return_value=("PROBLEM", "Sends data.", "Claude")):
            w = community_view.InstallWindow(page, entry); w.attributes("-alpha", 0); self.assertEqual(w.go.cget("state"), "disabled"); turn()
            shown = w.box.get("1.0", "end"); self.assertIn("Mods/Jump.dll", shown); self.assertIn("gets version 0.7.3", shown); self.assertEqual(self.inside(), {})
            w.check(); turn(); self.assertIn("Better don't install it", w.box.get("1.0", "end")); w.install(); until(lambda: not app.switching)
        self.assertIn("Mods/Jump.dll", self.inside()); self.assertIn("✓  In your library", texts(page.list)); m = self.mod(); key = app.chat(m)[0]; box = community_view.ctk.CTkFrame(app); menu = lambda label="Installed": {t: works for t, _, works in app.more(m, key, label, box)}; self.assertFalse(app.switching)
        self.assertNotIn("Share", menu()); self.assertEqual({t: menu()[t] for t in ("Fix", "What changed", "Open the folder", "Delete")}, dict.fromkeys(("Fix", "What changed", "Open the folder", "Delete"), True)); self.assertFalse(menu("Disabled")["Fix"]); app.switching[key] = "x"; self.assertFalse(menu()["Delete"]); app.switching.clear()
        del m["community"]; self.assertIn("Share", menu()); shown = texts(app.list); [self.assertIn(t, shown) for t in ("Play", "Change", "Disable", "⋯")]; self.assertNotIn("Delete", shown)
        self.online(2, pulled=[{"id": "jump", "version": 1}])
        with mock.patch("tkinter.messagebox.askyesno", return_value=True) as ask: page.load(); until(lambda: ask.called and not app.switching); page.load(); until(lambda: not page.loading)
        ask.assert_called_once(); self.assertEqual(self.inside(), {}); self.assertIn("Update to version 2", texts(page.list))
        del self.web["https://list/index.json"]; page.load(); turn(); self.assertIn("This isn't online (any more).", texts(page.list))


if __name__ == "__main__":
    unittest.main()
