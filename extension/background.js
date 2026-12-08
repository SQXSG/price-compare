importScripts("common.js");

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "pc-send", title: chrome.i18n.getMessage("menuSend"), contexts: ["page", "link"] });
  chrome.runtime.openOptionsPage();
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const target = info.linkUrl ? { ...tab, url: info.linkUrl, id: null } : tab;
  try {
    if (target.id === null) {
      // 右鍵點連結：只送網址，由桌面程式自己讀
      const { port, token } = await getSettings();
      const r = await fetch(`http://127.0.0.1:${port}/compare`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-PC-Token": token },
        body: JSON.stringify({ url: target.url, title: info.selectionText || "" }),
      });
      if (!r.ok) throw new Error(r.status === 403 ? _("errToken") : _("errApp") + r.status);
    } else {
      await sendToApp(target);
    }
    chrome.action.setBadgeText({ text: "✓", tabId: tab.id });
  } catch (e) {
    chrome.action.setBadgeText({ text: "!", tabId: tab.id });
    console.warn(e);
  }
  setTimeout(() => chrome.action.setBadgeText({ text: "", tabId: tab.id }), 3000);
});
