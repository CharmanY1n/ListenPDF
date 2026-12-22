# ListenPDF development and verification log

[简体中文](TASKS.md) · **English**

## Source review after 0.5.0

The library sidebar, export dialog, and playback navigation now live in separate modules. Navigation computes neighboring segments from the current paragraphs and caption order and reuses them as the playback clock advances. See the [Windows development guide](windows.en.md#verification) to repeat the checks. All 53 backend tests, four navigation tests, TypeScript checks, and the Vite build passed.

An isolated library verified English and Mandarin speech, offline export, progress transfer, and restart recovery with both the source and the existing Windows engine. Browser checks used a simulated desktop bridge for the sidebar, queue ordering, and export options. The README screenshots use a sample PDF, the real parser, and Windows speech. This review did not produce a new desktop package.

## Implementation status

| Step | Work | Evidence |
| --- | --- | --- |
| 1 | Review the project, dependencies, and prototype | Reviewed the README and prototype source. The original Vite build passed. There were no existing tests. The original Python app generated an MP3 with Edge from a sample PDF. |
| 2 | Product, architecture, tasks, and collaboration | Added SPEC, DESIGN, TASKS, and AGENTS. |
| 3 | Speech providers, caching, scheduling, and playback during synthesis | Tests cover first-segment priority, prefetch limits, retries, cancellation on jumps, and cache reuse. The installed build advanced automatically. With the network offline, Edge marked only the affected segment as failed. |
| 4 | Paragraphs, columns, quality checks, parsing rules, and MinerU | Tests cover two columns, scan warnings, paragraphs spanning pages, citation filtering, number preservation, and source mappings. Spot-checked public papers and long documents. MinerU 2.7.6 processed a scan. The packaged engine passed automatic fallback and page-coordinate checks. |
| 5 | Kokoro, model management, engine switching, and offline operation | Model download and SHA-256 verification passed. The packaged engine synthesized and exported audio on the CPU. The source build generated a local MP3 with external DNS and connections blocked. |
| 6 | Library, PDF.js, highlights, resume, export, and settings | SQLite duplicate detection and restart tests passed. The installed app imported, highlighted, played continuously, and resumed. The packaged engine exported entire documents with both speech engines. |
| 7 | Review, full tests, Windows build, and installation | Ten backend tests, TypeScript, Vite, Rust formatting, and the release build passed. A silent NSIS installation, launch, and uninstall succeeded on the test machine. Installation and launch used only Windows system directories in PATH. Testing on another Windows system without development tools remains open. |

**0.2.1** passed 14 backend tests, TypeScript, Vite, and the Rust release build. Desktop checks used a separate data directory. With a sample document, the packaged engine produced decodable English and Chinese audio, exported the full English document, and resumed playback.

**0.2.2** passed 18 backend tests, TypeScript, Vite, and the Rust release build. The packaged engine downloaded and parsed a public Chinese PDF and an open DOI. Repeating the DOI reused the document. Web links could open the original site. Desktop automation did not connect to the WebView2 debugging port, so the full dialog flow still needed verification. Under **Import PDF**, try `10.1371/journal.pone.0000001` for DOI import and `https://example.com/` for the original-site link.

The arXiv and Zotero development build passed 21 backend tests, TypeScript, Vite, plugin syntax checks, and Windows Rust checks. This iteration delivered the source.

The figure-reference and terminology build passed cross-page navigation and caption preview tests on Windows. Playback paused about 22 seconds into a long sample paragraph, stayed on the same paragraph after the caption, and continued to 27 seconds.

The Chinese preview passed 31 backend tests, TypeScript, Vite, and the Windows development build. MinerU extracted Chinese, English, numbers, and coordinates from an image-only scan in about 104 seconds. Edge synthesis and FFmpeg decoding confirmed Guy for English and Yunxi for Mandarin.

The combined test build paired the desktop development build with a newly packaged Windows engine. A cold start with `--zotero-pdf` opened a PDF with Chinese characters in its path. The same window received another PDF and reopened the original. All 31 backend tests and the frontend build passed again. The `ListenPDF-Zotero-0.2.0.xpi` archive matched the source and passed integrity checks. Simulated handoffs worked with both Zotero 7’s legacy menu and the newer menu. See the [plugin instructions](../integrations/zotero/README.en.md) for manual XPI installation.

Zotero 10.0.8 rejected plugin 0.2.0 because the manifest lacked `applications.zotero.update_url`. With the corrected manifest, the same installation API in an isolated profile installed and enabled 0.2.1 and wrote the XPI under `extensions`. The packaging script now rejects manifests without an HTTPS update URL.

In Zotero 10.0.8, plugin 0.2.1 showed its command only on PDF attachments. After an in-place upgrade to 0.2.2 in an isolated library, the menu and command callbacks worked on both a single-PDF parent item and its attachment. Both passed the same Chinese path to ListenPDF. For multiple PDFs, select the attachment explicitly.

Plugin 0.2.2 treated the first-run file picker’s path string as a file object and failed when reading `leafName`. A simulated picker result reproduced the error in an isolated Zotero 10.0.8 profile. After upgrading to 0.2.3, tests covered Zotero’s file picker wrapper, saved executable path, and Windows process launch. ListenPDF imported the test library’s PDF with Chinese characters in its path.

The Windows test build retained the title `ListenPDF` and switched to the Windows GUI subsystem. Verified the PE subsystem, actual window title, and executable hash at the existing test path. Zotero 10.0.8 launched the updated app for the first time and imported a PDF with a Chinese path.

The **0.3.0** Windows ZIP passed TypeScript, Vite, the Rust release build, and 31 backend tests. Setup succeeded from the extracted package in a fresh Python environment. A cold start opened an attachment with a Chinese path. The same window received an English attachment and reopened the original. The Zotero 0.2.3 package matched the source and the update manifest’s SHA-256 checksum.

A 53-page PDF of arXiv 2412.19437v2 verified margin-stamp filtering. Academic mode removed only the narration segment for the vertical first-page stamp. All other text and coordinates matched. Original mode produced identical extraction results. Reopening the paper from an older library resumed 8.25 seconds into the same segment. All 32 backend tests passed.

The **0.3.1** Windows ZIP passed TypeScript, Vite, the Rust release build, and first-run setup. A test library created with the extracted 0.3.0 package was reopened in 0.3.1. The test verified stamp removal, preservation of body coordinates, and resuming within the original segment.

## 0.4.0 local verification

All 37 backend tests, TypeScript, Vite, and the Windows x64 release build passed. The default GNU-linked executable initially exited at startup. After switching to Rust’s LLVM linker, checks confirmed the title, window responsiveness, and engine startup and exit both in staging and at the path configured in Zotero. See the [Windows development guide](windows.en.md).

The standalone engine used Edge to synthesize and decode 16.49 seconds of English speech from a sample. After changing the first paragraph to Chinese and skipping the second, the offline pack contained 8.69 seconds of audio and two timed entries. Edits and progress survived a restart. An isolated Edge test used the built frontend, simulated desktop APIs, and the standalone engine to check source text, editing, consecutive skips, restoring defaults, and export. The extracted player passed position, navigation, and highlighting checks on desktop and in a simulated 360 × 740 touch viewport. File access, background playback, and lock-screen playback on a physical Android device remained untested. This version was not published on GitHub.

## 0.5.0 local verification

All 52 backend tests, TypeScript, Vite, and the Windows x64 release build passed. The build used the LLVM linker. The desktop app and bundled engine were started in a temporary folder and retested at the original Zotero path. Plugin 0.2.3 and the existing library identifier were retained.

In an isolated library, the engine synthesized 3.00 seconds of English and 3.44 seconds of Mandarin using Windows voices. Tests verified decoding, pack export, progress validation, and persistence of bookmarks and queue order. A Kokoro full-document caching test created a 1.31-second sample and hit the cache on the next request. Local loopback services and temporary credentials tested speech and text requests from the packaged engine. Credential creation, isolation, retrieval, and deletion passed. Anthropic Messages used a loopback test. No paid accounts were connected.

Frontend checks used an isolated Edge instance, simulated desktop APIs, and the real standalone engine. Tests covered queue sorting and removal, bookmark navigation, formula expansion, Chinese text-to-PDF conversion, and caption playback and export in order 1 → 3 → 2. At a simulated 360 × 740 touch viewport, the offline player passed section navigation, synchronized highlighting, local resume, progress export, and handoff back to Windows. No physical Android device was connected. To verify on a device, extract the ZIP, open `index.html`, test background and lock-screen playback, export progress, and import it into the same document on Windows.

Academic mode produced 169 segments, 17 sections, and four matched captions for a 24-page local paper. The title kept coordinates for both lines. In both modes, each segment appeared exactly once after reordering. Reopening a saved parse preserved its original segmentation.

## 0.5.0 release verification

All 53 tests passed, including a Node.js regression test for background progress, resuming across segments, invalid progress, and preserving saved progress before audio loads. The release uses `com.listenpdf.desktop` to keep the existing public release library location. The local test build retains a separate library identifier. The rebuilt engine passed Windows bilingual synthesis, pack decoding, progress handoff, and restart tests.

### Remaining verification and evaluation

- Test file access, background and lock-screen playback, resume, and progress handoff on physical Android hardware using the steps above. Retest the download on Windows without development tools.
- Recheck ChinaXiv responses and user-selected cloud models when the services are available. Loopback tests cover protocols and error handling.
- Keep the Kokoro benchmark reproducible. Automatic synchronization, Apple clients, and visual figure analysis await usage feedback.

## 0.5.0 performance

The test machine had 16 logical cores. With two fixed English samples, the first run produced median real-time factors of 2.74, 2.80, 3.72, and 7.23 for 8, 6, 4, and 2 threads respectively. A second run produced 4.15, 3.52, 4.52, and 3.65 for 8, 10, 12, and 16 threads. Alternating default and dynamic chunking with 8 threads yielded about 3.2 for both. No consistent improvement emerged. The thread cap remains 8, and users can precompute the full document. Repeat with `scripts/benchmark_kokoro.py --models <model-directory> --threads 8 6 4 2`.

## Features and verification status

| Priority | Task | Status and evidence |
| --- | --- | --- |
| P1 | Titles and affiliation markers | The sample title became one segment with two lines of coordinates. Author and institution names remained. Affiliation numbers, `*`, and `†` were skipped. Regression tests cover body superscripts. |
| P1 | Voice picker near the player | Desktop tests covered rapid switching, real previews, and saved preferences. |
| P2 | Play by section or paragraph | Verified section selection, paragraph clicks, and jumps during playback. The sample index included experiments and subsections. A regression test covers resuming after reparsing an older document. |
| P3 | Chinese PDFs and speech | Chinese OCR, PDF.js character maps, and automatic Edge voices are implemented. Version 0.5.0 adds offline Windows Mandarin and English speech using installed desktop voices. |
| P3 | Simplified Chinese and English interface | Independent language selection and persistence verified. |
| P4 | Continuous playback and Kokoro performance | Desktop tests reused the preloaded audio element. One transition took 8 ms from the previous segment ending to the next starting. Kokoro profiling and thread tuning are complete. Long-document synthesis still needs improvement. |
| P5 | Public PDF links and DOI import | The packaged engine passed Chinese PDF, OpenAlex DOI, duplicate detection, and webpage fallback checks. Readers can import a downloaded file if a direct link is unavailable. |
| P6 | Paper and text import | Verified arXiv title, author, and ID search. Version 0.5.0 supports pasted text, TXT, public webpage text, and ChinaXiv IDs. ChinaXiv sample 202612.00649 yielded a PDF URL, but downloads and keyword search returned HTTP 403. The original site remains accessible from the app. |
| P7 | Listen with ListenPDF in Zotero | Adapted the newer menu API. A right-click on a test attachment in an isolated Zotero 10.0.8 library opened the correct PDF. The 0.2.1 installation and activation API checks passed. Verification in the regular library is left to the user. |
| P7 | Select a Zotero document in ListenPDF | Read-only search and attachment import use My Library. The local API responded in an isolated Zotero 7.0.32 profile. Loopback tests cover disabled communication, selected attachments, and missing files. |
| P8 | Locate and listen to referenced captions | Locate, bookmark, and preview captions. Version 0.5.0 optionally reorders captions for playback and export. Models interpret caption text only. Visual image analysis remains open. |
| P8 | Brief bilingual definitions | Select or enter a term, find an explicit definition or expanded abbreviation in the PDF, and jump to its source. If absent, optionally ask local Ollama. |
| P9 | Local Ollama explanations | Saved settings, manual requests, model labels, and cancellation are implemented. HTTP loopback tests cover current-segment context, remote model rejection, missing models, and redirects. A real request passed with portable Ollama 0.40.19 on CPU and smollm2:135m. |
| P1 | Narration edits and segment retries | Implemented edits, skips, restoration, and a list of changes. Version 0.5.0 adds asymmetric column detection and previews for common mathematical symbols. Readers can correct complex formulas manually. |
| P2 | Export listening packs on Windows | Version 0.4.0 supports a single MP3 or a ZIP with MP3, LRC, and an offline player. Navigate by paragraph or section, resume from the exported position, and see source page numbers. The original PDF stays out of the pack. |
| P2 | Manual Windows and Android handoff | Version 0.5.0 adds saved progress, return to desktop, sections, and media controls. File access, background and lock-screen playback, and resume need physical Android testing. |
| P3 | Bookmarks and listening queue | Version 0.5.0 supports paragraph and caption bookmarks, resume within a segment, and adding, ordering, and removing queued documents. |
| Undecided | Automatic sync, macOS, and iPhone | Evaluate progress and bookmark sync after verifying Windows and Android handoff. Apple platforms need test devices or community contributors. |
| Optional | Group documents without clear sections | A configured model can suggest topics for up to 12 upcoming segments. The preview supports jumps while preserving the original segmentation. |
| Optional | Cloud and local model extensions | Version 0.5.0 supports OpenAI-compatible speech, OpenAI-compatible and Anthropic-compatible explanations, Ollama, configurable base URLs, and Windows Credential Manager. See [configuration](windows.en.md) and [tests](../tests/test_services.py). Live cloud tests require a chosen service and credentials. |
