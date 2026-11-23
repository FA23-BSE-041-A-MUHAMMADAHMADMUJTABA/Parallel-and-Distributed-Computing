"""Small process-level helpers (safe for windowed PyInstaller builds)."""
import os
import sys


def fix_streams():
    """Windowed .exe files have no stdout/stderr; give libraries something to write to."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")


def lower_priority():
    """Run below normal priority so the user can keep working while the GPU trains."""
    try:
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
        else:
            os.nice(5)
    except Exception:
        pass


def app_dir(*parts):
    base = os.path.join(os.path.expanduser("~"), "LANShare")
    path = os.path.join(base, *parts)
    os.makedirs(path, exist_ok=True)
    return path
