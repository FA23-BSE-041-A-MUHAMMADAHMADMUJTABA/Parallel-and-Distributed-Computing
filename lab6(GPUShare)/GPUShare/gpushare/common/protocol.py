"""Shared constants used by both the Client and the Server."""
APP_NAME = "GPUShare"
VERSION = "1.0.0"
API_PORT = 8765
DISCOVERY_PORT = 8766
DISCOVER_REQUEST = b"GPUSHARE_DISCOVER_V1"

MODEL_CHOICES = [
    ("SimpleCNN", "Fast baseline · 0.09 M parameters"),
    ("ResNet-Mini", "Balanced · 0.48 M parameters"),
    ("VGG-Mini", "Most accurate · 1.15 M parameters"),
]
DEVICE_GPU_SERVER = "GPU on server"
DEVICE_CPU_SERVER = "CPU on server"
DEVICE_CPU_LOCAL = "CPU on this PC"
DEVICE_CHOICES = [DEVICE_GPU_SERVER, DEVICE_CPU_SERVER, DEVICE_CPU_LOCAL]


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def human_time(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h} h {m:02d} min"
    if m:
        return f"{m} min {s:02d} s"
    return f"{s} s"
