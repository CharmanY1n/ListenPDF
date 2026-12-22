# ListenPDF technical design

[简体中文](DESIGN.md) · **English**

## Runtime

ListenPDF uses Tauri 2, React, TypeScript, PyMuPDF, and Python. Rust manages a Python child process without a console window. Tauri commands exchange newline-delimited UTF-8 JSON with the child over standard input and output. Only document copies and cached audio in the application data directory are available through the WebView asset protocol. The desktop window handles file dialogs and drag and drop. React controls playback and PDF.js rendering. The existing CSS layout supports additional themes.

Python maintains one active session and one synthesis task. Starting at the current segment, the scheduler prefetches up to four segments ahead. A jump cancels synthesis outside the new window. Each completed file replaces its temporary file atomically. Cache keys include normalized narration, engine version, voice, generation speed, and format. The WebView controls playback speed. A failure marks only the affected segment, which can be retried. A separate export job fills gaps in order and uses FFmpeg to produce one MP3.

SQLite in the local application data directory tracks documents, source coordinates, parsing quality, recent playback, settings, cached audio, and segment state. A content hash detects duplicate imports. ListenPDF keeps its own PDF copy. After a restart, existing audio files determine which segments are ready. Incomplete work can be repeated.

The parser starts from PyMuPDF text blocks, preserving bounding boxes, fonts, and reading order. The interface shows diagnostics from layout heuristics. MinerU runs through an optional local command. Kokoro uses the ONNX CPU runtime and model files downloaded on demand. PyInstaller packages Python, and Tauri can build an NSIS installer. Release records distinguish packaging checks from tests on a clean system.

PDF.js character maps and standard fonts ship with the frontend and load locally. Edge can select a voice per paragraph. Cache entries use the actual voice ID. Chinese and English MinerU profiles maintain separate parsing caches and playback positions.

## Build and playback decisions

The release build used LLVM-MinGW in the workspace and the Windows linker libraries bundled with Rust. MSVC remains the default target in the project scripts. The standalone engine uses official CPython 3.13 and lives in a separate `engine` directory. The installer includes the Windows runtime DLLs. When WebView2 is missing, the installer fetches the bootstrapper from Microsoft.

Playback updates are incremental and carry a session and revision. Python writes directly to SQLite under `APPLOCALDATA`. React saves progress periodically during playback and on jumps, pauses, document changes, and window close. PDF.js parses documents in a worker. The frontend redraws only the current page and projects paragraph positions through the viewport. PDF and MP3 filenames use ASCII hashes, so the original paths can include Chinese characters.

## Importing links

PDF URLs and DOIs share an entry point. The DOI path first checks OpenAlex for an open copy and offers the original site when a PDF is unavailable. Downloads use public HTTP requests, validate each redirect, and cap download size and elapsed time. Only recognized, successfully parsed PDFs enter SHA-256 duplicate detection and the library. Search results reuse this import path. [OpenAlex full-text locations](https://help.openalex.org/data/locations/)

The official arXiv query API returns Atom records. Downloads use the version in each record. Searches are spaced at least three seconds apart. The **Import PDF** dialog lets readers choose a source. The Zotero option reads **My Library** and attachment paths from a fixed local address.

The Zotero context menu passes the absolute path of the selected PDF. Tauri’s single-instance plugin forwards subsequent launches to the running window, which processes the import when idle. ListenPDF stores listening progress. Zotero manages references, notes, and citations. [Zotero local API](https://www.zotero.org/support/dev/web_api/v3/local_api) · [Zotero plugin development](https://www.zotero.org/support/dev/zotero_7_for_developers)

## Reading aids and model integrations

- **Title and author block.** Position, font size, line spacing, and styling identify the title and authors. Preserve line and span coordinates and superscript flags. Detect affiliation markers separately in the author block and institution lines, where leading numbers may appear on the baseline. Use this structure for Academic narration and keep original text and coordinates for display.
- **Jumping to text.** PDF bookmarks, numbered headings, and layout determine the section hierarchy. Sections and paragraphs map to page coordinates and audio segments. Clicking a section goes to its start. Clicking a paragraph goes to the corresponding audio. Both use the same seek and priority queue.
- **Figure and table references.** Match numbered references using narration segments and source coordinates. Support cross-page jumps and avoid guessing when several captions share a number. Caption previews reuse cached speech and the preview channel while preserving the main playback position. Optional caption reordering applies to prefetching, playback, and export. Explanations use only the caption text.
- **Term lookup.** Prefer explicit definitions and expanded abbreviations near the current paragraph. Include source coordinates with each match. If necessary, the reader can query Ollama manually. The backend uses IPv4 loopback, checks model metadata to reject remote models, and sends the term with at most 600 characters from the current paragraph. Results identify the model. Requests can be cancelled. [Ollama Chat API](https://docs.ollama.com/api/chat)
- **Documents without sections.** A model can suggest headings for up to 12 segments starting at the current position. These provide jump targets while preserving paragraphs, bookmarks, and progress.
- **Model services.** The [speech and text adapters](../backend/services.py) support OpenAI-compatible speech and chat endpoints and Anthropic Messages. Speech caching distinguishes address, model, and voice. Windows Credential Manager stores keys by protocol and address. See the [configuration examples](windows.en.md#optional-services) and [loopback tests](../tests/test_services.py) to add a service.

## Offline listening

The [listening pack](../backend/listening_pack.py) uses actual audio frame durations for LRC timestamps and the offline player. Narration can differ from document order. The player finds the active line by audio time and returns the original segment index and elapsed seconds within it to the desktop. The progress key covers the document, parsing profile, and narration text to prevent importing a different document’s progress or using an outdated edit. When local storage is available, the player saves after the position changes by about five seconds, on pause, and when the page becomes hidden. It preserves the last saved position until audio is ready.
