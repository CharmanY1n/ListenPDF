import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import imageio_ffmpeg
import pymupdf


def verify_audio(path):
    decoded = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path),
                              "-f", "null", "-"], capture_output=True, text=True, check=True)
    duration = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", decoded.stderr)
    hours, minutes, seconds = map(float, duration.groups())
    return hours * 3600 + minutes * 60 + seconds


class Client:
    def __init__(self, engine, root):
        self.child = subprocess.Popen([*engine, "serve", str(root)], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, encoding="utf-8")

    def call(self, action, **args):
        self.child.stdin.write(json.dumps({"action": action, "args": args}) + "\n")
        self.child.stdin.flush()
        line = self.child.stdout.readline()
        if not line:
            raise RuntimeError(f"Sidecar closed: {self.child.poll()}")
        response = json.loads(line)
        if "error" in response:
            raise RuntimeError(response["error"])
        return response["result"]

    def operation(self, action, **args):
        token = self.call(action, **args)
        timeout = time.monotonic() + 180
        while time.monotonic() < timeout:
            state = self.call("operation", token=token)
            if state["status"] == "done":
                return state["result"]
            if state["status"] != "running":
                raise RuntimeError(state)
            time.sleep(.05)
        raise TimeoutError(action)

    def audio(self, token, index):
        timeout = time.monotonic() + 100
        while time.monotonic() < timeout:
            state = self.call("states", token=token)["states"][index]
            if state["status"] == "READY":
                return Path(state["path"])
            if state["status"] == "FAILED":
                raise RuntimeError(state["error"])
            time.sleep(.03)
        raise TimeoutError(f"segment {index}")

    def close(self):
        self.child.stdin.close()
        self.child.wait(timeout=15)
        self.child.stdout.close()
        assert self.child.returncode == 0


def smoke(engine, model):
    with tempfile.TemporaryDirectory(prefix="listenpdf-smoke-") as directory:
        scratch = Path(directory)
        data = scratch / "data"
        pdf = scratch / "英文测试.pdf"
        with pymupdf.open() as sample:
            page = sample.new_page()
            for i, text in enumerate([
                "ListenPDF starts playing as soon as the first paragraph is ready.",
                "The next paragraph is generated and stored in a reusable audio cache.",
                "An exported file contains all the paragraphs in their original order.",
            ]):
                page.insert_text((70, 90 + 80 * i), text)
            sample.save(pdf)
        if model:
            shutil.copytree(model, data / "models")
        client = Client(engine, data)
        try:
            document = client.operation("prepare", source=str(pdf))
            assert len(document["chunks"]) == 3
            args = {"id": document["id"], "profile": document["profile"], "speed": 85}
            for provider, voice in (("edge", "en-US-GuyNeural"), ("kokoro", "am_michael")):
                if provider == "kokoro" and not model:
                    continue
                config = args | {"provider": provider, "voice": voice}
                started = time.perf_counter()
                client.call("start", token=provider, index=0, **config)
                first = client.audio(provider, 0)
                first_latency = time.perf_counter() - started
                first_duration = verify_audio(first)
                second = client.audio(provider, 1)
                assert second != first
                destination = scratch / (provider + " export.mp3")
                client.operation("export", destination=str(destination), **config)
                total_duration = verify_audio(destination)
                assert total_duration > first_duration
                snapshot = client.call("start", token=provider, index=0, **config)
                hits = sum(item["status"] == "READY" for item in snapshot["states"])
                assert hits == 3
                print(f"{provider}: first audio {first_latency:.2f}s, decoded first segment {first_duration:.2f}s, "
                      f"cold RTF {first_latency / first_duration:.2f}, export {total_duration:.2f}s, cache {hits}/3")
            client.call("save", doc=args["id"], profile=args["profile"], position=1, seconds=1.2)
        finally:
            client.close()
        client = Client(engine, data)
        try:
            restored = client.operation("prepare", doc=document["id"])
            assert restored["progress"] == {"position": 1, "seconds": 1.2}
            print("SQLite playback position survived sidecar restart.")
        finally:
            client.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--engine", type=Path)
    cli.add_argument("--model", type=Path)
    options = cli.parse_args()
    engine = [str(options.engine.resolve())] if options.engine else [sys.executable, "backend/main.py"]
    smoke(engine, options.model)
