@echo off
REM OPTIONAL: give the Ethernet adapter a fixed address for a direct cable link.
REM Usage (as Administrator):   set_direct_lan_ip.bat "Ethernet" 192.168.10.1     (server)
REM                             set_direct_lan_ip.bat "Ethernet" 192.168.10.2     (client)
netsh interface ip set address name=%1 static %2 255.255.255.0
echo Done. Use "netsh interface ip set address name=%1 dhcp" to undo.
pause
