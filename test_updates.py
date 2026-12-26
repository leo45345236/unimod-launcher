import io, json, unittest
from unittest import mock
import updates, version


class T(unittest.TestCase):
    def ask(self, answer, now="1.9.0", repo="a/b"):
        what = {"side_effect": answer} if isinstance(answer, Exception) else {"return_value": io.BytesIO(answer)}
        with mock.patch.object(updates.urllib.request, "urlopen", **what) as self.web:
            return updates.newer(repo, now)

    def test_newer(self):
        page = "https://github.com/a/b/releases/latest"
        self.assertEqual(self.ask(json.dumps({"tag_name": "v1.10.0", "html_url": "https://evil.example"}).encode()), ("1.10.0", page))
        for tag in ("v1.9.0", "1.8.9", "beta", None, 5): self.assertIsNone(self.ask(json.dumps({"tag_name": tag}).encode()))

    def test_trouble(self):
        for answer in (OSError("no internet"), TimeoutError(), b"<html>", b"[]", b""): self.assertIsNone(self.ask(answer))
        for repo in ("", None, "x", "a/b/../c"):
            self.assertIsNone(self.ask(b"{}", repo=repo)); self.web.assert_not_called()

    def test_our_version_can_be_read(self): self.assertIsNotNone(updates.number(version.VERSION))


unittest.main()
