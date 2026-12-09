"""透過瀏覽器擴充搜尋 momo、蝦皮。

這些網站不讓程式直接搜尋，所以由使用者自己瀏覽器裡的擴充打開搜尋頁、讀出結果送回來，
就跟使用者自己打開網頁一樣。遇到登入或驗證時交給使用者處理，不會自動繞過。

流程：
1. 比價程式呼叫 search(site, url) → 放進待辦清單。
2. 擴充正在待命（剛送過網頁）就會馬上拿到；沒在待命時，程式用預設瀏覽器打開
   http://127.0.0.1:<port>/wake 叫醒擴充（擴充讀完會自動關掉這個分頁）。
3. 擴充 POST /task 拿待辦、搜尋完 POST /result 送回結果。
"""
import itertools
import threading
import time
import webbrowser
from collections import deque

PICKUP_TIMEOUT = 8     # 叫醒後幾秒內擴充沒來拿，就當作沒裝擴充或瀏覽器沒開
RESULT_TIMEOUT = 25    # 擴充拿走後最多等幾秒（網頁載入 15 秒 + 讀取）
QUEUE_TIMEOUT = 90     # 網站很多時排隊等擴充有空，最多等幾秒
POLL_FRESH = 2.5       # 擴充最近幾秒內有來問過，就算「正在待命」


class Bridge:
    def __init__(self, port_getter, mode_getter=lambda: "tab", opener=webbrowser.open):
        self._port = port_getter
        self._mode = mode_getter
        self._open = opener
        self._lock = threading.Lock()
        self._queue = deque()
        self._waiting = {}          # id → {"event", "result", "picked"}
        self._ids = itertools.count(1)
        self._last_poll = 0.0
        self._wake_at = 0.0
        self.disabled_until = 0.0   # 這次比價已確認沒有擴充，就不要每個網站都再等一次
        # 叫醒過一次沒有回應（沒裝擴充或瀏覽器沒開），之後就不再自動開叫醒分頁，免得每次比價都多一個分頁；
        # 擴充只要再來問過一次（例如從擴充送網頁）就恢復
        self.wake_failed = False

    # ---------- 給擴充（local_server）用 ----------
    def poll(self, take=True) -> dict | None:
        """擴充來問有沒有工作。take=False 表示擴充正忙（分頁開滿了），只更新「還在待命」。"""
        with self._lock:
            self._last_poll = time.time()
            self.wake_failed = False
            if not take or not self._queue:
                return None
            tid = self._queue.popleft()
            w = self._waiting.get(tid)
            if not w:
                return None
            w["picked"] = time.time()
            return {"id": tid, "site": w["site"], "url": w["url"], "mode": self._mode(), **w["extra"]}

    def deliver(self, tid, result: dict) -> bool:
        with self._lock:
            w = self._waiting.get(tid)
            if not w:
                return False
            w["result"] = result
            w["event"].set()
            return True

    # ---------- 給比價程式用 ----------
    def active(self) -> bool:
        return time.time() - self._last_poll < POLL_FRESH

    def wake(self):
        # 同一次比價只開一次叫醒分頁
        with self._lock:
            if time.time() - self._wake_at < PICKUP_TIMEOUT:
                return
            self._wake_at = time.time()
        self._open(f"http://127.0.0.1:{self._port()}/wake")

    def open_window(self, url: str):
        """請擴充另開一個視窗顯示網頁（不動使用者原本的視窗），回傳視窗編號；沒有擴充時回傳 None。"""
        r = self.search("", url, type="open")
        return r.get("window") if r.get("status") == "ok" else None

    def close_window(self, window_id) -> None:
        """關掉 open_window 開的視窗。"""
        if window_id is not None:
            self.search("", "", type="close", window=window_id)

    def search(self, site: str, url: str, **extra) -> dict:
        """回傳 {"status": "ok", "items": [...]} / {"status": "login"} / {"status": "none"}（沒有擴充或逾時）
        extra 會一起交給擴充（例如 type="open" 開視窗、type="close" 關視窗）。"""
        if time.time() < self.disabled_until:
            return {"status": "none"}
        tid = next(self._ids)
        w = {"event": threading.Event(), "result": None, "picked": 0.0, "site": site, "url": url, "extra": extra}
        with self._lock:
            self._waiting[tid] = w
            self._queue.append(tid)
        try:
            # 擴充剛送過網頁的話，它會自己來拿；等一下下再決定要不要叫醒
            for _ in range(15):
                if w["picked"] or w["event"].is_set():
                    break
                time.sleep(0.1)
            if not w["picked"] and not self.active():
                if self.wake_failed:
                    return {"status": "none"}
                self.wake()
            # 等擴充來拿：擴充一直在待命（只是前面還有工作在排隊）就繼續等，最多 QUEUE_TIMEOUT 秒
            start = time.time()
            while not w["picked"] and time.time() - start < QUEUE_TIMEOUT:
                if time.time() - start > PICKUP_TIMEOUT and not self.active():
                    break
                time.sleep(0.1)
            if not w["picked"]:
                self.disabled_until = time.time() + 5
                self.wake_failed = True
                return {"status": "none"}
            if not w["event"].wait(RESULT_TIMEOUT):
                return {"status": "none"}
            r = w["result"] or {}
            return r if r.get("status") in ("ok", "login") else {"status": "none"}
        finally:
            with self._lock:
                self._waiting.pop(tid, None)
                try:
                    self._queue.remove(tid)
                except ValueError:
                    pass


WAKE_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Price Compare</title>
<style>body{font-family:"Microsoft JhengHei","Segoe UI",sans-serif;background:#f3f6fb;color:#1f2937;
display:flex;align-items:center;justify-content:center;height:90vh}div{max-width:520px;text-align:center}
#no{display:none;color:#b91c1c;margin-top:14px}</style></head><body><div>
<h2>價格比對 · Price Compare · So sánh giá</h2>
<p>正在用瀏覽器擴充搜尋其他購物網站，這個分頁會自動關閉。<br>
Searching other shopping sites with the browser extension. This tab closes by itself.<br>
Đang tìm trên các trang mua sắm khác bằng tiện ích. Tab này sẽ tự đóng.</p>
<p id="no">沒有偵測到「價格比對小幫手」擴充。請照網站的擴充教學安裝，或直接關掉這個分頁。<br>
The "Price Compare Helper" extension was not detected. Install it from the guide, or just close this tab.<br>
Không thấy tiện ích "Trợ lý so sánh giá". Hãy cài theo hướng dẫn, hoặc đóng tab này.</p>
<p><a href="https://sqxsg.github.io/price-compare/#extension">sqxsg.github.io/price-compare</a></p>
</div><script>setTimeout(function(){document.getElementById("no").style.display="block"},6000)</script>
</body></html>"""
