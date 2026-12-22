"""Exercise Windows SAPI, two-language export and handoff without any online TTS."""
import argparse
import json
from pathlib import Path
import re
import sys
import tempfile
import zipfile

import pymupdf

from smoke import Client, verify_audio


def run(engine):
    with tempfile.TemporaryDirectory(prefix="listenpdf-win-") as folder:
        root = Path(folder)
        pdf = root / "demo.pdf"
        with pymupdf.open() as sample:
            page = sample.new_page()
            page.insert_text((72, 90), "Offline reading with a local voice.")
            page.insert_text((72, 180), "This text will be corrected.")
            sample.save(pdf)
        client = Client(engine, root / "library")
        try:
            config = {"provider": "windows", "voice": "en-US", "speed": 90}
            client.call("settings", **config, auto_voice=True)
            doc = client.operation("prepare", source=str(pdf))
            key = {"id": doc["id"], "profile": doc["profile"]}
            client.call("edit_narration", **key, index=1, text="现在测试本地中文朗读。", skipped=False)
            client.call("queue", id=doc["id"], op="add")
            client.call("bookmark", **key, index=1, seconds=.5)
            client.call("start", token="local", index=0, **config, **key)
            durations = [verify_audio(client.audio("local", i)) for i in range(2)]
            assert min(durations) > .5
            pack = root / "offline.zip"
            client.operation("export", **key, **config, destination=str(pack), pack=True)
            with zipfile.ZipFile(pack) as bundle:
                audio = root / "listen.mp3"
                audio.write_bytes(bundle.read("listen.mp3"))
                assert abs(verify_audio(audio) - sum(durations)) < .3
                html = bundle.read("index.html").decode()
                assert "现在测试本地中文朗读。" in html
                token = re.search(r'data-key="([0-9a-f]{64})"', html)[1]
                position = client.call("check_progress", **key, state={
                    "version": 1, "key": token, "index": 1, "seconds": .75})
                assert position == [1, .75]
                print("Windows EN/ZH and offline progress passed", durations)
        finally:
            client.close()
        client = Client(engine, root / "library")
        try:
            state = client.call("bootstrap")
            assert state["queue"] == [doc["id"]] and "api_key" not in json.dumps(state)
            assert client.operation("prepare", doc=doc["id"])["bookmarks"] == {"1": .5}
            print("Bookmarks and queue survived restart.")
        finally:
            client.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--engine", type=Path)
    options = cli.parse_args()
    run([str(options.engine.resolve())] if options.engine else [sys.executable, "backend/main.py"])
