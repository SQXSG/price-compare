// 共用：讀設定、抓目前分頁內容、送到桌面程式
const _ = (k) => chrome.i18n.getMessage(k);
async function getSettings() {
  const s = await chrome.storage.local.get({ port: 52525, token: "" });
  return s;
}

async function grabTab(tabId) {
  // 抓「瀏覽器已經載入完成」的網頁，連 JavaScript 產生的價格也抓得到（momo、蝦皮都需要這樣）
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId },
    func: () => {
      const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
      // 商品名稱：h1 → og:title → 網頁標題
      const h1 = clean(document.querySelector("h1")?.innerText);
      const og = clean(document.querySelector('meta[property="og:title"]')?.content);
      const name = [h1, og, clean(document.title)].find((s) => s && s.length >= 4) || "";
      // 價格：畫面上方、沒有刪除線、字最大的價格數字
      const money = /^(?:NT\$|\$|＄)\s*\d[\d,]*$|^\d{1,3}(?:,\d{3})+$/;
      let price = "", bestSize = 0, count = 0;
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      let n;
      while ((n = walker.nextNode()) && count++ < 30000) {
        const t = n.nodeValue.trim();
        if (!t || t.length > 15) continue;
        const el = n.parentElement;
        const near = clean(el.parentElement?.innerText).slice(0, 20);
        const ok = money.test(t) || (/^\d{2,7}$/.test(t) && /[$＄]/.test(near));
        if (!ok) continue;
        const r = el.getBoundingClientRect();
        if (r.width === 0 || r.height === 0 || r.top + window.scrollY > 1800) continue;
        const st = getComputedStyle(el);
        if (st.textDecorationLine.includes("line-through") || el.closest("del,s")) continue;
        const size = parseFloat(st.fontSize) || 0;
        if (size > bestSize) { bestSize = size; price = t; }
      }
      const html = document.documentElement.outerHTML;
      return { html: html.length > 4500000 ? html.slice(0, 4500000) : html, title: document.title,
               hint: { name, price } };
    },
  });
  return result;
}

// 送到桌面程式。程式沒開的話，透過 pricecompare:// 連結自動打開程式再重試
async function post(port, token, body) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-PC-Token"] = token; // 舊版程式或手動配對用；新版程式認得這個擴充，不需要
  return fetch(`http://127.0.0.1:${port}/compare`, { method: "POST", headers, body: JSON.stringify(body) });
}

async function launchApp(port) {
  // 安裝程式註冊了 pricecompare:// ，第一次瀏覽器會詢問是否開啟（可勾選「一律允許」）
  const t = await chrome.tabs.create({ url: "pricecompare://start", active: true });
  for (let i = 0; i < 40; i++) {
    await new Promise((r) => setTimeout(r, 500));
    try {
      const r = await fetch(`http://127.0.0.1:${port}/ping`);
      if (r.ok) { chrome.tabs.remove(t.id).catch(() => {}); return true; }
    } catch (e) { /* 還沒開好 */ }
  }
  chrome.tabs.remove(t.id).catch(() => {});
  return false;
}

async function sendBody(body, onStatus) {
  const { port, token } = await getSettings();
  let res;
  try {
    res = await post(port, token, body);
  } catch (e) {
    onStatus && onStatus(_("launching"));
    if (!(await launchApp(port))) throw new Error(_("errNoApp"));
    res = await post(port, token, body);
  }
  if (res.status === 403) throw new Error(_("errToken"));
  if (!res.ok) throw new Error(_("errApp") + res.status);
}

async function sendToApp(tab, onStatus) {
  if (!/^https?:/.test(tab.url || "")) throw new Error(_("errNotPage"));
  let page = { html: "", title: tab.title, hint: null };
  try { page = await grabTab(tab.id); } catch (e) { /* 部分頁面不允許讀取，只送網址 */ }
  await sendBody({ url: tab.url, title: page.title, html: page.html, hint: page.hint }, onStatus);
}
