from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

from backend.library import Library


class CollectionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = Library(self.root / "data")
        self.addCleanup(lambda: self.app.database.close())
        self.docs = []
        for i in range(2):
            source = self.root / f"book{i}.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page()
                page.insert_text((80, 120), f"See Figure 1 in chapter {i}.")
                page.insert_text((80, 200), "Figure 1. This diagram shows a relationship.")
                pdf.save(source)
            self.docs.append(await self.app.prepare(None, source=source))

    def restart(self):
        self.app.database.close()
        self.app = Library(self.root / "data")

    async def test_suggestions_validate_segment_ids_and_limit_context(self):
        doc = self.docs[0]
        request = {"doc": doc["id"], "profile": doc["profile"], "index": 0, "kind": "outline"}
        with patch.object(self.app, "ask", return_value='[{"index":0,"title":"Test"}]') as ask:
            result = await self.app.reading_suggestion(None, **request)
            self.assertEqual(result, [{"index": 0, "title": "Test"}])
            self.assertEqual(list(ask.await_args.args[1]["segments"]), ["0", "1"])
            for bad in ("[]", "not JSON", '[{"index":2,"title":"Fake"}]', '[{"index":true,"title":"X"}]'):
                ask.return_value = bad
                with self.assertRaises(ValueError):
                    await self.app.reading_suggestion(None, **request)
            ask.return_value = "Diagram."
            answer = await self.app.reading_suggestion(None, **(request | {"index": 1, "kind": "caption"}))
            self.assertEqual(answer, "Diagram.")
            self.assertEqual(ask.await_args.args[1], {"caption": doc["captions"][1]["text"]})

    async def test_prepare_kokoro_cache_without_extra_export(self):
        app = self.app
        doc = self.docs[0]
        key = {"id": doc["id"], "profile": doc["profile"]}
        await app.dispatch("edit_narration", {**key, "index": 1, "text": None, "skipped": True})
        async def synthesize(text, output, config):
            output.write_bytes(b"audio")

        app.kokoro.generate = synthesize
        request = dict(key, provider="kokoro", voice="af_heart", speed=85)
        token = await app.dispatch("prepare_audio", request)
        await app.operation_tasks["export"]
        self.assertEqual(app.operations[token]["status"], "done")
        self.assertEqual(app.operations[token]["done"], 1)
        self.assertEqual(len(list(app.cache.directory.glob("*.mp3"))), 1)
        self.assertFalse(list(self.root.glob("*.mp3")))
        state = await app.dispatch("start", dict(request, token="test", index=0))
        self.assertEqual([item["status"] for item in state["states"]], ["READY", "SKIPPED"])
        await app.scheduler.stop()

    async def test_service_cache_isolated_by_voice_model_and_url(self):
        app = self.app
        config = app.speech_config({"provider": "api", "voice": "custom", "speed": 85})
        targets = {app.cache.target("word", config)}
        for changes in ({"speech_voice": "a"}, {"speech_model": "test"}, {"speech_base": "http://localhost:9999/v1"}):
            app.settings_update(changes)
            targets.add(app.cache.target("word", config))
        self.assertEqual(len(targets), 4)
        with self.assertRaises(ValueError):
            app.settings_update({"api_key": "do-not-store"})

    async def test_queue_order_survives_restart_and_delete(self):
        a, b = [d["id"] for d in self.docs]
        for doc in (a, b, a):
            await self.app.dispatch("queue", {"id": doc, "op": "add"})
        self.assertEqual(self.app.queue(), [a, b])
        self.assertEqual(await self.app.dispatch("queue", {"id": b, "op": "up"}), [b, a])
        self.restart()
        self.assertEqual(self.app.queue(), [b, a])
        await self.app.dispatch("queue", {"id": b, "op": "down"})
        self.assertEqual(self.app.queue(), [a, b])
        await self.app.dispatch("delete", {"id": a})
        self.assertEqual(self.app.queue(), [b])
        await self.app.dispatch("queue", {"id": b, "op": "remove"})
        self.assertEqual(self.app.queue(), [])
        self.assertEqual(len(self.app.list_documents()), 1)

    async def test_bookmark_position_caption_and_cleanup(self):
        d = self.docs[0]
        args = {"id": d["id"], "profile": d["profile"]}
        for i, seconds in ((0, 3.75), (1, 0)):
            await self.app.dispatch("bookmark", {**args, "index": i, "seconds": seconds})
        self.restart()
        opened = await self.app.prepare(None, doc=d["id"])
        self.assertEqual(opened["bookmarks"], {"0": 3.75, "1": 0})
        self.assertEqual(opened["captions"][1]["page"], 1)
        for index, seconds in ((-1, 1), (3, 1), (True, 0), (0, -1), (0, float("nan"))):
            with self.assertRaises(ValueError):
                await self.app.dispatch("bookmark", {**args, "index": index, "seconds": seconds})
        await self.app.dispatch("edit_narration", {**args, "index": 0, "text": "New.", "skipped": False})
        marks = await self.app.dispatch("bookmark", {**args, "index": 1, "seconds": None})
        self.assertEqual(marks, {"0": 0})
        await self.app.dispatch("delete", {"id": d["id"]})
        self.assertFalse(self.app.database.execute("SELECT 1 FROM bookmarks").fetchone())
