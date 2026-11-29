import asyncio
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import time
from uuid import uuid4
import webbrowser

from backend.audio import AudioCache, Scheduler, SpeechConfig
from backend.link_import import fetch_pdf, public_url
from backend.local_model import explain_with_ollama, valid_model, valid_port
from backend.paper_sources import search_arxiv, search_zotero, zotero_pdf_path
from backend.pdf_reader import parse_pdf
from backend.providers import EdgeProvider, KokoroProvider, merge_mp3
from backend.reading_aids import caption_references, explain_term, find_caption, normalize_term

DEFAULTS = {
    "provider": "edge", "voice": "en-US-GuyNeural", "speed": 85, "playback_rate": 1,
    "mode": "academic", "parser": "pymupdf", "mineru": "", "theme": "system", "ui_language": "en",
    "ocr_language": "en",
    "auto_voice": True,
    "ollama_model": "", "ollama_port": 11434,
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, added REAL NOT NULL, opened REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS editions (
    doc TEXT REFERENCES documents(id) ON DELETE CASCADE, profile TEXT, metadata TEXT NOT NULL,
    PRIMARY KEY (doc, profile)
);
CREATE TABLE IF NOT EXISTS chunks (
    doc TEXT, profile TEXT, position INTEGER, content TEXT NOT NULL,
    PRIMARY KEY (doc, profile, position),
    FOREIGN KEY (doc, profile) REFERENCES editions(doc, profile) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS playback (
    doc TEXT, profile TEXT, position INTEGER NOT NULL, seconds REAL NOT NULL, updated REAL NOT NULL,
    PRIMARY KEY (doc, profile),
    FOREIGN KEY (doc, profile) REFERENCES editions(doc, profile) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS jobs (
    doc TEXT, profile TEXT, config TEXT, position INTEGER, status TEXT NOT NULL, error TEXT,
    PRIMARY KEY (doc, profile, config, position),
    FOREIGN KEY (doc, profile) REFERENCES editions(doc, profile) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS audio (
    name TEXT PRIMARY KEY, config TEXT NOT NULL, bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY, value TEXT NOT NULL
);
"""


def store_pdf(source, directory):
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as file:
        temporary = Path(file.name)
        try:
            with Path(source).open("rb") as original:
                while data := original.read(1024 * 1024):
                    file.write(data)
                    digest.update(data)
            file.close()
            identifier = digest.hexdigest()
            target = directory / (identifier + ".pdf")
            created = not target.exists()
            if created:
                temporary.replace(target)
            return identifier, target, created
        finally:
            file.close()
            temporary.unlink(missing_ok=True)


class Library:
    def __init__(self, root):
        self.root = root
        self.documents = root / "documents"
        self.documents.mkdir(parents=True, exist_ok=True)
        self.database = sqlite3.connect(root / "library.sqlite3", isolation_level=None)
        self.database.row_factory = sqlite3.Row
        self.database.execute("PRAGMA foreign_keys = ON")
        self.database.execute("PRAGMA journal_mode = WAL")
        self.database.executescript(SCHEMA)
        self.database.execute("UPDATE jobs SET status = 'CANCELLED' WHERE status = 'GENERATING'")
        self.settings = DEFAULTS | {row["key"]: json.loads(row["value"])
                                    for row in self.database.execute("SELECT * FROM settings")}
        self.kokoro = KokoroProvider(root / "models")
        self.cache = AudioCache(root / "audio", {"edge": EdgeProvider(), "kokoro": self.kokoro}, self.record_audio)
        self.scheduler = Scheduler(self.cache, record=self.record_job)
        self.operations = {}
        self.operation_tasks = {}
        self.next_arxiv_request = 0.0
        self.active = None

    def record_audio(self, path, config):
        self.database.execute("INSERT OR REPLACE INTO audio VALUES (?,?,?)",
                              (path.name, json.dumps(asdict(config)), path.stat().st_size))

    def record_job(self, token, index, state):
        if self.active and self.active["token"] == token:
            entry = self.active
            self.database.execute("INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?)", (
                entry["id"], entry["profile"], entry["config"], index, state["status"], state["error"]
            ))

    def list_documents(self):
        return [dict(row) for row in self.database.execute("""
            SELECT id, name, opened, COALESCE((
                SELECT position + 1 FROM playback WHERE doc = documents.id ORDER BY updated DESC LIMIT 1
            ), 0) AS last_segment FROM documents ORDER BY opened DESC
        """)]

    def get_document(self, doc, profile):
        row = self.database.execute(
            "SELECT d.name, e.metadata FROM documents d JOIN editions e ON e.doc = d.id WHERE d.id = ? AND profile = ?",
            (doc, profile),
        ).fetchone()
        if row is None:
            raise ValueError("Open and parse the document first.")
        progress = self.database.execute("SELECT position, seconds FROM playback WHERE doc = ? AND profile = ?",
                                         (doc, profile)).fetchone()
        chunks = []
        for item in self.database.execute("SELECT position, content FROM chunks WHERE doc = ? AND profile = ? ORDER BY position",
                                          (doc, profile)):
            index = item["position"]
            chunks.append(json.loads(item["content"]) | {
                "document_id": doc, "chunk_id": f"{doc}:{profile}:{index}", "chunk_index": index,
                "audio_path": None, "duration_ms": None, "status": "PENDING",
            })
        return json.loads(row["metadata"]) | {
            "id": doc, "profile": profile, "name": row["name"],
            "path": str(self.documents / (doc + ".pdf")), "chunks": chunks,
            "progress": dict(progress) if progress else {"position": 0, "seconds": 0},
        }

    async def prepare(self, progress, doc=None, source=None, display_name=None):
        mode, parser, mineru = (self.settings[k] for k in ("mode", "parser", "mineru"))
        ocr_language = self.settings["ocr_language"]
        parser_path = hashlib.sha256(mineru.encode()).hexdigest()[:12] if mineru and parser != "pymupdf" else ""
        if parser != "pymupdf" and ocr_language != "en":
            parser_path += f":ocr={ocr_language}"
        revision = 4 if mode == "academic" else 3
        profile = f"{revision}/{mode}/{parser}/{parser_path}"
        created = False
        if source:
            source = Path(source)
            if source.suffix.lower() != ".pdf":
                raise ValueError("Choose a PDF file.")
            doc, path, created = await asyncio.to_thread(store_pdf, source, self.documents)
            name = display_name or source.name
        else:
            row = self.database.execute("SELECT name FROM documents WHERE id = ?", (doc,)).fetchone()
            if row is None:
                raise ValueError("This document is no longer in the library.")
            name = row["name"]
            path = self.documents / (doc + ".pdf")

        try:
            existing = self.database.execute("SELECT 1 FROM editions WHERE doc = ? AND profile = ?",
                                             (doc, profile)).fetchone()
            stored = self.get_document(doc, profile) if existing else None
            failed_fallback = stored and parser == "auto" and stored["parser"] == "pymupdf" and any(
                warning.startswith("MinerU fallback unavailable") for warning in stored["warnings"]
            )
            if not existing or failed_fallback:
                parsed = await asyncio.to_thread(parse_pdf, path, mode, parser, mineru or None, ocr_language)
                chunks = parsed.pop("chunks")
                self.database.execute("BEGIN")
                try:
                    now = time.time()
                    self.database.execute("INSERT OR IGNORE INTO documents VALUES (?,?,?,?)", (doc, name, now, now))
                    self.database.execute("INSERT INTO editions VALUES (?,?,?) ON CONFLICT(doc, profile) "
                                          "DO UPDATE SET metadata = excluded.metadata", (doc, profile, json.dumps(parsed)))
                    if existing:
                        self.database.execute("DELETE FROM chunks WHERE doc = ? AND profile = ?", (doc, profile))
                        self.database.execute("DELETE FROM jobs WHERE doc = ? AND profile = ?", (doc, profile))
                        if parsed["parser"] != stored["parser"]:
                            self.database.execute("DELETE FROM playback WHERE doc = ? AND profile = ?", (doc, profile))
                    self.database.executemany("INSERT INTO chunks VALUES (?,?,?,?)", (
                        (doc, profile, index, json.dumps(chunk)) for index, chunk in enumerate(chunks)
                    ))
                    if not existing and chunks:
                        self.restore_previous_progress(doc, profile, parsed["parser"], chunks)
                    self.database.execute("COMMIT")
                except Exception:
                    self.database.execute("ROLLBACK")
                    raise
            self.database.execute("UPDATE documents SET opened = ? WHERE id = ?", (time.time(), doc))
        except Exception:
            if created and not self.database.execute("SELECT 1 FROM documents WHERE id = ?", (doc,)).fetchone():
                path.unlink(missing_ok=True)
            raise
        document = self.get_document(doc, profile)
        captions, references = caption_references(document["chunks"])
        return document | {"captions": captions, "caption_references": references}

    async def import_link(self, progress, value):
        with tempfile.TemporaryDirectory(dir=self.root, prefix="import-") as directory:
            source = Path(directory) / "download.pdf"
            result = await fetch_pdf(value, source)
            if "name" not in result:
                return result
            return await self.prepare(progress, source=source, display_name=result["name"])

    async def import_zotero(self, progress, key):
        return await self.prepare(progress, source=await zotero_pdf_path(key))

    async def find_papers(self, progress, source, value):
        if source == "arxiv":
            await asyncio.sleep(max(0, self.next_arxiv_request - time.monotonic()))
            self.next_arxiv_request = time.monotonic() + 3
            return await search_arxiv(value)
        return await search_zotero(value)

    def restore_previous_progress(self, doc, profile, parser, chunks):
        revision, settings = profile.split("/", 1)
        for older_revision in range(int(revision) - 1, 1, -1):
            row = self.database.execute("""
                SELECT p.seconds, c.content, e.metadata FROM playback p
                JOIN chunks c ON (c.doc, c.profile, c.position) = (p.doc, p.profile, p.position)
                JOIN editions e ON (e.doc, e.profile) = (p.doc, p.profile)
                WHERE p.doc = ? AND p.profile = ?
            """, (doc, f"{older_revision}/{settings}")).fetchone()
            if row is not None and json.loads(row["metadata"])["parser"] == parser:
                break
        else:
            return
        previous = json.loads(row["content"])
        if not previous["source_spans"]:
            return
        anchor = previous["source_spans"][0]
        ranked = []
        for index, chunk in enumerate(chunks):
            for span in chunk["source_spans"]:
                if span["page"] == anchor["page"]:
                    x0, y0 = span["bbox"][:2]
                    distance = abs(x0 - anchor["bbox"][0]) + abs(y0 - anchor["bbox"][1])
                    ranked.append((chunk["speech_text"] != previous["speech_text"], distance, index))
        if ranked:
            changed, _, index = min(ranked)
            self.database.execute("INSERT INTO playback VALUES (?,?,?,?,?)",
                                  (doc, profile, index, 0 if changed else row["seconds"], time.time()))

    def begin(self, kind, run, **args):
        if kind in self.operation_tasks:
            raise ValueError(f"A {kind} operation is already running.")
        previous = next((key for key, value in self.operations.items() if value["kind"] == kind), None)
        if previous:
            self.operations.pop(previous)
        token = uuid4().hex
        state = {"kind": kind, "status": "running"}
        self.operations[token] = state

        def progress(**updates):
            state.update(updates)

        async def perform():
            try:
                state.update(status="done", result=await run(progress, **args))
            except asyncio.CancelledError:
                state.update(status="cancelled")
                raise
            except Exception as error:
                state.update(status="error", error=str(error) or type(error).__name__)
            finally:
                self.operation_tasks.pop(kind, None)

        self.operation_tasks[kind] = asyncio.create_task(perform())
        return token

    def settings_update(self, changes):
        if not changes.keys() <= DEFAULTS.keys():
            raise ValueError("Unknown setting.")
        merged = self.settings | changes
        SpeechConfig(*(merged[k] for k in ("provider", "voice", "speed", "auto_voice")))
        if not valid_model(merged["ollama_model"]) or not valid_port(merged["ollama_port"]):
            raise ValueError("Enter a valid Ollama model name and port.")
        if (merged["mode"] not in {"original", "academic"} or merged["parser"] not in {"pymupdf", "auto", "mineru"}
                or merged["ocr_language"] not in {"en", "ch"}
                or merged["ui_language"] not in {"en", "zh"}
                or merged["theme"] not in {"light", "dark", "system"} or not isinstance(merged["mineru"], str)
                or type(merged["playback_rate"]) not in (float, int) or not .5 <= merged["playback_rate"] <= 2):
            raise ValueError("Invalid settings.")
        self.database.executemany("INSERT OR REPLACE INTO settings VALUES (?,?)",
                                  ((key, json.dumps(value)) for key, value in changes.items()))
        self.settings = merged
        return merged

    def speech_config(self, args):
        return SpeechConfig(args["provider"], args["voice"], args["speed"], self.settings["auto_voice"])

    async def voice_preview(self, progress, config):
        text = ("你好，欢迎使用 ListenPDF。你可以用这个声音听论文。"
                if config.voice.startswith("zh-CN-") else
                "This is how this voice sounds when reading with ListenPDF.")
        return str(await self.cache.get(text, config))

    async def caption_preview(self, progress, doc, profile, index, config):
        found = find_caption(self.get_document(doc, profile)["chunks"], index)
        if not found:
            raise ValueError("This caption could not be located.")
        _, _, caption = found
        return str(await self.cache.get(caption["text"], config))

    async def model_term(self, progress, doc, profile, term, index):
        model = self.settings["ollama_model"]
        if not model:
            raise ValueError("Set an Ollama model in Settings first.")
        chunks = self.get_document(doc, profile)["chunks"]
        if type(index) is not int or not 0 <= index < len(chunks):
            raise ValueError("Choose a readable paragraph first.")
        return await explain_with_ollama(
            model, self.settings["ollama_port"], normalize_term(term), chunks[index]["speech_text"],
            self.settings["ui_language"],
        )

    def save(self, doc, profile, position, seconds):
        if type(position) is not int or position < 0 or type(seconds) not in (int, float) or not 0 <= seconds < 86400:
            raise ValueError("Invalid playback position.")
        if self.database.execute("SELECT 1 FROM chunks WHERE doc = ? AND profile = ? AND position = ?",
                                 (doc, profile, position)).fetchone():
            self.database.execute("INSERT OR REPLACE INTO playback VALUES (?,?,?,?,?)",
                                  (doc, profile, position, seconds, time.time()))
            self.database.execute("UPDATE documents SET opened = ? WHERE id = ?", (time.time(), doc))

    async def export(self, progress, doc, profile, config, destination):
        target = Path(destination).resolve()
        if target.suffix.lower() != ".mp3" or target.is_relative_to(self.root):
            raise ValueError("Save the MP3 outside the application data directory.")
        chunks = self.get_document(doc, profile)["chunks"]
        if not chunks:
            raise ValueError("There are no segments to export.")
        paths = []
        progress(done=0, total=len(chunks))
        for item in chunks:
            text = item["speech_text"]
            path = self.cache.lookup(text, config)
            if not path:
                while self.scheduler.in_flight is not None:
                    await asyncio.sleep(.1)
                try:
                    path = await self.cache.get(text, config)
                except Exception as error:
                    raise RuntimeError(f"Export stopped at segment {len(paths) + 1}. {error}") from error
            paths.append(path)
            progress(done=len(paths))
        await merge_mp3(paths, target)
        return str(target)

    async def dispatch(self, action, args):
        if action == "bootstrap":
            return {"documents": self.list_documents(), "settings": self.settings, "model_ready": self.kokoro.ready()}
        if action == "prepare":
            return self.begin("parse", self.prepare, **args)
        if action == "import_link":
            return self.begin("parse", self.import_link, value=args["value"])
        if action == "import_zotero":
            return self.begin("parse", self.import_zotero, key=args["key"])
        if action in {"search_arxiv", "search_zotero"}:
            return self.begin("paper search", self.find_papers, source=action[7:], value=args["value"])
        if action == "open_import_source":
            if not await asyncio.to_thread(webbrowser.open, str(public_url(args["url"]))):
                raise ValueError("Could not open the source in your browser.")
            return None
        if action == "operation":
            return self.operations[args["token"]]
        if action == "documents":
            return self.list_documents()
        if action == "settings":
            return self.settings_update(args)
        if action == "save":
            return self.save(**args)
        if action == "voice_preview":
            return self.begin("voice preview", self.voice_preview, config=self.speech_config(args))
        if action == "caption_preview":
            return self.begin("voice preview", self.caption_preview, doc=args["doc"], profile=args["profile"],
                              index=args["index"], config=self.speech_config(args))
        if action == "explain_term":
            chunks = self.get_document(args["doc"], args["profile"])["chunks"]
            return explain_term(chunks, args["term"], args["index"])
        if action == "model_term":
            return self.begin("term model", self.model_term, **args)
        if action == "start":
            doc, profile, token = (args[k] for k in ("id", "profile", "token"))
            config = self.speech_config(args)
            chunks = self.get_document(doc, profile)["chunks"]
            await self.scheduler.stop()
            self.active = {"id": doc, "profile": profile, "token": token, "config": json.dumps(asdict(config))}
            await self.scheduler.start(token, [item["speech_text"] for item in chunks], config, args["index"])
            return self.states()
        if action in {"states", "focus", "retry", "stop"}:
            if not self.active or self.active["token"] != args["token"]:
                return None
            if action == "focus":
                await self.scheduler.focus(args["index"])
            if action == "retry":
                await self.scheduler.retry(args["index"])
            if action == "stop":
                await self.scheduler.stop()
            return self.states(args.get("since", -1))
        if action == "delete":
            if "parse" in self.operation_tasks or "export" in self.operation_tasks:
                raise ValueError("Wait for the active library operation before removing a document.")
            doc = args["id"]
            if not self.database.execute("SELECT 1 FROM documents WHERE id = ?", (doc,)).fetchone():
                raise ValueError("This document is no longer in the library.")
            if self.active and self.active["id"] == doc:
                await self.scheduler.stop()
                self.active = None
            (self.documents / (doc + ".pdf")).unlink(missing_ok=True)
            self.database.execute("DELETE FROM documents WHERE id = ?", (doc,))
            return self.list_documents()
        if action == "export":
            return self.begin("export", self.export, doc=args["id"], profile=args["profile"],
                              config=self.speech_config(args), destination=args["destination"])
        if action == "download_model":
            if self.kokoro.ready():
                raise ValueError("Kokoro is already installed.")
            return self.begin("model download", self.kokoro.download)
        if action == "cancel_operation":
            state = self.operations[args["token"]]
            if state["kind"] in {"model download", "export", "voice preview", "term model"} and state["status"] == "running":
                task = self.operation_tasks[state["kind"]]
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                state["status"] = "cancelled"
                if self.operation_tasks.get(state["kind"]) is task:
                    self.operation_tasks.pop(state["kind"])
            return state
        if action == "remove_model":
            if {"model download", "export", "voice preview"} & self.operation_tasks.keys():
                raise ValueError("Cancel the active audio operation before removing the model.")
            if self.scheduler.config and self.scheduler.config.provider == "kokoro":
                await self.scheduler.stop()
            await self.kokoro.unload()
            return False
        if action == "cache_size":
            return sum(file.stat().st_size for file in self.cache.directory.glob("*.mp3"))
        if action == "clear_cache":
            if {"export", "voice preview"} & self.operation_tasks.keys():
                raise ValueError("Cancel the active audio operation before clearing cache.")
            await self.scheduler.stop()
            self.active = None
            for path in self.cache.directory.glob("*.mp3"):
                path.unlink(missing_ok=True)
            self.database.execute("DELETE FROM audio")
            self.database.execute("DELETE FROM jobs")
            return 0
        raise ValueError("Unknown desktop command.")

    def states(self, since=-1):
        scheduler = self.scheduler
        return {"states": [state for state, changed_at in zip(scheduler.states, scheduler.changed_at)
                           if changed_at > since],
                "active": scheduler.active, "revision": scheduler.revision}
