import os, unittest
import paths, tray


class T(unittest.TestCase):
    """The real thing: an icon next to the clock for a moment."""
    def test_icon(self):
        name = f"UnimodTest{os.getpid()}"
        self.assertFalse(tray.show_running(name, 0))
        t = tray.Tray(paths.PROGRAM / "icon.ico", "Test", name); self.addCleanup(t.remove)
        self.assertTrue(t.ok); self.assertTrue(t.picture)
        self.assertTrue(tray.show_running(name, 0)); self.assertEqual(t.news.get(timeout=3), "open")
        for message, lparam, news in ((tray.QUIT, 0, "quit"), (tray.ICON, 0x202, "open"), (tray.ICON, 0x405, "told"), (t.restarted, 0, None)):
            tray.user.PostMessageW(t.hwnd, message, 0, lparam)
            if news: self.assertEqual(t.news.get(timeout=3), news)
        self.assertTrue(t.tell("Test", "Windows takes this message."))
        t.remove(); self.assertFalse(t.tell("a", "b")); self.assertFalse(t.thread.is_alive()); self.assertFalse(tray.show_running(name, 0))


unittest.main()
