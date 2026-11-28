from contextlib import asynccontextmanager
from ipaddress import ip_address
import asyncio
from pathlib import PurePosixPath
import re
import ssl
from urllib.parse import quote

import aiohttp
import certifi
from yarl import URL


MAX_PDF_BYTES = 100 * 1024 * 1024
DOI_PATTERN = re.compile(r"10\.\d{4,}/\S+", re.ASCII | re.IGNORECASE)
REDIRECTS = {301, 302, 303, 307, 308}


def is_public_ip(address):
    ip = ip_address(address)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast


def public_url(value):
    try:
        url = URL(value)
        host = url.host
        if (url.scheme not in {"http", "https"} or not host or url.user is not None
                or url.password is not None or any(ord(char) < 32 for char in str(value))):
            raise ValueError
        try:
            address = ip_address(host)
        except ValueError:
            address = None
    except (TypeError, ValueError) as error:
        raise ValueError("Enter a public PDF link or DOI.") from error
    if host.rstrip(".").lower().split(".")[-1] == "localhost" or (address and not is_public_ip(host)):
        raise ValueError("Only public links can be imported.")
    return url.with_fragment(None)


class PublicResolver(aiohttp.ThreadedResolver):
    async def resolve(self, host, port=0, family=0):
        addresses = await super().resolve(host, port, family)
        public = [address for address in addresses if is_public_ip(address["host"])]
        if not public:
            raise ValueError("Only public links can be imported.")
        return public


def split_input(value):
    value = value.strip()
    candidate = value[4:].strip() if value.lower().startswith("doi:") else value
    if DOI_PATTERN.fullmatch(candidate):
        return URL("https://doi.org/" + quote(candidate, safe="/")), candidate
    url = public_url(value)
    doi = url.path.lstrip("/")
    return url, doi if url.host.lower() in {"doi.org", "dx.doi.org"} and DOI_PATTERN.fullmatch(doi) else None


@asynccontextmanager
async def public_get(session, url):
    for _ in range(6):
        async with session.get(public_url(url), allow_redirects=False) as response:
            if response.status not in REDIRECTS or "Location" not in response.headers:
                yield response
                return
            url = response.url.join(URL(response.headers["Location"]))
    raise ValueError("The link redirects too many times.")


async def open_access_location(session, doi):
    # A keyless singleton lookup keeps DOI import usable without signing up.
    lookup = URL("https://api.openalex.org/works/https://doi.org/" + quote(doi, safe="/"))
    lookup = lookup.with_query(select="title,best_oa_location")
    try:
        async with public_get(session, lookup) as response:
            if response.status == 200:
                work = await response.json()
                return work.get("best_oa_location") or {}, work.get("title")
    except (aiohttp.ClientError, OSError, TimeoutError, ValueError):
        pass
    return {}, None


def pdf_name(response, title):
    disposition = response.content_disposition
    candidate = (disposition.filename if disposition else None) or response.url.name
    name = title or PurePosixPath(candidate.replace("\\", "/")).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if name.lower().endswith(".pdf"):
        name = name[:-4]
    return (name[:160].rstrip(" .") or "Document") + ".pdf"


async def download_pdf(session, url, destination, title):
    async with public_get(session, url) as response:
        if response.status in {401, 403}:
            return {"source_url": str(response.url)}
        response.raise_for_status()
        if response.content_type in {"text/html", "application/xhtml+xml"}:
            return {"source_url": str(response.url)}
        if response.content_length is not None and response.content_length > MAX_PDF_BYTES:
            raise ValueError("This PDF is larger than 100 MB.")
        try:
            prefix = await response.content.readexactly(1024)
        except asyncio.IncompleteReadError as error:
            prefix = error.partial
        if b"%PDF-" not in prefix:
            return {"source_url": str(response.url)}
        size = len(prefix)
        with destination.open("wb") as output:
            output.write(prefix)
            async for chunk in response.content.iter_chunked(256 * 1024):
                size += len(chunk)
                if size > MAX_PDF_BYTES:
                    raise ValueError("This PDF is larger than 100 MB.")
                output.write(chunk)
        return {"name": pdf_name(response, title)}


def public_session():
    connector = aiohttp.TCPConnector(resolver=PublicResolver(), ssl=ssl.create_default_context(cafile=certifi.where()))
    return aiohttp.ClientSession(
        connector=connector, timeout=aiohttp.ClientTimeout(total=25, connect=10, sock_read=15),
        cookie_jar=aiohttp.DummyCookieJar(),
    )


async def fetch_pdf(value, destination):
    url, doi = split_input(value)
    try:
        async with asyncio.timeout(60), public_session() as session:
            if not doi:
                return await download_pdf(session, url, destination, None)
            location, title = await open_access_location(session, doi)
            source = url
            try:
                if location.get("landing_page_url"):
                    source = public_url(location["landing_page_url"])
                pdf = location.get("pdf_url") or url
                result = await download_pdf(session, pdf, destination, title)
                if "name" in result:
                    return result
                if not location.get("landing_page_url"):
                    source = result["source_url"]
            except (aiohttp.ClientError, OSError, TimeoutError):
                pass
            return {"source_url": str(source)}
    except (aiohttp.ClientError, OSError, TimeoutError) as error:
        raise ValueError("Could not download this link. Check the address or try again.") from error
