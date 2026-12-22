from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.library import Library
from backend.text_import import Article, china_id, china_download


class TextTests(unittest.IsolatedAsyncioTestCase):
    def test_article_extracts_text_only(self):
        article = Article()
        article.feed("<nav><p>Navigation</p></nav><article><h1>Title</h1><p>中文 <b>text</b> &amp; data"
                     "<script>alert()</script></p></article><footer><p>Footer</p></footer>")
        self.assertEqual(article.text(), "Title\n\n中文 text & data")

    async def test_paste_and_web_preserve_bilingual_text_and_reuse_pdf(self):
        with tempfile.TemporaryDirectory() as temp:
            app = Library(Path(temp))
            try:
                text = "中英文听读测试。\n\nAn English paragraph with words.\n\n<img src='test'>"
                first = await app.import_text(None, text=text)
                joined = " ".join(c["speech_text"] for c in first["chunks"])
                self.assertIn("中英文听读测试", joined)
                self.assertIn("English paragraph", joined)
                self.assertIn("<img", joined)
                with patch("backend.library.article_text", return_value=text):
                    other = await app.import_text(None, url="https://example.org")
                self.assertEqual(first["id"], other["id"])
                for bad in ("   ", "a" * 200001):
                    with self.assertRaises(ValueError):
                        await app.import_text(None, text=bad)
            finally:
                app.database.close()

    def test_chinaxiv_id_and_official_download_only(self):
        for raw in ("ChinaXiv:202612.00649", "202612.00649", "https://chinaxiv.org/abs/202612.00649"):
            self.assertEqual(china_id(raw), "202612.00649")
        self.assertIsNone(china_id("https://not-chinaxiv.org/abs/202612.00649"))
        link = "/user/download.htm?uuid=" + "a" * 32 + "&filetype=pdf"
        self.assertIsNone(china_download('<a href="https://example.org' + link + '">bad</a>'))
        self.assertEqual(china_download('<a href="' + link + '">PDF</a>'), "https://chinaxiv.org" + link)
