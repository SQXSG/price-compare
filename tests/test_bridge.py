"""擴充搜尋 momo、蝦皮的流程測試（用假的擴充模擬）。"""
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
os.environ.setdefault("APPDATA", tempfile.mkdtemp())
import ext_bridge  # noqa: E402


def fake_extension(bridge, reply, stop):
    while not stop.is_set():
        task = bridge.poll()
        if task:
            bridge.deliver(task["id"], {"id": task["id"], **reply(task)})
        time.sleep(0.05)


def test_ok_without_wake():
    opened = []
    b = ext_bridge.Bridge(lambda: 52525, opener=opened.append)
    stop = threading.Event()
    threading.Thread(target=fake_extension, args=(b, lambda t: {"status": "ok", "items": [{"title": "x"}]}, stop),
                     daemon=True).start()
    r = b.search("蝦皮購物", "https://shopee.tw/search?keyword=a")
    stop.set()
    assert r["status"] == "ok" and r["items"], r
    assert not opened, "擴充在待命時不應該開叫醒分頁"


def test_login():
    b = ext_bridge.Bridge(lambda: 52525, opener=lambda u: None)
    stop = threading.Event()
    threading.Thread(target=fake_extension, args=(b, lambda t: {"status": "login"}, stop), daemon=True).start()
    assert b.search("蝦皮購物", "u")["status"] == "login"
    stop.set()


def test_no_extension_wakes_once():
    opened = []
    b = ext_bridge.Bridge(lambda: 52525, opener=opened.append)
    ext_bridge.PICKUP_TIMEOUT = 1
    t = time.time()
    assert b.search("momo購物網", "u")["status"] == "none"
    assert opened == ["http://127.0.0.1:52525/wake"], opened
    b.disabled_until = 0
    assert b.search("momo購物網", "u")["status"] == "none"
    assert len(opened) == 1, "沒有擴充時不應該每次都開叫醒分頁"
    assert time.time() - t < 8
    b.poll()  # 擴充出現後恢復
    assert not b.wake_failed


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
