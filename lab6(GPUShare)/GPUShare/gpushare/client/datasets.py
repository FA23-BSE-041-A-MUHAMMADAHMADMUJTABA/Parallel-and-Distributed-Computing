"""Dataset helpers for the Client: pack a folder for transfer and generate a sample 100k dataset."""
import os
import zipfile
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

from ..core.trainer import IMG_EXT


def pack_zip(folder, zip_path, progress=None, cancel=lambda: False):
    """Store (no compression) - images are already compressed, and this keeps the CPU free."""
    files = []
    for d in sorted(os.scandir(folder), key=lambda e: e.name):
        if d.is_dir():
            files += [(f.path, f"{d.name}/{f.name}") for f in os.scandir(d.path) if f.name.lower().endswith(IMG_EXT)]
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for i, (src, arc) in enumerate(files, 1):
            if cancel():
                raise RuntimeError("Cancelled")
            z.write(src, arc)
            if progress and i % 1000 == 0:
                progress(i, len(files))
    return len(files)


CLASSES = ["circle", "square", "triangle", "cross", "hbars", "vbars", "ring", "diamond", "dots", "diagonal"]


def _draw(cls, rng, size=32):
    bg = rng.integers(0, 90, 3).tolist()
    img = np.full((size, size, 3), bg, np.uint8)
    col = rng.integers(140, 255, 3).tolist()
    c = size // 2 + int(rng.integers(-3, 4))
    r = int(rng.integers(6, 11))
    k = CLASSES[cls]
    if k == "circle": cv2.circle(img, (c, c), r, col, -1)
    elif k == "square": cv2.rectangle(img, (c - r, c - r), (c + r, c + r), col, -1)
    elif k == "triangle": cv2.fillPoly(img, [np.array([[c, c - r], [c - r, c + r], [c + r, c + r]])], col)
    elif k == "cross": cv2.line(img, (c - r, c), (c + r, c), col, 3); cv2.line(img, (c, c - r), (c, c + r), col, 3)
    elif k == "hbars":
        for y in range(4, size, 8): cv2.line(img, (2, y), (size - 3, y), col, 2)
    elif k == "vbars":
        for x in range(4, size, 8): cv2.line(img, (x, 2), (x, size - 3), col, 2)
    elif k == "ring": cv2.circle(img, (c, c), r, col, 2)
    elif k == "diamond": cv2.fillPoly(img, [np.array([[c, c - r], [c + r, c], [c, c + r], [c - r, c]])], col)
    elif k == "dots":
        for _ in range(6): cv2.circle(img, tuple(rng.integers(4, size - 4, 2).tolist()), 2, col, -1)
    else: cv2.line(img, (2, 2), (size - 3, size - 3), col, 3)
    noise = rng.normal(0, 14, img.shape)
    return np.clip(img + noise, 0, 255).astype(np.uint8)


def generate_sample(folder, total=100_000, progress=None, cancel=lambda: False):
    """Synthetic 10-class image set (32x32 JPEG) so the system can be demonstrated without downloading data."""
    per = total // len(CLASSES)
    for k in CLASSES:
        os.makedirs(os.path.join(folder, k), exist_ok=True)
    done = [0]

    def work(cls):
        rng = np.random.default_rng(1000 + cls)
        for i in range(per):
            if cancel():
                return
            ok, buf = cv2.imencode(".jpg", _draw(cls, rng), [cv2.IMWRITE_JPEG_QUALITY, 90])
            with open(os.path.join(folder, CLASSES[cls], f"{i:05d}.jpg"), "wb") as f:
                f.write(buf.tobytes())
            done[0] += 1
            if progress and done[0] % 2000 == 0:
                progress(done[0], per * len(CLASSES))

    with ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as ex:
        list(ex.map(work, range(len(CLASSES))))
    return per * len(CLASSES)
