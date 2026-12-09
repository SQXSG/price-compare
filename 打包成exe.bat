@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || python -m venv .venv
)
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\pip install -r requirements.txt pyinstaller
.venv\Scripts\pyinstaller --noconfirm --onefile --windowed --name 價格比對 --paths app --icon app\icon.ico --add-data "app\icon.ico;." --add-data "app\icon.png;." app\main.py
echo.
echo 完成！執行檔在 dist\價格比對.exe
pause
