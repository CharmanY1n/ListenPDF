from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
import unittest

from aiohttp import web
import pymupdf

from backend.library import Library
from backend.local_model import explain_with_ollama


@asynccontextmanager
async def model_server(show, chat):
    app = web.Application()
    app.router.add_post("/api/show", show)
    app.router.add_post("/api/chat", chat)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        yield runner.addresses[0][1]
    finally:
        await runner.cleanup()


class LocalModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_is_opt_in_and_only_receives_the_selected_excerpt(self):
        requests = []

        async def show(request):
            requests.append(await request.json())
            return web.json_response({"model_info": {"general.architecture": "test"}})

        async def chat(request):
            requests.append(await request.json())
            return web.json_response({"message": {"content": "Calibration compares predictions with observed outcomes."}})

        async with model_server(show, chat) as port:
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                pdf = root / "test.pdf"
                with pymupdf.open() as document:
                    page = document.new_page()
                    page.insert_text((70, 100), "The paper compares calibration across its prediction tasks.")
                    page.insert_text((70, 180), "The unrelated second paragraph must stay out of the request.")
                    document.save(pdf)
                library = Library(root / "data")
                try:
                    opened = await library.prepare(lambda **_: None, source=pdf)
                    args = {"doc": opened["id"], "profile": opened["profile"], "index": 0, "term": "calibration"}
                    self.assertIsNone(await library.dispatch("explain_term", args))
                    with self.assertRaisesRegex(ValueError, "Set an Ollama model"):
                        await library.model_term(lambda **_: None, **args)
                    self.assertEqual(requests, [])
                    with self.assertRaisesRegex(ValueError, "valid Ollama"):
                        library.settings_update({"ollama_port": "11434@somewhere"})
                    library.settings_update({"ollama_port": port, "ollama_model": "paper-test:1"})
                    token = await library.dispatch("model_term", args)
                    await library.operation_tasks["term model"]
                    self.assertEqual(library.operations[token]["status"], "done", library.operations[token])
                    self.assertIn("observed outcomes", library.operations[token]["result"])
                    pending = await library.dispatch("model_term", args)
                    cancelled = await library.dispatch("cancel_operation", {"token": pending})
                    self.assertEqual(cancelled["status"], "cancelled")
                    self.assertNotIn("term model", library.operation_tasks)
                finally:
                    library.database.close()
                reopened = Library(root / "data")
                try:
                    self.assertEqual(reopened.settings["ollama_model"], "paper-test:1")
                    self.assertEqual(reopened.settings["ollama_port"], port)
                finally:
                    reopened.database.close()

        metadata, generation = requests
        self.assertEqual(metadata, {"model": "paper-test:1"})
        self.assertFalse(generation["stream"])
        self.assertEqual(json.loads(generation["messages"][1]["content"]), {
            "term": "calibration", "excerpt": "The paper compares calibration across its prediction tasks.",
        })

    async def test_cloud_model_metadata_prevents_sending_the_excerpt(self):
        async def show(_request):
            return web.json_response({"remote_host": "https://ollama.com", "model_info": {"general.architecture": "test"}})

        async def chat(_request):
            self.fail("The excerpt must not reach a cloud-backed model")

        async with model_server(show, chat) as port:
            with self.assertRaisesRegex(ValueError, "downloaded local Ollama model"):
                await explain_with_ollama("an-alias", port, "test", "PDF excerpt", "en")

    async def test_missing_model_error_and_metadata_redirect_are_handled(self):
        async def show(request):
            data = await request.json()
            if data["model"] == "missing":
                return web.Response(status=404)
            raise web.HTTPTemporaryRedirect(location="/api/chat")

        async def chat(_request):
            self.fail("Model metadata redirects must not be followed")

        async with model_server(show, chat) as port:
            with self.assertRaisesRegex(ValueError, "model not found"):
                await explain_with_ollama("missing", port, "test", "PDF excerpt", "en")
            with self.assertRaisesRegex(ValueError, "could not complete"):
                await explain_with_ollama("redirected", port, "test", "PDF excerpt", "en")
