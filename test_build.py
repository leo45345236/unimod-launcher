import os, tempfile, unittest
from pathlib import Path
from unittest import mock
import build, core, version

HERE = Path(__file__).resolve().parent


class T(unittest.TestCase):
    def test_nothing_personal_in_the_source(self): self.assertEqual(build.leaks(HERE / f for f in build.SHIPPED), [])

    def test_every_module_is_checked(self):
        mine = {p.name for p in HERE.glob("*.py*") if not p.name.startswith("test_")} - {"build.py", "run_tests.py", "move_my_data.py", "clean_pc.py"}
        self.assertEqual(mine - set(build.SHIPPED), set())

    def test_leaks_are_found(self):
        with tempfile.TemporaryDirectory() as t:
            for coding in ("utf-8", "utf-16-le"):
                f = Path(t) / coding; f.write_bytes(("x" + str(Path.home())).encode(coding)); self.assertTrue(build.leaks([f]))

    def test_texts_fit_the_version(self):
        self.assertIn(f"## {version.VERSION} (beta)\n", (HERE / "CHANGELOG.md").read_text("utf-8"))
        self.assertIn(f"github.com/{version.REPO}/releases", (HERE / "README.md").read_text("utf-8"))

    def test_other_programs_get_a_clean_environment(self):
        with mock.patch.dict(os.environ, {"TCL_LIBRARY": "x", "_PYI_ARCHIVE_FILE": "x", "KEEP": "1"}), mock.patch.object(core.sys, "frozen", True, create=True):
            env = core.clean_env()
        self.assertNotIn("TCL_LIBRARY", env); self.assertNotIn("_PYI_ARCHIVE_FILE", env); self.assertEqual(env["KEEP"], "1")


unittest.main()
