"""Keep both offline entry points on the same snapshot format."""

from html.parser import HTMLParser
from pathlib import Path
import unittest


class PageScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []
        self.inline = []
        self.in_inline_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            src = dict(attrs).get("src")
            if src:
                self.sources.append(src)
            else:
                self.in_inline_script = True

    def handle_data(self, data):
        if self.in_inline_script:
            self.inline.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_inline_script = False


class PageTests(unittest.TestCase):
    def test_both_pages_load_the_shared_offline_snapshot(self):
        showcase = Path(__file__).resolve().parents[1]
        for name in ("index.html", "traversee.html"):
            with self.subTest(page=name):
                scripts = PageScripts()
                scripts.feed((showcase / name).read_text(encoding="utf-8"))
                self.assertEqual(scripts.sources[:1], ["donnees.js"])
                self.assertIn("window.UNFOREST", "\n".join(scripts.inline))
                for source in scripts.sources[1:]:
                    self.assertTrue((showcase / source).is_file(), source)
