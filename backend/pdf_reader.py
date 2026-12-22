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

from backend.language import HAN

REFERENCES = re.compile(r"(?:\d+[. ]+)?(?:references|bibliography|works cited)\s*:?", re.I)
APPENDIX = re.compile(r"(?:appendix|supplementary material)\b.{0,80}", re.I)
ARXIV_STAMP = re.compile(r"arxiv\s*:\s*(?:\d{4}\.\d{4,5}|[a-z][\w.-]*/\d{7})(?:v\d+)?"
                         r"(?:\s*\[[a-z][\w.-]*\])?(?:\s+\d{1,2}\s+[a-z]{3}\s+\d{4})?", re.I)
NUMBERED_CITATION = re.compile(r"(?<=[A-Za-z]) +\[(?:\d{1,3}|\d{1,3}(?:\s*[-–]\s*\d{1,3})?(?:[,;]\s*\d{1,3}(?:\s*[-–]\s*\d{1,3})?)+)\](?=[.,;:!?]|$)")
AUTHOR_YEAR = re.compile(r" +\([A-Z][\w’'-]+(?: et al\.| (?:and|&) [A-Z][\w’'-]+)?[,]? (?:19|20)\d{2}[a-z]?\)")
AUTHOR_MARK = re.compile(r"[0-9¹²³⁴⁵⁶⁷⁸⁹⁰,，*†‡]+")
AFFILIATION = re.compile(r"(?<![^\W\d_])(?:university|institute|college|laborator(?:y|ies)|department|school|academy)\b", re.I)
NAME_WORD = r"[^\W\d_]+(?:[’'.-][^\W\d_]+)*\.?"
PERSON = re.compile(rf"{NAME_WORD}(?: +{NAME_WORD}){{1,5}}")
SECTION_NUMBER = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)\.?\s+(?=[^\W\d_])")
SECTION_NAMES = {"abstract", "introduction", "background", "related work", "method", "methods",
                 "methodology", "experiment", "experiments", "experimental setup", "results",
                 "discussion", "limitations", "conclusion", "conclusions", "references", "appendix",
                 "摘要", "引言", "绪论", "相关工作", "研究方法", "实验", "实验结果", "讨论", "结论", "参考文献", "附录"}
CJK_PUNCTUATION = "，。！？、；：）】》」』“”‘’（）【《「『"
HAN_SPACE = re.compile(rf"(?<=[{HAN}])\s+(?=[{HAN}{CJK_PUNCTUATION}])|"
                       rf"(?<=[{CJK_PUNCTUATION}])\s+(?=[{HAN}])")
SENTENCE_END = re.compile(r"""[.!?][”'"]?(?= )|[。！？；][”」』]?""")


@dataclass
class Paragraph:
    page: int
    number: int
    bbox: tuple
    lines: list
    font: str = ""
    size: float = 0
    bold: bool = False
    marks: tuple = ()
    role: str = ""

    @property
    def text(self):
        return "\n".join(text for text, _ in self.lines)


def source_marks(lines, size):
    marks = []
    for line_index, (text, _, spans) in enumerate(lines):
        raw = "".join(span["text"] for span in spans)
        position = len(raw.lstrip()) - len(raw)
        for span in spans:
            value = span["text"]
            end = position + len(value)
            if (AUTHOR_MARK.fullmatch(value.strip()) and span["size"] < size * .85
                    and 0 <= position < end <= len(text)):
                marked = bool(span["flags"] & pymupdf.TEXT_FONT_SUPERSCRIPT)
                starts_label = position == 0 or text[position - 1].isspace()
                marks.append((line_index, position, end, marked, starts_label))
            position = end
    return tuple(marks)


