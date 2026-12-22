# ListenPDF

[简体中文](README.md#user-content-listenpdf-chinese) · [**English**](#listenpdf)

**Click a paragraph to hear it read aloud and follow the highlighted text in the PDF.** ListenPDF is a Windows app for reading and listening to papers, books, and articles in English and Chinese. Open a paper from Zotero, jump to the experiments, and listen while you check the figures. Export the audio for your commute and pick up where you left off when you get back.

[Download for Windows x64](https://github.com/CharmanY1n/ListenPDF/releases/download/v0.5.0/ListenPDF-0.5.0-windows-x64.zip) · [Download the Zotero plugin](https://github.com/CharmanY1n/ListenPDF/releases/download/v0.5.0/ListenPDF-Zotero-0.2.3.xpi) · [All releases](https://github.com/CharmanY1n/ListenPDF/releases) · [Run from source](#run-from-source)

![ListenPDF highlights the current passage in the PDF, shows the matching text on the right, and tracks playback below.](docs/images/reading.png)

## Quick start

1. Download the Windows x64 ZIP and **extract the entire archive** to a folder you plan to keep. Leave `engine` and `WebView2Loader.dll` beside `listenpdf.exe`. Double-click `listenpdf.exe` to start. The package includes Python and uses [Microsoft WebView2](https://developer.microsoft.com/microsoft-edge/webview2/) for the interface.
2. Drag a PDF into the window and press Play. To start partway through, click a paragraph in the PDF or choose a section from the list.
3. Open **Settings** to change the interface language, voice, and speed. Choose **Academic** for papers or **Original** to hear the text as extracted. To listen offline, select **Windows · Local** and use an installed system voice.

You can start with a PDF and no API key. Install the optional plugin below if you keep your papers in Zotero.

### Open a PDF from Zotero

In Zotero, open **Tools → Plugins** and install `ListenPDF-Zotero-0.2.3.xpi` from a file. Right-click a downloaded PDF attachment and select **Listen with ListenPDF**. The first time the file picker appears, select the `listenpdf.exe` you just extracted. If an item has a single PDF, you can also right-click its title. [Plugin setup and executable path](integrations/zotero/README.en.md)

## When to use ListenPDF

| What you want to do | Tool | How it works |
| --- | --- | --- |
| Listen to a PDF already open in your browser | [Microsoft Edge](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-pdf#read-aloud) | Open the PDF and use Read aloud. |
| Organize papers, take notes, and cite sources | [Zotero](https://www.zotero.org/support/quick_start_guide) | Manage items and attachments in your library, then insert citations and bibliographies as you write. |
| Listen to a paper over several sessions and check figures as you go | **ListenPDF** | Start from a section or paragraph, hear captions when the text refers to them, correct pronunciations, and resume later. |
| Listen on the go and reread passages that catch your attention | **ListenPDF offline listening pack** | Take the audio and synchronized text with you, tap a paragraph to replay it, and bring your progress back to the desktop. |

If you already use Zotero, keep choosing papers in your library. The plugin opens the selected PDF in ListenPDF, where you can track your position and bookmark passages to revisit.

## Features

### Listen to the paper in reading order

- **Page layout.** Academic mode recognizes two-column text, joins titles that span multiple lines, and filters out affiliation markers and vertical arXiv stamps. The PDF view keeps the original layout.
- **Figures and tables.** Suppose the text mentions Figure 3 a page before it appears. Click the reference to locate the figure, listen to its caption separately, or enable **Read each caption after its first reference, including in exports** in Settings.
- **Pronunciation.** Use **Edit narration** to change how an abbreviation sounds, preview common mathematical expressions, or skip a paragraph. Playback and exports use your edits in the current reading mode. You can undo edits at any time. The PDF stays unchanged.
- **Terminology.** Look up definitions and expanded abbreviations in the paper. You can also ask a configured model to explain a term or caption, or suggest headings for upcoming paragraphs in a document without clear sections.

### Listen at your own pace

- **Voices.** Edge offers male and female voices in English and Mandarin, with automatic language selection for each paragraph. For offline listening, use installed Windows voices or download the English Kokoro model. You can also connect an OpenAI-compatible speech service.
- **Resume and bookmark.** ListenPDF remembers your position. Bookmark a paragraph or caption to revisit it. Click **+** next to a document to add it to **Listen later**, then arrange the queue in your preferred order.
- **Import.** Open local PDFs, public PDF links, DOIs, arXiv search results, ChinaXiv IDs, and Zotero attachments. Paste text, open a UTF-8 TXT file, or extract the main text of a public webpage to create a local PDF. For scans, set up [MinerU OCR](docs/windows.en.md#optional-ocr).

### Take your listening offline

Choose **Export → Export MP3** for audio alone. Choose **Export → Offline listening pack** to take synchronized text with you.

1. Copy the ZIP to another device and extract it completely. Open `index.html` in a browser. If prompted, select `listen.mp3` from the same folder.
2. Resume from the position saved at export. Tap a section or paragraph to replay it while following the text and page numbers. Players that support synchronized lyrics can also use `listen.lrc`.
3. Choose **Save progress** in the offline player. Back on your computer, open the same document, choose **Export → Import listening progress**, and select the saved JSON file.

## Data and optional services

Documents, progress, and cached audio stay on your computer. An offline pack contains audio and narration text and leaves out the original PDF. Edge and other online speech services receive the text they synthesize. For explanations, you can use local Ollama or an OpenAI-compatible or Anthropic-compatible service. ListenPDF sends relevant excerpts only when you request an explanation or topic suggestions. Windows Credential Manager stores your API keys. [Configuration and examples](docs/windows.en.md#optional-services)

## Run from source

Install Python 3.13, Node.js 22.13 or later, stable Rust, Visual Studio C++ Build Tools, and WebView2. Run these commands in PowerShell from the repository root.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm ci
npm run tauri dev
```

### Code map

- The [desktop interface](src/main.tsx) and [PDF viewer](src/PdfViewer.tsx) handle playback and highlighting. The [Tauri host](src-tauri/src/main.rs) manages the window and engine process.
- The [library sidebar](src/LibrarySidebar.tsx) manages the queue, [playback navigation](src/playback.ts) handles skipped passages and caption order, and the [export dialog](src/ExportDialog.tsx) offers audio, listening packs, and progress handoff.
- The [Python backend](backend/main.py) connects [paper parsing](backend/pdf_reader.py), [speech engines](backend/providers.py), and [offline listening packs](backend/listening_pack.py).
- The [Zotero plugin](integrations/zotero/README.en.md) opens a PDF from your library in the desktop app.

[Build and test](docs/windows.en.md#verification) · [Product specification](docs/SPEC.en.md) · [Technical design](docs/DESIGN.en.md) · [Development progress](docs/TASKS.en.md) · [Working agreements](AGENTS.en.md)

## Contributing

ListenPDF is open source under the [GNU AGPL-3.0](LICENSE). Third-party components retain their own licenses.

This is my first time building a complete desktop app, from the frontend to the backend. I’m still developing ListenPDF, and I’d love to have you join in. Fork the project, [open an issue](https://github.com/CharmanY1n/ListenPDF/issues), or send a pull request. If a paper sounds wrong, even a page number, what you heard, and how you expected it to sound can help. [Contribution guide](CONTRIBUTING.en.md)
