"""本機小型伺服器（只聽 127.0.0.1），讓瀏覽器擴充把目前網頁送進桌面程式。
每個請求都要帶配對碼（X-PC-Token），避免其他網頁偷偷呼叫而花掉你的 API 額度。"""
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def start(port: int, get_token, on_job) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):  # 不要在主控台印出每個請求
            pass

        def _cors(self):
            origin = self.headers.get("Origin", "")
            if origin.startswith(("chrome-extension://", "moz-extension://")):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-PC-Token")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authed(self):
            return hmac.compare_digest(self.headers.get("X-PC-Token", ""), get_token())

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self):
            if self.path == "/ping":
                self._send(200, {"ok": True, "app": "PriceCompare", "authed": self._authed()})
            else:
                self._send(404, {"ok": False})

        def do_POST(self):
            if self.path != "/compare":
                return self._send(404, {"ok": False})
            if not self._authed():
                return self._send(403, {"ok": False, "error": "配對碼錯誤"})
            try:
                n = min(int(self.headers.get("Content-Length", 0)), 5_000_000)
                data = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return self._send(400, {"ok": False, "error": "格式錯誤"})
            url = str(data.get("url", ""))
            if not url.startswith(("http://", "https://")):
                return self._send(400, {"ok": False, "error": "網址無效"})
            on_job({"url": url, "title": str(data.get("title", ""))[:500],
                    "html": str(data.get("html", "")),
                    "hint": data.get("hint") if isinstance(data.get("hint"), dict) else {}})
            self._send(200, {"ok": True})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
