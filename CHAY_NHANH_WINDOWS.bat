@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Khong tim thay Python Launcher ^(py^). Hay cai Python 3.10+ va chon Add Python to PATH.
    echo Sau do chay lai tep nay.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Dang tao moi truong Python trong thu muc do an...
    py -3 -m venv .venv
    if errorlevel 1 goto :failed
)

echo Dang cai cac thu vien can thiet...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo Dang mo ung dung...
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo Co loi. Kiem tra Python va ket noi Internet, sau do doc thong bao o tren.
pause
exit /b 1
