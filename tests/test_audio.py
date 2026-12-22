import asyncio
from pathlib import Path
import tempfile
import unittest

from backend.audio import AudioCache, Scheduler, SpeechConfig


class ControlledVoice:
    revision = "test"
    def __init__(self):
        self.calls = []
        self.gates = asyncio.Queue()
        self.fail = set()

    async def generate(self, text, output, config):
        self.calls.append(text)
        gate = asyncio.Event()
        await self.gates.put((text, gate))
        await gate.wait()
        if text in self.fail:
            raise ValueError("provider offline")
        output.write_bytes(b"test audio")


class AudioTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.voice = ControlledVoice()
        self.cache = AudioCache(Path(self.temp.name), {"edge": self.voice})
        self.scheduler = Scheduler(self.cache, window=2, attempts=1)
        self.config = SpeechConfig("edge", "en-US-GuyNeural", 85)

    async def asyncTearDown(self):
        await self.scheduler.stop()
        self.temp.cleanup()

    async def gate(self, name):
        text, gate = await asyncio.wait_for(self.voice.gates.get(), 2)
        self.assertEqual(name, text)
        return gate

    async def wait_for(self, index, status):
        async def wait():
            while self.scheduler.states[index]["status"] != status:
                await asyncio.sleep(0.001)
        await asyncio.wait_for(wait(), 2)

    def test_automatic_edge_voice_routes_per_segment_and_reuses_explicit_cache(self):
        english = "The introduction includes 中文 and other technical terms."
        chinese = "模型读取 PDF，可以连续朗读。"
        auto = SpeechConfig("edge", "en-US-JennyNeural", 85, auto_voice=True)
        mandarin = SpeechConfig("edge", "zh-CN-XiaoxiaoNeural", 85)
        self.assertEqual(auto.for_text(chinese), mandarin)
        self.assertEqual(auto.for_text(english).voice, "en-US-JennyNeural")
        self.assertEqual(mandarin.for_text(english), mandarin)
        self.assertEqual(self.cache.target(chinese, auto), self.cache.target(chinese, mandarin))
        self.assertNotEqual(self.cache.target(chinese, auto), self.cache.target(chinese, self.config))
        self.assertEqual(SpeechConfig("edge", "zh-CN-YunxiNeural", 85, True).for_text("123").voice,
                         "zh-CN-YunxiNeural")

    def test_windows_voice_routing(self):
        config = SpeechConfig("windows", "en-US", 90, True)
        self.assertEqual(config.for_text("这是一段中文。"), SpeechConfig("windows", "zh-CN", 90))
        self.assertEqual(config.for_text("English text.").voice, "en-US")
        self.assertEqual(SpeechConfig("windows", "zh-CN", 85).for_text("Hello.").voice, "zh-CN")

    async def test_chinese_kokoro_does_not_reuse_an_english_voice_or_switch_engines(self):
        text = "中文不应通过英文语音合成。"
        local = SpeechConfig("kokoro", "am_michael", 85, True)
        self.assertIsNone(self.cache.lookup(text, local))
        with self.assertRaisesRegex(ValueError, "Kokoro currently reads English"):
            await self.cache.get(text, local)
        self.assertEqual(self.voice.calls, [])

    async def test_reordered_prefetch_keeps_original_indices(self):
        await self.scheduler.start(1, ["caption", "one", "two"], self.config, 1, order=[1, 0, 2])
        (await self.gate("one")).set()
        (await self.gate("caption")).set()
        await self.wait_for(0, "READY")
        self.assertEqual(self.voice.calls, ["one", "caption"])
        await self.scheduler.focus(0)
        (await self.gate("two")).set()

    async def test_first_audio_before_next_and_bounded_lookahead(self):
        await self.scheduler.start(1, ["one", "two", "three"], self.config, 0)
        (await self.gate("one")).set()
        next_gate = await self.gate("two")
        self.assertEqual(self.scheduler.states[0]["status"], "READY")
        self.assertEqual(self.scheduler.states[1]["status"], "GENERATING")
        next_gate.set()
        await self.wait_for(1, "READY")
        self.assertEqual(self.voice.calls, ["one", "two"])
        await self.scheduler.focus(1)
        await self.gate("three")

    async def test_seek_cancel_failure_retry_and_reuse(self):
        self.voice.fail.add("three")
        await self.scheduler.start(1, ["one", "two", "three"], self.config, 0)
        await self.gate("one")
        await self.scheduler.focus(2)
        self.assertEqual(self.scheduler.states[0]["status"], "CANCELLED")
        (await self.gate("three")).set()
        await self.wait_for(2, "FAILED")
        self.voice.fail.clear()
        await self.scheduler.retry(2)
        (await self.gate("three")).set()
        await self.wait_for(2, "READY")
        await self.scheduler.start(2, ["three"], self.config, 0)
        self.assertEqual(self.scheduler.states[0]["status"], "READY")
        self.assertEqual(self.voice.calls, ["one", "three", "three"])
        other = SpeechConfig("edge", "en-US-GuyNeural", 100)
        self.assertIsNone(self.cache.lookup("three", other))
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), 1)

    async def test_stop_cleans_temp_and_cannot_publish_old_audio(self):
        await self.scheduler.start(1, ["one"], self.config, 0)
        gate = await self.gate("one")
        await self.scheduler.stop()
        gate.set()
        await asyncio.sleep(0)
        self.assertEqual(self.scheduler.states[0]["status"], "CANCELLED")
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    async def test_new_document_isolates_running_generation(self):
        await self.scheduler.start("old", ["old paragraph"], self.config, 0)
        old = await self.gate("old paragraph")
        await self.scheduler.start("new", ["new paragraph"], self.config, 0)
        old.set()
        (await self.gate("new paragraph")).set()
        await self.wait_for(0, "READY")
        self.assertEqual(self.scheduler.session, "new")
        self.assertIsNone(self.cache.lookup("old paragraph", self.config))
        self.assertIsNotNone(self.cache.lookup("new paragraph", self.config))
