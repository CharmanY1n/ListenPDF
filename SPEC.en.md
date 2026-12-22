# ListenPDF for Windows · Product specification

[简体中文](SPEC.md) · **English**

ListenPDF is a PDF listening app for research papers and long articles. Readers can follow the original PDF, locate passages, and resume listening. The default voice is Guy from Edge, with synthesis speed at 0.85× and playback speed at 1×. Documents and playback progress stay on the local computer.

## Acceptance criteria

| Area | Expected behavior |
| --- | --- |
| First segment and continuous playback | Play as soon as the first segment is ready, then continue in order. Show a waiting state when needed. A jump moves the prefetch window. A cancelled task or a task from another document cannot take over playback. |
| Resume and recovery | Support pause, previous and next segment, skip forward and back, seeking within a segment, speed changes, and retrying a failed segment. Reopening restores the document, segment, and position within it. |
| Cache and export | Reuse complete audio for identical text and voice settings. Regenerate after clearing the cache. Export one playable MP3 in narration order. |
| Narration edits | Correct or skip a segment for a specific document and reading mode. Restore it from the edits list. Keep the source text and highlights intact. Playback, prefetching, and export use the same edits. |
| Offline listening pack | Optionally export a ZIP containing MP3, LRC, and an offline player with synchronized text. Show page numbers, allow jumps to sections and paragraphs, and resume from the position at export. Leave out the PDF by default. |
| Parsing | Preserve pages, paragraphs, and coordinates in ordinary PDFs and two-column papers. Report scans, garbled text, likely missing characters, broken words, and complex layouts. Offer MinerU as a manual choice or fallback. |
| Text fidelity | Original mode retains extracted reading content. Academic mode conservatively filters repeated headers and footers, vertical arXiv stamps, recognizable citations, and bibliographies. Preserve inline arXiv IDs, meaningful numbers, formulas, table text, and paragraph mappings. |
| Local speech | Download Kokoro on demand. Support CPU synthesis, two English voices, and adjustable generation speed. Work offline after download. |
| Reader and library | Open a PDF through the file picker or drag and drop. Show local documents and recent progress. Display the original PDF, follow playback, highlight the current passage, and allow removal of the local copy. |
| Distribution | Include the runtimes for Python, audio processing, and basic parsing in the Windows x64 installer. Verify installation, launch, import, synthesis, playback, and export on Windows without development tools. |

The two reading modes are Original and Academic. Windows offline speech uses installed Mandarin and English voices. Users can cache an entire document with Kokoro or configure a compatible speech service. No account is required. Offline playback progress transfers manually through a file.

Measure time to first audio, real-time factor, and cache hits. Report reading order, voice naturalness, and environments still awaiting verification separately.

## Additional features

| Feature | Expected behavior |
| --- | --- |
| Paper title and authors | In Academic mode, read a multiline title as one segment while preserving its words and meaningful hyphens. Read authors in order and skip identifiable affiliation numbers and author notes. Keep institution names, body text numbers, formulas, and meaningful superscripts and subscripts. Map highlights to both title lines. |
| Section and paragraph playback | In a paper with clear sections, let the reader start from a subsection in the list or a paragraph in the PDF. Move playback and highlights to the selection. Prioritize synthesis if the audio is missing. |
| Voices and languages | Select and preview a voice near the player. Edge can choose English or Mandarin for each paragraph while retaining the preferred voice gender. Preserve Chinese line breaks, punctuation, and mixed text. Offer Simplified Chinese and English recognition in MinerU. |
| Interface language | Switch between Simplified Chinese and English in Settings and remember the choice independently of the voice. |

For a matched figure or table reference, expand **Referenced figures and tables** to see its caption, locate the original page, bookmark it, or play it separately. With caption reordering enabled, move each unambiguous caption after its first valid reference. Prefetching, playback, and export share this order. Keep source coordinates and section indices. Store bookmarks by document and parsing profile, and order the listening queue by document.

Import local PDFs, public PDF links, and DOIs. Look up an open copy for a DOI. Route downloadable files through the existing parser and duplicate detection. If only a landing page is available or login is required, let the reader open the site in a browser and import a downloaded copy.

Search papers by title, author, or arXiv ID with the [official arXiv API](https://info.arxiv.org/help/api/user-manual.html). Use the ChinaXiv website for search and accept IDs or public paper pages for import. Convert public webpage text, pasted text, and UTF-8 TXT files to PDFs locally. Extract the main text without running webpage scripts or preserving the page layout.

Let readers select a term in the narration or enter it manually. Search the local PDF for explicit definitions and expanded abbreviations, favor the nearest match, and link to the source. If there is no match, readers can request a one-sentence explanation from their configured local Ollama model. Identify the model in the result.

## Zotero integration

- **From Zotero.** The Windows plugin adds **Listen with ListenPDF** to the PDF attachment menu. ListenPDF opens the document and restores any saved position. The reader starts playback.
- **From ListenPDF.** Under **Import PDF → Zotero**, search the local **My Library** collection and choose an attachment. Explain when Zotero is closed, local communication is disabled, or the file is missing locally.

## Optional models

Keep the main interface focused on opening PDFs, finding passages, and listening. Built-in voices work without an account or API setup. Edge uses the network. Kokoro works offline after model download. Keep advanced options in Settings and let readers choose speech and explanation models independently.

- **Narration.** Keep Edge and Kokoro available and support extensions for cloud speech services and local engines.
- **Explanations.** Off by default. Local Ollama and OpenAI-compatible or Anthropic-compatible services can explain terms and captions or suggest groups for the next 12 segments of a document without sections. Keep the PDF and original segmentation intact. Exclude images and full documents from these requests.
- **Community extensions.** Provide configurable addresses, adapters, and examples for custom models. Offer services only for capabilities they support.
