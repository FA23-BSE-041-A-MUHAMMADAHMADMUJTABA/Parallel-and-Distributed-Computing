"""
Path helper so the program works both from source (python client_gui.py) and as a
packaged .exe (PyInstaller).  User data (downloads / storage) is always created
NEXT TO the program, never inside PyInstaller's temporary unpack folder.
"""
import os
import sys


def app_dir() -> str:
    """Folder that contains the .exe (frozen) or this source file (python)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def resource_dir() -> str:
    """Folder holding bundled read-only resources."""
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
