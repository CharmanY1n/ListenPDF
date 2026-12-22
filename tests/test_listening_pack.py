import asyncio
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from backend.listening_pack import PLAYER, progress_key, read_progress
from backend.listening_pack import write_pack
from backend.providers import ffmpeg


class ListeningPackTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipUnless(shutil.which("node"), "Offline player tests require Node.js")
    def test_offline_player_checkpoints_and_resumes_in_background(self):
        script = PLAYER.split("<script>", 1)[1].split("</script>", 1)[0]
        subprocess.run(["node", str(Path(__file__).with_name("offline_player.mjs"))],
                       input=script, text=True, encoding="utf-8", check=True, timeout=15)

    def test_handoff_rejects_wrong_doc_bad_time_or_changed_content(self):
        doc = {"id": "paper", "profile": "academic", "chunks": [
            {"speech_text": "First"}, {"speech_text": "Second", "skipped": True}]}
        state = {"version": 1, "key": progress_key(doc), "index": 0, "seconds": 1.25}
        self.assertEqual(read_progress(doc, state), (0, 1.25))
        for edit in ({"index": True}, {"index": 1}, {"index": -1}, {"seconds": -1}, {"seconds": "x"},
                     {"version": 2}, {"version": True}, {"version": 1.0}, {"key": "other"}):
            with self.assertRaises(ValueError):
                read_progress(doc, state | edit)
        doc["chunks"][0]["override"] = "Changed"
        with self.assertRaises(ValueError):
            read_progress(doc, state)

    async def test_offline_pack_uses_audio_frames_and_safe_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clip = root / "clip.mp3"
            await ffmpeg("-f", "lavfi", "-i", "sine=duration=1:sample_rate=24000",
                         "-q:a", "3", "-f", "mp3", clip)
            target = root / "中文.zip"
            doc = {"id": "doc", "profile": "test", "name": "测试 <title>.pdf", "sections": [{"index": 1, "title": "第二节"}],
                   "progress": {"position": 2, "seconds": .2}}
            chunks = [{"chunk_index": i, "speech_text": "Text", "source_spans": [{"page": i + 1}]}
                      for i in (0, 2)]
            chunks[1]["override"] = "已更正。</button><script>bad()</script>"
            doc["chunks"] = chunks
            await write_pack([clip, clip], target, doc, chunks, "zh")
            with zipfile.ZipFile(target) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertEqual(set(bundle.namelist()), {"listen.mp3", "listen.lrc", "index.html"})
                lyrics = bundle.read("listen.lrc").decode("utf-8")
                self.assertRegex(lyrics, r"^\[00:00\.00\]Text\n\[00:01\.0\d\]已更正。")
                html = bundle.read("index.html").decode("utf-8")
                self.assertNotIn("<script>bad()", html)
                self.assertIn("第二节", html)
                self.assertIn("第 3 页", html)
                self.assertRegex(html, r'data-resume="1\.2\d+"')
                (root / "check.mp3").write_bytes(bundle.read("listen.mp3"))
            await ffmpeg("-xerror", "-i", root / "check.mp3", "-f", "null", "-")

    async def test_cancel_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "existing.zip"
            target.write_bytes(b"keep")
            with patch("backend.listening_pack.merge_mp3", side_effect=asyncio.CancelledError):
                with self.assertRaises(asyncio.CancelledError):
                    await write_pack([root / "clip.mp3"], target, {}, [], "en")
            self.assertEqual(target.read_bytes(), b"keep")
            self.assertEqual(list(root.iterdir()), [target])
