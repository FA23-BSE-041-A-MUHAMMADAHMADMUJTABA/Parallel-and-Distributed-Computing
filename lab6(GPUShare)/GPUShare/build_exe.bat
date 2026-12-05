@echo off
REM ==========================================================================
REM  GPUShare - build two Windows programs:  dist\GPUShare-Client.exe  and  dist\GPUShare-Server.exe
REM  Run this once on ANY Windows PC that has Python 3.10 - 3.12 installed.
REM  (Build on Windows: PyInstaller cannot cross-compile from Linux/Mac.)
REM ==========================================================================
setlocal
cd /d "%~dp0"

if not exist .venv (
    py -3 -m venv .venv || goto :fail
)
call .venv\Scripts\activate.bat

python -m pip install --upgrade pip || goto :fail
python -m pip install PySide6 fastapi "uvicorn[standard]" websockets requests numpy opencv-python-headless pyinstaller || goto :fail

REM --- PyTorch: choose ONE of the two lines below -------------------------------------------
REM   NVIDIA GPU computer (SERVER) needs the CUDA build:
python -m pip install torch --index-url https://download.pytorch.org/whl/cu124 || goto :fail
REM   Computer without NVIDIA GPU (client only) can use the smaller CPU build instead:
REM python -m pip install torch --index-url https://download.pytorch.org/whl/cpu

set COMMON=--noconfirm --clean --onedir --noupx --windowed --collect-submodules uvicorn --collect-submodules websockets --collect-submodules fastapi --collect-submodules starlette --hidden-import PySide6.QtSvg

pyinstaller %COMMON% --name GPUShare-Server run_server.py || goto :fail
pyinstaller %COMMON% --name GPUShare-Client run_client.py || goto :fail

echo.
echo Done. Your programs are in the "dist" folder:
echo     dist\GPUShare-Server\GPUShare-Server.exe   (copy the whole GPUShare-Server folder to the GPU computer)
echo     dist\GPUShare-Client\GPUShare-Client.exe   (copy the whole GPUShare-Client folder to the dataset computer)
pause
exit /b 0

:fail
echo.
echo BUILD FAILED - read the message above.
pause
exit /b 1
