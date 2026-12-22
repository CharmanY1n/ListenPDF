import asyncio
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Protocol

from backend.language import chinese_text


WINDOWS_LANGUAGE_PAIRS = {"zh-CN": "en-US", "en-US": "zh-CN"}

EDGE_LANGUAGE_PAIRS = {
    "en-US-GuyNeural": "zh-CN-YunxiNeural",
    "zh-CN-YunxiNeural": "en-US-GuyNeural",
    "en-US-JennyNeural": "zh-CN-XiaoxiaoNeural",
    "zh-CN-XiaoxiaoNeural": "en-US-JennyNeural",
}


@dataclass(frozen=True)
class SpeechConfig:
    provider: str
    voice: str
    speed: int
    auto_voice: bool = False

    def __post_init__(self):
        voices = {
            "edge": ("en-US-GuyNeural", "en-US-JennyNeural", "zh-CN-XiaoxiaoNeural", "zh-CN-YunxiNeural"),
            "kokoro": ("am_michael", "af_heart"),
            "windows": WINDOWS_LANGUAGE_PAIRS,
            "api": ("custom",),
        }
        if self.voice not in voices.get(self.provider, ()):
            raise ValueError("Choose a voice supported by the selected engine.")
        if type(self.speed) is not int or not 60 <= self.speed <= 120:
            raise ValueError("Generation speed must be between 60% and 120%.")
        if type(self.auto_voice) is not bool:
            raise ValueError("Invalid automatic voice setting.")

    def for_text(self, text):
        if not self.auto_voice or self.provider not in ("edge", "windows"):
            return self
        pairs = WINDOWS_LANGUAGE_PAIRS if self.provider == "windows" else EDGE_LANGUAGE_PAIRS
        voice = self.voice
        if chinese_text(text) != voice.startswith("zh-CN") and any(character.isalpha() for character in text):
            voice = pairs[voice]
        return SpeechConfig(self.provider, voice, self.speed)

    def supports(self, text):
        return self.provider != "kokoro" or not chinese_text(text)


class TTSProvider(Protocol):
    revision: str

    async def generate(self, text: str, output: Path, config: SpeechConfig) -> None: ...


class AudioCache:
    def __init__(self, directory, providers, record=None):
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.providers = providers
        self.record = record
        self.lock = asyncio.Lock()

    def target(self, text, config):
        config = config.for_text(text)
        voice_settings = {"provider": config.provider, "voice": config.voice, "speed": config.speed}
        key = json.dumps([voice_settings, self.providers[config.provider].revision, "mp3", text],
                         ensure_ascii=False, sort_keys=True)
        return self.directory / (hashlib.sha256(key.encode()).hexdigest() + ".mp3")

    def lookup(self, text, config):
        if not config.supports(text):
            return None
        target = self.target(text, config)
        try:
            return target if target.stat().st_size else None
        except FileNotFoundError:
            return None

    async def get(self, text, config):
        config = config.for_text(text)
        if not config.supports(text):
            raise ValueError("Kokoro currently reads English. Select Edge for Mandarin speech.")
        async with self.lock:
            target = self.lookup(text, config)
            if target is not None:
                return target
            target = self.target(text, config)
            with tempfile.NamedTemporaryFile(dir=self.directory, suffix=".part", delete=False) as file:
                temporary = Path(file.name)
            try:
                await self.providers[config.provider].generate(text, temporary, config)
                if not temporary.stat().st_size:
                    raise RuntimeError("The speech engine returned empty audio.")
                temporary.replace(target)
                if self.record:
                    self.record(target, config)
                return target
            finally:
                temporary.unlink(missing_ok=True)


class Scheduler:
    """One synthesis worker, with the current segment ahead of bounded lookahead."""

    def __init__(self, cache, window=4, attempts=2, record=None):
        self.cache, self.window, self.attempts, self.record = cache, window, attempts, record
        self.states = []
        self.texts = []
        self.config = None
        self.session = None
        self.cursor = 0
        self.order, self.ranks = [], {}
        self.worker = None
        self.in_flight = None
        self.active = False
        self.revision = 0
        self.changed_at = []

    def update(self, index, status, path=None, error=None):
        self.revision += 1
        self.changed_at[index] = self.revision
        self.states[index] = {"index": index, "status": status,
                              "path": str(path) if path else None, "error": error}
        if self.record:
            self.record(self.session, index, self.states[index])

    async def start(self, session, texts, config, index, order=None):
        await self.stop()
        self.order = list(range(len(texts))) if order is None else order
        self.ranks = {position: rank for rank, position in enumerate(self.order)}
        self.session, self.texts, self.config = session, texts, config
        self.states = []
        self.revision = 0
        self.changed_at = [0] * len(texts)
        for position, text in enumerate(texts):
            if text is None:
                self.states.append({"index": position, "status": "SKIPPED", "path": None, "error": None})
                continue
            path = self.cache.lookup(text, config)
            self.states.append({"index": position, "status": "READY" if path else "PENDING",
                                "path": str(path) if path else None, "error": None})
        self.active = True
        await self.focus(index)

    async def focus(self, index):
        if not 0 <= index < len(self.texts):
            return
        self.cursor = index
        if self.in_flight is not None and (self.in_flight not in self.positions()
                or (self.ranks[index] < self.ranks[self.in_flight] and self.states[index]["status"] in {"PENDING", "CANCELLED"})):
            await self.cancel_worker()
        self.kick()

    def positions(self):
        positions = []
        for rank in range(self.ranks.get(self.cursor, 0), len(self.order)):
            index = self.order[rank]
            if self.texts[index] is not None:
                positions.append(index)
                if len(positions) >= self.window:
                    break
        return positions

    def kick(self):
        if self.active and (self.worker is None or self.worker.done()):
            self.worker = asyncio.create_task(self.run())

    async def retry(self, index):
        if 0 <= index < len(self.states) and self.states[index]["status"] in {"FAILED", "CANCELLED"}:
            self.update(index, "PENDING")
        self.active = True
        await self.focus(index)

    async def cancel_worker(self):
        if self.worker is not None and not self.worker.done():
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
        self.worker = None

    async def stop(self):
        if self.active:
            self.revision += 1
        self.active = False
        await self.cancel_worker()
        for index in self.positions():
            if self.states[index]["status"] == "PENDING":
                self.update(index, "CANCELLED")

    async def run(self):
        while self.active:
            index = next((i for i in self.positions()
                          if self.states[i]["status"] in {"PENDING", "CANCELLED"}), None)
            if index is None:
                return
            self.in_flight = index
            self.update(index, "GENERATING")
            try:
                for attempt in range(self.attempts):
                    try:
                        path = await self.cache.get(self.texts[index], self.config)
                        self.update(index, "READY", path)
                        break
                    except Exception as error:
                        if attempt + 1 == self.attempts:
                            self.update(index, "FAILED", error=str(error) or type(error).__name__)
                        else:
                            await asyncio.sleep(0.6 * (attempt + 1))
            except asyncio.CancelledError:
                self.update(index, "CANCELLED")
                raise
            finally:
                self.in_flight = None
