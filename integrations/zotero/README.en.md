# ListenPDF for Zotero

[简体中文](README.md) · **English**

This plugin runs on Windows. Its manifest supports Zotero 7.0 through 10.0.x. Installation and PDF handoff were tested in Zotero 10.0.8. [Download the desktop app and XPI](https://github.com/CharmanY1n/ListenPDF/releases/latest)

## Install and listen

1. Open **Tools → Plugins** in Zotero. Drag `ListenPDF-Zotero-0.2.3.xpi` into the plugin window or use the gear menu to install it from a file.
2. Right-click an item or PDF attachment in your library and choose **Listen with ListenPDF**. If an item has one PDF, you can right-click its title. If it has several, expand the item and right-click the downloaded attachment you want.
3. On first use, select `listenpdf.exe` from the fully extracted Windows ZIP. If the plugin still opens an older version, go to **Settings → Advanced → Config Editor** in Zotero, reset `extensions.zotero.listenpdf.executable`, and use the context menu again to choose the new path.

## Build from source

Run this command from the repository root. The script reads the version from `manifest.json` and puts the manifest and `bootstrap.js` at the root of the XPI.

~~~powershell
.\.venv\Scripts\python.exe integrations/zotero/build_xpi.py --output-dir ../ListenPDF-Acceptance
~~~

The Zotero `update_url` points to `updates.json` in this repository. When releasing a new XPI, update the manifest with the published filename, SHA-256 checksum, and supported Zotero versions.

## Test PDF handoff independently

Use PowerShell and a PDF you created. Run the command once with ListenPDF closed and again while it is running.

~~~powershell
& 'D:\path\to\listenpdf.exe' --zotero-pdf 'D:\path\to\sample.pdf'
~~~
