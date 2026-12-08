"""檢查更新：版本比較、下載與檔案檢查（用本機假伺服器，不連網）。"""
import functools
import hashlib
import http.server
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import updater  # noqa: E402


def test_versions():
    assert updater.is_newer("1.3.2", "1.3.1")
    assert updater.is_newer("v1.10.0", "1.9.9")
    assert not updater.is_newer("1.3.1", "1.3.1")
    assert updater.is_newer("1.0.0", "dev")


def test_download_and_checksum():
    d = tempfile.mkdtemp()
    data = os.urandom(1_200_000)
    with open(os.path.join(d, "PriceCompare-Setup.exe"), "wb") as f:
        f.write(data)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=d))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/PriceCompare-Setup.exe"
    seen = []
    p = updater.download({"url": url, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()},
                         lambda a, b: seen.append(a))
    assert open(p, "rb").read() == data and seen[-1] == len(data)
    try:
        updater.download({"url": url, "size": len(data), "sha256": "0" * 64})
        raise AssertionError("壞掉的檔案應該被擋下")
    except RuntimeError:
        pass
    srv.shutdown()


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
