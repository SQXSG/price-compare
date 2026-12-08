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

async function sendToApp(tab) {
  const { port, token } = await getSettings();
  if (!token) throw new Error(_("errNoToken"));
  if (!/^https?:/.test(tab.url || "")) throw new Error(_("errNotPage"));
  let page = { html: "", title: tab.title, hint: null };
  try { page = await grabTab(tab.id); } catch (e) { /* 部分頁面不允許讀取，只送網址 */ }
  let res;
  try {
    res = await fetch(`http://127.0.0.1:${port}/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-PC-Token": token },
      body: JSON.stringify({ url: tab.url, title: page.title, html: page.html, hint: page.hint }),
    });
  } catch (e) {
    throw new Error(_("errNoApp"));
  }
  if (res.status === 403) throw new Error(_("errToken"));
  if (!res.ok) throw new Error(_("errApp") + res.status);
}
