import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from backend.audio import SpeechConfig
from backend.library import Library


class NarrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        source = self.root / "sample.pdf"
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            for i in range(3):
                page.insert_text((70, 100 + i * 80), f"This is test paragraph number {i + 1}.")
            pdf.save(source)
        self.app = Library(self.root / "data")
        self.addCleanup(lambda: self.app.database.close())
        self.original = await self.app.prepare(None, source=source)
        self.key = {k: self.original[k] for k in ("id", "profile")}
        self.config = SpeechConfig("edge", "en-US-GuyNeural", 85, True)

    async def edit(self, index, text=None, skipped=False):
        return await self.app.dispatch("edit_narration", {
            **self.key, "index": index, "text": text, "skipped": skipped,
        })

    async def test_restart_restore_and_edition_isolation(self):
        doc, profile = self.key["id"], self.key["profile"]
        self.app.save(doc, profile, 0, 7)
        await self.edit(1, skipped=True)
        self.assertEqual(self.app.get_document(doc, profile)["progress"]["seconds"], 7)
        await self.edit(0, "  读作平方。  ")
        self.app.database.close()
        self.app = Library(self.root / "data")
        reopened = await self.app.prepare(None, doc=doc)
        self.assertEqual(reopened["progress"], {"position": 0, "seconds": 0})
        self.assertEqual(reopened["chunks"][0]["override"], "读作平方。")
        self.assertTrue(reopened["chunks"][1]["skipped"])
        for key in ("original_text", "speech_text", "source_spans"):
            self.assertEqual(reopened["chunks"][0][key], self.original["chunks"][0][key])
        self.app.settings_update({"mode": "original"})
        other = await self.app.prepare(None, doc=doc)
        self.assertFalse(any(c.get("override") or c.get("skipped") for c in other["chunks"]))
        await self.edit(0)
        await self.edit(1)
        self.assertEqual(self.app.get_document(doc, profile)["chunks"], self.original["chunks"])

    async def test_prefetch_cache_export_and_stale_session(self):
        app = self.app
        spoken = []

        async def record(text, path, config):
            spoken.append((text, config.voice))
            path.write_bytes(b"audio")

        app.cache.providers["edge"].generate = record
        args = self.key | {"provider": "edge", "voice": self.config.voice, "speed": 85, "index": 0}
        await app.dispatch("start", args | {"token": "first"})
        await app.scheduler.worker
        spoken.clear()
        await self.edit(0, "朗读新的文字。")
        self.assertIsNone(await app.dispatch("states", {"token": "first"}))
        await self.edit(1, skipped=True)
        await app.dispatch("start", args | {"token": "second"})
        await app.scheduler.worker
        self.assertEqual(spoken, [("朗读新的文字。", "zh-CN-YunxiNeural")])
        self.assertEqual([s["status"] for s in app.scheduler.states], ["READY", "SKIPPED", "READY"])
        destination = self.root / "result.mp3"
        with patch("backend.library.merge_mp3") as merge:
            await app.export(lambda **_: None, self.key["id"], self.key["profile"], self.config, destination)
            merge.assert_awaited_once_with([Path(app.scheduler.states[i]["path"]) for i in (0, 2)], destination)
        await self.edit(0)
        await app.dispatch("start", args | {"token": "third"})
        await app.scheduler.worker
        self.assertEqual(len(spoken), 1)
        await app.scheduler.stop()

    async def test_invalid_edits_and_empty_export(self):
        for index, text, skip in [(-1, None, False), (3, None, False), (True, None, False),
                                  (0, "  ", False), (0, "x" * 4001, False), (0, None, 1)]:
            with self.assertRaises(ValueError):
                await self.edit(index, text, skip)
        for index in range(3):
            await self.edit(index, skipped=True)
        with self.assertRaisesRegex(ValueError, "no segments"):
            await self.app.export(lambda **_: None, self.key["id"], self.key["profile"],
                                  self.config, self.root / "empty.mp3")
