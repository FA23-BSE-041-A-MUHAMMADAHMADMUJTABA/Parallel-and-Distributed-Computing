@echo off
REM OPTIONAL fixed addresses for a direct cable (run as Administrator).
REM   set_direct_lan_ip.bat "Ethernet" 192.168.10.1     (PC 1)
REM   set_direct_lan_ip.bat "Ethernet" 192.168.10.2     (PC 2)
netsh interface ip set address name=%1 static %2 255.255.255.0
echo Done. Undo with:  netsh interface ip set address name=%1 dhcp
pause
