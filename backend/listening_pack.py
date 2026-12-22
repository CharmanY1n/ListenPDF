"""Offline audio and timed text. The source PDF and library paths stay local."""

import asyncio
from bisect import bisect_left
import hashlib
import json
from html import escape
from pathlib import Path
import tempfile
import zipfile

from backend.providers import ffmpeg, merge_mp3


def progress_key(document):
    texts = [None if c.get("skipped") else c.get("override", c["speech_text"]) for c in document["chunks"]]
    return hashlib.sha256(json.dumps([document["id"], document["profile"], texts]).encode()).hexdigest()


def read_progress(document, state):
    if (not isinstance(state, dict) or type(state.get("version")) is not int
            or state["version"] != 1 or state.get("key") != progress_key(document)):
        raise ValueError("Progress does not match this document or narration.")
    index, seconds = state.get("index"), state.get("seconds")
    if (type(index) is not int or not 0 <= index < len(document["chunks"])
            or document["chunks"][index].get("skipped")
            or type(seconds) not in (int, float) or not 0 <= seconds < 86400):
        raise ValueError("Invalid playback position.")
    return index, seconds


async def packet_duration(path):
    # The MP3 merger copies complete packets, including padding between clips.
    # Sum their durations, not the rounded, gapless duration shown by players.
    frames = await ffmpeg("-i", path, "-map", "0:a:0", "-c:a", "copy", "-f", "framecrc", "-", capture=True)
    ticks = 0
    scale = 0
    for line in frames.splitlines():
        if line.startswith(b"#tb 0:"):
            numerator, denominator = map(int, line.split()[-1].split(b"/"))
            scale = numerator / denominator
        elif line.startswith(b"0,"):
            ticks += int(line.split(b",", 4)[3])
    if ticks * scale <= 0:
        raise ValueError("Could not measure MP3 duration.")
    return ticks * scale


def timestamp(seconds):
    minutes, rest = divmod(round(seconds * 100), 6000)
    return f"{minutes:02}:{rest // 100:02}.{rest % 100:02}"


def transcript(document, chunks, durations, language):
    zh = language == "zh"
    title = escape(document["name"])
    lyrics, rows, links = [], [], []
    elapsed = 0
    resume = 0
    progress = document["progress"]
    available = sorted(chunk["chunk_index"] for chunk in chunks)
    headings = {}
    for section in document["sections"]:
        rank = bisect_left(available, section["index"])
        if rank < len(available):
            headings.setdefault(available[rank], []).append(section)
    resume_rank = min(bisect_left(available, progress["position"]), len(available) - 1)
    for chunk, duration in zip(chunks, durations, strict=True):
        index = chunk["chunk_index"]
        for section in headings.get(index, []):
            label = escape(section["title"])
            links.append(f'<option value="{elapsed:.3f}">{label}</option>')
            rows.append(f"<h2>{label}</h2>")
        if index == available[resume_rank]:
            resume = elapsed + (min(progress["seconds"], duration) if index == progress["position"] else 0)
        text = " ".join(chunk.get("override", chunk["speech_text"]).split())
        page = chunk["source_spans"][0]["page"]
        label = f"第 {page} 页" if zh else f"Page {page}"
        stamp = timestamp(elapsed)
        lyrics.append(f"[{stamp}]{text}\n")
        rows.append(f'<button data-index="{index}" data-time="{elapsed:.3f}"><small>{stamp[:-3]} · {label}</small>{escape(text)}</button>')
        elapsed += duration
    menu = ""
    if links:
        heading = "章节" if zh else "Sections"
        menu = f'<select aria-label="{heading}"><option value="">{heading}</option>{"".join(links)}</select>'
    key = progress_key(document)
    html = f"""<!doctype html><html lang="{'zh-CN' if zh else 'en'}">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · ListenPDF</title>
<style>
body{{margin:auto;max-width:44rem;background:#f5f3eb;color:#23332a;font:17px/1.6 system-ui;overflow-wrap:anywhere}}
header{{position:sticky;top:0;background:#20352c;color:white;padding:.8rem 1rem;border-radius:0 0 12px 12px}}
#progress{{float:right;color:white;background:#39604d;padding:.25rem .5rem;border-radius:6px;font-size:.85rem;margin-left:.5rem}}
strong{{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
audio,select{{display:block;width:100%;margin-top:.5rem}}select{{padding:.4rem;border-radius:6px}}
h2{{font-size:1.1rem;padding:0 1rem}}
button{{font:inherit;text-align:left;background:transparent;color:inherit;width:100%;padding:.8rem 1rem;
border:0;border-radius:10px;cursor:pointer;overflow-wrap:anywhere;scroll-margin-top:12rem}}
small{{display:block;color:#435e50}}button:hover{{background:#fffdf7}}button[aria-current]{{background:#d4e6cd}}
</style>
<header><a id="progress" download="ListenPDF-progress.json" href="#">{'导出进度' if zh else 'Save progress'}</a>
<strong>{title}</strong><audio controls preload="metadata" src="listen.mp3" data-key="{key}" data-resume="{resume:.3f}"></audio>
<label id="picker" hidden>{'请选择包里的 listen.mp3' if zh else 'Choose listen.mp3 from the pack'}
<input type="file" accept="audio/mpeg,.mp3"></label>{menu}</header>
<main>{"".join(rows)}</main>"""
    return "".join(lyrics), html + PLAYER


