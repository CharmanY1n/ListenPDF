from collections import defaultdict
from dataclasses import dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unicodedata

import pymupdf

REFERENCES = re.compile(r"(?:\d+[. ]+)?(?:references|bibliography|works cited)\s*:?", re.I)
APPENDIX = re.compile(r"(?:appendix|supplementary material)\b.{0,80}", re.I)
NUMBERED_CITATION = re.compile(r"(?<=[A-Za-z]) +\[(?:\d{1,3}|\d{1,3}(?:\s*[-–]\s*\d{1,3})?(?:[,;]\s*\d{1,3}(?:\s*[-–]\s*\d{1,3})?)+)\](?=[.,;:!?]|$)")
AUTHOR_YEAR = re.compile(r" +\([A-Z][\w’'-]+(?: et al\.| (?:and|&) [A-Z][\w’'-]+)?[,]? (?:19|20)\d{2}[a-z]?\)")


@dataclass
class Paragraph:
    page: int
    number: int
    bbox: tuple
    lines: list
    font: str = ""
    size: float = 0

    @property
    def text(self):
        return "\n".join(text for text, _ in self.lines)


def reading_order(blocks, width):
    middle = width * 0.5
    left, right, spanning = [], [], []
    for block in blocks:
        if block.bbox[2] <= middle + width * 0.015:
            left.append(block)
        elif block.bbox[0] >= middle - width * 0.06:
            right.append(block)
        else:
            spanning.append(block)
    paired = (len(left) >= 2 and len(right) >= 2
              and max(b.bbox[3] for b in left) >= min(b.bbox[1] for b in right)
              and max(b.bbox[3] for b in right) >= min(b.bbox[1] for b in left))
    top = lambda block: (block.bbox[1], block.bbox[0])
    if not paired:
        return sorted(blocks, key=top), False
    left.sort(key=top)
    right.sort(key=top)
    result = []
    li = ri = 0
    for block in sorted(spanning, key=top):
        while li < len(left) and left[li].bbox[1] < block.bbox[1]:
            result.append(left[li])
            li += 1
        while ri < len(right) and right[ri].bbox[1] < block.bbox[1]:
            result.append(right[ri])
            ri += 1
        result.append(block)
    return result + left[li:] + right[ri:], True


def extract(path):
    pages, warnings, sizes = [], [], []
    with pymupdf.open(path) as doc:
        if not doc.is_pdf or not len(doc):
            raise ValueError("Choose a valid PDF with at least one page.")
        if doc.needs_pass:
            raise ValueError("Remove the PDF password before importing.")
        for page in doc:
            rect = page.rect * page.derotation_matrix
            sizes.append((rect.width, rect.height))
            blocks = []
            for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]:
                lines = []
                for line in block["lines"]:
                    text = "".join(span["text"] for span in line["spans"]).strip()
                    if text:
                        lines.append((text, tuple(line["bbox"]), line["spans"]))
                middle = rect.width * .5
                left = [line for line in lines if line[1][2] < middle]
                right = [line for line in lines if line[1][0] > middle]
                groups = [left, right] if left and right and len(left) + len(right) == len(lines) else [lines]
                for group in filter(None, groups):
                    boxes = [line[1] for line in group]
                    box = tuple(func(b[i] for b in boxes) for i, func in enumerate((min, min, max, max)))
                    font = max((span for _, _, spans in group for span in spans), key=lambda span: len(span["text"]))
                    blocks.append(Paragraph(page.number + 1, len(blocks), box,
                                            [(text, box) for text, box, _ in group], font["font"], font["size"]))
            ordered, columns = reading_order(blocks, rect.width)
            text = " ".join(block.text for block in blocks)
            notes = []
            if len(re.findall(r"[A-Za-z]", text)) < 12:
                notes.append("little or no extractable English text (scan, image or sparse page)")
            if "\ufffd" in text or any("\ue000" <= char <= "\uf8ff" for char in text):
                notes.append("unrecognized or private-use glyphs")
            if len(re.findall(r"\w-\n\w", text)) >= 3:
                notes.append("frequent line-end hyphens")
            if columns:
                notes.append("two-column reading order applied")
            if (len(blocks) > 28 and not columns) or (columns and any(
                block.bbox[0] > rect.width * 0.2 and block.bbox[2] < rect.width * 0.8
                and block.bbox[0] < rect.width * 0.48 < block.bbox[2]
                for block in blocks
            )):
                notes.append("complex layout, check paragraph order")
            if notes:
                warnings.append(f"Page {page.number + 1}: " + "; ".join(notes) + ".")
            pages.extend(ordered)
    return pages, sizes, warnings


def paragraphs_for_mode(blocks, sizes, mode):
    if mode == "original":
        return blocks
    def margin(block):
        height = sizes[block.page - 1][1]
        return block.bbox[1] < height * .075 or block.bbox[3] > height * .925

    duplicates = defaultdict(set)
    for block in blocks:
        if margin(block):
            duplicates[" ".join(block.text.casefold().split())].add(block.page)
    selected = []
    references = False
    for block in blocks:
        text = block.text.strip()
        key = " ".join(text.casefold().split())
        if margin(block) and (len(duplicates[key]) > 1 or re.fullmatch(r"\d{1,4}", text)):
            continue
        if REFERENCES.fullmatch(text):
            references = True
        elif references and APPENDIX.fullmatch(text):
            references = False
        if not references:
            selected.append(block)
    return selected


def paragraph_groups(blocks, sizes):
    groups = []
    for block in blocks:
        if groups:
            previous = groups[-1][-1]
            height = sizes[previous.page - 1][1]
            if (block.page == previous.page + 1 and previous.bbox[3] >= height * .72
                    and block.bbox[1] <= sizes[block.page - 1][1] * .27
                    and re.search(r"[a-zA-Z,–-]$", previous.text)
                    and re.match(r"[a-z]", block.text)):
                groups[-1].append(block)
                continue
        groups.append([block])
    return groups


