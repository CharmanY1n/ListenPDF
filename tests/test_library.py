import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

from backend.library import Library


class LibraryTests(unittest.IsolatedAsyncioTestCase):
    async def test_scan_language_has_an_independent_mineru_edition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "scan.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page()
                pdf.save(source)
            app = Library(root / "library")
            try:
                app.settings_update({"parser": "auto"})
                with patch("backend.library.parse_pdf") as parse:
                    parse.side_effect = lambda *args: {
                        "pages": 1, "parser": "mineru", "warnings": [], "sections": [],
                        "chunks": [{"speech_text": args[-1], "source_spans": [
                            {"page": 1, "paragraph_id": 0, "bbox": [10, 10, 20, 20]}
                        ]}],
                    }
                    english = await app.prepare(lambda **_: None, source=source)
                    app.save(english["id"], english["profile"], 0, 2)
                    app.settings_update({"ocr_language": "ch"})
                    chinese = await app.prepare(lambda **_: None, doc=english["id"])
                    self.assertNotEqual(english["profile"], chinese["profile"])
                    self.assertEqual(parse.call_args.args[-1], "ch")
                    app.settings_update({"ocr_language": "en"})
                    restored = await app.prepare(lambda **_: None, doc=english["id"])
                    self.assertEqual(restored["profile"], english["profile"])
                    self.assertEqual(restored["progress"]["seconds"], 2)
                    self.assertEqual(parse.call_count, 2)
            finally:
                app.database.close()

    async def test_import_deduplicates_and_progress_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "输入.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((75, 100), "A real PDF paragraph for the library integration test.")
                pdf.save(source)
            app = Library(root / "data")

            async def prepare(app, **args):
                token = await app.dispatch("prepare", args)
                await app.operation_tasks["parse"]
                return app.operations[token]["result"]

            first = await prepare(app, source=str(source))
            duplicate = await prepare(app, source=str(source))
            self.assertEqual(first["id"], duplicate["id"])
            self.assertEqual(len(app.list_documents()), 1)
            self.assertTrue(Path(first["path"]).is_file())
            self.assertEqual(len(first["chunks"]), 1)
            app.save(first["id"], first["profile"], 0, 2.1)
            app.settings_update({"playback_rate": 1.25, "ui_language": "zh"})
            app.database.close()

            reopened = Library(root / "data")
            again = await prepare(reopened, doc=first["id"])
            self.assertEqual(again["progress"], {"position": 0, "seconds": 2.1})
            self.assertEqual(reopened.settings["playback_rate"], 1.25)
            self.assertEqual(reopened.settings["ui_language"], "zh")
            self.assertEqual(await reopened.dispatch("delete", {"id": first["id"]}), [])
            self.assertFalse(Path(first["path"]).exists())
            self.assertFalse(reopened.database.execute("SELECT 1 FROM playback").fetchone())
            reopened.database.close()

    async def test_async_cancelled_operation_leaves_terminal_status(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Library(Path(directory))
            token = app.begin("export", lambda progress: asyncio.sleep(5))
            state = await app.dispatch("cancel_operation", {"token": token})
            self.assertEqual(state["status"], "cancelled")
            self.assertNotIn("export", app.operation_tasks)
            app.database.close()

    async def test_parser_upgrade_restores_progress_at_same_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "paper.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((80, 120), "The introduction is the first segment.")
                page.insert_text((80, 180), "This is the segment that was partially read.")
                pdf.save(source)
            app = Library(root / "library")
            try:
                first = await app.prepare(lambda **_: None, source=str(source))
                doc, profile = first["id"], first["profile"]
                for revision in (2, 3):
                    with self.subTest(revision=revision):
                        legacy = f"{revision}/" + profile.split("/", 1)[1]
                        self.assertNotEqual(legacy, profile)
                        app.database.execute("INSERT INTO editions VALUES (?,?,?)",
                                             (doc, legacy, json.dumps({"parser": "pymupdf"})))
                        app.database.execute("INSERT INTO chunks VALUES (?,?,?,?)",
                                             (doc, legacy, 2, json.dumps(first["chunks"][1])))
                        seconds = revision + .25
                        app.save(doc, legacy, 2, seconds)
                        app.database.execute("DELETE FROM editions WHERE doc = ? AND profile = ?", (doc, profile))
                        restored = await app.prepare(lambda **_: None, doc=doc)
                        self.assertEqual(restored["progress"], {"position": 1, "seconds": seconds})
            finally:
                app.database.close()
