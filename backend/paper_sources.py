import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import url2pathname
from xml.etree import ElementTree

import aiohttp
from yarl import URL

from backend.link_import import public_get, public_session


ARXIV_ID = re.compile(r"(?:\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7})(?:v[1-9]\d*)?", re.IGNORECASE | re.ASCII)
ATOM = {"a": "http://www.w3.org/2005/Atom"}
ZOTERO_ITEMS = "/api/users/0/items"
ZOTERO_KEY = re.compile(r"[A-Z0-9]{8}")


def arxiv_identifier(value):
    candidate = value.strip()
    candidate = re.sub(r"^arxiv:\s*|^https?://(?:www\.)?arxiv\.org/(?:abs|pdf)/", "", candidate,
                       flags=re.IGNORECASE)
    if candidate.lower().endswith(".pdf"):
        candidate = candidate[:-4]
    return candidate if ARXIV_ID.fullmatch(candidate) else None


def arxiv_query(value):
    identifier = arxiv_identifier(value)
    if identifier:
        return {"id_list": identifier, "max_results": 1}
    terms = " ".join(value.replace('"', " ").split())
    if not terms:
        raise ValueError("Enter a paper title, author, or arXiv ID.")
    return {"search_query": f'ti:"{terms}" OR au:"{terms}"', "max_results": 12}


def arxiv_results(payload):
    results = []
    for entry in ElementTree.fromstring(payload).findall("a:entry", ATOM):
        identifier = arxiv_identifier(entry.findtext("a:id", "", ATOM))
        if not identifier:
            if entry.findtext("a:title", "", ATOM).strip().lower() == "error":
                raise ValueError("arXiv could not complete the search. Try again later.")
            continue
        results.append({
            "id": identifier,
            "title": " ".join(entry.findtext("a:title", "", ATOM).split()),
            "authors": [author.text for author in entry.findall("a:author/a:name", ATOM) if author.text],
        })
    return results


async def search_arxiv(value):
    query = arxiv_query(value)
    url = URL("https://export.arxiv.org/api/query").with_query(query)
    try:
        async with asyncio.timeout(20), public_session() as session, public_get(session, url) as response:
            response.raise_for_status()
            return arxiv_results(await response.read())
    except (aiohttp.ClientError, TimeoutError, ElementTree.ParseError) as error:
        raise ValueError("arXiv could not complete the search. Try again later.") from error


def zotero_session():
    return aiohttp.ClientSession(
        "http://127.0.0.1:23119", timeout=aiohttp.ClientTimeout(total=5),
        connector=aiohttp.TCPConnector(limit_per_host=4),
        cookie_jar=aiohttp.DummyCookieJar(), headers={"Zotero-API-Version": "3"},
    )


@asynccontextmanager
async def zotero_get(session, endpoint, **params):
    try:
        async with session.get(endpoint, params=params, allow_redirects=False) as response:
            if response.status == 403:
                raise ValueError("Enable local app access in Zotero under Settings → Advanced.")
            yield response
    except (aiohttp.ClientError, TimeoutError) as error:
        if isinstance(error, aiohttp.ClientResponseError):
            raise ValueError("Zotero could not read this library or attachment.") from error
        raise ValueError("Could not connect to Zotero. Start Zotero and try again.") from error


def zotero_pdf(item, title=""):
    data = item.get("data", {})
    key, filename = item.get("key", ""), data.get("filename", "")
    if (not ZOTERO_KEY.fullmatch(key) or data.get("itemType") != "attachment"
            or data.get("linkMode") == "linked_url"
            or (data.get("contentType") != "application/pdf" and not filename.lower().endswith(".pdf"))):
        return None
    return {"id": key, "title": title or data.get("title") or filename or "PDF", "attachment": filename or data.get("title")}


async def search_zotero(value):
    if not value.strip():
        raise ValueError("Enter a title or author in your Zotero library.")
    async with zotero_session() as session:
        async with zotero_get(session, ZOTERO_ITEMS + "/top", q=value.strip(), itemType="-note", limit=20) as response:
            response.raise_for_status()
            parents = await response.json()

        async def pdfs_for(item):
            direct = zotero_pdf(item)
            if direct:
                return [direct]
            key = item.get("key", "")
            if not ZOTERO_KEY.fullmatch(key) or not item.get("meta", {}).get("numChildren"):
                return []
            async with zotero_get(session, f"{ZOTERO_ITEMS}/{key}/children", itemType="attachment", limit=20) as response:
                response.raise_for_status()
                children = await response.json()
            title = item.get("data", {}).get("title", "")
            return [pdf for child in children if (pdf := zotero_pdf(child, title))]

        attachments = await asyncio.gather(*(pdfs_for(parent) for parent in parents))
        return [pdf for group in attachments for pdf in group][:20]


async def zotero_pdf_path(key):
    if not ZOTERO_KEY.fullmatch(key):
        raise ValueError("Select a PDF attachment from the Zotero results.")
    async with zotero_session() as session, zotero_get(session, f"{ZOTERO_ITEMS}/{key}/file/view/url") as response:
        if response.status == 404:
            raise ValueError("This Zotero PDF is not available locally. Download it in Zotero first.")
        response.raise_for_status()
        target = urlsplit((await response.text()).strip())
    if target.scheme != "file" or target.netloc.lower() not in {"", "localhost"} or not target.path:
        raise ValueError("This Zotero PDF is not available locally. Download it in Zotero first.")
    path = Path(url2pathname(target.path))
    if (not path.is_absolute() or path.drive.startswith("\\\\") or path.suffix.lower() != ".pdf"
            or not await asyncio.to_thread(path.is_file)):
        raise ValueError("This Zotero PDF is not available locally. Download it in Zotero first.")
    return path
