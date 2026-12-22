"""Explicitly configured speech and text APIs. Keys never enter library settings."""
import hashlib
import json
import ssl

import aiohttp
import certifi
from yarl import URL

from backend.providers import ffmpeg


def endpoint(value):
    try:
        if not isinstance(value, str) or len(value) > 512 or any(c.isspace() or c in "?#\\" for c in value):
            raise ValueError
        url = URL(value)
        if not url.host or not url.port or url.user is not None or url.password is not None:
            raise ValueError
        if url.scheme != "https" and not (url.scheme == "http" and url.host in {"127.0.0.1", "::1", "localhost"}):
            raise ValueError
        return str(url).rstrip("/")
    except (ValueError, TypeError, UnicodeError):
        raise ValueError("Use an HTTPS API base URL or a local loopback address.") from None


def credential_name(kind, base):
    return "ListenPDF/" + kind + "/" + hashlib.sha256(endpoint(base).encode()).hexdigest()


def read_key(kind, base):
    import win32cred
    import pywintypes
    try:
        entry = win32cred.CredRead(credential_name(kind, base), win32cred.CRED_TYPE_GENERIC)
        value = entry["CredentialBlob"]
        return value.decode("utf-16-le") if isinstance(value, bytes) else value
    except pywintypes.error as error:
        if error.winerror == 1168:
            return ""
        raise ValueError("Could not access Windows Credential Manager.") from None


def save_key(kind, base, key):
    import win32cred
    import pywintypes
    if kind not in {"speech", "openai", "anthropic"} or not isinstance(key, str) or len(key) > 1024:
        raise ValueError("Invalid service credentials.")
    name = credential_name(kind, base)
    if key:
        if not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("Invalid service credentials.")
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": name,
                             "CredentialBlob": key, "UserName": "ListenPDF",
                             "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE}, 0)
    else:
        try:
            win32cred.CredDelete(name, win32cred.CRED_TYPE_GENERIC)
        except pywintypes.error as error:
            if error.winerror != 1168:
                raise ValueError("Could not access Windows Credential Manager.") from None


async def post(kind, base, path, payload):
    base = endpoint(base)
    key = read_key(kind, base)
    headers = {}
    if kind == "anthropic":
        headers["anthropic-version"] = "2023-06-01"
        if key:
            headers["x-api-key"] = key
    elif key:
        headers["Authorization"] = "Bearer " + key
    limit = 24 * 1024 * 1024 if kind == "speech" else 1024 * 1024
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90, connect=10),
                                         cookie_jar=aiohttp.DummyCookieJar(), trust_env=False) as session:
            async with session.post(base + path, headers=headers, json=payload, allow_redirects=False,
                                    ssl=ssl.create_default_context(cafile=certifi.where())) as response:
                if response.status != 200:
                    raise ValueError(f"API request failed (HTTP {response.status}).")
                data = bytearray()
                async for part in response.content.iter_chunked(65536):
                    data.extend(part)
                    if len(data) > limit:
                        raise ValueError("The API response was too large.")
                return bytes(data)
    except (aiohttp.ClientError, TimeoutError):
        raise ValueError("Could not connect to the configured API.") from None


async def completion(kind, base, model, instruction, fields):
    user = {"role": "user", "content": json.dumps(fields, ensure_ascii=False)}
    if kind == "anthropic":
        raw = await post(kind, base, "/messages", {"model": model, "system": instruction,
                                                   "messages": [user], "max_tokens": 512})
    elif kind == "openai":
        raw = await post(kind, base, "/chat/completions", {
            "model": model, "messages": [{"role": "system", "content": instruction}, user],
        })
    else:
        raise ValueError("Choose a supported API.")
    try:
        reply = json.loads(raw)
        if kind == "anthropic":
            text = next(item["text"] for item in reply["content"] if item["type"] == "text")
        else:
            text = reply["choices"][0]["message"]["content"]
        if isinstance(text, str) and text.strip():
            return text.strip()
    except (ValueError, TypeError, KeyError, IndexError, StopIteration):
        pass
    raise ValueError("The API returned no usable text.")


class SpeechAPI:
    def __init__(self, base, model, voice):
        self.base, self.model, self.voice = endpoint(base), model, voice
        self.revision = json.dumps(["api/mp3/v1", self.base, model, voice])

    async def generate(self, text, output, config):
        data = await post("speech", self.base, "/audio/speech", {
            "model": self.model, "voice": self.voice, "input": text,
            "response_format": "mp3", "speed": config.speed / 100,
        })
        await ffmpeg("-f", "mp3", "-i", "pipe:0", "-ar", 24000, "-ac", 1, "-c:a", "libmp3lame",
                     "-q:a", 3, "-f", "mp3", output, data=data)
