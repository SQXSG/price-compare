// 幫桌面程式搜尋 momo、蝦皮：在你的瀏覽器打開搜尋頁、讀出前 10 筆結果送回程式。
// 跟你自己打開網頁一樣；遇到登入或驗證時把分頁切到前面讓你處理，不會自動繞過。

const LOAD_TIMEOUT = 15000; // 每個網站最多等 15 秒
const IDLE_STOP = 10000;    // 這麼久沒有新的搜尋就停止待命
const MAX_ITEMS = 10;

let looping = false;
let searchWindow = null; // 「縮小的視窗」模式共用的視窗

async function api(path, body) {
  const { port, token } = await getSettings();
  const headers = { "Content-Type": "application/json" };
  if (token) headers["X-PC-Token"] = token;
  const r = await fetch(`http://127.0.0.1:${port}${path}`, { method: "POST", headers, body: JSON.stringify(body || {}) });
  if (!r.ok) throw new Error("HTTP " + r.status);
  return r.json();
}

// 待命：一直問程式有沒有要搜尋的網站，直到一段時間沒有新的工作
async function startLoop(wakeTabId) {
  if (looping) { if (wakeTabId) closeLater(wakeTabId); return; }
  looping = true;
  let last = Date.now();
  const running = new Set();
  try {
    while (Date.now() - last < IDLE_STOP || running.size) {
      chrome.runtime.getPlatformInfo(() => {}); // 讓背景程式保持清醒
      let task = null;
      try {
        task = (await api("/task")).task;
        if (wakeTabId) { closeLater(wakeTabId); wakeTabId = null; }
      } catch (e) {
        break; // 程式關了
      }
      if (task) {
        last = Date.now();
        const p = runTask(task).finally(() => { running.delete(p); last = Date.now(); });
        running.add(p);
      } else {
        await sleep(400);
      }
    }
  } finally {
    looping = false;
    if (searchWindow) { chrome.windows.remove(searchWindow).catch(() => {}); searchWindow = null; }
  }
}

function closeLater(tabId) { setTimeout(() => chrome.tabs.remove(tabId).catch(() => {}), 800); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function openTab(url, mode) {
  if (mode === "window") {
    if (searchWindow) {
      try {
        const t = await chrome.tabs.create({ windowId: searchWindow, url, active: false });
        return t.id;
      } catch (e) { searchWindow = null; }
    }
    const w = await chrome.windows.create({ url, state: "minimized", focused: false });
    searchWindow = w.id;
    return w.tabs[0].id;
  }
  const t = await chrome.tabs.create({ url, active: false });
  return t.id;
}

async function showTab(tabId) {
  const t = await chrome.tabs.update(tabId, { active: true });
  await chrome.windows.update(t.windowId, { state: "normal", focused: true });
  if (t.windowId === searchWindow) searchWindow = null; // 這個視窗交給使用者，不要自動關掉
}

async function runTask(task) {
  let tabId = null, keep = false;
  let result = { id: task.id, status: "none", items: [] };
  try {
    tabId = await openTab(task.url, task.mode);
    const start = Date.now();
    let prev = -1, stable = 0, loaded = false;
    while (Date.now() - start < LOAD_TIMEOUT) {
      await sleep(1000);
      let r;
      try {
        [{ result: r }] = await chrome.scripting.executeScript({ target: { tabId }, func: readResults, args: [MAX_ITEMS] });
      } catch (e) { continue; } // 還在載入
      loaded = true;
      if (r.status === "login") {
        result = { id: task.id, status: "login", items: [] };
        keep = true;
        await showTab(tabId);
        break;
      }
      result = { id: task.id, status: r.items.length ? "ok" : "none", items: r.items };
      if (r.items.length >= MAX_ITEMS) break;
      stable = r.items.length && r.items.length === prev ? stable + 1 : 0;
      if (stable >= 2) break; // 筆數不再增加
      prev = r.items.length;
    }
    if (result.status === "none" && loaded) result.status = "ok"; // 頁面正常但沒有結果
  } catch (e) {
    console.warn(e);
  }
  if (tabId && !keep) chrome.tabs.remove(tabId).catch(() => {});
  try { await api("/result", result); } catch (e) { /* 程式已關閉 */ }
}

// 在搜尋結果頁裡執行：讀出商品標題、價格、網址
function readResults(max) {
  const path = location.pathname + location.search;
  if (/\/buyer\/login|\/verify\/|captcha|\/login\b/i.test(path)) return { status: "login", items: [] };
  const shopee = location.hostname.endsWith("shopee.tw");
  const link = shopee ? /-i\.\d+\.\d+|\/product\/\d+\/\d+/ : /GoodsDetail\.jsp\?i_code=\d+|\/goods\/GoodsDetail/i;
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const struck = (el) => el.closest("del,s,strike") || getComputedStyle(el).textDecorationLine.includes("line-through");
  const items = [], seen = new Set();
  for (const a of document.querySelectorAll("a[href]")) {
    if (items.length >= max) break;
    const href = a.href;
    if (!link.test(href)) continue;
    const key = shopee ? href.split("?")[0] : (href.match(/i_code=\d+/) || [href])[0];
    if (seen.has(key)) continue;
    // 商品卡片：連結本身，或往外找到含價格的區塊
    let card = a;
    for (let i = 0; i < 4 && card && !/[$＄]\s*\d/.test(card.innerText || ""); i++) card = card.parentElement;
    if (!card) continue;
    const lines = (card.innerText || "").split("\n").map(clean).filter(Boolean);
    let title = lines.map((l) => l.replace(/\s*[$＄]\s*\d[\d,]*.*$/, "")) // 同一行後面接著價格時去掉
                     .filter((l) => !/^[\d,.%折]+$/.test(l) && l.length >= 6)
                     .sort((x, y) => y.length - x.length)[0] || "";
    const img = a.querySelector("img[alt]");
    if (img && clean(img.alt).length > title.length) title = clean(img.alt);
    // 價格：沒有刪除線的第一個 $ 數字（蝦皮的價格區間取最低價）
    const parts = [];
    const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walker.nextNode())) {
      if (n.parentElement && !struck(n.parentElement)) parts.push(n.nodeValue.trim());
    }
    const m = parts.join(" ").match(/[$＄]\s*(\d[\d,]*)/);
    if (!title) continue;
    seen.add(key);
    items.push({ title: title.slice(0, 300), price: m ? m[1] : null, url: href });
  }
  if (items.length < max) window.scrollBy(0, 1200); // 讓還沒顯示的商品載入
  return { status: "ok", items };
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg && msg.type === "pc-wake") startLoop(sender.tab && sender.tab.id);
  if (msg && msg.type === "pc-loop") startLoop();
});
