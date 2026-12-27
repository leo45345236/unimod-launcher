import json, queue, runpy, tempfile, time, tkinter, unittest
from pathlib import Path
from unittest import mock
import agent, core, help_text, paths, setup_ai, updates, views

for what in ("lift", "focus"):          # don't get in the way of someone working on this PC
    setattr(views.Steps, what, lambda self, *a: self.attributes("-alpha", 0))


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name)
        self.ok = False
        items = lambda ai: [setup_ai.Item(k, k, self.ok, "", "x", k != "ffmpeg") for k in ("git", "ai", "login", "modder", "ffmpeg")]
        for target, name, value in ((paths, "DATA", self.d / "data"), (core, "PROJECTS", self.d / "mods"), (setup_ai, "check", items),
                                    (core, "find_games", lambda: [{"name": "G", "appid": None, "path": str(self.d)}])):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)

    def app(self):
        app = runpy.run_path("app.pyw", run_name="test")["App"](); app.geometry("+-4000+0")
        app.attributes("-alpha", 0); self.addCleanup(self.close, app)
        self.turn(app); return app

    def close(self, app):
        try: app.destroy()
        except tkinter.TclError: pass          # the test closed it itself

    def turn(self, app, seconds=1.0):
        end = time.time() + seconds
        while time.time() < end: app.update(); time.sleep(.02)

    def test_tutorial_shows_once(self):
        app = self.app(); self.assertIsNotNone(app.tutorial)
        for _ in range(3): app.tutorial.go(1); self.turn(app, .2)
        app.tutorial.use("low gravity"); self.turn(app, .3)
        self.assertEqual(app.wish.get("1.0", "end").strip(), "low gravity"); self.assertEqual(app.tabs.get(), "Make a mod")
        self.assertFalse((self.d / "mods").exists())                 # nothing was started
        self.turn(app, .8); self.assertIsInstance(app.tutorial, views.ShareTutorial)         # now the question
        app.tutorial.no(); self.assertIn("Help tab", " ".join(w.cget("text") for w in app.tutorial.body.winfo_children())); app.tutorial.go(1); app.destroy()
        self.assertIsNone(self.app().tutorial)

    def test_question_for_people_who_had_the_app(self):
        paths.save_settings(tutorial_done=True); app = self.app(); w = app.tutorial; self.assertIsInstance(w, views.ShareTutorial); w.go(1)
        titles = []
        for _ in range(5): titles.append(w.body.winfo_children()[0].cget("text")[:2]); w.go(1)
        self.assertEqual(titles, ["Co", "1.", "2.", "3.", "4."]); self.assertIsNone(app.tutorial); app.destroy(); self.assertIsNone(self.app().tutorial)

    def test_teach_your_ai(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); app = self.app(); app.words.insert("1.0", "Make it silly"); app.save_words(); self.assertEqual(agent.words(), "Make it silly")
        app.words.insert("end", "x" * 3000); app.save_words(); self.assertIn("Too long", app.words_saved.cget("text")); self.assertEqual(agent.words(), "Make it silly")
        with mock.patch("tkinter.messagebox.showinfo") as info: app.show_learned(); info.assert_called_once()
        agent.learned().parent.mkdir(parents=True); agent.learned().write_text("note", "utf-8")
        with mock.patch("tkinter.messagebox.askyesno", return_value=True), mock.patch("switch.recycle", lambda p: p.unlink()): app.forget_learned()
        self.assertFalse(agent.learned().exists()); app.destroy()

    def test_two_games_ask_once_about_the_games(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); app = self.app(); two = [{"name": n, "appid": 1, "path": str(self.d)} for n in "GH"]
        with mock.patch.object(app, "selected", return_value=two), mock.patch.object(app, "ask"), mock.patch.object(app, "open_chat"), mock.patch("tkinter.messagebox.askyesno", return_value=True) as ask:
            app.idea("a"); app.update_new(); app.submit(); app.idea("b"); app.update_new(); app.submit()
        ask.assert_called_once(); self.assertIn(agent.MY_GAMES, ask.call_args[0][1]); self.assertIs(paths.settings()["my_games"], True); self.assertTrue(app.my_games.get()); app.destroy()

    def test_make_a_mod_stays_in_the_app(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); self.ok = True; app = self.app(); app.make_for("G"); app.idea("big jumps"); self.turn(app, .3); asked = []
        def call(chat, prompt, session):
            asked.append(prompt); info = json.loads(chat.info.read_text("utf-8"))
            if len(asked) == 2: chat.info.write_text(json.dumps({**info, "state": "done"}), "utf-8")
            return True, "Which key?\nANSWERS: F6 | Space twice" if len(asked) == 1 else "Done.", ""
        with mock.patch.object(agent.Chat, "call", call), mock.patch("subprocess.Popen") as window:
            app.submit(); w = next(iter(app.windows.values())); w.attributes("-alpha", 0); self.turn(app, 1); window.assert_not_called()
            self.assertIn("Which key?", w.log.get("1.0", "end")); self.assertIn("big jumps", w.log.get("1.0", "end")); self.assertIn("REQUEST.md", asked[0]); self.assertIn("only place where", asked[0])
            self.assertNotIn("ANSWERS", w.log.get("1.0", "end")); buttons = w.answers.winfo_children(); self.assertEqual([b.cget("text") for b in buttons], ["F6", "Space twice"])
            buttons[1].invoke(); self.turn(app, 1); self.assertEqual(w.answers.winfo_children(), [])
        self.assertIn("Space twice", asked[1]); self.assertIn("Done.", w.log.get("1.0", "end")); self.assertFalse(w.chat.unfinished()); self.assertFalse(w.chat.can_undo())

    def test_help_shows_every_topic(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); app = self.app()
        for name, blocks in help_text.guide()[1:]:
            app.help.show(name); shown = app.help.text.get("1.0", "end")
            for part in [name] + [t for k, t in blocks if k != "img"]: self.assertIn(part, shown)

    def test_update_notice(self):
        paths.save_settings(tutorial_done=True, upload_asked=True)
        with mock.patch.object(updates, "newer", lambda repo, v: ("9.0.0", "https://x")): app = self.app()
        self.assertIn("Get version 9.0.0", [w.cget("text") for w in app.top.winfo_children()]); app.destroy()
        paths.save_settings(check_updates=False)
        with mock.patch.object(updates, "newer") as ask: self.app(); ask.assert_not_called()

    def test_close_hides_it(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); app = self.app(); app.show_tutorial(); self.turn(app, .3)
        app.tray = mock.Mock(ok=True, news=queue.Queue()); app.close(); self.turn(app, .3)
        self.assertEqual((app.state(), app.tutorial.state()), ("withdrawn", "withdrawn")); self.assertEqual(app.tray.mock_calls, [])     # and no message
        with mock.patch.object(type(app), "focus_force"): app.tray.news.put("open"); self.turn(app, .5)
        self.assertEqual((app.state(), app.tutorial.state()), ("normal", "normal"))
        app.close(); self.turn(app, .2)
        app.tray.news.put("quit"); self.turn(app, .6); self.assertRaises(tkinter.TclError, app.state); app.tray.remove.assert_called()

    def test_what_changed(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); (self.d / "mods/m").mkdir(parents=True); (self.d / "mods/m/modapp.json").write_text('{"title": "Jump", "games": ["G"], "changes": ["Twice as high"]}')
        app = self.app(); m, = app.mods; key, _ = app.chat(m); box = tkinter.Frame(tkinter.Frame(app)); entry = lambda: next(e for e in app.more(m, key, "Installed", box) if "hat changed" in e[0])
        for shown in (True, False, True):
            entry()[1](); app.update_idletasks(); self.assertEqual(bool(box.winfo_manager()), shown); self.assertEqual([w.cget("text") for w in box.winfo_children()], ["•  Twice as high"])
        app.destroy()

    def test_message_when_nobody_looks(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); (self.d / "mods/m").mkdir(parents=True); (self.d / "mods/m/modapp.json").write_text('{"title": "Jump", "games": ["G"]}')
        app = self.app(); key, = app.chats; app.tray = mock.Mock(news=queue.Queue())
        for looking, given, ok, said in ((app, None, True, None), (None, ["a"], True, "has a question"), (None, None, True, "is done"), (None, None, False, "couldn't finish")):
            app.tray.tell.reset_mock(); app.chats[key].state["answers"] = given
            with mock.patch.object(app, "focus_displayof", return_value=looking): app.finished.put((key, False, ok, "secret words")); self.turn(app, .4)
            self.assertEqual(app.tray.tell.called, said is not None)
            if said: self.assertIn(said, app.tray.tell.call_args[0][1]); self.assertNotIn("secret", str(app.tray.tell.call_args))
        with mock.patch.object(app, "show"), mock.patch.object(app, "open_chat") as chat: app.tray.news.put("told"); self.turn(app, .4); chat.assert_called_once_with(key)
        app.destroy()

    def test_close_really_closes(self):
        paths.save_settings(tutorial_done=True, upload_asked=True, background=False)
        app = self.app(); app.tray = mock.Mock(ok=True, news=queue.Queue()); app.close(); self.assertRaises(tkinter.TclError, app.state)
        paths.save_settings(background=True)                                                # no icon to come back with
        app = self.app(); app.tray = mock.Mock(ok=False, news=queue.Queue()); app.close(); self.assertRaises(tkinter.TclError, app.state)

    def test_quit_asks_while_working(self):
        paths.save_settings(tutorial_done=True, upload_asked=True); app = self.app(); chat = mock.Mock(busy="fix", mod={"title": "M"}); app.chats["m"] = chat
        app.tray = mock.Mock(ok=True, news=queue.Queue()); app.close(); chat.stop.assert_not_called()
        for answer in (False, True):
            with mock.patch("tkinter.messagebox.askyesno", return_value=answer), mock.patch.object(type(app), "focus_force"):
                self.assertEqual(app.quit_app(), answer)
            self.assertEqual(chat.stop.called, answer)

    def test_skip_is_remembered(self):
        app = self.app(); app.tutorial.finish(); self.assertTrue(paths.settings()["tutorial_done"])

    def test_make_a_mod_waits_for_the_setup(self):
        paths.save_settings(tutorial_done=True, upload_asked=True)
        app = self.app(); app.make_for("G"); app.idea("x"); self.turn(app, .2)
        self.assertEqual(app.go.cget("text"), "Finish the setup")
        self.ok = True; app.setup.check(); self.turn(app, .6)
        self.assertEqual(app.go.cget("text"), "Let Claude do it"); self.assertEqual(app.go.cget("state"), "normal")


unittest.main()
