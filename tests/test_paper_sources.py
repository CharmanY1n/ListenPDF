from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aiohttp import ClientSession, web
import pymupdf

from backend.library import Library
from backend.paper_sources import arxiv_query, arxiv_results, search_zotero, zotero_pdf_path


class PaperSourceTests(unittest.IsolatedAsyncioTestCase):
    def test_arxiv_query_accepts_versioned_ids_and_encodes_text_as_a_phrase(self):
        self.assertEqual(arxiv_query("https://arxiv.org/abs/hep-th/9901001v2")["id_list"], "hep-th/9901001v2")
        self.assertEqual(arxiv_query("arXiv:1706.03762")["id_list"], "1706.03762")
        self.assertEqual(arxiv_query('An "Exact" Title')["search_query"], 'ti:"An Exact Title" OR au:"An Exact Title"')

    def test_arxiv_feed_has_versions_and_authors(self):
        payload = b"""<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><id>http://arxiv.org/abs/1706.03762v7</id>
            <title>Attention Is
              All You Need</title><author><name>Ashish Vaswani</name></author>
          </entry>
        </feed>"""
        self.assertEqual(arxiv_results(payload), [{
            "id": "1706.03762v7", "title": "Attention Is All You Need", "authors": ["Ashish Vaswani"],
        }])

    async def test_zotero_search_selects_pdf_children_and_imports_local_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "带空格的 文档.PDF"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((75, 100), "A local PDF attachment for the Zotero test.")
                pdf.save(source)
            attachment = {"key": "ZXCVBN12", "data": {
                "itemType": "attachment", "contentType": "application/pdf", "filename": source.name,
            }}

            async def top(request):
                if request.query["q"] == "disabled":
                    return web.Response(status=403)
                return web.json_response([{
                    "key": "PARENT12", "meta": {"numChildren": 2},
                    "data": {"itemType": "journalArticle", "title": "Sample research paper"},
                }])

            async def children(_request):
                return web.json_response([attachment, {"key": "NOTE1234", "data": {"itemType": "note"}}])

            async def file_url(_request):
                return web.Response(text=source.as_uri()) if source.exists() else web.Response(status=404)

            app = Library(root / "library")
            server = web.Application()
            server.router.add_get("/api/users/0/items/top", top)
            server.router.add_get("/api/users/0/items/PARENT12/children", children)
            server.router.add_get("/api/users/0/items/ZXCVBN12/file/view/url", file_url)
            runner = web.AppRunner(server)
            await runner.setup()
            try:
                await web.TCPSite(runner, "127.0.0.1", 0).start()
                port = runner.addresses[0][1]
                with patch("backend.paper_sources.zotero_session", lambda: ClientSession(f"http://127.0.0.1:{port}")):
                    with self.assertRaisesRegex(ValueError, "Enable local app access"):
                        await search_zotero("disabled")
                    results = await search_zotero("Sample")
                    self.assertEqual(results, [{"id": "ZXCVBN12", "title": "Sample research paper", "attachment": source.name}])
                    token = await app.dispatch("import_zotero", {"key": results[0]["id"]})
                    await app.operation_tasks["parse"]
                    result = app.operations[token]
                    self.assertEqual(result["status"], "done", result)
                    self.assertEqual(result["result"]["name"], source.name)
                    self.assertEqual(len(app.list_documents()), 1)
                    source.rename(source.with_suffix(".bak"))
                    with self.assertRaisesRegex(ValueError, "not available locally"):
                        await zotero_pdf_path(results[0]["id"])
            finally:
                await runner.cleanup()
                app.database.close()
