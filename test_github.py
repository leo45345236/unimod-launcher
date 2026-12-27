import base64, io, json, runpy, sys, tempfile, threading, time, unittest, urllib.error
from pathlib import Path
from unittest import mock
import github, github_view, paths, version
sys.path.insert(0, str(Path.home() / "unimod-mods"))

BOT = {"login": github.BOT}
PASSED = '<!-- unimod {"sha256": "x", "id": "jump", "version": 1} -->\n## Checks passed'


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.web, self.asked = [], []
        for target, name, value in ((paths, "DATA", Path(t.name)), (version, "CLIENT_ID", "app"), (github.time, "sleep", lambda s: None), (github.urllib.request, "urlopen", self.open)):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)

    def open(self, r, timeout):
        self.asked.append((r.method, r.full_url, r.data, r.unredirected_hdrs.get("Authorization"))); a = self.web.pop(0)
        if isinstance(a, int): raise urllib.error.HTTPError(r.full_url, a, "", {}, None)
        return io.BytesIO(json.dumps(a).encode())

    def signed_in(self, left=999): github.save({"name": "anna", "token": "old", "until": time.time() + left, "refresh": "r1"})

    def test_sign_in(self):
        self.assertIsNone(github.name()); stop = mock.Mock(**{"wait.return_value": False, "is_set.return_value": False})
        self.web = [{"user_code": "AB", "device_code": "d", "interval": 5}, {"error": "authorization_pending"}, {"error": "slow_down", "interval": 10}, {"access_token": "secret-t", "expires_in": 28800, "refresh_token": "r"}, {"login": "anna"}]
        self.assertEqual(github.wait(github.start(), stop), "anna"); self.assertEqual([c.args[0] for c in stop.wait.call_args_list], [5, 5, 10]); self.assertEqual((github.name(), github.token()), ("anna", "secret-t"))
        self.assertNotIn(b"secret-t", (paths.DATA / "github.bin").read_bytes()); github.sign_out(); self.assertIsNone(github.name())
        for answer in ("access_denied", "expired_token"):
            self.web = [{"error": answer}]
            with self.assertRaises(github.Problem): github.wait({"device_code": "d"}, stop)
        done = threading.Event(); done.set(); self.assertIsNone(github.wait({"device_code": "d"}, done))

    def test_refresh_and_lost_sign_in(self):
        self.signed_in(-1); self.web = [{"access_token": "new", "expires_in": 28800, "refresh_token": "r2"}]; self.assertEqual(github.token(), "new"); self.assertIn(b"refresh_token=r1", self.asked[0][2]); self.assertEqual(github.load()["refresh"], "r2"); self.assertEqual(github.token(), "new")
        self.web = [401]
        with self.assertRaises(github.SignedOut): github.page("GET", "issues")
        self.signed_in(-1); self.web = [{"error": "bad_refresh_token"}]
        with self.assertRaises(github.SignedOut): github.token()
        (paths.DATA / "github.bin").write_bytes(b"broken"); self.assertIsNone(github.name())

    def test_upload_fits_the_mods_page(self):
        self.signed_in(); info = {"title": "Jump", "version": 2}; self.web = [{"number": 7}]; self.assertEqual(github.upload(b"small", info), 7); self.assertEqual(json.loads(self.asked[0][2])["title"], "[Mod] Jump, version 2"); self.assertEqual(self.asked[0][3], "Bearer old")
        data = bytes(range(256)) * 400; self.asked.clear(); self.web = [{"number": 8}, {}, {}, {}]; github.upload(data, info); sent = [json.loads(a[2]) for a in self.asked]
        self.assertEqual([a[0] for a in self.asked], ["POST", "POST", "POST", "PATCH"]); self.assertTrue(sent[0]["title"].startswith("[Upload]")); self.assertEqual(sent[-1], {"title": "[Mod] Jump, version 2"}); self.assertTrue(all(len(x["body"]) < 65536 for x in sent[:-1]))
        if (Path.home() / "unimod-mods/mods_site.py").is_file():
            import mods_site; user = {"id": 1, "login": "anna"}
            api = mock.Mock(); api.comments.return_value = [{"user": user, "body": x["body"]} for x in sent[1:-1]]; self.assertEqual(mods_site.received(api, {"number": 8, "user": user, "body": sent[0]["body"]}), data)
        self.asked.clear(); self.web = [{"number": 9}, 403, {}]
        with self.assertRaises(github.Problem): github.upload(data, info)
        self.assertEqual(json.loads(self.asked[-1][2]), {"state": "closed"})
        with self.assertRaises(github.Problem): github.upload(bytes(github.MOST + 1), info)

    def test_states(self):
        s = lambda *said, state="open", who=BOT: github.state({"state": state}, [{"user": who, "body": b} for b in said])
        self.assertEqual(s(), ("checking", "", None)); self.assertEqual(s(PASSED), ("waiting", "", "jump")); self.assertEqual(s(PASSED, "This mod is online now. Thank you", state="closed"), ("online", "", "jump"))
        self.assertEqual(s("## This can't go online yet\n\n- The id jump&#45;x is taken.\n\nYou can edit your text and"), ("problem", "- The id jump-x is taken.", None)); self.assertEqual(s(PASSED, state="closed")[0], "removed"); self.assertEqual(s("Something went wrong on this side, so"), ("error", "", None))
        self.assertEqual(s(PASSED, "This mod is online now.", "This mod was taken off the list.", state="closed")[0], "removed"); self.assertEqual(s("This mod was not accepted.", state="closed")[0], "rejected"); self.assertEqual(s(PASSED, who={"login": "ben"})[0], "checking")

    def test_list_and_delete(self):
        self.signed_in(); on = [{"user": BOT, "body": PASSED}, {"user": BOT, "body": "This mod is online now."}]; i = lambda n, title, state="closed": {"number": n, "title": title, "state": state, "state_reason": "completed" if state == "closed" else None}
        self.web = [[i(4, "[Remove] x"), i(3, "[Mod] Other, version 1", "open"), i(2, "[Mod] Jump, version 2"), i(1, "[Mod] Jump, version 1")], [], on, on]; found = github.uploads()
        self.assertEqual([(f["number"], f["title"], f["state"]) for f in found], [(3, "Other, version 1", "checking"), (2, "Jump, version 2", "online")]); self.asked.clear()
        self.web = [{}, {}]; github.delete(found[0]); github.delete(found[1]); self.assertEqual((self.asked[0][0], json.loads(self.asked[0][2])), ("PATCH", {"state": "closed"})); self.assertIn("<!-- unimod-remove jump -->", json.loads(self.asked[1][2])["body"])

    def test_owner_sees_what_waits(self):
        import base64, hashlib, package; from test_package import INFO, files
        self.assertFalse(github.is_owner()); self.signed_in(); self.assertFalse(github.is_owner()); github.save({"name": version.MODS.split("/")[0].upper(), "token": "t", "until": time.time() + 99, "refresh": "r"}); self.assertTrue(github.is_owner())
        data = package.build(INFO, files()); sha = hashlib.sha256(data).hexdigest(); mark = {"user": BOT, "body": PASSED.replace('"x"', f'"{sha}"')}; ben = {"login": "ben", "id": 2}
        i = lambda n, title, body="", *labels: {"number": n, "title": title, "body": body, "user": ben, "state": "open", "labels": [{"name": x} for x in labels]}
        self.web = [[i(1, "[Mod] Jump, version 1"), i(2, "[Mod] New"), i(3, "[Mod] Done", "", "approved"), i(4, "[Remove] x"), i(5, "[Upload] y"), i(6, "[Report] Jump", "Mod: Jump (jump, version 1)\n\nbad"), i(7, "Hello"), i(8, "[Mod] Broken", "", "approved")], [mark], [], [mark], [mark, {"user": BOT, "body": "Something went wrong"}]]
        mods, reports = github.waiting(); self.assertEqual([(m["number"], m["state"]) for m in mods], [(1, "waiting"), (8, "error")]); self.assertEqual([(r["number"], r["mod"]) for r in reports], [(6, "jump"), (7, None)]); self.assertEqual((mods[0]["sha256"], mods[0]["owner"]), (sha, "ben"))
        text = base64.b64encode(data).decode(); part = lambda n, t: f"<!-- unimod-file {n}/2\n{t}\n-->"; issue = i(1, "[Mod] Jump", part(1, text[:400])); more = [{"user": {"login": "eve", "id": 9}, "body": part(2, "AAAA")}, {"user": ben, "body": part(2, text[400:])}]
        self.web = [issue, more]; self.assertEqual(github.package_of(mods[0]), data); self.web = [issue, more[:1]]; self.assertRaises(github.Problem, github.package_of, mods[0]); self.web = [i(1, "x"), []]; self.assertRaises(github.Problem, github.package_of, mods[0])
        self.asked.clear(); self.web = [404, []]; github.decide(1, "approved"); self.assertEqual([a[0] for a in self.asked], ["DELETE", "POST"]); self.assertEqual(json.loads(self.asked[1][2]), {"labels": ["approved"]})
        self.web = [401]; self.assertRaises(github.SignedOut, github.decide, 1, "approved")

    def test_owner_windows(self):
        import owner_view, package, picture; from PIL import Image; from test_package import INFO, files
        paths.save_settings(tutorial_done=True, upload_asked=True, check_updates=False); app = runpy.run_path("app.pyw", run_name="test")["App"](); app.attributes("-alpha", 0); self.addCleanup(app.destroy)
        def turn(s=.6):
            end = time.time() + s
            while time.time() < end: app.update(); time.sleep(.02)
        app.look_for_waiting(); self.assertFalse(app.community.owner.winfo_manager()); Image.new("RGB", (64, 36), "red").save(paths.DATA / "a.png"); data = package.build(INFO, files(**{package.PICTURE: picture.prepare(paths.DATA / "a.png")}))
        entry = {"number": 1, "title": "Jump, version 1", "owner": "ben", "state": "waiting", "sha256": "x"}; report = {"number": 6, "title": "[Report] Jump", "owner": "eve", "text": "bad", "mod": "jump"}; quiet = lambda w, *a: w.attributes("-alpha", 0)
        with mock.patch.object(owner_view.Waiting, "lift", quiet), mock.patch.object(owner_view.Decide, "lift", quiet), mock.patch.object(github, "is_owner", return_value=True), mock.patch.object(github, "waiting", return_value=([entry, {**entry, "state": "error"}], [report])), \
                mock.patch.object(github, "package_of", side_effect=[data, github.Problem("Not the one.")]), mock.patch.object(github, "decide") as decide, mock.patch.object(owner_view.messagebox, "askyesno", return_value=True) as ask, mock.patch.object(owner_view.community, "fetch", return_value=([{"id": "jump", "issue": 4}], {})):
            app.look_for_waiting(); turn(); self.assertEqual(app.waiting_button.cget("text"), "3 waiting for you"); app.show_waiting(); turn(); w = app.waiting_window; self.assertEqual(len(w.list.winfo_children()), 3)
            d = app.look_at(entry); self.assertEqual(d.yes.cget("state"), "disabled"); turn(); self.assertEqual(d.yes.cget("state"), "normal"); self.assertIn("class Jump {}", d.box.get("1.0", "end"))
            with mock.patch.object(owner_view.review.Review, "run", return_value=("PROBLEM", "Sends data.", "Claude")): d.check(); turn(); self.assertIn("Sends data.", d.box.get("1.0", "end"))
            ask.return_value = False; d.decide("approved"); turn(.2); decide.assert_not_called(); ask.return_value = True; d.decide("approved"); turn(); decide.assert_called_once_with(1, "approved"); self.assertFalse(d.winfo_exists())
            d = app.look_at(entry); turn(); self.assertEqual(d.yes.cget("state"), "disabled"); self.assertIn("Not the one.", d.box.get("1.0", "end")); d.close(); w.take_off(report); turn(); decide.assert_called_with(4, "pulled")

    def test_windows(self):
        self.signed_in(); paths.save_settings(tutorial_done=True, upload_asked=True, check_updates=False); app = runpy.run_path("app.pyw", run_name="test")["App"](); app.attributes("-alpha", 0); self.addCleanup(app.destroy)
        def turn(s=.6):
            end = time.time() + s
            while time.time() < end: app.update(); time.sleep(.02)
        def words(w): return " ".join([w.cget("text")] if "text" in getattr(w, "keys", lambda: [])() or hasattr(w, "_text") else []) + " ".join(words(c) for c in w.winfo_children())
        found = [{"number": 3, "title": "Jump, version 1", "state": s, "more": "", "mod": "jump"} for s in github_view.STATES]
        with mock.patch.object(github_view.Uploads, "lift", lambda w, *a: w.attributes("-alpha", 0)), mock.patch.object(github, "uploads", return_value=found), mock.patch.object(github, "delete") as delete, mock.patch.object(github_view.messagebox, "askyesno", return_value=True):
            app.community.my_uploads(); turn(); w = app.uploads; self.assertEqual(len(w.list.winfo_children()), len(github_view.STATES)); w.delete(found[2]); turn(); delete.assert_called_once_with(found[2]); w.destroy()
        github.sign_out(); app.tutorial = None; app.ask_upload(); t = app.tutorial; t.attributes("-alpha", 0); t.go(1); turn(.3); box = t.body.winfo_children()[-1]; self.assertIsInstance(box, github_view.ConnectBox)
        with mock.patch.object(github, "start", side_effect=github.Problem("No internet.")): box.start(); turn(); self.assertIsNone(box.code)
        hold = threading.Event()
        with mock.patch.object(github, "start", return_value={"user_code": "AB-12"}), mock.patch.object(github, "wait", lambda code, stop: stop.wait(5) and None), mock.patch("webbrowser.open") as web:
            box.start(); turn(); self.assertEqual(box.code["user_code"], "AB-12"); web.assert_not_called(); stop = box.stop; t.go(1); turn(.2); self.assertTrue(stop.is_set())       # leaving the page stops waiting
        t.finish()


if __name__ == "__main__":
    unittest.main()
