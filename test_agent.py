import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import agent, core, paths

FAKE = r'''
import json, sys, pathlib
sys.stdout.reconfigure(encoding="utf-8")
root = pathlib.Path(sys.argv[1]); session = sys.argv[2]; ai = sys.argv[3]
p = sys.stdin.buffer.read().decode("utf-8") if ai == "claude" else pathlib.Path(sys.argv[4]).read_text("utf-8")
text = p.split("</launcher>")[-1].split("under 200 lines.\n\n")[-1]
if session == "lost":
    sys.stderr.write("No conversation found with session ID: lost" if ai == "claude" else "Error: No saved copy of session lost was found"); sys.exit(1)
if "CRASH" in text:
    sys.stderr.write("boom"); sys.exit(3)
print(json.dumps({"type": "system", "subtype": "init", "session_id": ai + "-1"}))
if "EDIT" in text:
    (root / "game/mod.dll").write_text("new version")
    (root / "game/extra.dll").write_text("x")
    (root / "proj/new.cs").write_text("x")
    i = next((root / "chats").glob("*/mod.json")); d = json.loads(i.read_text("utf-8"))
    d["files"].append(str(root / "game/extra.dll")); d["changes"] = ["Edited"]; i.write_text(json.dumps(d), "utf-8")
for part in ("First I look.", text.strip()):
    print(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": part}]}}, ensure_ascii=False))
print(json.dumps({"type": "result", "is_error": False, "result": text.strip() if ai == "claude" else "First I look." + text.strip()}, ensure_ascii=False))
'''


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name).resolve()
        for n in ("game", "proj", "mods"): (self.d / n).mkdir()
        self.dll = self.d / "game/mod.dll"; self.dll.write_text("old")
        (self.d / "proj/a.cs").write_text("code")
        (self.d / "fake.py").write_text(FAKE, "utf-8")
        self.mod = {"title": "T", "games": ["G"], "files": [str(self.dll)], "changes": [], "folder": str(self.d / "proj"),
                    "summary": "", "how": "", "date": "", "play": []}
        (self.d / "mods.json").write_text(json.dumps([self.mod]))
        for target, name, value in ((paths, "DATA", self.d), (core, "HOME", self.d),
                                    (core, "PROJECTS", self.d / "mods"), (core, "find_games", lambda: []),
                                    (agent, "command", lambda ai, f, s=None, dirs=(): [sys.executable, str(self.d / "fake.py"), str(self.d), s or "-", ai, str(f)])):
            p = mock.patch.object(target, name, value); p.start(); self.addCleanup(p.stop)

    def go(self, chat, text, fix=False):
        chat.start(text, fix); return chat.run(text, fix)

    def test_answers_to_click(self):
        f = agent.split_answers
        self.assertEqual(f("Which key?\n\nANSWERS: F6 | Space twice | F6 |"), ("Which key?", ["F6", "Space twice"])); self.assertEqual(f("Q\n**ANSWERS: a | b**"), ("Q", ["a", "b"]))
        for text in ("Done.", "ANSWERS: a | b", "ANSWERS: a\nmore text", ""): self.assertEqual(f(text), (text, []))
        self.assertEqual(len(f("Q\nANSWERS: 1|2|3|4|5|6")[1]), 4)

    def test_change_question_undo(self):
        c = agent.Chat(self.mod)
        self.assertTrue(self.go(c, "EDIT")[0])
        self.assertEqual(core.load_mods()[0]["changes"], ["Edited"])
        self.go(c, "just a question")
        c = agent.Chat(self.mod)                      # launcher restarted
        self.assertEqual(len(c.state["messages"]), 4)
        self.assertTrue(c.can_undo()); c.undo()
        self.assertEqual(self.dll.read_text(), "old")
        self.assertFalse((self.d / "game/extra.dll").exists())
        self.assertFalse((self.d / "proj/new.cs").exists())
        self.assertEqual((self.d / "proj/a.cs").read_text(), "code")
        self.assertEqual(core.load_mods()[0]["changes"], [])
        self.assertFalse(c.can_undo())
        self.assertIn("pressed Undo", self.go(c, "next")[1])
        self.assertNotIn("pressed Undo", self.go(c, "again")[1])

    def test_two_changes_undo_only_the_last(self):
        c = agent.Chat(self.mod); self.go(c, "EDIT")
        real = c.ask
        def second(prompt):
            self.dll.write_text("third version"); return real(prompt)
        with mock.patch.object(c, "ask", second): self.go(c, "more")
        self.assertEqual(self.dll.read_text(), "third version"); c.undo()
        self.assertEqual(self.dll.read_text(), "new version")
        self.assertTrue((self.d / "game/extra.dll").exists())     # unchanged file, shared between the backups

    def test_build_tools_are_not_backed_up(self):
        for n in ("tools/gradle-home", "tools/jdk", ".git", "src"):
            (self.d / "proj" / n).mkdir(parents=True); (self.d / "proj" / n / "f").write_text("x")
        names = {Path(p).parent.name for p in agent.Chat(self.mod).scan()[0]}
        self.assertEqual(names, {"proj", "src"})

    def test_question_leaves_nothing_to_undo(self):
        c = agent.Chat(self.mod); self.go(c, "hello"); self.assertFalse(c.can_undo())

    def test_odd_text(self):
        text = 'größer "bitte" 💣 {x} & %PATH%\nzweite Zeile'
        self.assertEqual(self.go(agent.Chat(self.mod), text), (True, text))
        core.set_ai("grok")
        self.assertTrue(self.go(agent.Chat(self.mod), text)[1].endswith(text))

    def test_lost_session(self):
        for ai in core.AIS:
            core.set_ai(ai)
            c = agent.Chat(self.mod); c.state["sessions"][ai] = "lost"
            ok, reply = self.go(c, "hi")
            self.assertTrue(ok); self.assertTrue(reply.endswith("hi")); self.assertEqual(c.state["sessions"][ai], ai + "-1")

    def test_switching_shares_the_chat_once(self):
        c = agent.Chat(self.mod); self.go(c, "make it blue")
        core.set_ai("grok")
        first = self.go(c, "now red")[1]
        self.assertIn("User: make it blue", first); self.assertEqual(first.count("now red"), 1)
        self.assertEqual(self.go(c, "bigger"), (True, "bigger"))          # nothing missed, and only the last remark
        self.assertEqual([m[0] for m in c.state["messages"]], ["you", "claude", "you", "grok", "you", "grok"])
        core.set_ai("claude")
        self.assertIn("User: now red", self.go(c, "back")[1])
        self.assertEqual(c.state["sessions"], {"claude": "claude-1", "grok": "grok-1"})

    def test_chat_from_before_the_setting(self):
        c = agent.Chat(self.mod); c.dir.mkdir(parents=True)
        (c.dir / "state.json").write_text(json.dumps({"session": "old", "messages": [["you", "a"], ["claude", "b"]], "note": ""}))
        c = agent.Chat(self.mod); self.assertEqual(c.state["sessions"], {"claude": "old"})
        self.assertEqual(self.go(c, "hi"), (True, "hi"))

    def test_broken_settings_mean_claude(self):
        for s in ("{oops", "[]", '{"ai": "x"}', '{"ai": []}'):
            (self.d / "settings.json").write_text(s); self.assertEqual(core.get_ai(), "claude")

    def test_crash_and_missing_claude(self):
        c = agent.Chat(self.mod)
        ok, reply = self.go(c, "CRASH"); self.assertFalse(ok); self.assertIn("boom", reply); self.assertIsNone(c.busy)
        with mock.patch.object(agent, "command", lambda *a: [str(self.d / "nope.exe")]):
            ok, reply = self.go(c, "x"); self.assertFalse(ok); self.assertIn("couldn't be started", reply)

    def test_locked_file_can_be_undone_later(self):
        c = agent.Chat(self.mod); self.go(c, "EDIT")
        real = agent.shutil.copy2
        def locked(a, b):
            if str(b) == str(self.dll): raise PermissionError("in use")
            return real(a, b)
        with mock.patch.object(agent.shutil, "copy2", locked), self.assertRaisesRegex(RuntimeError, "mod.dll"): c.undo()
        self.assertTrue(c.can_undo()); c.undo(); self.assertEqual(self.dll.read_text(), "old")

    def test_backup_failure_starts_nothing(self):
        c = agent.Chat(self.mod)
        with mock.patch.object(c, "snapshot", side_effect=OSError("disk full")), mock.patch.object(c, "ask") as ask:
            self.assertFalse(self.go(c, "EDIT")[0]); ask.assert_not_called()

    def test_one_job_at_a_time(self):
        c = agent.Chat(self.mod); c.start("a")
        with self.assertRaises(RuntimeError): c.start("b")

    def test_vault_is_offered_only_if_it_exists(self):
        c = agent.Chat(self.mod); self.assertNotIn("Obsidian", c.prompt("x"))
        paths.save_settings(vault=str(self.d / "proj"))
        self.assertIn("claude-log", c.prompt("x")); self.assertIn(str(self.d / "proj"), c.dirs())

    def test_odd_events_and_leftovers(self):
        for e in ({}, {"message": "x"}, {"message": {"content": "text"}}, {"message": {"content": ["a", None, {"type": "text", "text": "hi"}]}}):
            agent.describe({"type": "assistant", **e}); self.assertIn(agent.text_of({"type": "assistant", **e}), ("", "hi"))
        c = agent.Chat(self.mod); started = []; real = agent.subprocess.Popen
        def popen(*a, **k): started.append(real(*a, **k)); return started[-1]
        with mock.patch.object(agent, "describe", side_effect=RuntimeError("odd")), mock.patch.object(agent.subprocess, "Popen", popen): self.assertFalse(self.go(c, "hi")[0])
        self.assertIsNotNone(started[0].poll()); self.assertIsNone(c.proc)                      # it did not go on alone
        (c.dir / "backup-new").mkdir()
        with mock.patch.object(agent.Chat, "settle", side_effect=OSError("in use")): agent.Chat(self.mod)      # the launcher still starts
        (c.dir / "state.json").write_text('{"messages": 5}'); self.assertEqual(agent.Chat(self.mod).state["messages"], [])

    def test_owner_is_only_said_when_checked(self):
        paths.save_settings(my_games=True); c = agent.Chat(self.mod)
        for owned in (True, False):
            with mock.patch.object(core, "find_games", lambda: [{"name": "G", "path": str(self.d / "game"), "appid": 1, "owned": owned}, {"name": "Other", "path": "x", "appid": 2, "owned": True}]): p = c.prompt("x")
            self.assertEqual("used on this PC: G." in p, owned); self.assertEqual("Steam family): G." in p, not owned); self.assertNotIn("Other", p); self.assertIn("bought my games", p); self.assertNotIn("{checked}", p)

    def test_teaching(self):
        c = agent.Chat(self.mod); self.assertNotIn("from_the_user", c.prompt("x")); paths.save_settings(words=" Use {short} words. "); p = c.prompt("x"); self.assertIn("Use {short} words.\n</from_the_user>", p)
        self.assertIn(agent.learned().as_posix(), p); self.assertIn(str(agent.learned().parent), c.dirs()); self.assertNotIn(str(paths.DATA), c.dirs())             # the sign-in lies in DATA itself
        c.mod["community"] = {"id": "x"}; self.assertNotIn("learned", c.prompt("x")); self.assertNotIn(str(agent.learned().parent), c.dirs()); self.assertIn("Use {short}", c.prompt("x"))
        paths.save_settings(words=5); self.assertEqual(agent.words(), "")

    def test_the_users_word_about_the_games(self):
        c = agent.Chat(self.mod); self.assertNotIn("about_my_games", c.prompt("x")); paths.save_settings(my_games=True); self.assertIn(agent.MY_GAMES, c.prompt("x"))
        c.busy = "make"; self.assertIn(agent.MY_GAMES, c.prompt("x")); paths.save_settings(my_games=False); self.assertNotIn("about_my_games", c.prompt("x"))

    def test_missing_facts_are_asked_for_until_known(self):
        c = agent.Chat(self.mod); self.assertIn("no `originals` yet", c.prompt("x"))
        ok, reply = self.go(c, agent.FACTS); self.assertIn("still not complete", reply)
        self.assertEqual(c.state["messages"][0][1], "Find out which files belong to this mod")
        c.info.write_text(json.dumps({**self.mod, "originals": {}}), "utf-8")
        self.assertNotIn("no `originals` yet", c.prompt("x")); self.assertNotIn("still not", self.go(c, agent.FACTS)[1])

    def test_fix_prompt(self):
        ok, reply = self.go(agent.Chat(self.mod), "", fix=True); self.assertIn("Find the error", reply)


unittest.main()
