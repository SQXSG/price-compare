// 幫桌面程式搜尋 momo、蝦皮：在你的瀏覽器打開搜尋頁、讀出前 10 筆結果送回程式。
// 跟你自己打開網頁一樣；遇到登入或驗證時把分頁切到前面讓你處理，不會自動繞過。

const LOAD_TIMEOUT = 15000; // 每個網站最多等 15 秒
const IDLE_STOP = 10000;    // 這麼久沒有新的搜尋就停止待命
const MAX_ITEMS = 10;
const MAX_TABS = 3;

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
  let reload = false;
  const running = new Set();
  try {
    while (Date.now() - last < IDLE_STOP || running.size || infoWindows.size) {
      chrome.runtime.getPlatformInfo(() => {}); // 讓背景程式保持清醒
      if (running.size >= MAX_TABS) {
        // 同時最多開 3 個搜尋分頁；滿了就只跟程式說「還在忙」，不拿新工作
        try { await api("/task", { busy: true }); } catch (e) { break; }
        await sleep(400);
        continue;
      }
      let task = null;
      try {
        const res = await api("/task");
        task = res.task;
        // 程式更新後桌面資料夾裡是新版擴充：做完手上的工作就自動重新載入
        if (!reload && res.ext_version && res.ext_version !== chrome.runtime.getManifest().version) {
          // 同一個版本只重新載入一次（擴充若是從別的資料夾載入，版本永遠對不上，避免一直重新載入）
          const { reloadedFor } = await chrome.storage.local.get("reloadedFor");
          if (reloadedFor !== res.ext_version) {
            await chrome.storage.local.set({ reloadedFor: res.ext_version });
            reload = true;
          }
        }
        if (reload && !task && !running.size) break;
        if (wakeTabId) { closeLater(wakeTabId); wakeTabId = null; }
      } catch (e) {
        break; // 程式關了
      }
      if (task && (task.type === "open" || task.type === "close")) {
        // 程式要顯示網頁（例如檢查更新的更新日誌）：另開一個視窗，不動使用者原本的視窗；看完由程式叫我們關掉
        last = Date.now();
        await windowTask(task);
      } else if (task) {
        last = Date.now();
        const p = (task.type === "page" ? runPage(task) : runTask(task)).finally(() => { running.delete(p); last = Date.now(); });
        running.add(p);
      } else {
        // 搜尋都做完了：馬上關掉搜尋視窗（不用等待命結束）
        if (searchWindow && !running.size && Date.now() - last > 2500) {
          chrome.windows.remove(searchWindow).catch(() => {});
          searchWindow = null;
        }
        await sleep(400);
      }
    }
  } finally {
    looping = false;
    if (searchWindow) { chrome.windows.remove(searchWindow).catch(() => {}); searchWindow = null; }
    if (reload) {
      if (wakeTabId) chrome.tabs.remove(wakeTabId).catch(() => {});
      setTimeout(() => chrome.runtime.reload(), 1000);
    }
  }
}

function closeLater(tabId) { setTimeout(() => chrome.tabs.remove(tabId).catch(() => {}), 800); }
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const infoWindows = new Set(); // 程式要求開的說明視窗：開著時繼續待命，才收得到「關掉」
chrome.windows.onRemoved.addListener((id) => infoWindows.delete(id));

async function windowTask(task) {
  let result = { id: task.id, status: "none", items: [] };
  try {
    if (task.type === "open") {
      const w = await chrome.windows.create({ url: task.url, focused: true, type: "normal", width: 980, height: 820 });
      infoWindows.add(w.id);
      result = { id: task.id, status: "ok", items: [], window: w.id };
    } else {
      infoWindows.delete(task.window);
      await chrome.windows.remove(task.window).catch(() => {});
      result = { id: task.id, status: "ok", items: [] };
    }
  } catch (e) { console.warn(e); }
  try { await api("/result", result); } catch (e) { /* 程式已關閉 */ }
}

