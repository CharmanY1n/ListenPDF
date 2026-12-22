"""Convert only plain, user-selected text to a local PDF for the existing reader."""
from html import escape
from html.parser import HTMLParser
import re

import aiohttp
import pymupdf

from backend.link_import import public_get, public_session, public_url


class Article(HTMLParser):
    ignore = {"nav", "footer", "script", "style", "aside", "form", "noscript", "svg", "template"}
    blocks = {"p", "h1", "h2", "h3", "h4", "li", "blockquote", "pre"}

    def __init__(self):
        super().__init__()
        self.parts, self.current, self.hidden = [], [], []
        self.active = False

    def flush(self):
        text = " ".join("".join(self.current).split())
        if text:
            self.parts.append(text)
        self.current.clear()

    def handle_starttag(self, tag, attrs):
        if tag in self.ignore:
            self.hidden.append(tag)
        elif not self.hidden and tag in self.blocks:
            self.flush()
            self.active = True
        elif tag == "br":
            self.handle_data(" ")

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()
        elif not self.hidden and tag in self.blocks:
            self.flush()
            self.active = False

    def handle_data(self, data):
        if self.active and not self.hidden:
            self.current.append(data)

    def text(self):
        self.flush()
        return "\n\n".join(self.parts)


async def page_html(value):
    try:
        async with public_session() as session, public_get(session, public_url(value)) as response:
            response.raise_for_status()
            if response.content_type not in {"text/html", "application/xhtml+xml", "text/plain"}:
                raise ValueError("No readable article. Try pasting the text.")
            data = bytearray()
            async for block in response.content.iter_chunked(65536):
                data.extend(block)
                if len(data) > 3_000_000:
                    raise ValueError("No readable article. Try pasting the text.")
            return data.decode(response.charset or "utf-8", errors="replace"), response.content_type
    except (aiohttp.ClientError, OSError, TimeoutError, LookupError) as error:
        raise ValueError("No readable article. Try pasting the text.") from error


async def article_text(value):
    html, kind = await page_html(value)
    if kind == "text/plain":
        return html
    parser = Article()
    parser.feed(html)
    return parser.text()


def text_pdf(text, path):
    if not isinstance(text, str) or not text.strip() or len(text) > 200000 or "\x00" in text:
        raise ValueError("Enter 1 to 200,000 characters of plain text.")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    body = "".join("<p>" + escape(line) + "</p>" for line in lines)
    html = '<html><head><meta charset="utf-8"></head><body>' + body + "</body></html>"
    with pymupdf.open(stream=html.encode("utf-8"), filetype="html") as doc:
        doc.layout(width=595, height=842, fontsize=14)
        path.write_bytes(doc.convert_to_pdf())
    title = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", lines[0][:60]).strip(" .")
    return (title or "ListenPDF") + ".pdf"


def china_id(value):
    found = re.fullmatch(r"(?:chinaxiv:\s*|https://(?:www\.)?chinaxiv\.org/abs/)?(\d{6}\.\d{5}(?:v\d+)?)/?",
                         value.strip(), re.I | re.ASCII)
    return found[1] if found else None


def china_download(html):
    match = re.search(r'''href=["'](/user/download\.htm\?uuid=[0-9a-f]{32}&filetype=pdf)["']''',
                      html.replace("&amp;", "&"), re.I)
    return "https://chinaxiv.org" + match[1] if match else None


async def china_pdf(identifier):
    page = "https://chinaxiv.org/abs/" + identifier
    try:
        html, _ = await page_html(page)
        return china_download(html), page
    except ValueError:
        return None, page
