@echo off
REM Run as Administrator on the SERVER computer once, so the client can reach it.
netsh advfirewall firewall add rule name="GPUShare API" dir=in action=allow protocol=TCP localport=8765 profile=any
netsh advfirewall firewall add rule name="GPUShare Discovery" dir=in action=allow protocol=UDP localport=8766 profile=any
echo Firewall rules added.
pause
