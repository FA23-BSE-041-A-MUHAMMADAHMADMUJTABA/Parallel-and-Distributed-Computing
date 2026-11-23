@echo off
REM ==========================================================================
REM  LANShare - builds ONE Windows program:  dist\LANShare.exe
REM  The same .exe runs on BOTH computers (it has Send and Receive modes).
REM  Run this on any Windows PC with Python 3.10 - 3.12 installed.
REM ==========================================================================
setlocal
cd /d "%~dp0"
if not exist .venv ( py -3 -m venv .venv || goto :fail )
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip || goto :fail
python -m pip install PySide6 pyinstaller || goto :fail
pyinstaller --noconfirm --clean --onefile --windowed --name LANShare run_lanshare.py || goto :fail
echo.
echo Done.  Copy  dist\LANShare.exe  to BOTH computers.
pause
exit /b 0
:fail
echo.
echo BUILD FAILED - read the message above.
pause
exit /b 1
