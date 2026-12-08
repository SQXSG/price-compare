"""在 Windows 上實際建立桌面捷徑，確認檔案存在且指向正確，再刪除。"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import shortcut  # noqa: E402

path = shortcut.create()
print("建立：", path)
assert os.path.exists(path), "捷徑檔不存在"
r = subprocess.run(["powershell", "-NoProfile", "-Command",
                    "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                    "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
                    "Write-Output $s.TargetPath; Write-Output $s.Arguments"],
                   env=dict(os.environ, LNK=path), capture_output=True, text=True, encoding="utf-8")
print(repr(r.stdout), repr(r.stderr))
target, args, _ = shortcut.target()
lines = [x.strip().lstrip("\ufeff") for x in r.stdout.splitlines() if x.strip()]
print("預期目標：", target)
assert lines and lines[0].lower() == target.lower(), "捷徑目標不對"
os.remove(path)
print("OK")
