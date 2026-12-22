import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from aiohttp import web

from backend.services import endpoint, completion, credential_name, SpeechAPI
from backend.audio import SpeechConfig


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    def test_destinations_and_separate_credentials(self):
        for value in ("http://example.com", "https://a:b@example.com", "file:///etc", "https://host/v1?key=abc",
                      "https://example.com/#fragment", "http://127.0.0.1.example.com", "https://host:bad"):
            with self.assertRaises(ValueError):
                endpoint(value)
        self.assertEqual(endpoint("https://example.com/v1/"), "https://example.com/v1")
        self.assertEqual(endpoint("http://localhost:1234/v1"), "http://localhost:1234/v1")
        self.assertNotEqual(credential_name("speech", "https://a/v1"), credential_name("openai", "https://a/v1"))
        self.assertNotEqual(credential_name("openai", "https://a/v1"), credential_name("openai", "https://b/v1"))

    async def test_protocols_and_speech(self):
        requests = []

        async def reply(request):
            data = await request.json()
            requests.append((request.path, request.headers, data))
            if data["model"] == "redirect":
                raise web.HTTPTemporaryRedirect(location="/v1/messages")
            if request.path.endswith("/messages"):
                return web.json_response({"content": [{"type": "text", "text": "Claude answer."}]})
            if request.path.endswith("/speech"):
                return web.Response(body=b"ID3test", content_type="audio/mpeg")
            return web.json_response({"choices": [{"message": {"content": "GPT answer."}}]})

        app = web.Application()
        app.router.add_post("/{tail:.*}", reply)
        runner = web.AppRunner(app)
        await runner.setup()
        self.addAsyncCleanup(runner.cleanup)
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        base = f"http://127.0.0.1:{runner.addresses[0][1]}/v1"
        with patch("backend.services.read_key", return_value="dummy"):
            for api, text in (("openai", "GPT"), ("anthropic", "Claude")):
                result = await completion(api, base, "model", "Explain.", {"term": "cat"})
                self.assertIn(text, result)
            with self.assertRaisesRegex(ValueError, "307"):
                await completion("openai", base, "redirect", "Explain.", {})
            self.assertEqual(len(requests), 3)
            with tempfile.TemporaryDirectory() as temp:
                target = Path(temp) / "speech.mp3"
                with patch("backend.services.ffmpeg") as convert:
                    await SpeechAPI(base, "test", "alloy").generate("Hello", target, SpeechConfig("api", "custom", 85))
                    self.assertEqual(convert.await_args.kwargs["data"], b"ID3test")
        self.assertEqual(requests[0][0], "/v1/chat/completions")
        self.assertEqual(requests[0][1]["Authorization"], "Bearer dummy")
        self.assertEqual(json.loads(requests[0][2]["messages"][-1]["content"]), {"term": "cat"})
        self.assertEqual(requests[1][0], "/v1/messages")
        self.assertEqual(requests[1][1]["x-api-key"], "dummy")
        self.assertEqual(requests[-1][0], "/v1/audio/speech")
        self.assertEqual(requests[-1][2]["voice"], "alloy")
