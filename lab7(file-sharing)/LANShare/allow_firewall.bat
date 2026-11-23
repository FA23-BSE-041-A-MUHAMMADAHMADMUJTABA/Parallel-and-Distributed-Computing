@echo off
REM Run once as Administrator on the RECEIVING computer (or both).
netsh advfirewall firewall add rule name="LANShare Transfer" dir=in action=allow protocol=TCP localport=8780 profile=any
netsh advfirewall firewall add rule name="LANShare Discovery" dir=in action=allow protocol=UDP localport=8781 profile=any
echo Firewall rules added.
pause
