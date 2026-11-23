@echo off
REM ============================================================================
REM  CSC-334 Lab 4 - builds ONE ready-to-run .exe for Computer A and ONE for Computer B
REM  Run this file ONCE on any Windows PC that has Python 3.10+ installed.
REM  Result:  release\CapCutOffload_Client.exe   (copy to Computer A)
REM           release\CapCutOffload_Server.exe   (copy to Computer B)
REM ============================================================================
setlocal
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
echo [1/4] Installing build requirements...
%PY% -m pip install --upgrade pip
%PY% -m pip install -r requirements-build.txt || goto :fail

echo [2/4] Building CLIENT exe (Computer A)...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name CapCutOffload_Client ^
  --paths client --collect-all customtkinter --collect-all imageio_ffmpeg ^
  --hidden-import theme --hidden-import capcut_bridge --hidden-import capcut_export_tab ^
  --exclude-module matplotlib --exclude-module cv2 --exclude-module torch ^
  client\client_app.py || goto :fail

echo [3/4] Building SERVER exe (Computer B)...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin --name CapCutOffload_Server ^
  --paths server --collect-all customtkinter --collect-all imageio_ffmpeg ^
  --hidden-import theme --hidden-import timeline_renderer --hidden-import numpy ^
  --exclude-module matplotlib --exclude-module cv2 --exclude-module torch ^
  server\server_app.py || goto :fail

echo [4/4] Collecting release folder...
if not exist release mkdir release
copy /y dist\CapCutOffload_Client.exe release\ >nul
copy /y dist\CapCutOffload_Server.exe release\ >nul
copy /y setup_lan_ip_client.bat release\ >nul
copy /y setup_lan_ip_server.bat release\ >nul
echo.
echo DONE.  Open the "release" folder:
echo    CapCutOffload_Client.exe  -^> Computer A  (just double-click)
echo    CapCutOffload_Server.exe  -^> Computer B  (double-click, press Yes on the admin prompt)
pause
exit /b 0
:fail
echo.
echo BUILD FAILED - see the messages above.
pause
exit /b 1
