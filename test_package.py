import io, json, struct, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock
import core, package, paths, share

INFO = {"id": "jump", "title": "Jump", "summary": "Jump higher.", "how": "", "version": 1, "license": "MIT",
        "game": {"name": "G", "appid": 5}, "loader": {"name": "MelonLoader", "version": "0.7.3.0"}}


def dll(extra=b"", net=True):
    """The smallest file that looks like a .NET DLL."""
    head = bytearray(400); head[:2] = b"MZ"; struct.pack_into("<I", head, 0x3C, 64); head[64:68] = b"PE\0\0"
    struct.pack_into("<H", head, 88, 0x10B); struct.pack_into("<II", head, 88 + 96 + 112, 8192 if net else 0, 72 if net else 0)
    return bytes(head) + extra


def files(**more): return {"game/Mods/Jump.dll": dll(), "source/Jump.cs": b"class Jump {}", **more}


def raw(entries, info=None):
    """A zip made by hand, for things that build() would never do."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in ([("mod.json", json.dumps(info))] if info is not None else []) + entries: z.writestr(name, data)
    return out.getvalue()


class Package(unittest.TestCase):
    def bad(self, data, text, names=()):
        with self.assertRaises(package.Bad) as e: package.check(data, names)
        self.assertIn(text, str(e.exception))

    def with_file(self, path, data=b"x"): return package.build(INFO, files(**{path: data}))

    def test_good(self):
        data = package.build(INFO, files())
        got, info, hints = package.check(data, ["muster"])
        self.assertEqual((got, info["title"], hints), (files(), "Jump", [])); self.assertEqual(data, package.build(INFO, files()))

    def test_places(self):
        for path in ("game/Jump.dll", "game/version.dll", "game/G_Data/x.dll", "game/BepInEx/plugins/x.dll", "game/UserData/x.cfg"):
            self.bad(self.with_file(path, dll()), "outside the folders")
        self.bad(self.with_file("other/x.txt"), "doesn't belong")
        for path in ("game/Mods/../../x.dll", "game/Mods/./x.dll", "/game/Mods/x.dll", "game/Mods//x.dll", "game\\Mods\\x.dll", "game/Mods/a:b.txt",
                     "game/Mods/con.txt", "game/Mods/x.txt.", "game/Mods/ x.txt", "game/Mods/.hidden.txt", "game/Mods/x\u202etxt.dll", "game/Mods/" + "a" * 200 + ".txt"):
            with self.subTest(path), self.assertRaises(package.Bad): package.check(package.build(INFO, files(**{path: b"x"})))

    def test_kinds(self):
        for name in ("a.exe", "a.bat", "a.ps1", "a.zip", "a.dll.exe", "noending"): self.bad(self.with_file("game/Mods/" + name), "can't be shared")
        self.bad(self.with_file("source/x.dll"), "can't be in the source")
        self.bad(self.with_file("source/CLAUDE.md"), "orders"); self.bad(self.with_file("source/a/agents.MD"), "orders")

    def test_contents(self):
        self.bad(self.with_file("game/Mods/a.txt", b"MZ rest"), "program or archive"); self.bad(self.with_file("game/Mods/a.png", b"hello"), "not what its name")
        self.bad(self.with_file("game/Mods/a.cfg", b"\xff\xfe\0"), "plain text"); self.bad(self.with_file("game/Mods/n.dll", dll(net=False)), "not a normal .NET")
        self.bad(self.with_file("game/Mods/n.dll", b""), "not a normal .NET")
        for name in ("Assembly-CSharp", "UnityEngine.CoreModule", "MelonLoader", "0Harmony", "GameAssembly", "Il2Cppmscorlib"):
            self.bad(self.with_file(f"game/Mods/{name}.dll", dll()), "belongs to the game")

    def test_more_private_things(self):
        f = lambda t, **k: package.private(t if isinstance(t, bytes) else t.encode(), **k)
        for t, say in (("mail me: max.muster@web.de!", "e-mail"), (r'"S:\\private\\My stuff\\mod"', "folder"), (r"D:\Übung\Mod\obj", "folder"), ("E:/Projects/Mod/x.cs", "folder"), (r"C:\Users\max", "folder"), ("id 76561198000000001", "Steam"), ("AIza" + "b" * 35, "key"), ("http://max:geheim1@host.de/x", "key")):
            for data in (t.encode(), t.encode("utf-16-le")):
                if "Ü" in t and data == t.encode("utf-16-le"): continue
                with self.subTest(t): self.assertTrue(any(say in x for x in f(data)), f(data))
        for t in (r"C:\Program Files (x86)\Steam\steamapps\common\G", r"G:\SteamLibrary\steamapps\common\G", r"C:\Windows\System32\x.dll", "https://github.com/a/b/c", "a@b", "x@users.noreply.github.com", "1/2/2026 at 10:30/45/50", "me@example.com", r"C:\path", "var a = b ? c:d/e/f;"):
            with self.subTest(t): self.assertEqual(f(t), [])
        self.assertEqual(f("a.b@web.de", licence=True), []); self.assertEqual(f("a.b@web.de", words=False), [])
        self.bad(self.with_file("source/a.cs", b"// max@web.de"), "e-mail"); self.bad(self.with_file("game/Mods/b.dll", dll("max@web.de".encode("utf-16-le"))), "e-mail"); package.check(self.with_file("game/Mods/LICENSE-x.txt", b"(c) max@web.de"))

    def test_hidden_notes_in_pictures(self):
        from PIL import Image, PngImagePlugin
        pic = Image.effect_noise((40, 30), 90).convert("RGB"); notes = PngImagePlugin.PngInfo(); notes.add_text("Author", "Max Muster"); exif = Image.Exif(); exif[271] = "Max Phone"; exif[0x8825] = {1: "N", 2: (52.0, 31.0, 0.0)}
        for kind, extra in (("png", {"pnginfo": notes, "exif": exif}), ("jpeg", {"exif": exif, "comment": b"Max Muster"})):
            out = io.BytesIO(); pic.save(out, kind, **extra); data = out.getvalue(); clean = package.without_notes(data); self.assertIn(b"Max", data); self.assertNotIn(b"Max", clean)
            a, b = Image.open(io.BytesIO(data)), Image.open(io.BytesIO(clean)); self.assertEqual(a.convert("RGB").tobytes(), b.convert("RGB").tobytes()); self.assertFalse(dict(b.getexif())); self.assertEqual(package.without_notes(clean), clean)
            self.bad(self.with_file("game/Mods/a." + kind, data), "hidden notes"); package.check(self.with_file("game/Mods/a." + kind, clean)); self.bad(self.with_file("game/Mods/a." + kind, clean[:60]), "damaged"); self.bad(self.with_file("game/Mods/a." + kind, clean + b"more"), "hidden notes")

    def test_picture(self):
        import picture; from PIL import Image
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); exif = Image.Exif(); exif[271] = "Max Phone"; exif[274] = 6; Image.effect_noise((3000, 2000), 80).convert("RGB").save(t / "a.jpg", exif=exif, comment=b"Max")
            data = picture.prepare(t / "a.jpg"); self.assertNotIn(b"Max", data); self.assertLess(len(data), 300_000); self.assertEqual(package.jpg_size(data), picture.read(data).size); self.assertEqual(max(package.jpg_size(data)), 1280); self.assertGreater(package.jpg_size(data)[1], package.jpg_size(data)[0])      # turned upright
            Image.new("RGBA", (50, 40), (255, 0, 0, 0)).save(t / "b.png"); clear = picture.prepare(t / "b.png"); self.assertLess(max(picture.read(clear).getpixel((5, 5))), 60)
            (t / "c.png").write_bytes(b"no picture"); self.assertRaises(picture.Unusable, picture.prepare, t / "c.png"); self.assertRaises(picture.Unusable, picture.prepare, t / "gone.png")
            package.check(self.with_file("picture.jpg", data)); self.bad(self.with_file("sub/picture.jpg", data), "doesn't belong"); self.bad(self.with_file("picture.jpg", b"\xff\xd8" + b"x" * 400_000), "damaged")
            Image.new("RGB", (5000, 20)).save(t / "d.jpg"); self.bad(self.with_file("picture.jpg", (t / "d.jpg").read_bytes()), "large or damaged"); self.assertIsNone(picture.read(b"")); self.assertIsNone(picture.read((t / "d.jpg").read_bytes()))
        self.assertEqual(picture.fit(Image.new("RGB", (1000, 100)), (200, 200)), (200, 20))

    def test_nothing_hidden_in_the_zip(self):
        data = package.build(INFO, files()); package.check(data)
        self.bad(b"x" + data, "hidden"); out = io.BytesIO(data)
        with zipfile.ZipFile(out, "a") as z: z.comment = b"Max"
        self.bad(out.getvalue(), "hidden")

    def test_names(self):
        self.assertIsInstance(share.full_name(), str)
        share.names.cache_clear(); self.addCleanup(share.names.cache_clear); (self.home / ".gitconfig").write_text("[user]\n\tname = Max Muster\n\temail = max@web.de\n")
        with mock.patch.object(core, "HOME", self.home), mock.patch.object(share, "full_name", return_value="Max M. Muster"), mock.patch.dict("os.environ", {"USERNAME": "user", "COMPUTERNAME": "DESKTOP-ABC1"}):
            got = share.names(); self.assertEqual(got[1:], ["DESKTOP-ABC1", "Max M. Muster", "Max Muster", "max@web.de"]); self.assertTrue(package.private(b"by max muster.", got))

    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.home = Path(t.name)

    def test_private(self):
        for text in (rb"C:\Users\anna\mods\a.pdb", "C:\\Users\\änna\\x".encode(), "C:\\Users\\anna\\x".encode("utf-16-le"), b"/home/anna/x", rb"C:\\Users\\anna\\x"):
            self.bad(self.with_file("game/Mods/b.dll", dll(text)), "folder of a Windows user")
            self.bad(self.with_file("game/Mods/b.dll", dll(b"!" + text)), "folder of a Windows user")
        self.bad(self.with_file("game/Mods/b.dll", dll("by MusTer.".encode("utf-16-le"))), "your name", ["muster"])
        package.check(self.with_file("game/Mods/b.dll", dll(b"musterin")), ["muster"])
        self.bad(self.with_file("source/k.txt", b"ghp_" + b"a1" * 18), "password or key")
        self.bad(self.with_file("source/k.txt", b"https://discord.com/api/webhooks/123/abc"), "password or key")
        self.bad(package.build({**INFO, "summary": "see C:\\Users\\anna\\x"}, files()), "mod.json contains")

    def test_info(self):
        for change in ({"title": ""}, {"title": "a" * 61}, {"title": 5}, {"title": "a\u202eb"}, {"id": "../x"}, {"id": "a-"}, {"version": 0}, {"version": True}, {"version": 1.0},
                       {"game": {"name": "G", "appid": "5"}}, {"game": None}, {"loader": {"name": "Evil", "version": "1.0"}}, {"loader": {"name": "BepInEx", "version": "1;x"}}, {"loader": []}):
            with self.subTest(change): self.bad(package.build({**INFO, **change}, files()), "mod.json")
        for text in ("[]", "5", "{", "[" * 100000): self.bad(raw([("mod.json", text)]), "mod.json")

    def test_must_have_source(self):
        self.bad(package.build(INFO, {"game/Mods/Jump.dll": dll()}), "source code is missing"); self.bad(package.build(INFO, {"source/a.cs": b""}), "no mod")

    def test_list_must_match(self):
        good = package.build(INFO, files()); info = json.loads(zipfile.ZipFile(io.BytesIO(good)).read("mod.json"))
        self.bad(raw([(p, d) for p, d in files().items()] + [("game/Mods/extra.txt", "x")], info), "doesn't match")
        self.bad(raw([("game/Mods/Jump.dll", dll(b"other")), ("source/Jump.cs", files()["source/Jump.cs"])], info), "doesn't match")
        for wrong in (None, 5, [5], [{"path": "a"}], [{"path": 5}], [{"path": "a", "size": "1", "sha256": 2}]): self.bad(raw(list(files().items()), {**info, "files": wrong}), "doesn't match")

    def test_zip_tricks(self):
        self.bad(b"nonsense", "not a working zip"); self.bad(b"", "not a working zip"); self.bad(package.build(INFO, files())[:-40], "not a working zip")
        self.bad(raw([("game/Mods/a.txt", "1"), ("game/Mods/A.txt", "2")]), "twice"); self.bad(raw([("game/", "")]), "folders, links")
        link = zipfile.ZipInfo("game/Mods/a.txt"); link.create_system = 3; link.external_attr = 0o120777 << 16; self.bad(raw([(link, "C:/")]), "folders, links")
        with mock.patch.object(package, "MAX_UNPACKED", 1000): self.bad(raw([("game/Mods/a.txt", "a" * 100000)]), "when unpacked")
        self.bad(raw([(f"game/Mods/{i}.txt", "") for i in range(401)]), "More than 400")
        with mock.patch.object(package, "MAX_ZIP", 10): self.bad(package.build(INFO, files()), "25 MB")

    def test_hints(self):
        said = package.check(self.with_file("game/Mods/b.dll", dll(b"\0Process\0Start\0HttpClient\0")))[2]
        self.assertEqual(sorted(said), ["can start other programs", "can use the internet"])


class Share(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name).resolve(); self.game = self.d / "G"; self.folder = self.d / "project"
        for target, name, value in ((paths, "DATA", self.d / "data"), (core, "find_games", lambda: [{"name": "G", "appid": 5, "path": str(self.game)}]),
                                    (share, "names", lambda: ["muster"]), (share, "file_version", lambda p: "0.7.3.0")):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)
        for path, data in {"MelonLoader/net6/MelonLoader.dll": b"loader", "MelonLoader/Latest.log": b"log", "version.dll": b"proxy", "Mods/Jump.dll": dll(), "Mods/Jump.pdb": rb"C:\Users\muster\x"}.items(): self.put(self.game / path, data)
        for path, data in {"mod/Jump.cs": b"class Jump {}", "mod/obj/Gen.cs": rb"C:\Users\muster\x", "MODLOG.md": rb"C:\Users\muster\x", "backups/Old.cs": b"old"}.items(): self.put(self.folder / path, data)
        self.mod = {"title": "Jump!", "summary": "Jump higher.", "how": "", "folder": str(self.folder), "games": ["G"], "originals": {}, "files": [str(self.game / x) for x in ("MelonLoader", "version.dll", "Mods/Jump.dll", "Mods/Jump.pdb")]}

    def put(self, p, data): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)

    def fails(self, kind, text):
        with self.assertRaises(kind) as e: share.pack(self.mod, "MIT")
        self.assertIn(text, str(e.exception)); return e.exception

    def test_only_the_mod(self):
        got, info, _ = package.check(share.pack(self.mod, "MIT", 3))
        self.assertEqual(sorted(got), ["game/Mods/Jump.dll", "source/mod/Jump.cs"]); self.assertEqual((info["id"], info["version"], info["loader"]["name"]), ("jump", 3, "MelonLoader"))

    def test_name_is_found_and_fixable(self):
        self.put(self.game / "Mods/Jump.dll", dll(rb"C:\Users\muster\mods\Jump.pdb")); self.assertIn("PathMap", self.fails(share.Fixable, "folder of a Windows user").job)
        self.put(self.game / "Mods/Jump.dll", dll()); self.mod["summary"] = "made by muster"; self.fails(share.Fixable, "mod.json contains your name")

    def test_key_is_never_sent_to_the_ai(self):
        self.put(self.folder / "mod/Key.cs", b"ghp_" + b"a1" * 18); self.assertNotIsInstance(self.fails(package.Bad, "password or key"), share.Fixable)

    def test_stops(self):
        self.mod["taken"] = ["Casino Game"]; self.fails(package.Bad, "content from Casino Game"); self.mod["taken"] = []
        self.mod["originals"] = {"a": "b"}; self.fails(package.Bad, "own files"); del self.mod["originals"]; self.fails(share.Fixable, "which files"); self.mod["originals"] = {}
        self.put(self.folder / "cache/map.bin", b"x"); self.mod["files"].append(str(self.folder / "cache/map.bin")); self.assertIn("map.bin", self.fails(share.Fixable, "only in your project").job); self.mod["files"].pop()
        self.put(self.d / "else.txt", b"x"); self.mod["files"].append(str(self.d / "else.txt")); self.fails(package.Bad, "outside the game"); self.mod["files"].pop()
        self.mod["state"] = "working"; self.fails(package.Bad, "finished"); self.mod["state"] = "done"
        (self.game / "MelonLoader/net6/MelonLoader.dll").unlink(); self.fails(package.Bad, "BepInEx or MelonLoader")

    def test_real_version(self):
        self.assertRegex(share.__dict__["file_version"]("") or "", ".*")
        mock.patch.stopall()
        import os
        self.assertRegex(share.file_version(Path(os.environ["SystemRoot"]) / "System32/kernel32.dll") or "", r"^\d+\.\d+\.\d+\.\d+$")


class SameRules(unittest.TestCase):
    def test_our_own_code_names_nobody(self):
        """The code is public too, so the name of the PC it is written on must not be in it."""
        here, names = Path(package.__file__).parent, share.names()
        for f in [p for kind in ("*.py", "*.pyw", "*.md", "*.iss", "guide/*.*") for p in here.glob(kind)]:
            if f.name != "move_my_data.py":         # stays on this PC
                self.assertNotIn("your name, or the name of your PC", package.private(f.read_bytes(), names), f.name)

    @unittest.skipUnless((Path.home() / "unimod-mods/package.py").is_file(), "only on the PC where the mods page is made")
    def test_the_page_uses_the_same_checks(self):
        self.assertEqual((Path.home() / "unimod-mods/package.py").read_text("utf-8"), Path(package.__file__).read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