def mark_paper_front_matter(blocks, width, height):
    abstract = next((i for i, block in enumerate(blocks)
                     if block.bbox[1] < height * .46 and re.fullmatch(r"abstract\s*:?", block.text, re.I)), None)
    if abstract is None:
        return
    header = blocks[:abstract]
    centered = lambda block: abs((block.bbox[0] + block.bbox[2]) / 2 - width / 2) <= width * .12
    candidates = [i for i, block in enumerate(header) if block.bold and centered(block)
                  and block.bbox[1] < height * .24 and block.bbox[2] - block.bbox[0] > width * .24]
    if not candidates:
        return
    start = max(candidates, key=lambda i: header[i].size)
    title = header[start]
    title.role = "title"
    end = start + 1
    while end < len(header):
        previous, following = header[end - 1], header[end]
        if (not centered(following) or following.font != title.font or abs(following.size - title.size) > .25
                or not 0 < following.bbox[1] - previous.bbox[1] < title.size * 2
                or following.bbox[1] - previous.bbox[3] > title.size * .7):
            break
        following.role = "title_continuation"
        end += 1

    authors_found = False
    for block in header[end:]:
        if block.size > title.size or block.bbox[1] - header[end - 1].bbox[3] > height * .13:
            continue
        if authors_found and AFFILIATION.search(block.text):
            block.role = "affiliation"
            continue
        if AFFILIATION.search(block.text) or not any(mark[3] for mark in block.marks):
            continue
        cleaned_lines = []
        for i, (text, _) in enumerate(block.lines):
            for line, start, stop, marked, _ in reversed(block.marks):
                if i == line and marked:
                    text = text[:start] + text[stop:]
            cleaned_lines.append(text)
        names = [name.strip() for name in re.split(r"[,;]\s*|\s+and\s+", " ".join(cleaned_lines)) if name.strip()]
        if names and all(PERSON.fullmatch(name) for name in names):
            block.role = "authors"
            authors_found = True


def reading_order(blocks, width):
    middle = width * 0.5
    # Look for a sustained gutter on asymmetric pages. Short labels and
    # isolated indents cannot establish a second column by themselves.
    rows = [b.bbox for b in blocks if b.bbox[2] - b.bbox[0] >= width * .21]
    anchors = sorted(box[0] for box in rows if .34 * width <= box[0] <= .68 * width)
    candidates = []
    for start in dict.fromkeys(round(x / width, 2) * width for x in anchors):
        right_rows = [box for box in rows if abs(box[0] - start) < .018 * width]
        left_rows = [box for box in rows if box[0] < width * .22 and .015 * width < start - box[2] < .13 * width]
        if min(len(left_rows), len(right_rows)) < 2:
            continue
        if (max(b[3] for b in left_rows) > min(b[1] for b in right_rows)
                and max(b[3] for b in right_rows) > min(b[1] for b in left_rows)):
            gutter = (max(b[2] for b in left_rows) + min(b[0] for b in right_rows)) / 2
            candidates.append((min(len(left_rows), len(right_rows)), -abs(gutter - middle), gutter))
    if candidates and abs(max(candidates)[2] - middle) > .04 * width:
        middle = max(candidates)[2]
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
        outline = [(level, label, page, getattr(destination.get("to"), "y", 0))
                   for level, label, page, destination in doc.get_toc(simple=False) if page > 0]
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
                                            [(text, box) for text, box, _ in group], font["font"], font["size"],
                                            bool(font["flags"] & pymupdf.TEXT_FONT_BOLD), source_marks(group, font["size"])))
            ordered, columns = reading_order(blocks, rect.width)
            if not page.number:
                mark_paper_front_matter(ordered, rect.width, rect.height)
            text = " ".join(block.text for block in blocks)
            notes = []
            if len(re.findall(rf"[A-Za-z{HAN}]", text)) < 12:
                notes.append("little or no extractable text (scan, image or sparse page)")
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
    return pages, sizes, warnings, outline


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
        if ARXIV_STAMP.fullmatch(text):
            width = sizes[block.page - 1][0]
            left, top, right, bottom = block.bbox
            if bottom - top > 3 * (right - left) and (right <= width * .12 or left >= width * .88):
                continue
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
            if block.role == "title_continuation" and previous.role in {"title", "title_continuation"}:
                groups[-1].append(block)
                continue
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
    lines = [(block, i, box, text) for block in group for i, (text, box) in enumerate(block.lines)]
    raw = "\n".join(text for _, _, _, text in lines)
    ranges, omitted, start = [], set(), 0
    for block, line_index, box, text in lines:
        ranges.append((start, start + len(text), block, box))
        if mode == "academic" and block.role in {"authors", "affiliation"}:
            for line, lo, hi, is_super, starts_label in block.marks:
                if line == line_index and (is_super or (block.role == "affiliation" and starts_label)):
                    omitted.update(range(start + lo, start + hi))
        start += len(text) + 1

    origins = [index for index in range(len(raw)) if index not in omitted]
    speech = "".join(raw[index] for index in origins)
    rules = [(re.compile(r"[ﬀﬁﬂﬃﬄﬅﬆ]"), lambda match: unicodedata.normalize("NFKC", match[0])),
             (re.compile(r"\u00ad\s*"), "")]
    hyphen_break = r"(?<=-)\n(?=\w)" if group[0].role == "title" else r"(?<=[a-z]{3})-\n(?=[a-z]{3})"
    rules.append((re.compile(hyphen_break), ""))
    rules.extend(((HAN_SPACE, ""), (re.compile(r"\s+"), " ")))
    if mode == "academic":
        rules += [(NUMBERED_CITATION, ""), (AUTHOR_YEAR, ""), (re.compile(r" +(?=[.,;:!?])"), "")]
    for pattern, replacement in rules:
        speech, origins = replace_mapped(speech, origins, pattern, replacement)

    cursor = 0
    raw_start = 0
    while cursor < len(speech):
        end = min(cursor + limit, len(speech))
        if end < len(speech):
            full_sentence = list(SENTENCE_END.finditer(speech, cursor, end))
            if full_sentence and full_sentence[-1].end() >= cursor + limit // 3:
                end = full_sentence[-1].end()
            else:
                space = speech.rfind(" ", cursor, end)
                if space >= cursor + limit // 3:
                    end = space
        while end < len(origins) and origins[end] == origins[end - 1]:
            end += 1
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


