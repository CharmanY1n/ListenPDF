import asyncio
import json
from pathlib import Path
import sys

if __package__ in {None, ""} and not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.audio import AudioCache, SpeechConfig
from backend.library import Library
from backend.pdf_reader import parse_pdf
from backend.providers import EdgeProvider


async def serve(root):
    transport = sys.stdout
    sys.stdout = sys.stderr
    library = Library(root)
    while line := await asyncio.to_thread(sys.stdin.buffer.readline):
        try:
            request = json.loads(line)
            response = {"result": await library.dispatch(request["action"], request.get("args", {}))}
        except Exception as error:
            response = {"error": str(error) or type(error).__name__}
        print(json.dumps(response, ensure_ascii=True), file=transport, flush=True)
    await library.scheduler.stop()
    for task in list(library.operation_tasks.values()):
        task.cancel()
    await asyncio.gather(*library.operation_tasks.values(), return_exceptions=True)
    library.database.close()


async def standalone(path, output, rate, voice):
    result = await asyncio.to_thread(parse_pdf, Path(path), "academic")
    cache = AudioCache(Path(output), {"edge": EdgeProvider()})
    config = SpeechConfig("edge", voice, 100 + int(rate))
    segments = []
    for chunk in result["chunks"]:
        text = chunk["speech_text"]
        path = await cache.get(text, config)
        segments.append({"page": chunk["source_spans"][0]["page"], "text": text, "path": str(path)})
    print(json.dumps(segments, ensure_ascii=True))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "serve":
        asyncio.run(serve(Path(sys.argv[2]).resolve()))
    elif len(sys.argv) == 5:
        asyncio.run(standalone(*sys.argv[1:]))
    else:
        raise SystemExit("Usage: main.py serve DATA_DIR | PDF OUTPUT_DIR RATE VOICE")
