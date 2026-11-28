from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf
from yarl import URL

from backend.library import Library
from backend.link_import import download_pdf, public_url, split_input


class LinkImportTests(unittest.IsolatedAsyncioTestCase):
    def test_accepts_doi_or_web_address(self):
        for value in ("10.1234/example", " DOI:10.1234/example ", "https://doi.org/10.1234/example"):
            url, doi = split_input(value)
            self.assertEqual(str(url), "https://doi.org/10.1234/example")
            self.assertEqual(doi, "10.1234/example")
        self.assertEqual(split_input("https://example.org/download?id=1#page=3"),
                         (URL("https://example.org/download?id=1"), None))

    def test_rejects_local_files_and_private_addresses(self):
        for value in ("file:///C:/paper.pdf", "http://127.0.0.1/paper.pdf", "http://[::1]/paper.pdf",
                      "https://user:password@example.org/paper.pdf"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                public_url(value)

    async def test_chunked_download_does_not_exceed_size_limit(self):
        class Response:
            content_type = "application/pdf"
            content_length = None
            status = 200
            url = URL("https://example.org/paper.pdf")

            def raise_for_status(self):
                pass

        class Content:
            async def readexactly(self, size):
                return b"%PDF-" + b"a" * (size - 5)

            async def iter_chunked(self, _size):
                yield b"b" * 1024

        response = Response()
        response.content = Content()

        @asynccontextmanager
        async def public_get(session, url):
            yield response

        with tempfile.TemporaryDirectory() as directory, patch("backend.link_import.MAX_PDF_BYTES", 1500), \
                patch("backend.link_import.public_get", public_get):
            destination = Path(directory) / "paper.pdf"
            with self.assertRaisesRegex(ValueError, "larger"):
                await download_pdf(None, response.url, destination, None)
            self.assertLessEqual(destination.stat().st_size, 1500)

    async def test_import_reuses_document_and_cleans_up_staged_downloads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "local.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((75, 100), "A test paragraph with both local and remote copies.")
                pdf.save(source)
            data = root / "data"
            app = Library(data)

            async def fetch(value, destination):
                if value.endswith("/article"):
                    return {"source_url": value}
                destination.write_bytes(source.read_bytes())
                return {"name": "Paper.pdf"}

            try:
                with patch("backend.library.fetch_pdf", fetch):
                    token = await app.dispatch("import_link", {"value": "https://example.org/paper"})
                    await app.operation_tasks["parse"]
                    document = app.operations[token]["result"]
                    self.assertEqual(document["name"], "Paper.pdf")
                    app.save(document["id"], document["profile"], 0, 2)
                    local = await app.prepare(lambda **_: None, source=source)
                    self.assertEqual(local["id"], document["id"])
                    self.assertEqual(local["progress"]["seconds"], 2)
                    fallback = await app.import_link(lambda **_: None, "https://example.org/article")
                    self.assertEqual(fallback, {"source_url": "https://example.org/article"})
                    self.assertEqual(len(app.list_documents()), 1)
                    self.assertEqual(list(data.glob("import-*")), [])
            finally:
                app.database.close()
