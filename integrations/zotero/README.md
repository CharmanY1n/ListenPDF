# ListenPDF 的 Zotero 插件

**简体中文** · [English](README.en.md)

插件面向 Windows。清单支持 Zotero 7.0 至 10.0.x，已在 Zotero 10.0.8 验证安装和 PDF 交接。 [下载桌面版和 XPI](https://github.com/CharmanY1n/ListenPDF/releases/latest)

## 安装与使用

1. 在 Zotero 打开「工具 → 插件」，将 `ListenPDF-Zotero-0.2.3.xpi` 拖到插件窗口，或在齿轮菜单中选择从文件安装。
2. 在文库列表中右键文献或 PDF 附件，再选择「用 ListenPDF 收听」。文献下有一份 PDF 时，可以直接右键文献标题。有多份 PDF 时，展开文献，右键你要听的已下载附件。
3. 第一次使用时，选择 Windows 下载包完整解压后的 `listenpdf.exe`。若之前选过旧版本，在 Zotero 的「设置 → 高级 → 配置编辑器」中重置 `extensions.zotero.listenpdf.executable`，再点一次右键菜单选择新位置。

## 从源码打包

在仓库根目录运行以下命令。脚本从 `manifest.json` 读取版本号，将清单和 `bootstrap.js` 放在 XPI 根目录。

~~~powershell
.\.venv\Scripts\python.exe integrations/zotero/build_xpi.py --output-dir ../ListenPDF-Acceptance
~~~

Zotero 的 `update_url` 指向仓库里的 `updates.json`。发布新版 XPI 时，在更新清单中登记实际发布的文件名、SHA-256 校验值和兼容范围。

## 单独检查桌面程序的交接入口

可以用 PowerShell 和自制 PDF 检查 ListenPDF 的交接入口，分别在 ListenPDF 关闭和运行时执行一次。

~~~powershell
& 'D:\path\to\listenpdf.exe' --zotero-pdf 'D:\path\to\sample.pdf'
~~~
