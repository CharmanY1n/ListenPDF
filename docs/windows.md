# Windows 开发说明

**简体中文** · [English](windows.en.md)

桌面下载和首次配置见 [快速开始](../README.md#快速开始)。开发环境见 [从源码运行](../README.md#从源码运行)。下列命令在项目根目录的 PowerShell 中运行。

## 验证

先按[从源码运行](../README.md#从源码运行)安装依赖。使用 Node.js 22.13 或更新版本运行下面的测试。`npm test` 会检查 TypeScript 类型和播放顺序，覆盖跳过段落、图注重排与文末边界。

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm test
npm run build
cargo check --manifest-path src-tauri/Cargo.toml --locked
~~~

真实语音测试会生成自制英文 PDF，把三个测试段落交给 Edge 合成，再修改首段为中文、跳过第二段。它会验证 MP3、缓存、同步歌词、听读包解码和重启后的纠错及续播进度。

~~~powershell
.\.venv\Scripts\python.exe tests/smoke.py
~~~

用冻结引擎和已下载的 Kokoro 模型复验时，可在同一命令后加上下面的参数，并将模型目录替换为本机的路径。

~~~powershell
.\.venv\Scripts\python.exe tests/smoke.py --engine src-tauri/binaries/listenpdf-engine/listenpdf-engine.exe --model 'D:\path\to\models'
~~~

### Windows 离线验收

安装系统的普通话和美式英文桌面语音后，可用以下命令验证双语合成、MP3 解码、听读包、书签、待听顺序及进度文件。测试在临时文库中进行。

~~~powershell
.\.venv\Scripts\python.exe tests/smoke_windows.py
.\.venv\Scripts\python.exe tests/smoke_windows.py --engine src-tauri/binaries/listenpdf-engine/listenpdf-engine.exe
~~~

## Windows GNU 构建兼容性

本机使用 Rust 1.100.1 的 `x86_64-pc-windows-gnu` 工具链时，默认链接产物启动报错 `0xc0000005`。在已有 LLVM-MinGW 资源编译器的环境中，先执行 `npm run build`，再用以下命令直接指定 Rust 自带的 LLVM 链接器。常规 MSVC 构建无需此步骤。

~~~powershell
$env:RUSTFLAGS = "-C linker-flavor=ld.lld -C linker=rust-lld.exe"
cargo build --release --features tauri/custom-protocol --manifest-path src-tauri/Cargo.toml --locked
~~~

用临时目录放置生成的主程序、WebView2Loader.dll 和独立引擎目录 `engine`。验证主窗口、引擎、打开 PDF 和播放后再替换旧版。复验通过后清理本轮临时文件。

## 构建安装包

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-build.txt
.\scripts\build-windows.ps1
~~~

NSIS 安装包写入 `src-tauri\target\release\bundle\nsis`。若指定了 Rust 目标或自定义 Cargo 输出目录，请查看对应的 `release\bundle\nsis`。安装包内含冻结的 CPython、PyMuPDF、FFmpeg 和本地合成运行时。缺少 WebView2 时，安装程序从微软下载。Kokoro 权重按需下载。分发安装包前请核对 PyMuPDF、FFmpeg 和 eSpeak NG 等打包依赖的许可证。

## 构建 Windows 便携版

在安装构建依赖后，运行 `.\scripts\build-windows.ps1 -EngineOnly` 生成独立引擎。使用 `npm run tauri -- build --no-bundle` 构建主程序，或按上面的 Windows GNU 步骤构建。发布时使用仓库默认的 `com.listenpdf.desktop` 应用标识。

在空目录中放入同一构建的 `listenpdf.exe`、`WebView2Loader.dll`，将 `src-tauri/binaries/listenpdf-engine` 整个目录复制为 `engine`。加入项目许可证、第三方许可与对应源码获取说明，再压缩整个目录。解压后在单独目录复验主窗口及 `tests/smoke_windows.py --engine`。便携版已包含 Python 运行环境，仓库中的 `Setup-ListenPDF.cmd` 用于源码环境。

GitHub Releases 单独提供 Windows ZIP、Zotero XPI 和校验文件。源码标签与桌面版本一致。公开分发时同步提供 [AGPL-3.0 许可](../LICENSE)、相应版本的源码和构建说明，第三方组件保留各自许可。

## 可选扫描识别

在独立的 Python 环境中安装 `mineru[pipeline]==2.7.6` 和所需模型。将该环境中 `Scripts\mineru.exe` 的绝对路径填入 **Settings → MinerU executable**，再选择 **MinerU 2.x** 或 **PyMuPDF with MinerU fallback**。如果是中文扫描件，在「扫描件识别语言」选择「简体中文和英文」。识别在本机 CPU 执行，首次运行可能下载模型。

需要通过 ModelScope 下载模型时，可以从设置了下列环境变量的 PowerShell 启动 ListenPDF。

~~~powershell
$env:MINERU_MODEL_SOURCE = "modelscope"
~~~

## 可选服务

从「设置」分别选择语音引擎和内容解读模型。基础地址填写到版本号为止，程序会附加下表中的路径。自建服务支持 HTTPS 或本机回环地址，禁用重定向。密钥按协议和地址分开保存在 Windows 凭据管理器中。留空沿用对应服务的密钥，换地址前可点击「清除密钥」删除旧项。无密钥的本机服务也能使用。

| 用途 | 基础地址示例 | 请求路径与约定 |
| --- | --- | --- |
| 朗读 | `https://api.openai.com/v1` | [Speech](https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create) 的 `/audio/speech`，填写模型与声音 ID，返回 MP3。 |
| 内容解读 | `https://api.openai.com/v1` | [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) 的 `/chat/completions`，返回文本消息。 |
| 内容解读 | `https://api.anthropic.com/v1` | [Messages](https://platform.claude.com/docs/en/api/messages/create) 的 `/messages`，返回文本内容块。 |

本机兼容服务示例：如果服务在 `http://127.0.0.1:1234/v1/chat/completions` 接受请求，选择 OpenAI / Compatible，基础地址填 `http://127.0.0.1:1234/v1`，使用该服务实际加载的模型名。先在文档里查询术语，找不到定义时点击「询问已配置的模型」。[回环服务测试](../tests/test_services.py) 展示了两个文本接口和语音接口的最小响应格式。

云端语音按段发送朗读文字，试听、预取和全文导出也会产生请求。模型解释仅在点击时发送术语与最多 600 字上下文，或最多 600 字图注。无章节文档可从当前段起提供至多 12 段、每段最多 140 字的预览，返回可点播的小标题。模型结果不会修改原文。外部服务可能收费，请确认文档适合发送给所选服务。

## 可选术语模型

启动本机 Ollama，下载想用的模型，再把 `ollama list` 中的模型名填入 ListenPDF 的「设置 → 内容解读模型 → Ollama」。默认端口为 11434。在 PDF 中查不到术语时，可以主动点「询问本地 Ollama 模型」。
