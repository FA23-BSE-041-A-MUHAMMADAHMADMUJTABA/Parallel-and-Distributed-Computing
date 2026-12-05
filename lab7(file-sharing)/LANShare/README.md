# LANShare - LAN-Based File Transfer Software
Assignment 02: transfer files, folders and data between two PCs over an Ethernet cable, with no USB drive and no internet.

One app with **Send** and **Receive** modes. Run the same program on both computers.

## Run from source
```
pip install PySide6
python run_lanshare.py
```
## Make the .exe (one file for both PCs)
Double-click `build_exe.bat` on Windows (Python 3.10-3.12). Result: `dist\LANShare.exe`. Copy it to both computers.

## Use it
1. Join the PCs with one Ethernet cable (Windows gives them 169.254.x.x addresses automatically; optional fixed IPs: `set_direct_lan_ip.bat`).
2. Run `allow_firewall.bat` once as Administrator (or click "Allow" when Windows asks).
3. Open LANShare on both PCs. The Receive page shows "Listening" and saves files automatically.
4. On the sending PC: **Send** page -> click the receiving PC (found automatically, or type its address) -> Add files / Add folder (or drag and drop) -> **Send**.

## Features
Fast TCP streaming (1 MB chunks) | real-time speed, progress and time left | files, folders and nested/empty folders | automatic PC discovery (UDP broadcast, no IP setup) | per-file CRC32 + size check | safe paths (no `..` tricks) | name clashes get "(1)" | disk-space check | clear errors (receiver offline, refused, cable unplugged) | **Bonus:** compress folders into one ZIP before sending (receiver unzips), transfer history log, auto-discover connected PCs.

## Protocol (sockets)
TCP port 8780: JSON offer -> accept/reject -> raw bytes per file + CRC -> done. UDP 8781: discovery.

## Layout
`lanshare/transfer.py` engine | `netutil.py` discovery | `main.py` window and pages | `theme.py`, `widgets.py`, `shell.py` UI kit (same tokens as the Figma file)

## Documentation & Guides (Roman Urdu)
* [Concepts Guide (`../concept.txt`)](../concept.txt) — Dual-mode P2P architecture, APIPA networking, UDP discovery, length-prefixed JSON framing, CRC32 & path safety.
* [Detailed Code Working (`../working.txt`)](../working.txt) — Line-by-line module walkthrough (`protocol.py`, `netutil.py`, `transfer.py`, `main.py`).
* [Lab Report (`../LANShare_Report.docx`)](../LANShare_Report.docx)

## Screenshots
* [Sending Mode](./ss/sending.PNG) · [Receiving Mode](./ss/reciveing.PNG) · [Transfer History](./ss/history.PNG)