def mineru_blocks(path, sizes, command=None, ocr_language="en"):
    executable = command or shutil.which("mineru")
    if not executable:
        raise ValueError("Install the optional MinerU 2.x local CLI or set its executable in Settings.")
    with tempfile.TemporaryDirectory(prefix="listenpdf-mineru-") as directory:
        completed = subprocess.run(
            [executable, "-p", str(path), "-o", directory, "-b", "pipeline", "-m", "auto", "-d", "cpu", "-l", ocr_language],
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
            blocks.append(Paragraph(page + 1, i, box, [(text.strip(), box)], bold=bool(item.get("text_level"))))
    if not blocks:
        raise ValueError("MinerU found no readable text with page coordinates.")
    return blocks


def document_sections(blocks, chunks, outline):
    first_chunk, by_page = {}, defaultdict(list)
    for index, chunk in enumerate(chunks):
        first_span_on_page = {}
        for span in chunk["source_spans"]:
            first_chunk.setdefault((span["page"], span["paragraph_id"]), index)
            first_span_on_page.setdefault(span["page"], span["bbox"][1])
        for page, top in first_span_on_page.items():
            by_page[page].append((index, top))

    indexed, labels = {}, {}
    for block in blocks:
        index = first_chunk.get((block.page, block.number))
        if index is None:
            continue
        label = " ".join(block.text.split())
        if not 2 <= len(label) <= 110:
            continue
        key = re.sub(r"[^\w]", "", label.casefold())
        labels.setdefault((block.page, key), index)
        if not block.bold or block.role or len(block.lines) > 3 or label.endswith((".", ",", ";")):
            continue
        number = SECTION_NUMBER.match(label)
        if number and len(label[number.end():].split()) <= 12:
            normalized = number[1] + " " + label[number.end():].strip()
            indexed.setdefault(index, {"title": normalized, "level": number[1].count(".") + 1,
                                       "page": block.page, "index": index})
        elif label.casefold().rstrip(":") in SECTION_NAMES:
            indexed.setdefault(index, {"title": label, "level": 1, "page": block.page, "index": index})

    for level, label, page, top in outline:
        if not by_page[page] or not label.strip():
            continue
        key = re.sub(r"[^\w]", "", label.casefold())
        index = labels.get((page, key))
        if index is None:
            index, _ = min(by_page[page], key=lambda entry: abs(entry[1] - top))
        indexed[index] = {"title": label.strip(), "level": level, "page": page, "index": index}
    return [indexed[index] for index in sorted(indexed)]


def parse_pdf(path, mode, parser="pymupdf", command=None, ocr_language="en"):
    blocks, sizes, warnings, outline = extract(path)
    used_parser = "pymupdf"
    if parser == "mineru":
        blocks = mineru_blocks(path, sizes, command, ocr_language)
        used_parser = parser
    elif parser == "auto" and (not blocks or any("little or no" in note or "glyphs" in note
                                                or "complex layout" in note for note in warnings)):
        try:
            blocks = mineru_blocks(path, sizes, command, ocr_language)
            used_parser = "mineru"
        except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
            warnings.append(f"MinerU fallback unavailable. {error}")

    groups = paragraph_groups(paragraphs_for_mode(blocks, sizes, mode), sizes)
    chunks = [chunk for group in groups for chunk in segment_group(group, mode)]
    if not chunks:
        warnings.append("No readable segments. Try Original mode or use MinerU to recognize scanned text.")
    return {"pages": len(sizes), "parser": used_parser, "warnings": warnings, "chunks": chunks,
            "sections": document_sections(blocks, chunks, outline)}
