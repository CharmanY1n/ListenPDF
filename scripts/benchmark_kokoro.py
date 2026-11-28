import argparse
import asyncio
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import onnxruntime as ort
from kokoro_onnx import Kokoro

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.providers import ffmpeg

TEXT = [
    "ListenPDF can read from a local model with the network disconnected.",
    "The next English paragraph uses the same in-memory speech model.",
]


async def measure(models, threads):
    options = ort.SessionOptions()
    if threads:
        options.intra_op_num_threads = threads
    start = perf_counter()
    session = ort.InferenceSession(str(models / "kokoro-v1.0.int8.onnx"), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    engine = Kokoro.from_session(session, str(models / "voices-v1.0.bin"))
    load_time = perf_counter() - start
    print(f"{threads or 'default'} threads: load {load_time:.2f}s", flush=True)
    samples = []
    with TemporaryDirectory() as root:
        for text in TEXT:
            tick = perf_counter()
            phones = engine.tokenizer.phonemize(text, "en-us")
            phoneme_time = perf_counter() - tick
            tick = perf_counter()
            waveform, rate = engine.create(phones, voice="af_heart", speed=.85, lang="en-us", is_phonemes=True)
            inference = perf_counter() - tick
            tick = perf_counter()
            await ffmpeg("-f", "f32le", "-ar", rate, "-ac", 1, "-i", "pipe:0",
                         "-c:a", "libmp3lame", "-q:a", 3, "-f", "mp3", Path(root) / "sample.mp3",
                         data=waveform.astype("<f4", copy=False).tobytes())
            encode = perf_counter() - tick
            duration = len(waveform) / rate
            samples.append((phoneme_time + inference + encode) / duration)
            print(f"  G2P {phoneme_time:.2f}s, synthesis {inference:.2f}s, "
                  f"MP3 {encode:.2f}s, audio {duration:.2f}s", flush=True)
    print(f"  median RTF {median(samples):.2f}", flush=True)


async def main(args):
    for threads in args.threads:
        await measure(args.models, threads)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="Measure Kokoro CPU stages. Use 0 for ONNX Runtime's default thread count.")
    cli.add_argument("--models", type=Path, required=True)
    cli.add_argument("--threads", nargs="+", type=int, default=[4])
    asyncio.run(main(cli.parse_args()))
