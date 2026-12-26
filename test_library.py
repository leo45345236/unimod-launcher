import unittest
from unittest import mock
import core, library

def mod(title, games, **more): return {"title": title, "summary": "", "games": games, "files": [], "folder": "", **more}
GAMES = [{"name": "Bodycam", "appid": 1, "path": "x"}, {"name": "GTA", "appid": 2, "path": "y"}]

class T(unittest.TestCase):
    def test_by_game(self):
        a, b, c, d = mod("a", ["Bodycam", "GTA"], target="GTA"), mod("b", ["Bodycam", "GTA"]), mod("c", ["Gone"], appid=9), mod("d", [])
        found = {g["name"]: g for g in library.by_game([a, b, c, d], GAMES)}
        self.assertEqual({n: [m["title"] for m in g["mods"]] for n, g in found.items()},
                         {"GTA": ["a"], "Bodycam": ["b"], "Gone": ["c"], "Other": ["d"]})
        self.assertEqual((found["Gone"]["appid"], found["Gone"]["installed"], found["GTA"]["installed"]), (9, False, True))
        self.assertEqual([g["name"] for g in library.by_game([a], GAMES)], ["GTA", "Bodycam"])     # with mods first

    def test_search(self):
        mods = [mod("Monkey", ["GTA"]), mod("Übung", ["Bodycam"], summary="gorilla")]
        titles = lambda *a: [m["title"] for m in library.search(mods, *a)]
        self.assertEqual(titles("MONK"), ["Monkey"]); self.assertEqual(titles("übung"), ["Übung"])
        self.assertEqual(titles("gorilla body"), ["Übung"]); self.assertEqual(titles(" "), ["Monkey", "Übung"])

    def test_filter(self):
        states = {"i": "Installed", "p": "Partly missing", "d": "Disabled", "w": "Not finished yet", "n": "Not installed"}
        with mock.patch.object(core, "status", lambda m: (states[m["title"]], "")):
            found = {s: "".join(m["title"] for m in library.search([mod(t, []) for t in states], "", s)) for s in library.STATES}
        self.assertEqual(found, {"All": "ipdwn", "On": "ip", "Off": "dn", "Not finished": "w"})

unittest.main()
