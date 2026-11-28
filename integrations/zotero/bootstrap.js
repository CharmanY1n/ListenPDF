const MENU_ID = 'listenpdf-open-attachment';
const EXECUTABLE_PREF = 'listenpdf.executable';
const localFile = Components.Constructor('@mozilla.org/file/local;1', 'nsIFile', 'initWithPath');
const menuListeners = new WeakMap();

function selectedPdf(window) {
    const selected = window.ZoteroPane.getSelectedItems();
    return selected.length === 1 && selected[0].isPDFAttachment() ? selected[0] : null;
}

async function chooseExecutable(window, chinese) {
    const saved = Zotero.Prefs.get(EXECUTABLE_PREF);
    if (saved) {
        const executable = new localFile(saved);
        if (executable.exists() && executable.isFile()) return executable;
    }

    const { FilePicker } = ChromeUtils.importESModule('chrome://zotero/content/modules/filePicker.mjs');
    const picker = new FilePicker();
    picker.init(window, chinese ? '选择 listenpdf.exe' : 'Choose listenpdf.exe', picker.modeOpen);
    picker.appendFilter('ListenPDF', 'listenpdf.exe');
    if (await picker.show() !== picker.returnOK) return null;
    const executable = picker.file;
    if (!executable || executable.leafName.toLowerCase() !== 'listenpdf.exe') {
        window.alert(chinese ? '请选择 listenpdf.exe。' : 'Please choose listenpdf.exe.');
        return null;
    }
    Zotero.Prefs.set(EXECUTABLE_PREF, executable.path);
    return executable;
}

async function openInListenPdf(window, chinese) {
    const attachment = selectedPdf(window);
    if (!attachment) return;
    const path = await attachment.getFilePathAsync();
    if (!path) {
        window.alert(chinese ? '请先在 Zotero 中下载此 PDF。' : 'Download this PDF in Zotero first.');
        return;
    }
    const executable = await chooseExecutable(window, chinese);
    if (executable) await Zotero.Utilities.Internal.exec(executable, ['--zotero-pdf', path]);
}

function onMainWindowLoad({ window }) {
    if (!Zotero.isWin || window.document.getElementById(MENU_ID)) return;
    const menu = window.document.getElementById('zotero-itemmenu');
    if (!menu) return;
    const chinese = Zotero.locale?.startsWith('zh');
    const item = window.document.createXULElement('menuitem');
    item.id = MENU_ID;
    item.setAttribute('label', chinese ? '用 ListenPDF 收听' : 'Listen with ListenPDF');
    item.addEventListener('command', () => {
        void openInListenPdf(window, chinese).catch(error => {
            Zotero.logError(error);
            window.alert(chinese ? '无法打开 ListenPDF。' : 'Could not open ListenPDF.');
        });
    });
    const update = () => { item.hidden = !selectedPdf(window); };
    menu.addEventListener('popupshowing', update);
    menu.appendChild(item);
    menuListeners.set(window, update);
}

function onMainWindowUnload({ window }) {
    const update = menuListeners.get(window);
    if (update) window.document.getElementById('zotero-itemmenu')?.removeEventListener('popupshowing', update);
    menuListeners.delete(window);
    window.document.getElementById(MENU_ID)?.remove();
}

function startup() {}
function shutdown(_data, reason) {
    if (reason === APP_SHUTDOWN) return;
    for (const window of Zotero.getMainWindows()) onMainWindowUnload({ window });
}
