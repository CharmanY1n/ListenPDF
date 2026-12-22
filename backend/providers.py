import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
from importlib.metadata import version
import os
from pathlib import Path
import ssl
import subprocess
import tempfile

import aiohttp
import certifi
import edge_tts
import imageio_ffmpeg

MODELS = {
    "kokoro-v1.0.int8.onnx": "ae315a79b623f244700e4afb9246c46a26066782e049ba174bf3ba433970ee9c",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"


async def ffmpeg(*args, data=None, capture=False, cwd=None):
    process = await asyncio.create_subprocess_exec(
        imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error", "-y",
        *map(str, args), stdin=asyncio.subprocess.PIPE if data is not None else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE if capture else asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), cwd=cwd,
    )
    try:
        output, error = await process.communicate(data)
    except asyncio.CancelledError:
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise RuntimeError(error.decode("utf-8", errors="replace").strip() or "FFmpeg failed.")
    return output


async def merge_mp3(paths, destination):
    with tempfile.NamedTemporaryFile(mode="w", encoding="ascii", dir=paths[0].parent,
                                     suffix=".ffconcat", delete=False) as file:
        manifest = Path(file.name)
        file.write("ffconcat version 1.0\n")
        file.writelines(f"file {path.name}\n" for path in paths)
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, suffix=".part", delete=False) as file:
            temporary = Path(file.name)
        try:
            # Absolute concat URLs containing '#' truncate the cache path in FFmpeg.
            await ffmpeg("-f", "concat", "-safe", "1", "-i", manifest.name, "-c:a", "copy", "-f", "mp3",
                         temporary.resolve(), cwd=manifest.parent)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)
    finally:
        manifest.unlink(missing_ok=True)


class EdgeProvider:
    revision = "neural-mp3/edge-tts-" + version("edge-tts")

    async def generate(self, text, output, config):
        try:
            async with asyncio.timeout(45):
                connection = edge_tts.Communicate(text, config.voice, rate=f"{config.speed - 100:+d}%",
                                                  connect_timeout=12, receive_timeout=20)
                await connection.save(str(output))
        except (TimeoutError, OSError, aiohttp.ClientError, edge_tts.exceptions.NoAudioReceived) as error:
            detail = str(error).strip()
            raise RuntimeError(f"Edge speech service unavailable. Check the connection and retry. {detail}") from error


class WindowsProvider:
    revision = "windows-sapi/v1"

    @staticmethod
    def render(text, language):
        if os.name != "nt":
            raise ValueError("Windows speech requires Windows.")
        import pythoncom
        from win32com.client.dynamic import Dispatch

        pythoncom.CoInitialize()
        voice = tokens = stream = selected = None
        try:
            voice = Dispatch("SAPI.SpVoice")
            tokens = voice.GetVoices()
            code = "804" if language == "zh-CN" else "409"
            selected = next((tokens.Item(i) for i in range(tokens.Count)
                             if code in tokens.Item(i).GetAttribute("Language").split(";")), None)
            if selected is None:
                raise ValueError("Install the selected Windows speech language or switch to Edge.")
            voice.Voice = selected
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "voice.wav"
                stream = Dispatch("SAPI.SpFileStream")
                stream.Open(str(path), 3, False)
                try:
                    voice.AudioOutputStream = stream
                    voice.Speak(text, 16)  # SVSFIsNotXML: always treat document text as plain text.
                finally:
                    stream.Close()
                return path.read_bytes()
        finally:
            voice = tokens = stream = selected = None
            pythoncom.CoUninitialize()

    async def generate(self, text, output, config):
        samples = await asyncio.to_thread(self.render, text, config.voice)
        await ffmpeg("-f", "wav", "-i", "pipe:0", "-af", f"atempo={config.speed / 100}",
                     "-ar", 24000, "-ac", 1, "-c:a", "libmp3lame", "-q:a", 3, "-f", "mp3", output, data=samples)


class KokoroProvider:
    revision = "kokoro-82m/v1.0-int8-" + MODELS["kokoro-v1.0.int8.onnx"][:12] + "/onnx-" + version("kokoro-onnx")

    def __init__(self, directory):
        self.directory = directory
        self.engine = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kokoro")

    def ready(self):
        return all((self.directory / name).is_file() for name in MODELS)

    def remove(self):
        self.engine = None
        for name in MODELS:
            (self.directory / name).unlink(missing_ok=True)

    async def download(self, progress):
        self.directory.mkdir(parents=True, exist_ok=True)
        async with aiohttp.ClientSession(
            connector=aiohttp.TCPConnector(ssl=ssl.create_default_context(cafile=certifi.where())),
            timeout=aiohttp.ClientTimeout(total=None, sock_connect=20, sock_read=45),
            trust_env=True,
        ) as session:
            for name, expected in MODELS.items():
                target = self.directory / name
                partial = target.with_suffix(".part")
                try:
                    async with session.get(MODEL_URL + name) as response:
                        response.raise_for_status()
                        digest = hashlib.sha256()
                        count = 0
                        with partial.open("wb") as file:
                            async for chunk in response.content.iter_chunked(256 * 1024):
                                file.write(chunk)
                                digest.update(chunk)
                                count += len(chunk)
                                progress(name=name, bytes=count, total_bytes=response.content_length)
                    if digest.hexdigest() != expected:
                        raise ValueError(f"Checksum mismatch for {name}.")
                    partial.replace(target)
                finally:
                    partial.unlink(missing_ok=True)
        return {"ready": self.ready()}

    def render(self, text, config):
        if self.engine is None:
            from kokoro_onnx import Kokoro
            import onnxruntime as ort

            if not self.ready():
                raise ValueError("Download the Kokoro model in Settings before synthesizing.")
            options = ort.SessionOptions()
            options.intra_op_num_threads = min(8, max(1, (os.cpu_count() or 2) // 2))
            session = ort.InferenceSession(str(self.directory / "kokoro-v1.0.int8.onnx"),
                                           sess_options=options, providers=["CPUExecutionProvider"])
            self.engine = Kokoro.from_session(session, str(self.directory / "voices-v1.0.bin"))
        samples, rate = self.engine.create(text, voice=config.voice, speed=config.speed / 100, lang="en-us")
        return samples.astype("<f4", copy=False).tobytes(), rate

    async def generate(self, text, output, config):
        samples, rate = await asyncio.get_running_loop().run_in_executor(self.executor, self.render, text, config)
        await ffmpeg("-f", "f32le", "-ar", rate, "-ac", 1, "-i", "pipe:0",
                     "-c:a", "libmp3lame", "-q:a", 3, "-f", "mp3", output, data=samples)

    async def unload(self):
        # A cancelled playback may have already entered an ONNX call. Wait behind it before deleting model files.
        await asyncio.get_running_loop().run_in_executor(self.executor, self.remove)