let windowOpening = null;
async function openTab(url, mode) {
  if (mode === "window") {
    if (searchWindow) {
      try {
        const t = await chrome.tabs.create({ windowId: searchWindow, url, active: false });
        return t.id;
      } catch (e) { searchWindow = null; }
    }
    // 同時有好幾個搜尋時，等第一個把視窗開好，大家共用同一個視窗
    if (windowOpening) {
      try {
        await windowOpening;
        if (searchWindow) {
          const t = await chrome.tabs.create({ windowId: searchWindow, url, active: false });
          return t.id;
        }
      } catch (e) { searchWindow = null; }
    }
    // 另開一個小視窗搜尋（不在使用者原本的視窗開一堆分頁），分頁搜完就關，最後一個關掉時視窗也會關閉。
    // 不縮到最小：縮小的視窗瀏覽器會暫停載入，商品讀不完整
    // 視窗第一個分頁是「正在搜尋」說明頁：搜尋分頁一個個關掉時視窗不會跟著關又重開，全部搜完才整個關閉
    windowOpening = chrome.windows.create({ url: chrome.runtime.getURL("searching.html"), focused: false,
                                            state: "normal", width: 560, height: 680, left: 40, top: 40 });
    try {
      const w = await windowOpening;
      searchWindow = w.id;
    } finally { windowOpening = null; }
    const t = await chrome.tabs.create({ windowId: searchWindow, url, active: false });
    return t.id;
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
    let prev = -1, stable = 0, loaded = false, checking = 0;
    while (Date.now() - start < LOAD_TIMEOUT + (checking ? 8000 : 0)) {
      await sleep(1000);
      let r;
      try {
        [{ result: r }] = await chrome.scripting.executeScript({ target: { tabId }, func: readResults, args: [MAX_ITEMS] });
      } catch (e) { continue; } // 還在載入
      if (r.status === "checking") {
        // 檢查頁：多等一下讓它自己通過；8 秒還沒過就跟登入一樣，把分頁切到前面讓使用者完成
        checking = checking || Date.now();
        if (Date.now() - checking < 8000) continue;
        r = { status: "login", items: [] };
      }
      loaded = true;
      if (r.status === "login") {
        result = { id: task.id, status: "login", items: [] };
        keep = true;
        await showTab(tabId);
        break;
      }
      result = { id: task.id, status: r.items.length ? "ok" : "none", items: r.items, debug: r.debug, empty: r.empty };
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

// 打開 Google 搜尋找到的商品頁，等載入完成後讀出名稱、價格、商品資料，交給程式再比對一次
async function runPage(task) {
  let tabId = null, keep = false;
  let result = { id: task.id, status: "none", items: [] };
  try {
    tabId = await openTab(task.url, task.mode);
    const start = Date.now();
    let checking = 0, readyAt = 0;
    while (Date.now() - start < LOAD_TIMEOUT + (checking ? 8000 : 0)) {
      await sleep(1000);
      let r;
      try {
        [{ result: r }] = await chrome.scripting.executeScript({ target: { tabId }, func: readProduct });
      } catch (e) { continue; } // 還在載入
      if (r.status === "checking") {
        checking = checking || Date.now();
        if (Date.now() - checking < 8000) continue;
        r = { status: "login" };
      }
      if (r.status === "login") {
        result = { id: task.id, status: "login", items: [] };
        keep = true;
        await showTab(tabId);
        break;
      }
      if (!r.ready) continue;
      readyAt = readyAt || Date.now();
      result = { id: task.id, status: "ok", items: [], page: r.page };
      // 價格常常是載入後才出現：有名稱和價格就好，否則載入完成後最多再等 4 秒
      if ((r.page.hint.name && r.page.hint.price) || Date.now() - readyAt > 4000) break;
    }
  } catch (e) {
    console.warn(e);
  }
  if (tabId && !keep) chrome.tabs.remove(tabId).catch(() => {});
  try { await api("/result", result); } catch (e) { /* 程式已關閉 */ }
}

// 在商品頁裡執行：只送摘要（標題、meta、JSON-LD、前段文字），不送整頁 HTML
function readProduct() {
  const host = location.hostname, path = location.pathname + location.search;
  if (/\/buyer\/login|\/verify\/|captcha|punish|\/login\b|_____tmd_____/i.test(path) || /^login\./.test(host)) {
    return { status: "login" };
  }
  if (/^(請稍候|Just a moment|Attention Required|請稍等)/i.test(document.title) ||
      document.querySelector("#challenge-form, #cf-challenge-running, .cf-turnstile, iframe[src*='challenges.cloudflare.com']")) {
    return { status: "checking" };
  }
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const h1 = clean(document.querySelector("h1")?.innerText);
  const og = clean(document.querySelector('meta[property="og:title"]')?.content);
  const name = [h1, og, clean(document.title)].find((s) => s && s.length >= 4) || "";
  // 價格：畫面上方、沒有刪除線、字最大的價格數字（跟送網頁到程式時的規則一樣）
  const money = /^(?:NT\$|\$|＄)\s*\d[\d,]*$|^\d{1,3}(?:,\d{3})+$/;
  let price = "", bestSize = 0, count = 0;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode()) && count++ < 30000) {
    const t = n.nodeValue.trim();
    if (!t || t.length > 15) continue;
    const el = n.parentElement;
    const near = clean(el.parentElement?.innerText).slice(0, 20);
    if (!(money.test(t) || (/^\d{2,7}$/.test(t) && /[$＄]/.test(near)))) continue;
    const rc = el.getBoundingClientRect();
    if (rc.width === 0 || rc.height === 0 || rc.top + window.scrollY > 1800) continue;
    const st = getComputedStyle(el);
    if (st.textDecorationLine.includes("line-through") || el.closest("del,s")) continue;
    const size = parseFloat(st.fontSize) || 0;
    if (size > bestSize) { bestSize = size; price = t; }
  }
  const meta = [...document.querySelectorAll("meta[content]")].slice(0, 200)
    .map((m) => [m.getAttribute("property") || m.getAttribute("name") || m.getAttribute("itemprop") || "", m.content.slice(0, 500)])
    .filter((kv) => kv[0]);
  const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].slice(0, 10)
    .map((s) => (s.textContent || "").slice(0, 50000));
  return { status: "ok", ready: document.readyState === "complete" && !!name,
           page: { url: location.href, title: document.title, meta, ld,
                   text: (document.body?.innerText || "").slice(0, 20000), hint: { name, price } } };
}

