import html, runpy, unittest
from pathlib import Path
import help_text

HERE = Path(__file__).resolve().parent


class T(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(help_text.parse("# A\nx\n\n## B\n- l\n1. n\n![d](f.png)"),
                         [("A", [("p", "x")]), ("B", [("li", "l"), ("ol", "n"), ("img", ("f.png", "d"))])])

    def test_page_is_up_to_date_and_complete(self):
        page = runpy.run_path(str(HERE / "guide/build.py"))["page"]()
        self.assertEqual((HERE / "guide/index.html").read_text("utf-8"), page, "run guide/build.py")
        for heading, blocks in help_text.guide():
            self.assertIn(html.escape(heading) + "</h", page)
            for kind, what in blocks:
                if kind == "img": self.assertTrue((HERE / "guide/images" / what[0]).is_file(), what[0])

    def test_buttons_in_the_guide_exist(self):
        code = "".join((HERE / f).read_text("utf-8") for f in ("app.pyw", "views.py", "core.py", "library.py", "community_view.py", "share_window.py", "github_view.py"))
        for name in ("Add a game that isn't listed", "Check again", "Undo last change", "What changed", "Not finished", "By game", "All mods",
                     "Finish the setup", "Partly missing", "Not finished yet", "Continue", "Check the mod", "Upload", "My uploads", "Report"):
            self.assertIn(name, code)


unittest.main()
