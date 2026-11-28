# ListenPDF

ListenPDF 是一款 Windows 桌面 PDF 听读工具。打开中英文论文或长文，从想听的章节或段落开始，边听边对照原文。

## 快速开始

需要 Windows x64、Python 3.13、Node.js 22、Rust stable、Visual Studio C++ Build Tools 和 WebView2。从项目根目录运行以下命令。

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm ci
npm run tauri dev
~~~

把有文字层的 PDF 拖入窗口，点击 **Play**。也可以点 PDF 正文或 **Sections** 里的章节直接开始听。播放器旁可以换声音和试听。在 **Settings → Language / 界面语言** 可切换中英文界面。

## 功能

- **听读。** 支持中英文 PDF、章节与段落点播、原文高亮、续播及 MP3 导出。首段生成后即可播放，后续音频按段预生成。
- **声音。** Edge 提供英文与普通话男女声，合成时会把朗读文本发送给在线服务。Kokoro 下载英文模型后可在本机离线合成。导入的 PDF、音频缓存、设置和进度保存在本机。
- **导入。** 支持本地 PDF、公开 PDF 链接或 DOI。DOI 通过 OpenAlex 找开放版本，也可用 arXiv 按标题、作者或 ID 搜索。在「导入 PDF → Zotero」可从本机文库选取附件。Windows Zotero 7.0.x 的右键入口见 [插件说明](integrations/zotero/README.md)。
- **对照原文。** 从当前段的图表引用跳到图注或表注，也可单独收听。选中术语或手动输入，可在这份 PDF 中查找明确的定义和缩写全称。

功能和桌面验收状态见 [任务记录](TASKS.md)。Windows 打包、可选 OCR 和真实音频测试见 [Windows 开发说明](docs/windows.md)。

## 项目结构

| 目录 | 内容 |
| --- | --- |
| [src/](src/) | React 与 TypeScript 界面、PDF.js 阅读视图和播放器 |
| [src-tauri/](src-tauri/) | Tauri 窗口、文件对话框、Zotero 交接和 Python 进程管理 |
| [backend/](backend/) | Python PDF 解析、导入、文档库、语音合成与调度 |
| [integrations/zotero/](integrations/zotero/) | Zotero 右键插件源码 |
| [tests/](tests/) | 解析、播放调度、导入和听读辅助的回归测试 |
| [scripts/](scripts/) | Windows 打包与 Kokoro 性能测量 |

界面通过 Tauri 将请求交给 Python 后端，后端返回原文坐标、音频状态等数据。需求和技术细节见 [产品规格](SPEC.md) 与 [技术设计](DESIGN.md)。

## 参与贡献

这是我第一次尝试从头做一个同时包含前端和后端的完整项目。非常欢迎大家 Fork、提 Issue 或发 Pull Request。修一个小 bug、改进文档、分享能复现解析问题的公开论文，或者试试不同的语音和 PDF 布局，都很有帮助。 [贡献指南](CONTRIBUTING.md)

项目许可证待确定。