// 在搜尋結果頁裡執行：讀出商品標題、價格、網址（每個網站的商品連結長得不一樣）
function readResults(max) {
  const host = location.hostname, path = location.pathname + location.search;
  // Google 搜尋結果：讀出第一頁所有外部連結（哪些是支援的購物網站由程式判斷）
  if (/(^|\.)google\.[a-z.]+$/.test(host)) {
    if (/^consent\./.test(host) || /^\/sorry\//.test(location.pathname) || document.querySelector("#captcha-form, form[action*='sorry']")) {
      return { status: "login", items: [] }; // 同意頁或「我們的系統偵測到異常流量」：交給使用者
    }
    const items = [], seen = new Set();
    for (const a of document.querySelectorAll("#search a[href], #rso a[href], #botstuff a[href], a[href]")) {
      if (items.length >= 40) break;
      let u;
      try { u = new URL(a.href, location.href); } catch (e) { continue; }
      if (/(^|\.)google\./.test(u.hostname) && u.pathname === "/url") {
        try { u = new URL(u.searchParams.get("q") || u.searchParams.get("url") || ""); } catch (e) { continue; }
      }
      if (!/^https?:$/.test(u.protocol) || /(^|\.)(google|gstatic|youtube|googleusercontent)\./.test(u.hostname)) continue;
      if (seen.has(u.href)) continue;
      seen.add(u.href);
      const title = (a.querySelector("h3")?.innerText || a.innerText || "").replace(/\s+/g, " ").trim();
      items.push({ title: title.slice(0, 300), price: null, url: u.href });
    }
    return { status: "ok", items, debug: null, empty: false };
  }
  // 登入或驗證頁：交給使用者處理
  if (/\/buyer\/login|\/verify\/|captcha|punish|\/login\b|_____tmd_____/i.test(path) || /^login\./.test(host)) {
    return { status: "login", items: [] };
  }
  // 「請稍候」之類的瀏覽器檢查頁（例如 Cloudflare）：通常幾秒內會自己通過，太久就交給使用者
  if (/^(請稍候|Just a moment|Attention Required|請稍等)/i.test(document.title) ||
      document.querySelector("#challenge-form, #cf-challenge-running, .cf-turnstile, iframe[src*='challenges.cloudflare.com']")) {
    return { status: "checking", items: [] };
  }
  const SITES = [
    [/shopee\.tw$/, /-i\.\d+\.\d+|\/product\/\d+\/\d+/],
    [/momoshop\.com\.tw$/, /GoodsDetail\.jsp\?i_code=\d+|\/goods\/GoodsDetail/i],
    [/rakuten\.com\.tw$/, /\/shop\/[^/]+\/product\/[^/?#]+/],
    [/books\.com\.tw$/, /\/products\/[0-9A-Z]{6,}/i],
    [/friday\.tw$/, /\/product\/|[?&](pid|productId|prodId)=\d+|\/p\/\d+|\/\d{6,}(\.html)?(\?|$)/i],
    [/etmall\.com\.tw$/, /\/i\/\d+/],
    [/(taobao|tmall)\.com$/, /item\.htm\?.*\bid=\d+|[?&]id=\d+/],
  ];
  const rule = SITES.find(([h]) => h.test(host));
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const struck = (el) => el.closest("del,s,strike") || getComputedStyle(el).textDecorationLine.includes("line-through");
  // 價格：$1,290 / NT$1,290 / ¥59.90 / 395元
  const PRICE = /(?:NT\$|\$|＄|¥|￥)\s*(\d[\d,]*(?:\s*\.\s*\d+)?)|(\d[\d,]*)\s*元/;
  const hasPrice = (el) => PRICE.test(el.innerText || "") || !!el.querySelector('[class*="price" i],[class*="money" i]');
  const parts3 = host.split(".");
  const base = parts3.slice(/\.(com|net|org)\.tw$/.test(host) ? -3 : -2).join(".");
  const BAD = /search|login|logout|cart|member|account|javascript:|\/category|\/cate|\/brand|\/help|\/service|\/event|\/activity|\/promo|\/campaign|\/store\/?$|\/shop\/[^/]+\/?$/i;

  function priceOf(card) {
    // 沒有刪除線的第一個價格（蝦皮的價格區間取最低價）
    const parts = [];
    const walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walker.nextNode())) {
      if (n.parentElement && !struck(n.parentElement)) parts.push(n.nodeValue.trim());
    }
    const m = parts.join(" ").match(PRICE);
    if (m) return (m[1] || m[2]).replace(/\s+/g, "");
    // 有些網站的 $ 是用樣式畫的（不在文字裡）：找 class 名稱有 price / money 的數字
    for (const el of card.querySelectorAll('[class*="price" i],[class*="money" i],[class*="amount" i]')) {
      if (struck(el)) continue;
      const v = clean(el.innerText).match(/\d[\d,]*(?:\.\d+)?/);
      if (v && parseFloat(v[0].replace(/,/g, "")) > 0) return v[0];
    }
    return null;
  }

  function collect(test) {
    const items = [], seen = new Set();
    for (const a of document.querySelectorAll("a[href]")) {
      if (items.length >= max) break;
      let href;
      try { href = new URL(a.href, location.href); } catch (e) { continue; }
      if (!test(href)) continue;
      const idm = (href.pathname + href.search).match(/(?:i_code|[?&]id|pid|productId|prodId)=(\d+)/);
      const key = href.hostname + (idm ? idm[1] : href.pathname);
      if (seen.has(key)) continue;
      // 商品卡片：連結本身，或往外找到含價格的區塊（不要大到包住好幾個商品）
      let card = a;
      for (let i = 0; i < 6 && card && !hasPrice(card); i++) card = card.parentElement;
      if (!card || (card.innerText || "").length > 600) continue;
      const lines = (card.innerText || "").split("\n").map(clean).filter(Boolean);
      let title = lines.map((l) => l.replace(/\s*(?:NT\$|\$|＄|¥|￥)\s*\d[\d,.]*.*$/, ""))
                       .filter((l) => !/^[\d,.%折元\s]+$/.test(l) && l.length >= 6)
                       .sort((x, y) => y.length - x.length)[0] || clean(a.title);
      const img = a.querySelector("img[alt]") || card.querySelector("img[alt]");
      if (img && clean(img.alt).length > title.length) title = clean(img.alt);
      if (!title || title.length < 6) continue;
      seen.add(key);
      items.push({ title: title.slice(0, 300), price: priceOf(card), url: href.href });
    }
    return items;
  }

  // 1. 先用這個網站已知的商品連結格式
  let items = rule ? collect((u) => rule[1].test(u.pathname + u.search)) : [];
  // 2. 讀不到時：找同一個網站、旁邊有價格的連結（通用的商品卡片）
  if (!items.length) {
    const generic = collect((u) => u.hostname.endsWith(base) && u.pathname.length > 3 &&
                                   !BAD.test(u.pathname + u.search) && u.href.split("#")[0] !== location.href.split("#")[0]);
    if (generic.length >= 2) items = generic;
  }
  if (items.length < max) window.scrollBy(0, 1200); // 讓還沒顯示的商品載入
  let debug = null, empty = false;
  if (!items.length && /查無|找不到|沒有找到|沒有符合|無符合|搜尋結果\s*[:：]?\s*0|共\s*0\s*(筆|項|件)|0\s*筆結果|no results/i
      .test((document.body && document.body.innerText || "").slice(0, 20000))) {
    empty = true; // 網站明確說查無商品（不是讀不到）
  }
  if (!items.length) {
    // 診斷資料：讀不到時存起來，方便調整這個網站的讀取規則
    const anchors = [...document.querySelectorAll("a[href]")].slice(0, 60)
      .map((a) => [a.getAttribute("href").slice(0, 160), clean(a.innerText).slice(0, 50)]);
    const prices = [];
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode()) && prices.length < 15) {
      if (PRICE.test(n.nodeValue)) {
        const el = n.parentElement;
        prices.push([clean(n.nodeValue).slice(0, 40), el.tagName, (el.className || "").toString().slice(0, 60),
                     clean(el.parentElement?.parentElement?.innerText).slice(0, 120)]);
      }
    }
    debug = { url: location.href, title: document.title, textLength: (document.body.innerText || "").length,
              anchors, prices };
  }
  return { status: "ok", items, debug, empty };
}

chrome.runtime.onMessage.addListener((msg, sender) => {
  if (msg && msg.type === "pc-wake") startLoop(sender.tab && sender.tab.id);
  if (msg && msg.type === "pc-loop") startLoop();
});
