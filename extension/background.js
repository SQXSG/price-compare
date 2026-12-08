importScripts("common.js");

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({ id: "pc-send", title: chrome.i18n.getMessage("menuSend"), contexts: ["page", "link"] });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  try {
    if (info.linkUrl) {
      // 右鍵點連結：只送網址，由桌面程式自己讀
      await sendBody({ url: info.linkUrl, title: info.selectionText || "" });
    } else {
      await sendToApp(tab);
    }
    chrome.action.setBadgeText({ text: "✓", tabId: tab.id });
  } catch (e) {
    chrome.action.setBadgeText({ text: "!", tabId: tab.id });
    console.warn(e);
  }
  setTimeout(() => chrome.action.setBadgeText({ text: "", tabId: tab.id }), 3000);
});
