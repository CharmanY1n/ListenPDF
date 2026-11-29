const MENU_ID = 'listenpdf-open-attachment';
const EXECUTABLE_PREF = 'listenpdf.executable';
const localFile = Components.Constructor('@mozilla.org/file/local;1', 'nsIFile', 'initWithPath');
const menuListeners = new WeakMap();
let registeredMenu;

function selectedPdf(items = []) {
    if (items.length !== 1) return null;
    const [item] = items;
    if (item.isPDFAttachment()) return item;
    if (!item.isRegularItem()) return null;
    const pdfs = Zotero.Items.get(item.getAttachments()).filter(attachment => attachment.isPDFAttachment());
    return pdfs.length === 1 ? pdfs[0] : null;
}

async function chooseExecutable(window, chinese) {
    const saved = Zotero.Prefs.get(EXECUTABLE_PREF);
    if (saved) {
        const executable = new localFile(saved);
        if (executable.exists() && executable.isFile()) return executable;
    }

    const { FilePicker } = ChromeUtils.importESModule('chrome://zotero/content/modules/filePicker.mjs');
    const picker = new FilePicker();
    picker.init(window, chinese ? '选择 ListenPDF 程序（listenpdf.exe）' : 'Choose the ListenPDF app (listenpdf.exe)', picker.modeOpen);
    picker.appendFilter('ListenPDF', 'listenpdf.exe');
    if (await picker.show() !== picker.returnOK) return null;
    const path = picker.file;
    const executable = path ? new localFile(path) : null;
    if (!executable?.isFile() || executable.leafName.toLowerCase() !== 'listenpdf.exe') {
        window.alert(chinese ? '请选择 listenpdf.exe。' : 'Please choose listenpdf.exe.');
        return null;
    }
    Zotero.Prefs.set(EXECUTABLE_PREF, path);
    return executable;
}

async function openInListenPdf(window, chinese, attachment) {
    if (!attachment) return;
    const path = await attachment.getFilePathAsync();
    if (!path) {
        window.alert(chinese ? '请先在 Zotero 中下载此 PDF。' : 'Download this PDF in Zotero first.');
        return;
    }
    const executable = await chooseExecutable(window, chinese);
    if (executable) await Zotero.Utilities.Internal.exec(executable, ['--zotero-pdf', path]);
}

function handleCommand(window, chinese, attachment) {
    void openInListenPdf(window, chinese, attachment).catch(error => {
        Zotero.logError(error);
        const message = chinese ? '无法打开 ListenPDF。' : 'Could not open ListenPDF.';
        window.alert(`${message}\n\n${error.message || error}`);
    });
}

function onMainWindowLoad({ window }) {
    if (!Zotero.isWin || Zotero.MenuManager || window.document.getElementById(MENU_ID)) return;
    const menu = window.document.getElementById('zotero-itemmenu');
    if (!menu) return;
    const chinese = Zotero.locale?.startsWith('zh');
    const item = window.document.createXULElement('menuitem');
    item.id = MENU_ID;
    item.setAttribute('label', chinese ? '用 ListenPDF 收听' : 'Listen with ListenPDF');
    const selection = () => selectedPdf(window.ZoteroPane.getSelectedItems());
    item.addEventListener('command', () => handleCommand(window, chinese, selection()));
    const update = () => { item.hidden = !selection(); };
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

function startup({ id }) {
    if (!Zotero.isWin || !Zotero.MenuManager) return;
    const chinese = Zotero.locale?.startsWith('zh');
    registeredMenu = Zotero.MenuManager.registerMenu({
        pluginID: id, menuID: MENU_ID, target: 'main/library/item',
        menus: [{
            menuType: 'menuitem',
            onShowing(_event, context) {
                context.setVisible(Boolean(selectedPdf(context.items)));
                context.menuElem?.setAttribute('label', chinese ? '用 ListenPDF 收听' : 'Listen with ListenPDF');
            },
            onCommand(event, context) {
                handleCommand(event.target.ownerGlobal, chinese, selectedPdf(context.items));
            },
        }],
    });
}
function shutdown(_data, reason) {
    if (reason === APP_SHUTDOWN) return;
    if (registeredMenu) Zotero.MenuManager.unregisterMenu(registeredMenu);
    for (const window of Zotero.getMainWindows()) onMainWindowUnload({ window });
}
