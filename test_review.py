import queue, runpy, tempfile, time, unittest
from pathlib import Path
from unittest import mock
import agent, core, github, github_view, package, version, paths, review, share, share_window
from test_package import INFO, dll, files


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name)
        for target, name, value in ((paths, "DATA", self.d / "data"), (core, "PROJECTS", self.d / "mods"), (core, "find_games", lambda: [])):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)
        self.data = package.build(INFO, files(**{"game/Mods/Jump.dll": dll(b"\0HttpClient\0" + "secret url".encode("utf-16-le"))}))

    def test_answer(self):
        self.assertEqual(review.answer("I will read it.\nVERDICT: OK\nIt jumps."), ("OK", "It jumps.")); self.assertEqual(review.answer("**VERDICT: PROBLEM**\nBad.")[0], "PROBLEM")
        for text in ("", "All good", "VERDICT: OK", "VERDICT: OK\nx\nVERDICT: PROBLEM\ny", "VERDICT: OK and PROBLEM\nx"): self.assertEqual(review.answer(text)[0], "UNSURE", text)

    def test_copy_has_no_program(self):
        out = self.d / "x"; out.mkdir(); review.lay_out(self.data, out)
        self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()), ["dll/Mods/Jump.dll.txt", "mod.json", "source/Jump.cs"])
        text = (out / "dll/Mods/Jump.dll.txt").read_text("utf-8"); self.assertIn("HttpClient", text); self.assertIn("secret url", text)

    def test_picture_is_only_shown_for_sharing(self):
        import picture; from PIL import Image
        Image.new("RGB", (64, 36), "red").save(self.d / "a.png"); data = package.build(INFO, files(**{package.PICTURE: picture.prepare(self.d / "a.png")}))
        for wanted in (True, False): out = self.d / str(wanted); out.mkdir(); review.lay_out(data, out, wanted); self.assertEqual((out / "picture.jpg").is_file(), wanted)

    def test_only_reading_tools(self):
        for ai in core.AIS:
            cmd = " ".join(review.command(ai, "p")); self.assertIn("--tools", cmd); self.assertIn("dontAsk", cmd)
            for word in ("Bash", "Write", "Edit", "bypass", "auto", "add-dir"): self.assertNotIn(word, cmd)

    def test_run_cleans_up(self):
        proc = mock.Mock(returncode=0); proc.communicate.return_value = (b"VERDICT: OK\nJumps.", b""); proc.poll.return_value = 0
        with mock.patch.object(review.subprocess, "Popen", return_value=proc): self.assertEqual(review.Review().run(self.data), ("OK", "Jumps.", "Claude"))
        self.assertEqual(list((paths.DATA / "review").iterdir()), [])
        proc.returncode = 1
        with mock.patch.object(review.subprocess, "Popen", return_value=proc), self.assertRaises(RuntimeError): review.Review().run(self.data)
        r = review.Review(); r.stop()
        with mock.patch.object(review.subprocess, "Popen") as start, self.assertRaises(review.Stopped): r.run(self.data)
        start.assert_not_called()

    def test_jobs_have_a_short_name(self):
        for text in (share.CLEAN, share.FOLDER, share.REVIEWED): self.assertTrue(text.startswith(agent.SHARING))

    def test_window(self):
        paths.save_settings(tutorial_done=True, upload_asked=True, check_updates=False); app = runpy.run_path("app.pyw", run_name="test")["App"](); app.geometry("+-4000+0"); app.attributes("-alpha", 0); self.addCleanup(app.destroy)
        mod = {"title": "Jump", "folder": str(self.d / "p"), "games": ["G"], "files": [], "summary": "", "how": ""}; key, _ = app.chat(mod)
        def turn(s=.6):
            end = time.time() + s
            while time.time() < end: app.update(); time.sleep(.02)
        with mock.patch.object(share_window.ShareWindow, "lift", lambda w, *a: w.attributes("-alpha", 0)):
            app.share(mod, key); w = app.sharing[key]; w.attributes("-alpha", 0); turn()
            text = lambda: w.box.get("1.0", "end")
            self.assertEqual(w.go.cget("state"), "disabled"); w.mine.select(); w.show(); self.assertEqual(w.go.cget("state"), "normal")
            with mock.patch.object(share, "pack", side_effect=share.Fixable("name inside", share.CLEAN.format(found="x"))): w.start(); turn()
            self.assertIn("name inside", text()); self.assertEqual(w.go.cget("text"), "Let Claude fix it"); w.fix = None
            with mock.patch.object(share, "pack", return_value=self.data), mock.patch.object(review.Review, "run", return_value=("PROBLEM", "Sends data.", "Claude")): w.start(); turn()
            self.assertIn("Sends data.", text()); self.assertIsNone(w.data); self.assertEqual(w.go.cget("text"), "Let Claude fix it"); self.assertIn("Sends data.", w.fix); w.fix = None                   # a problem can't be sent
            with mock.patch.object(share, "pack", return_value=self.data), mock.patch.object(review.Review, "run", return_value=("OK", "Jumps.", "Claude")): w.start(); turn()
            self.assertIn("game/Mods/Jump.dll", text()); self.assertIn("can use the internet", text()); self.assertEqual(package.check(w.data)[1]["ai"], "Claude")
            with mock.patch.object(github, "MOST", 10), mock.patch("os.startfile") as folder, mock.patch("webbrowser.open") as web: w.send(); self.assertIsNone(w.file); self.assertEqual(w.go.cget("state"), "disabled"); self.assertIn("class Jump {}", text()); w.seen.select(); w.show(); self.assertEqual(w.go.cget("state"), "normal"); w.send(); folder.assert_not_called(); web.assert_not_called(); self.assertIn("Drag jump-1.zip", text()); self.assertEqual(w.go.cget("text"), "Open the GitHub page"); w.go.invoke(); w.second.invoke()
            self.assertEqual([p.name for p in Path(folder.call_args[0][0]).iterdir()], ["jump-1.zip"]); self.assertIn("unimod-mods/issues/new?title=%5BMod%5D+Jump%2C+version+1", web.call_args[0][0])
            self.assertEqual(share_window.last_version(mod), 1); w.close(); self.assertEqual(app.sharing, {})
            from PIL import Image
            shot = self.d / "shot.png"; Image.effect_noise((1920, 1080), 60).save(shot); app.share(mod, key); w = app.sharing[key]; w.use_picture(self.d / "none.png"); self.assertIn("can't be used", w.status.cget("text")); self.assertIsNone(w.picture)
            w.use_picture(shot); self.assertEqual(w.choose.cget("text"), "Change"); big = w.enlarge(); big.attributes("-alpha", 0); big.destroy(); w.mine.select()
            shown = package.build(INFO, files(**{package.PICTURE: w.picture}))
            with mock.patch.object(share, "pack", return_value=shown) as pack, mock.patch.object(review.Review, "run", return_value=("OK", "Jumps.", "Claude")): w.start(); turn()
            self.assertEqual(pack.call_args[0][3], w.picture); self.assertIn("Your picture becomes public", text()); self.assertEqual(w.choose.cget("state"), "disabled"); share_window.save(mod, w.data, w.info); w.close()
            self.assertIsNotNone(share_window.old_picture(mod)); share_window.save(mod, self.data, INFO); self.assertIsNone(share_window.old_picture(mod))
            with mock.patch.object(version, "CLIENT_ID", "x"), mock.patch.object(github_view.ConnectWindow, "lift", lambda w, *a: w.attributes("-alpha", 0)):
                app.share(mod, key); w = app.sharing[key]; w.mine.select()
                with mock.patch.object(share, "pack", return_value=self.data), mock.patch.object(review.Review, "run", return_value=("OK", "Jumps.", "Claude")): w.start(); turn()
                self.assertEqual(w.go.cget("text"), "Upload"); w.seen.select(); w.show(); ask = w.send(); self.assertIsInstance(ask, github_view.ConnectWindow); sent = []; self.assertEqual(github.name(), None)
                code = {"user_code": "AB-12", "device_code": "d"}
                def wait(code, stop): github.save({"name": "anna", "token": "t", "until": time.time() + 99, "refresh": "r"}); return "anna"
                with mock.patch.object(github, "start", return_value=code), mock.patch.object(github, "wait", wait), mock.patch.object(github, "upload", side_effect=[github.Problem("No internet."), 5]) as up:
                    ask.box.start(); turn(1.2); self.assertFalse(ask.winfo_exists()); self.assertIn("No internet.", w.status.cget("text")); self.assertEqual(w.go.cget("text"), "Upload")
                    w.go.invoke(); turn(); self.assertIn("Uploaded!", text()); self.assertEqual(w.go.cget("text"), "My uploads"); self.assertEqual(up.call_count, 2)
                w.close()


if __name__ == "__main__":
    unittest.main()
