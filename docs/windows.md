# Windows 开发说明

桌面下载和首次配置见 [快速开始](../README.md#快速开始)。开发环境见 [从源码运行](../README.md#从源码运行)。下列命令在项目根目录的 PowerShell 中运行。

## 验证

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npm run build
cargo check --manifest-path src-tauri/Cargo.toml --locked
~~~

真实语音测试会生成自制英文 PDF，把三个测试段落交给 Edge 合成，并验证 MP3、缓存和续播。

~~~powershell
.\.venv\Scripts\python.exe tests/smoke.py
~~~

用冻结引擎和已下载的 Kokoro 模型复验时，可在同一命令后加上下面的参数，并将模型目录替换为本机的路径。

~~~powershell
.\.venv\Scripts\python.exe tests/smoke.py --engine src-tauri/binaries/listenpdf-engine/listenpdf-engine.exe --model 'D:\path\to\models'
~~~

## 构建安装包

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-build.txt
.\scripts\build-windows.ps1
~~~

NSIS 安装包写入 `src-tauri\target\release\bundle\nsis`。若指定了 Rust 目标或自定义 Cargo 输出目录，请查看对应的 `release\bundle\nsis`。安装包内含冻结的 CPython、PyMuPDF、FFmpeg 和本地合成运行时。缺少 WebView2 时，安装程序从微软下载。Kokoro 权重按需下载。分发安装包前请核对 PyMuPDF、FFmpeg 和 eSpeak NG 等打包依赖的许可证。

GitHub 发布的 Windows ZIP 使用 `npm run tauri -- build --no-bundle` 生成桌面程序。解压后 `listenpdf.exe` 与 `WebView2Loader.dll`、`backend/`、`Setup-ListenPDF.cmd` 同目录。首次配置在该目录创建 `.venv` 并通过 pip 安装 Python 运行依赖。

## 可选扫描识别

在独立的 Python 环境中安装 `mineru[pipeline]==2.7.6` 和所需模型。将该环境中 `Scripts\mineru.exe` 的绝对路径填入 **Settings → MinerU executable**，再选择 **MinerU 2.x** 或 **PyMuPDF with MinerU fallback**。如果是中文扫描件，在「扫描件识别语言」选择「简体中文和英文」。识别在本机 CPU 执行，首次运行可能下载模型。

需要通过 ModelScope 下载模型时，可以从设置了下列环境变量的 PowerShell 启动 ListenPDF。

~~~powershell
$env:MINERU_MODEL_SOURCE = "modelscope"
~~~

## 可选术语模型

启动本机 Ollama，下载想用的模型，再把 `ollama list` 中的模型名填入 ListenPDF 的「设置 → 术语简释的本地模型」。默认端口为 11434。在 PDF 中查不到术语时，可以主动点「询问本地 Ollama 模型」。
