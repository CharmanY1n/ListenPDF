from pathlib import Path
import tempfile
import unittest

import pymupdf

from backend.library import Library
from backend.reading_aids import caption_references, citation_order, explain_term


def chunk(text, page, paragraph=0):
    return {"speech_text": text, "source_spans": [{"page": page, "paragraph_id": paragraph, "bbox": (10, 10, 80, 24)}]}


class ReadingAidsTests(unittest.TestCase):
    def test_captions_move_once_after_first_audible_reference(self):
        items = [chunk("Figure 2: Results.", 1), chunk("See Figure 2 and Table 1.", 2),
                 chunk("Ordinary text.", 3), chunk("See Table 1 again.", 4),
                 chunk("Table 1: Numbers.", 5), chunk("Continued.", 5)]
        _, refs = caption_references(items)
        self.assertEqual(citation_order(items, refs), [1, 0, 4, 5, 2, 3])
        items[1]["skipped"] = True
        self.assertEqual(citation_order(items, refs), list(range(6)))

    def test_cross_page_caption_reference_deduplicates_and_keeps_continuation(self):
        chunks = [
            chunk("See Fig. 1a, Figure 1, and Table 2.", 1),
            chunk("Table 2: The measured values.", 2),
            chunk("Figure 1: Layout of the system.", 3),
            chunk("This continues the same caption.", 3),
            chunk("图3：系统运行过程。", 4),
            chunk("运行过程如图3所示。", 5),
        ]
        captions, references = caption_references(chunks)
        self.assertEqual(references, {0: [2, 1], 5: [4]})
        self.assertEqual(captions[2]["page"], 3)
        self.assertIn("continues the same caption", captions[2]["text"])
        self.assertEqual(captions[4]["label"], "图3")

    def test_duplicate_caption_labels_are_ambiguous(self):
        chunks = [chunk("See Figure 1.", 1), chunk("Figure 1: Main results.", 2), chunk("Figure 1: Other results.", 3)]
        self.assertEqual(caption_references(chunks), ({}, {}))

    def test_term_lookup_prefers_nearby_explicit_definitions(self):
        chunks = [
            chunk("We study a large language model (LLM).", 1),
            chunk("梯度是指函数在各坐标方向上的偏导数组成的向量。这里是下一句。", 2),
            chunk("A local linear method (LLM) approximates the function.", 3),
            chunk("Recall refers to the fraction of relevant items retrieved. Precision is separate.", 4),
        ]
        self.assertEqual(explain_term(chunks, "LLM", 0)["text"], "large language model")
        self.assertEqual(explain_term(chunks, "LLM", 2)["page"], 3)
        self.assertEqual(explain_term(chunks, "梯度", 1)["text"], "梯度是指函数在各坐标方向上的偏导数组成的向量。")
        self.assertEqual(explain_term(chunks, "recall", 1)["text"], "Recall refers to the fraction of relevant items retrieved.")
        self.assertIsNone(explain_term(chunks, "Precision", 3))


class ReadingAidsLibraryTests(unittest.IsolatedAsyncioTestCase):
    async def test_caption_preview_uses_original_caption_and_keeps_playback_position(self):
        class TestVoice:
            revision = "test-voice"

            async def generate(self, text, output, config):
                self.text = text
                output.write_bytes(b"test-audio")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "sample.pdf"
            with pymupdf.open() as pdf:
                pdf.new_page().insert_text((70, 120), "Please refer to Figure 1 for details.")
                pdf.new_page().insert_text((70, 150), "Figure 1: A sample diagram for the test.")
                pdf.save(source)
            app = Library(root / "library")
            voice = TestVoice()
            app.cache.providers["edge"] = voice
            try:
                doc = await app.prepare(lambda **_: None, source=source)
                reference = doc["caption_references"][0][0]
                app.save(doc["id"], doc["profile"], 0, 2.0)
                operation = await app.dispatch("caption_preview", {
                    "doc": doc["id"], "profile": doc["profile"], "index": reference,
                    "provider": "edge", "voice": "en-US-GuyNeural", "speed": 85,
                })
                await app.operation_tasks["voice preview"]
                result = app.operations[operation]
                self.assertEqual(result["status"], "done", result)
                self.assertEqual(voice.text, "Figure 1: A sample diagram for the test.")
                self.assertTrue(Path(result["result"]).is_file())
                self.assertEqual(app.get_document(doc["id"], doc["profile"])["progress"], {"position": 0, "seconds": 2})
            finally:
                await app.scheduler.stop()
                app.database.close()