def replace_mapped(text, origins, pattern, replacement):
    parts, mapped = [], []
    last = 0
    for match in pattern.finditer(text):
        start, end = match.span()
        substitute = replacement(match) if callable(replacement) else replacement
        parts.extend((text[last:start], substitute))
        mapped.extend(origins[last:start])
        mapped.extend([origins[start]] * len(substitute))
        last = end
    parts.append(text[last:])
    mapped.extend(origins[last:])
    return "".join(parts), mapped


def segment_group(group, mode, limit=550):
    lines = [(block, box, text) for block in group for text, box in block.lines]
    raw = "\n".join(text for _, _, text in lines)
    ranges, start = [], 0
    for block, box, text in lines:
        ranges.append((start, start + len(text), block, box))
        start += len(text) + 1

    speech, origins = raw, list(range(len(raw)))
    rules = [(re.compile(r"[ﬀﬁﬂﬃﬄﬅﬆ]"), lambda match: unicodedata.normalize("NFKC", match[0])),
             (re.compile(r"\u00ad\s*"), ""), (re.compile(r"(?<=[a-z]{3})-\n(?=[a-z]{3})"), ""),
             (re.compile(r"\s+"), " ")]
    if mode == "academic":
        rules += [(NUMBERED_CITATION, ""), (AUTHOR_YEAR, ""), (re.compile(r" +(?=[.,;:!?])"), "")]
    for pattern, replacement in rules:
        speech, origins = replace_mapped(speech, origins, pattern, replacement)

    cursor = 0
    raw_start = 0
    while cursor < len(speech):
        end = min(cursor + limit, len(speech))
        if end < len(speech):
            full_sentence = list(re.finditer(r"[.!?][”'\"]?(?= )", speech[cursor:end]))
            if full_sentence and full_sentence[-1].end() >= limit // 3:
                end = cursor + full_sentence[-1].end()
            else:
                space = speech.rfind(" ", cursor, end)
                if space > cursor:
                    end = space
        next_cursor = end
        while next_cursor < len(speech) and speech[next_cursor].isspace():
            next_cursor += 1
        raw_end = origins[next_cursor] if next_cursor < len(origins) else len(raw)
        spoken = speech[cursor:end].strip()
        if spoken:
            spans = [
                {"page": block.page, "paragraph_id": block.number, "bbox": box,
                 "start": max(raw_start, start) - raw_start, "end": min(raw_end, stop) - raw_start,
                 "font": block.font, "font_size": block.size}
                for start, stop, block, box in ranges if start < raw_end and stop > raw_start
            ]
            yield {"original_text": raw[raw_start:raw_end], "speech_text": spoken, "source_spans": spans}
        cursor, raw_start = next_cursor, raw_end


class TableText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        if data.strip():
            self.parts.append(data.strip())


def mineru_blocks(path, sizes, command=None):
    executable = command or shutil.which("mineru")
    if not executable:
        raise ValueError("Install the optional MinerU 2.x local CLI or set its executable in Settings.")
    with tempfile.TemporaryDirectory(prefix="listenpdf-mineru-") as directory:
        completed = subprocess.run(
            [executable, "-p", str(path), "-o", directory, "-b", "pipeline", "-m", "auto", "-d", "cpu", "-l", "en"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=1800,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        matches = list(Path(directory).rglob("*_content_list.json"))
        if completed.returncode or len(matches) != 1:
            details = completed.stderr.decode("utf-8", errors="replace").strip().splitlines()
            message = details[-1][:500] if details else "Expected one MinerU 2.x content list."
            raise RuntimeError(f"MinerU could not parse this PDF. {message}")
        content = json.loads(matches[0].read_text(encoding="utf-8"))
    blocks = []
    for i, item in enumerate(content):
        page = item.get("page_idx")
        if type(page) is not int or not 0 <= page < len(sizes):
            continue
        text = item.get("text") or ""
        for name in ("image_caption", "image_footnote", "table_caption", "table_footnote"):
            caption = item.get(name) or []
            text += " " + " ".join(caption if isinstance(caption, list) else [caption])
        if item.get("table_body"):
            table = TableText()
            table.feed(item["table_body"])
            text += " " + " | ".join(table.parts)
        bbox = item.get("bbox")
        if text.strip() and isinstance(bbox, list) and len(bbox) == 4:
            width, height = sizes[page]
            box = tuple(value * scale / 1000 for value, scale in zip(bbox, (width, height, width, height)))
            blocks.append(Paragraph(page + 1, i, box, [(text.strip(), box)]))
    if not blocks:
        raise ValueError("MinerU found no readable text with page coordinates.")
    return blocks


def parse_pdf(path, mode, parser="pymupdf", command=None):
    blocks, sizes, warnings = extract(path)
    used_parser = "pymupdf"
    if parser == "mineru":
        blocks = mineru_blocks(path, sizes, command)
        used_parser = parser
    elif parser == "auto" and (not blocks or any("little or no" in note or "glyphs" in note
                                                or "complex layout" in note for note in warnings)):
        try:
            blocks = mineru_blocks(path, sizes, command)
            used_parser = "mineru"
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
            warnings.append(f"MinerU fallback unavailable. {error}")

    groups = paragraph_groups(paragraphs_for_mode(blocks, sizes, mode), sizes)
    chunks = [chunk for group in groups for chunk in segment_group(group, mode)]
    if not chunks:
        warnings.append("No readable segments. Try Original mode or use MinerU to recognize scanned text.")
    return {"pages": len(sizes), "parser": used_parser, "warnings": warnings, "chunks": chunks}
