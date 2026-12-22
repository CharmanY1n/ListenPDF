# Windows development guide

[简体中文](windows.md) · **English**

See [Quick start](../README.en.md#quick-start) for the desktop download and [Run from source](../README.en.md#run-from-source) for development prerequisites. Run the following commands in PowerShell from the repository root.

## Verification

Install the dependencies in [Run from source](../README.en.md#run-from-source) first. Use Node.js 22.13 or later for the tests below. `npm test` checks TypeScript types and playback order, including skipped passages, reordered captions, and document boundaries.

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm test
npm run build
cargo check --manifest-path src-tauri/Cargo.toml --locked
~~~

The speech smoke test creates an English PDF, synthesizes three sample paragraphs with Edge, changes the first to Chinese, and skips the second. It checks the MP3, cache, synchronized lyrics, offline pack decoding, and whether narration edits and playback position survive a restart.

~~~powershell
.\.venv\Scripts\python.exe tests/smoke.py
~~~

To repeat the test with the packaged engine and a downloaded Kokoro model, replace the model directory below with your local path.

~~~powershell
.\.venv\Scripts\python.exe tests/smoke.py --engine src-tauri/binaries/listenpdf-engine/listenpdf-engine.exe --model 'D:\path\to\models'
~~~

### Offline tests on Windows

Install the Mandarin and US English desktop voices. These tests use a temporary library to check bilingual speech, MP3 decoding, offline packs, bookmarks, queue order, and progress files.

~~~powershell
.\.venv\Scripts\python.exe tests/smoke_windows.py
.\.venv\Scripts\python.exe tests/smoke_windows.py --engine src-tauri/binaries/listenpdf-engine/listenpdf-engine.exe
~~~

## Windows GNU builds

On the test machine, the default linker for Rust 1.100.1 with `x86_64-pc-windows-gnu` produced an executable that exited with `0xc0000005` at startup. With the LLVM-MinGW resource compiler available, run `npm run build`, then use Rust’s bundled LLVM linker as shown below. Standard MSVC builds can skip this step.

~~~powershell
$env:RUSTFLAGS = "-C linker-flavor=ld.lld -C linker=rust-lld.exe"
cargo build --release --features tauri/custom-protocol --manifest-path src-tauri/Cargo.toml --locked
~~~

Place the executable, `WebView2Loader.dll`, and the standalone `engine` directory in a temporary folder. Check the main window, engine startup, PDF import, and playback before replacing the working version. Repeat the checks before cleaning up temporary files.

## Build the installer

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-build.txt
.\scripts\build-windows.ps1
~~~

The NSIS installer goes to `src-tauri\target\release\bundle\nsis`. With a custom Rust target or Cargo output directory, look under the corresponding `release\bundle\nsis`. The installer includes CPython, PyMuPDF, FFmpeg, and the local speech runtime. If WebView2 is missing, the installer downloads it from Microsoft. Kokoro weights download on demand. Before distribution, review the licenses for bundled dependencies, including PyMuPDF, FFmpeg, and eSpeak NG.

## Build the portable Windows ZIP

After installing the build dependencies, run `.\scripts\build-windows.ps1 -EngineOnly` to create the standalone engine. Build the desktop executable with `npm run tauri -- build --no-bundle` or follow the Windows GNU steps above. Keep the default application ID `com.listenpdf.desktop` for releases.

In an empty folder, place `listenpdf.exe` and `WebView2Loader.dll` from the same build. Copy the entire `src-tauri/binaries/listenpdf-engine` directory there as `engine`. Include the project license, third-party notices, and instructions for obtaining the corresponding source, then zip the folder. Extract it elsewhere, launch the app, and rerun `tests/smoke_windows.py --engine` with the extracted engine path. The portable ZIP includes Python. The repository’s `Setup-ListenPDF.cmd` is for source environments.

Publish the Windows ZIP, Zotero XPI, and checksums as separate GitHub release assets. Match the source tag to the desktop version. Include the [AGPL-3.0 license](../LICENSE), corresponding source, and build instructions when distributing the app. Third-party components retain their own licenses.

## Optional OCR

Install `mineru[pipeline]==2.7.6` and the required models in a separate Python environment. In **Settings → MinerU executable**, enter the absolute path to that environment’s `Scripts\mineru.exe`. Select **MinerU 2.x** or **PyMuPDF with MinerU fallback**. For Chinese scans, choose **Simplified Chinese and English** under **Scan language**. OCR runs on the local CPU and may download models on first use.

To download models through ModelScope, set this environment variable in PowerShell and start ListenPDF from the same session.

~~~powershell
$env:MINERU_MODEL_SOURCE = "modelscope"
~~~

## Optional services

Choose the speech engine and the model for explanations separately in **Settings**. Enter the base URL through the API version. ListenPDF appends the endpoint path shown below. Custom services can use HTTPS or a local loopback address. Redirects are disabled. Windows Credential Manager stores each key by protocol and address. Leave the key field blank to reuse the saved key. To delete an old key, clear it before changing the address. Local services can also run without a key.

| Use | Example base URL | Endpoint and response |
| --- | --- | --- |
| Narration | `https://api.openai.com/v1` | [Speech](https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create) uses `/audio/speech`. Supply a model and voice ID to receive MP3 audio. |
| Explanations | `https://api.openai.com/v1` | [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) uses `/chat/completions` and returns a text message. |
| Explanations | `https://api.anthropic.com/v1` | [Messages](https://platform.claude.com/docs/en/api/messages/create) uses `/messages` and returns text content blocks. |

For example, if your local server accepts requests at `http://127.0.0.1:1234/v1/chat/completions`, select **OpenAI / Compatible**, enter `http://127.0.0.1:1234/v1` as the base URL, and use the name of the model loaded on that server. Look up a term in the document, then select **Ask configured model** if the document has no definition. The [loopback tests](../tests/test_services.py) show minimal responses for both text protocols and the speech endpoint.

Cloud speech services receive narration one segment at a time. Voice previews, prefetching, and full exports also send requests. When you request an explanation, the model receives a term and up to 600 characters of context, or up to 600 characters of caption text. For documents without sections, topic suggestions use previews of up to 12 segments starting at your current position, with at most 140 characters each. You can jump to suggested headings without changing the document. External services may charge for requests. Make sure you can share the text with the service you choose.

## Optional local terminology model

Start Ollama locally and download a model. Run `ollama list` and enter the model name in ListenPDF under the Ollama option for explanations in Settings. The default port is 11434. If the PDF has no definition for a term, you can ask the local Ollama model for one.
