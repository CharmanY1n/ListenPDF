# ListenPDF 0.2

ListenPDF 是一个 Windows x64 英文 PDF 听读工具。默认 Edge Guy 以 0.85× 合成，播放器从 1× 开始。导入的 PDF、音频缓存、设置和进度保存在本机。

## 使用方法

1. 运行 Windows 安装包并启动 ListenPDF。
2. 选择 **Import PDF**，或将英文 PDF 拖进窗口。
3. 点击 **Play**。首段生成后开始播放，后续音频按阅读顺序预生成。
4. 在 **Settings** 选择女声、Original／Academic 模式、解析器或深色主题。**Kokoro · Local** 下载模型后使用 CPU 离线合成。已经缓存的 Edge 音频也可离线播放。
5. 点击 **Export MP3** 保存整篇朗读。若音频尚未齐备，导出会先生成缺失段落。

Edge 合成会将朗读文本提交给在线服务。导入的 PDF 和解析坐标保留在本机。Edge 是非正式服务，访问异常时可重试或使用 Kokoro。解析提示显示疑似扫描、乱码和复杂布局。默认解析器适用于有文字层的英文 PDF。

## 可选扫描识别

在独立的 Python 环境中安装 `mineru[pipeline]==2.7.6` 和所需模型。将该环境中 `Scripts\mineru.exe` 的绝对路径填入 **Settings → MinerU executable**，然后选择 **MinerU 2.x** 或 **PyMuPDF with MinerU fallback**。识别使用本地英文 OCR 和 CPU，首次运行可能下载 MinerU 的模型。

如果 Hugging Face 无法连接，可以在启动 ListenPDF 的 PowerShell 环境中设置 `$env:MINERU_MODEL_SOURCE = "modelscope"`。本机用此源下载模型后完成了扫描样本识别。

## 本机开发

使用 Windows x64、官方 CPython 3.12 或 3.13、Node.js 22、Rust stable、Visual Studio C++ Build Tools 和 WebView2。以下命令从项目根目录运行。

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-build.txt
npm ci
npm run tauri dev
```

## 测试和打包

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm run build
.\scripts\build-windows.ps1
```

NSIS 安装包写入 `src-tauri\target\release\bundle\nsis`。若指定 Rust 目标或自定义 Cargo 输出目录，请查看该目标的 `release\bundle\nsis`。安装包内含冻结的 CPython、PyMuPDF、FFmpeg 和本地合成运行时。缺少 WebView2 时，安装程序从微软下载。Kokoro 权重按需下载。

真实 Edge 和导出烟雾测试会创建自制英文 PDF，并提交三个测试段落给 Edge。可提供已经下载的 Kokoro 模型目录及冻结引擎进行复验。

```powershell
.\.venv\Scripts\python.exe tests/smoke.py
.\.venv\Scripts\python.exe tests/smoke.py --engine src-tauri/binaries/listenpdf-engine/listenpdf-engine.exe --model <模型目录>
```

功能范围与验收要求见 [SPEC.md](SPEC.md)，技术设计见 [DESIGN.md](DESIGN.md)，实测状态见 [TASKS.md](TASKS.md)。本构建面向个人使用。对外分发前请核对 PyMuPDF、FFmpeg 和 eSpeak NG 等打包依赖的许可证。
