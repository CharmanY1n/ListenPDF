# ListenPDF 的 Zotero 插件

源码面向 Windows 和 Zotero 7.0.x。使用支持 --zotero-pdf 参数的 ListenPDF 开发构建或之后的发布版。

将 manifest.json 和 bootstrap.js 放在 ZIP 根目录，扩展名改为 .xpi，在 Zotero 的「工具 → 插件」中从文件安装。右键单个本机 PDF 附件，选择「用 ListenPDF 收听」。第一次使用时选择 listenpdf.exe。ListenPDF 会导入 PDF 或打开已导入的副本并定位到上次进度。

在 Zotero 关闭且 ListenPDF 打开、关闭两种状态下，可在 PowerShell 中用同一个自制 PDF 验证程序交接。

~~~powershell
& 'D:\path\to\listenpdf.exe' --zotero-pdf 'D:\path\to\sample.pdf'
~~~
