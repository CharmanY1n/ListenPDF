# ListenPDF

<details name="listenpdf-language">
<summary><strong>简体中文</strong></summary>

<a name="listenpdf-chinese"></a>

[**English**](#user-content-listenpdf-english)

**点一下论文里想听的段落，跟着声音看原文。** ListenPDF 是一款 Windows 中英文 PDF 听读应用。可以从 Zotero 打开论文，跳到实验部分，边听边看高亮原文。出门前还能把音频和同步文字一起带走。

[下载 Windows x64 版](https://github.com/CharmanY1n/ListenPDF/releases/download/v0.5.0/ListenPDF-0.5.0-windows-x64.zip) · [下载 Zotero 插件](https://github.com/CharmanY1n/ListenPDF/releases/download/v0.5.0/ListenPDF-Zotero-0.2.3.xpi) · [全部版本](https://github.com/CharmanY1n/ListenPDF/releases) · [从源码运行](#从源码运行)

![中文界面中，PDF 高亮的段落与右侧朗读文本一致，底部显示播放进度。](docs/images/reading-zh.png)

## 快速开始

1. 下载上方 **Windows x64 版**，完整解压后双击 `listenpdf.exe`。保留同目录的 `engine` 和 `WebView2Loader.dll`。程序包已包含 Python，界面使用 [Microsoft WebView2](https://developer.microsoft.com/microsoft-edge/webview2/)。
2. 把 PDF 拖进窗口，点播放。想从中间开始，可以点 PDF 正文中的段落，或在章节列表中选择起点。
3. 在「设置」中切换语言、声音和语速。听论文可以选「学术」模式，想按提取的原文听可以选「原文」模式。要离线朗读，选择「Windows · 离线」并使用已安装的系统语音。

拖入 PDF 就能开始听，无需配置 API。用 Zotero 管理论文的读者还可以安装下面的插件。

### 从 Zotero 打开

在 Zotero 的「工具 → 插件」里选择从文件安装，打开下载的 `ListenPDF-Zotero-0.2.3.xpi`。在文库里右键已下载的 PDF 附件，选择「用 ListenPDF 收听」。第一次弹出文件选择框时，选刚解压的 `listenpdf.exe`。文献只有一份 PDF 时，也可以直接右键文献标题。[插件安装与路径设置](integrations/zotero/README.md)

## 什么时候用 ListenPDF

| 你想做的事 | 适合的工具 | 具体用法 |
| --- | --- | --- |
| 临时听一份正在浏览的 PDF | [Microsoft Edge](https://learn.microsoft.com/en-us/deployedge/microsoft-edge-pdf#read-aloud) | 打开 PDF，用内置的朗读功能开始听。 |
| 整理文献、做笔记、写论文时插入引用 | [Zotero](https://www.zotero.org/support/quick_start_guide) | 在文库里管理条目和附件，写作时生成引文和参考文献。 |
| 分几次听完论文，遇到图表时回看原文 | **ListenPDF** | 从章节或段落点播，按引用顺序听图注，修正术语读法，记住听到的位置。 |
| 通勤时听，遇到感兴趣的段落再细读 | **ListenPDF 离线听读包** | 带走音频和同步文字，点段落回听，再把进度带回电脑。 |

如果你已经用 Zotero，可以继续在原来的文库里选论文。ListenPDF 插件负责把选中的 PDF 交给桌面应用，听到哪里、哪些段落想重听，都在 ListenPDF 里管理。

## 功能

### 听论文时少受排版干扰

- **整理朗读顺序**　学术模式识别双栏正文，合并跨行标题，过滤作者单位角标、arXiv 侧边版本标记等信息。PDF 视图保留原始排版。
- **跟着引用看图表**　例如正文先提到 Figure 3，图片却排在下一页。可以点引用定位原图、单独听图注，或在设置中开启「首次引用后朗读图表说明」，导出时也按这个顺序。
- **修正读法**　点击「朗读纠错」修改缩写、预览常见公式的读法，或跳过整段。改动用于当前模式的播放和导出，可随时恢复，PDF 原文保持不变。
- **查术语**　先在文中找定义和缩写全称。需要进一步解释时，可以主动向配置的模型询问术语或图注。没有明确章节时，也可以让模型为接下来的段落建议小标题。

### 按自己的节奏听

- **声音**　Edge 在线语音提供英语和普通话男女声，可按段自动选声。离线时可用 Windows 已安装的中英文桌面语音，或下载 Kokoro 英文模型。也可以配置兼容 OpenAI 的语音接口。
- **续播与书签**　应用会记录听到的位置。给段落或图注加书签，方便回到原文。点击文档旁的「＋」加入待听列表，按自己的顺序排列。
- **导入**　支持本地 PDF、公开 PDF 链接、DOI、arXiv 搜索、ChinaXiv 编号和 Zotero 文库。也能粘贴文字、打开 UTF-8 TXT 或提取公开网页正文，排成便于听读的本地 PDF。扫描件可配置 [MinerU 识别](docs/windows.md#可选扫描识别)。

### 离开电脑后继续听

只带音频，选「导出 → 导出 MP3」。想边听边看文字，选「导出 → 离线听读包」。

1. 将听读包 ZIP 复制到另一台设备并完整解压。用浏览器打开 `index.html`，按需选择同目录的 `listen.mp3`。
2. 从导出时的位置继续听，点章节或段落回听，查看同步文字和页码。支持同步歌词的播放器也可以搭配 `listen.lrc` 使用。
3. 在离线播放器点「导出进度」。回到电脑后，在同一文档的「导出 → 导入听读进度」中选择保存的 JSON 文件。

## 数据与可选服务

文档、进度和音频缓存保存在本机。离线听读包包含音频和朗读文字，不含原始 PDF。使用 Edge 或自选在线语音时，待朗读文本会发送到相应服务。内容解读可选本机 Ollama、OpenAI 或 Anthropic 兼容服务，只有主动请求解读时才发送相关摘录。自选 API 密钥由 Windows 凭据管理器保存。[服务配置和示例](docs/windows.md#可选服务)

## 从源码运行

准备 Python 3.13、Node.js 22.13 或更新版本、Rust stable、Visual Studio C++ Build Tools 和 WebView2。在仓库根目录运行以下 PowerShell 命令。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm ci
npm run tauri dev
```

### 代码入口

- [桌面界面](src/main.tsx) 和 [PDF 阅读器](src/PdfViewer.tsx) 负责播放交互与高亮，[Tauri 主程序](src-tauri/src/main.rs) 负责桌面窗口和引擎进程。
- [文库侧栏](src/LibrarySidebar.tsx) 管理待听列表，[播放导航](src/playback.ts) 处理跳过段落与图注顺序，[导出窗口](src/ExportDialog.tsx) 提供音频、听读包和进度交接入口。
- [Python 后端](backend/main.py) 串联 [论文解析](backend/pdf_reader.py)、[语音引擎](backend/providers.py) 和 [离线听读包](backend/listening_pack.py)。
- [Zotero 插件](integrations/zotero/README.md) 把文库中的 PDF 交给桌面程序打开。

[构建与测试](docs/windows.md#验证) · [产品规格](docs/SPEC.md) · [技术设计](docs/DESIGN.md) · [开发进度](docs/TASKS.md) · [协作约定](AGENTS.md)

## 一起开发

ListenPDF 采用 [GNU AGPL-3.0](LICENSE) 开源，第三方组件保留各自的许可证。

这是我第一次尝试把前端、后端和桌面应用做成一个完整的项目。ListenPDF 还在持续开发和迭代，欢迎大家 Fork、[提 Issue](https://github.com/CharmanY1n/ListenPDF/issues) 或提交 Pull Request。遇到一篇读起来不顺的论文，告诉我具体页码、哪里读错了、你希望怎么读，就是很有帮助的贡献。[贡献指南](CONTRIBUTING.md)

</details>

<details name="listenpdf-language" open>
<summary><strong>English</strong></summary>

<a name="listenpdf-english"></a>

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

</details>