PLAYER = """
<script>
const audio = document.querySelector('audio'), menu = document.querySelector('select');
const rows = Array.from(document.querySelectorAll('button'));
let current;
let lastSaved = 0;
const storageKey = 'listenpdf:' + audio.dataset.key;
function activeRow() {
  let left = 0, right = rows.length;
  while (left + 1 < right) {
    const mid = Math.floor((left + right) / 2);
    if (Number(rows[mid].dataset.time) <= audio.currentTime) left = mid;
    else right = mid;
  }
  return rows[left];
}
function position() {
  const row = activeRow();
  return {version:1, key:audio.dataset.key, index:Number(row.dataset.index),
          seconds:Math.max(0, audio.currentTime - Number(row.dataset.time))};
}
function remember() {
  if (!audio.readyState || audio.error) return;
  lastSaved = audio.currentTime;
  try { localStorage.setItem(storageKey, JSON.stringify(position())); } catch {}
}
document.getElementById('progress').onclick = event => {
  event.currentTarget.href = 'data:application/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(position()));
};
audio.onpause = remember;
window.addEventListener('pagehide', remember);
document.addEventListener('visibilitychange', () => { if (document.hidden) remember(); });
if ('mediaSession' in navigator) {
  const session = navigator.mediaSession;
  if ('MediaMetadata' in window) session.metadata = new MediaMetadata({title: document.title, artist: 'ListenPDF'});
  for (const [action, offset] of [['nexttrack',1], ['previoustrack',-1]]) {
    try { session.setActionHandler(action, () => {
      const row = rows[rows.indexOf(current) + offset];
      if (row) seek(row.dataset.time);
    }); } catch {}
  }
}
function follow() {
  const row = activeRow();
  if (!row || current === row) return;
  current?.removeAttribute('aria-current');
  current = row;
  row.setAttribute('aria-current', 'true');
  row.scrollIntoView({block:'nearest'});
}
function seek(seconds) {
  audio.currentTime = Number(seconds);
  audio.play().catch(() => {});
}
for (const row of rows) row.onclick = () => seek(row.dataset.time);
if (menu) menu.onchange = () => { if (menu.value) seek(menu.value); menu.selectedIndex = 0; };
audio.ontimeupdate = () => {
  follow();
  if (Math.abs(audio.currentTime - lastSaved) >= 5) remember();
};
function restore() {
  let time = Number(audio.dataset.resume);
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    const row = rows.find(r => Number(r.dataset.index) === saved?.index);
    if (saved?.version === 1 && saved.key === audio.dataset.key && row &&
        Number.isFinite(saved.seconds) && saved.seconds >= 0) {
      const next = rows[rows.indexOf(row) + 1];
      const target = Number(row.dataset.time) + saved.seconds;
      if (target < (next ? Number(next.dataset.time) : audio.duration)) time = target;
    }
  } catch {}
  if (time < audio.duration) audio.currentTime = time;
  lastSaved = audio.currentTime;
  follow();
}
const picker = document.querySelector('#picker');
let chosen;
picker.querySelector('input').onchange = event => {
  const file = event.target.files[0];
  if (!file) return;
  if (chosen) URL.revokeObjectURL(chosen);
  chosen = URL.createObjectURL(file);
  audio.src = chosen;
};
audio.onerror = () => { picker.hidden = false; };
audio.onloadedmetadata = () => { picker.hidden = true; restore(); };
if (audio.error) picker.hidden = false;
else if (audio.readyState) restore();
</script></html>"""


async def write_pack(paths, target, document, chunks, language):
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="listenpdf-") as work:
        audio = Path(work) / "listen.mp3"
        await merge_mp3(paths, audio)
        durations = {}
        for path in dict.fromkeys(paths):
            durations[path] = await packet_duration(path)
        lyrics, html = transcript(document, chunks, [durations[p] for p in paths], language)
        temp = Path(work) / "pack.zip"
        with zipfile.ZipFile(temp, "w") as bundle:
            with bundle.open("listen.mp3", "w", force_zip64=True) as out, audio.open("rb") as source:
                while block := source.read(1024 * 1024):
                    out.write(block)
                    await asyncio.sleep(0)
            bundle.writestr("listen.lrc", lyrics)
            bundle.writestr("index.html", html)
        temp.replace(target)
