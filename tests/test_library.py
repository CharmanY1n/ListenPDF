import asyncio
from pathlib import Path
import tempfile
import unittest

import pymupdf

from backend.library import Library


class LibraryTests(unittest.IsolatedAsyncioTestCase):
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
            app.settings_update({"playback_rate": 1.25})
            app.database.close()

            reopened = Library(root / "data")
            again = await prepare(reopened, doc=first["id"])
            self.assertEqual(again["progress"], {"position": 0, "seconds": 2.1})
            self.assertEqual(reopened.settings["playback_rate"], 1.25)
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
