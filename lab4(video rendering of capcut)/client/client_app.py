"""Entry point for the packaged Client.exe (Computer A). Run from source: python client_app.py"""
import os
import sys
import subprocess

if getattr(sys, "frozen", False):
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.platform == "win32":  # no flashing console windows for ffmpeg/arp/ipconfig
        _orig_init = subprocess.Popen.__init__

        def _patched_init(self, *a, **k):
            k["creationflags"] = k.get("creationflags", 0) | 0x08000000
            _orig_init(self, *a, **k)
        subprocess.Popen.__init__ = _patched_init

from client_gui import main

if __name__ == "__main__":
    main()
