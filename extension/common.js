// 共用：讀設定、抓目前分頁內容、送到桌面程式
async function getSettings() {
  const s = await chrome.storage.local.get({ port: 52525, token: "" });
  return s;
}

async function grabTab(tabId) {
  // 抓「瀏覽器已經載入完成」的網頁 HTML，連 JavaScript 產生的價格也抓得到
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    func: () => {
      const html = document.documentElement.outerHTML;
      return { html: html.length > 4500000 ? html.slice(0, 4500000) : html, title: document.title };
    },
  });
  return result;
}

async function sendToApp(tab) {
  const { port, token } = await getSettings();
  if (!token) throw new Error("尚未設定配對碼，請到擴充的「選項」頁貼上桌面程式的配對碼");
  if (!/^https?:/.test(tab.url || "")) throw new Error("這個分頁不是一般網頁");
  let page = { html: "", title: tab.title };
  try { page = await grabTab(tab.id); } catch (e) { /* 部分頁面不允許讀取，只送網址 */ }
  let res;
  try {
    res = await fetch(`http://127.0.0.1:${port}/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-PC-Token": token },
      body: JSON.stringify({ url: tab.url, title: page.title, html: page.html }),
    });
  } catch (e) {
    throw new Error("連不到桌面程式，請確認「價格比對」程式已開啟");
  }
  if (res.status === 403) throw new Error("配對碼錯誤，請到選項頁重新貼上");
  if (!res.ok) throw new Error("桌面程式回覆錯誤：" + res.status);
}
