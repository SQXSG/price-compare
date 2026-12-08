"""在 Windows 桌面建立「價格比對」捷徑（用 Windows 內建的 PowerShell，不需額外套件）。"""
import os
import subprocess
import sys

PS = r"""
$desk = [Environment]::GetFolderPath('Desktop')
$lnk = Join-Path $desk $env:PC_NAME
# 先用英文檔名建立再改名：部分非中文 Windows 無法直接用中文檔名儲存捷徑
$tmp = Join-Path $desk 'PriceCompare_tmp.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($tmp)
$s.TargetPath = $env:PC_TARGET
$s.Arguments = $env:PC_ARGS
$s.WorkingDirectory = $env:PC_WORKDIR
$s.IconLocation = $env:PC_ICON
$s.Description = '價格比對'
$s.Save()
Move-Item -LiteralPath $tmp -Destination $lnk -Force
Write-Output $lnk
"""


def target() -> tuple[str, str, str]:
    """回傳 (執行檔, 參數, 工作資料夾)。打包成 exe 時就是 exe 本身。"""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return exe, "", os.path.dirname(exe)
    py = sys.executable
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    main = os.path.abspath(os.path.join(os.path.dirname(__file__), "main.py"))
    return (pyw if os.path.exists(pyw) else py), f'"{main}"', os.path.dirname(main)


def create() -> str:
    """建立捷徑，回傳捷徑路徑；失敗時丟出 RuntimeError。"""
    if sys.platform != "win32":
        raise RuntimeError("只有 Windows 可以建立桌面捷徑")
    exe, args, workdir = target()
    env = dict(os.environ, PC_TARGET=exe, PC_ARGS=args, PC_WORKDIR=workdir, PC_ICON=exe + ",0",
               PC_NAME="價格比對.lnk")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + PS],
        env=env, capture_output=True, text=True, encoding="utf-8",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=30)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:300] or "PowerShell 執行失敗")
    return r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "桌面"
