importScripts("common.js", "search.js");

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
    startLoop(); // 等程式請擴充搜尋 momo、蝦皮
    chrome.action.setBadgeText({ text: "✓", tabId: tab.id });
  } catch (e) {
    chrome.action.setBadgeText({ text: "!", tabId: tab.id });
    console.warn(e);
  }
  setTimeout(() => chrome.action.setBadgeText({ text: "", tabId: tab.id }), 3000);
});
