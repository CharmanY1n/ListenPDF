# ListenPDF

ListenPDF 是一款 Windows 桌面 PDF 听读工具，适合边听边看中英文论文、书籍和长文。可以从想听的章节或段落开始，播放时对照高亮原文，下次接着听。平时用 Zotero 管理文献，也可以从文库里直接把 PDF 交给 ListenPDF。

## 快速开始

1. 从发布页下载 `ListenPDF-0.3.0-windows-x64.zip`，解压整个目录。需要 Windows x64、Python 3.13 和 WebView2。 [GitHub Releases](https://github.com/CharmanY1n/ListenPDF/releases/latest) · [Python 3.13](https://www.python.org/downloads/windows/) · [WebView2](https://developer.microsoft.com/microsoft-edge/webview2/)
2. 首次运行解压目录中的 `Setup-ListenPDF.cmd`，等依赖配置完成。以后直接打开同一目录的 `listenpdf.exe`。
3. 把 PDF 拖进窗口，点击播放。想跳着听时，可以直接点正文段落或章节列表。在设置里可切换中英文界面。

### 从 Zotero 打开

从同一发布页下载 `ListenPDF-Zotero-0.2.3.xpi`。在 Zotero 的「工具 → 插件」中从文件安装，然后在文库里右键 PDF 附件，选「用 ListenPDF 收听」。第一次提示选择程序时，指向刚配置好的 `listenpdf.exe`。文献只有一份 PDF 时，也可以直接右键文献标题。 [插件安装说明](integrations/zotero/README.md)

## 功能

- **听读和续播** — 按章节或段落点播，播放时高亮原文，保存进度，并可导出 MP3。
- **中英文声音** — Edge 提供英语和普通话男女声，可按段自动匹配语言。配置 Kokoro 后可以离线朗读英文。
- **文献导入** — 支持本地 PDF、公开链接、DOI、arXiv 搜索和 Zotero 文库。中文或英文扫描件可选用 MinerU 识别。 [OCR 配置](docs/windows.md#可选扫描识别)
- **论文阅读辅助** — 跟随正文里的图表引用定位并试听图注。查找 PDF 中的术语定义或缩写全称，也可以按需用本地 Ollama 获得简短解释。 [本地模型配置](docs/windows.md#可选术语模型)

PDF、进度和音频缓存保存在本机。使用在线 Edge 语音时，待朗读的文字会发送给语音服务。

## 从源码运行

需要 Python 3.13、Node.js 22、Rust stable、Visual Studio C++ Build Tools 和 WebView2。 [Windows 开发说明](docs/windows.md)

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm ci
npm run tauri dev
```

## 一起开发

ListenPDF 还在持续开发迭代中。这是我第一次尝试从前端到后端做完一个完整项目。欢迎大家 Fork、提 Issue 或发 Pull Request，一起改进听读体验、PDF 解析和文档。 [贡献指南](CONTRIBUTING.md) · [开发进度](TASKS.md)
