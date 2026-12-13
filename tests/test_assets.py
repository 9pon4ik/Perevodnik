"""Static checks for assets served by the local panel."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

from bridge.server import FILES, STATIC


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if "id" in values:
            self.ids.append(values["id"])
        for attr in ("src", "href"):
            if attr in values:
                self.links.append(values[attr])


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.html = (STATIC / "index.html").read_text(encoding="utf-8")
        self.page = Page()
        self.page.feed(self.html)

    def test_app_name_across_interfaces(self):
        from bridge.engine import HELP
        from bridge.server import Handler

        self.assertIn("<title>Hiko", self.html)
        self.assertIn('alt="">Hiko</div>', self.html)
        self.assertTrue(HELP.startswith("Hiko "))
        self.assertEqual(Handler.server_version, "Hiko")
        for file in ("README.md", "README.en.md", "START.bat", "START_RU.txt"):
            doc = (STATIC.parents[1] / file).read_text(encoding="utf-8-sig")
            self.assertIn("Hiko", doc, file)

    def test_self_contained_assets(self):
        for link in self.page.links:
            if link.startswith("#"):
                self.assertIn(link[1:], self.page.ids)
            else:
                self.assertIn(link, FILES)
                self.assertTrue((STATIC / FILES[link][0]).is_file())
        self.assertEqual(self.html.count("{{NONCE}}"), 1)

    def test_controls_have_unique_ids(self):
        self.assertEqual(len(self.page.ids), len(set(self.page.ids)))
        source = (STATIC / "app.js").read_text(encoding="utf-8")
        references = re.findall(r"\$\('([\w-]+)'\)", source)
        self.assertGreater(len(references), 0)
        self.assertFalse(set(references).difference(self.page.ids))

    def test_documentation_links(self):
        root = Path(__file__).parent.parent
        for doc in ("README.md", "README.en.md", "CONTRIBUTING.md", "docs/TESTING.md"):
            for target in re.findall(r"\]\(([^)]+)\)", (root / doc).read_text(encoding="utf-8")):
                if "://" not in target:
                    path, _, section = target.partition("#")
                    destination = (root / doc).parent / path if path else root / doc
                    self.assertTrue(destination.is_file(), target)
                    if section:
                        headings = re.findall(r"^#+ (.+)$", destination.read_text(encoding="utf-8"), re.M)
                        self.assertIn(section, [h.lower().replace(" ", "-") for h in headings])


if __name__ == "__main__":
    unittest.main()
