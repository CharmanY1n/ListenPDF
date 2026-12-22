from collections import defaultdict
import re
import unicodedata


LABEL = r"(?<![A-Za-z])(?P<kind>fig(?:ures?|s)?\.?|tables?|图|表)\s*(?P<number>[A-Z]?\d+(?:[.-]\d+)*[A-Z]?|[IVXLCDM]{1,7})(?![A-Z0-9])"
REFERENCE = re.compile(LABEL, re.I)
CAPTION = re.compile(LABEL + r"\s*[.:：。]\s*(?=\S)", re.I)
SENTENCE_BREAK = re.compile(r"[.!?](?=\s|$)|[。！？；]")


def reference_key(match):
    kind = match["kind"].casefold()
    return ("figure" if kind.startswith("fig") or kind == "图" else "table", match["number"].casefold())


def paragraph_key(chunk):
    span = chunk["source_spans"][0]
    return span["page"], span["paragraph_id"]


def find_caption(chunks, index):
    if type(index) is not int or not 0 <= index < len(chunks):
        return None
    chunk = chunks[index]
    text = unicodedata.normalize("NFKC", chunk["speech_text"])
    match = CAPTION.match(text)
    if not match or not chunk["source_spans"]:
        return None
    key = paragraph_key(chunk)
    end = index + 1
    while end < len(chunks) and chunks[end]["source_spans"] and paragraph_key(chunks[end]) == key:
        end += 1
    parts = chunks[index:end]
    kind = match["kind"]
    label = kind + ("" if kind in {"图", "表"} else " ") + match["number"]
    return reference_key(match), end, {
        "index": index, "label": label, "page": key[0],
        "text": " ".join(part["speech_text"] for part in parts),
        "source_spans": [span for part in parts for span in part["source_spans"]],
    }


def caption_references(chunks):
    captions, candidates = {}, defaultdict(list)
    body = []
    index = 0
    while index < len(chunks):
        match = find_caption(chunks, index)
        if match:
            key, end, caption = match
            captions[index] = caption
            candidates[key].append(index)
            index = end
        else:
            body.append(index)
            index += 1

    references = {}
    for index in body:
        matches = []
        text = unicodedata.normalize("NFKC", chunks[index]["speech_text"])
        for match in REFERENCE.finditer(text):
            kind, number = reference_key(match)
            targets = candidates.get((kind, number))
            if not targets and re.search(r"\d[a-z]$", number):
                targets = candidates.get((kind, number[:-1]))
            if targets and len(targets) == 1:
                matches.append(targets[0])
        if matches:
            references[index] = list(dict.fromkeys(matches))
    used = {target for targets in references.values() for target in targets}
    return {index: captions[index] for index in used}, references


def citation_order(chunks, references):
    """Move each unambiguous caption (including continuations) exactly once."""
    after, moved = {}, set()
    for index, targets in references.items():
        if chunks[index].get("skipped"):
            continue
        for target in targets:
            if target in moved:
                continue
            found = find_caption(chunks, target)
            if found:
                group = range(target, found[1])
                after.setdefault(index, []).extend(group)
                moved.update(group)
    order = []
    for index in range(len(chunks)):
        if index not in moved:
            order.append(index)
            order.extend(after.get(index, []))
    return order


def abbreviation_expansion(text, term):
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]{1,11}", term) or not any(char.isupper() for char in term):
        return None
    matches = re.finditer(r"\(\s*" + re.escape(term) + r"\s*\)", text, re.I)
    for match in matches:
        previous = text[max(0, match.start() - 160):match.start()].rstrip()
        words = list(re.finditer(r"[A-Za-z0-9]+", previous))[-len(term):]
        if "".join(word[0][0] for word in words).casefold() != term.casefold():
            continue
        expansion = previous[words[0].start():]
        if re.fullmatch(r"[A-Za-z0-9]+(?:[ -]+[A-Za-z0-9]+)*", expansion):
            return expansion
    return None


def explicit_definition(text, term):
    escaped = re.escape(term)
    if re.search(r"[\u3400-\u9fff]", term):
        pattern = escaped + r"\s*(?:是指|指的是|指|定义为)\s*(?=[^\W\d])"
    else:
        pattern = (r"(?<![A-Za-z0-9_])" + escaped +
                   r"\s+(?:stands for|refers to|is defined as|means|is (?:an?|the) (?:type|form|method|measure|process) of)\s+")
    for match in re.finditer(pattern, text, re.I):
        remainder = text[match.end():]
        if len(remainder) < 3:
            continue
        boundary = SENTENCE_BREAK.search(text, match.end())
        definition = text[match.start():boundary.end() if boundary else len(text)].strip()
        if len(definition) > 220:
            excerpt = definition[:220]
            cut = excerpt.rfind(" ")
            definition = (excerpt[:cut] if cut > 175 else excerpt).rstrip(" ,，") + "…"
        return definition
    return None


def normalize_term(term):
    term = " ".join(unicodedata.normalize("NFKC", term).split()).strip(".,;:!?，。；：！？()[]\"'“”")
    if not term or len(term) > 80 or not re.search(r"[^\W\d_]", term):
        raise ValueError("Choose or enter a short term.")
    return term


def explain_term(chunks, term, position):
    term = normalize_term(term)
    for index in sorted(range(len(chunks)), key=lambda index: abs(index - position)):
        chunk = chunks[index]
        if not chunk["source_spans"]:
            continue
        context = unicodedata.normalize("NFKC", chunk["speech_text"])
        explanation = abbreviation_expansion(context, term) or explicit_definition(context, term)
        if explanation:
            return {"text": explanation, "page": chunk["source_spans"][0]["page"],
                    "source_spans": chunk["source_spans"]}
    return None
