"""檢查並安裝新版本。

1. 問 GitHub 最新發佈的版本號（不需要登入）。
2. 有新版時下載安裝程式到暫存資料夾，檢查檔案（GitHub 提供的 SHA-256）。
3. 以安裝模式 /SILENT 執行：只顯示進度條，覆蓋原本的程式資料夾和桌面的擴充資料夾，
   沿用上次選的語言與桌面捷徑設定，裝完自動重新打開程式（/UPDATE=1）。
"""
import hashlib
import os
import re
import subprocess
import tempfile

import requests

API = "https://api.github.com/repos/SQXSG/price-compare/releases/latest"
ASSET = "PriceCompare-Setup.exe"


def parse(v: str) -> tuple:
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def is_newer(latest: str, current: str) -> bool:
    return parse(latest) > parse(current)


def latest() -> dict:
    """回傳 {"version", "notes", "url", "size", "sha256"}；連不上時丟出例外。"""
    r = requests.get(API, headers={"Accept": "application/vnd.github+json"}, timeout=15)
    r.raise_for_status()
    j = r.json()
    asset = next((a for a in j.get("assets", []) if a.get("name") == ASSET), None)
    if not asset:
        raise RuntimeError("no installer in the latest release")
    digest = asset.get("digest") or ""
    return {"version": j.get("tag_name", "").lstrip("v"), "notes": j.get("body") or "",
            "url": asset["browser_download_url"], "size": asset.get("size") or 0,
            "sha256": digest.split(":", 1)[1] if digest.startswith("sha256:") else ""}


def download(info: dict, progress=None) -> str:
    """下載到暫存資料夾，回傳檔案路徑。progress(已下載, 總大小) 用來更新進度條。"""
    path = os.path.join(tempfile.mkdtemp(prefix="pc-update-"), ASSET)
    h = hashlib.sha256()
    done = 0
    with requests.get(info["url"], stream=True, timeout=30) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length") or info.get("size") or 0)
        with open(path, "wb") as f:
            for chunk in r.iter_content(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    if done < 1_000_000:
        raise RuntimeError("download too small")
    if info.get("sha256") and h.hexdigest() != info["sha256"].lower():
        raise RuntimeError("checksum mismatch")
    return path


def run_installer(path: str):
    """執行安裝程式（只顯示進度條，不必按下一步）。呼叫後程式要自己關閉，檔案才能被覆蓋。"""
    log = os.path.join(os.path.dirname(path), "install.log")  # 安裝失敗時可以看原因
    args = ["/SILENT", "/SP-", "/SUPPRESSMSGBOXES", "/NOCANCEL", "/NORESTART", "/CLOSEAPPLICATIONS",
            "/UPDATE=1", f"/LOG={log}"]
    if os.name == "nt":
        # 先讓本程式完全結束，等 3 秒再啟動安裝程式；否則安裝程式一開始就看到程式還在，會判定關不掉而放棄
        cmd = f'ping -n 4 127.0.0.1 >nul & start "" "{path}" ' + " ".join(f'"{a}"' for a in args)
        subprocess.Popen(f'cmd /c {cmd}', close_fds=True,
                         creationflags=0x08000000 | 0x00000200)  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    else:
        subprocess.Popen([path] + args, close_fds=True)
    return log
