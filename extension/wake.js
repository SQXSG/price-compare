// 桌面程式打開 http://127.0.0.1:<port>/wake 時，叫醒擴充去拿搜尋工作（擴充會自動關掉這個分頁）
chrome.runtime.sendMessage({ type: "pc-wake" });
