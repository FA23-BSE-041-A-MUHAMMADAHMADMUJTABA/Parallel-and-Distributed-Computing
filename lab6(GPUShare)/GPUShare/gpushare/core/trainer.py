"""CNN training engine shared by the Server (GPU/CPU) and the Client (local CPU baseline)."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp", ".webp")


class Cancelled(Exception):
    pass


def torch_mod():
    import torch  # imported lazily so GUIs start fast
    return torch


def gpu_info():
    try:
        torch = torch_mod()
        if torch.cuda.is_available():
            p = torch.cuda.get_device_properties(0)
            return {"available": True, "name": p.name, "memory_gb": round(p.total_memory / 1024 ** 3, 1)}
    except Exception:
        pass
    return {"available": False, "name": "No CUDA GPU found", "memory_gb": 0}


# ---------------------------------------------------------------- dataset
def scan_folder(folder):
    """Fast scan: returns (image_count, class_names, total_bytes)."""
    classes, count, size = [], 0, 0
    for d in sorted(os.scandir(folder), key=lambda e: e.name):
        if not d.is_dir():
            continue
        n = 0
        for f in os.scandir(d.path):
            if f.name.lower().endswith(IMG_EXT):
                n += 1
                size += f.stat().st_size
        if n:
            classes.append(d.name)
            count += n
    return count, classes, size


def _read(path, size):
    data = np.fromfile(path, dtype=np.uint8)  # works with non-ASCII Windows paths
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        return None
    img = cv2.cvtColor(cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    return img


def load_dataset(folder, image_size, progress=None, cancel=None):
    """Folder layout: folder/<class_name>/*.jpg. Returns uint8 array N x H x W x 3, labels, classes."""
    files, labels, classes = [], [], []
    for d in sorted(os.scandir(folder), key=lambda e: e.name):
        if not d.is_dir():
            continue
        names = [f.path for f in os.scandir(d.path) if f.name.lower().endswith(IMG_EXT)]
        if names:
            classes.append(d.name)
            files += names
            labels += [len(classes) - 1] * len(names)
    if not files:
        raise ValueError("No images found. Expected sub-folders such as dataset/cat/*.jpg")
    X = np.zeros((len(files), image_size, image_size, 3), np.uint8)
    keep = np.ones(len(files), bool)
    done = [0]

    def work(i):
        if cancel and cancel():
            return
        img = _read(files[i], image_size)
        if img is None:
            keep[i] = False
        else:
            X[i] = img
        done[0] += 1
        if progress and done[0] % 2000 == 0:
            progress(done[0], len(files))

    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4))) as ex:
        list(ex.map(work, range(len(files))))
    if cancel and cancel():
        raise Cancelled()
    y = np.array(labels, np.int64)
    return X[keep], y[keep], classes


# ---------------------------------------------------------------- models
def build_model(name, num_classes):
    torch = torch_mod()
    nn = torch.nn

    def block(i, o):
        return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))

    class Res(nn.Module):
        def __init__(self, c):
            super().__init__()
            self.a, self.b = block(c, c), nn.Sequential(nn.Conv2d(c, c, 3, padding=1, bias=False), nn.BatchNorm2d(c))

        def forward(self, x):
            return torch.relu(x + self.b(self.a(x)))

    if name == "SimpleCNN":
        return nn.Sequential(block(3, 32), nn.MaxPool2d(2), block(32, 64), nn.MaxPool2d(2), block(64, 128),
                             nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Dropout(0.2), nn.Linear(128, num_classes))
    if name == "ResNet-Mini":
        return nn.Sequential(block(3, 32), Res(32), nn.MaxPool2d(2), block(32, 64), Res(64), nn.MaxPool2d(2),
                             block(64, 128), Res(128), nn.AdaptiveAvgPool2d(1), nn.Flatten(),
                             nn.Dropout(0.2), nn.Linear(128, num_classes))
    if name == "VGG-Mini":
        return nn.Sequential(block(3, 64), block(64, 64), nn.MaxPool2d(2), block(64, 128), block(128, 128), nn.MaxPool2d(2),
                             block(128, 256), block(256, 256), nn.AdaptiveAvgPool2d(1), nn.Flatten(),
                             nn.Dropout(0.3), nn.Linear(256, num_classes))
    raise ValueError(f"Unknown model: {name}")


def count_params(name, num_classes=10):
    return sum(p.numel() for p in build_model(name, num_classes).parameters())


# ---------------------------------------------------------------- training
def train(cfg, X, y, classes, device_name, on_progress, cancel=lambda: False, paused=lambda: False):
    """cfg: model, epochs, batch_size, lr. Returns (state_dict, report dict)."""
    torch = torch_mod()
    nn = torch.nn
    device = torch.device(device_name)
    if device.type == "cpu":
        torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    torch.manual_seed(7)
    rng = np.random.default_rng(7)
    idx = rng.permutation(len(X))
    n_val = max(1, int(len(X) * 0.1))
    val_idx, tr_idx = idx[:n_val], idx[n_val:]
    Xt = torch.from_numpy(X).to(device)          # uint8, NHWC, kept on the training device
    yt = torch.from_numpy(y).to(device)
    mean = torch.tensor([0.5, 0.5, 0.5], device=device).view(1, 3, 1, 1)

    def prep(batch, augment=False):
        b = batch.permute(0, 3, 1, 2).float().div_(255.0).sub_(mean).div_(0.25)
        if augment:
            flip = torch.rand(b.shape[0], device=device) < 0.5
            b = torch.where(flip.view(-1, 1, 1, 1), b.flip(3), b)
        return b

    model = build_model(cfg["model"], len(classes)).to(device)
    model = model.to(memory_format=torch.channels_last) if device.type == "cuda" else model
    epochs, bs, lr = int(cfg["epochs"]), int(cfg["batch_size"]), float(cfg["lr"])
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    steps = epochs * (len(tr_idx) // bs + 1)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps)
    scaler = torch.amp.GradScaler("cuda", enabled=device.type == "cuda")
    lossf = nn.CrossEntropyLoss()
    tr_t = torch.from_numpy(tr_idx).to(device)
    val_t = torch.from_numpy(val_idx).to(device)
    n_batches = (len(tr_idx) + bs - 1) // bs
    history, t0, seen = [], time.time(), 0
    last_emit, val_loss, val_acc = 0.0, 0.0, 0.0

    def evaluate():
        model.eval()
        tot_l, correct = 0.0, 0
        with torch.no_grad():
            for i in range(0, len(val_t), 512):
                ids = val_t[i:i + 512]
                with torch.autocast(device.type, enabled=device.type == "cuda"):
                    out = model(prep(Xt[ids]))
                    tot_l += lossf(out, yt[ids]).item() * len(ids)
                correct += (out.argmax(1) == yt[ids]).sum().item()
        return tot_l / len(val_t), correct / len(val_t)

    for epoch in range(1, epochs + 1):
        model.train()
        perm = tr_t[torch.randperm(len(tr_t), device=device)]
        run_l, run_c, run_n = 0.0, 0, 0
        for b in range(n_batches):
            while paused() and not cancel():
                time.sleep(0.2)
            if cancel():
                raise Cancelled()
            ids = perm[b * bs:(b + 1) * bs]
            xb, yb = prep(Xt[ids], True), yt[ids]
            opt.zero_grad(set_to_none=True)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                out = model(xb)
                loss = lossf(out, yb)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            run_l += loss.item() * len(ids)
            run_c += (out.argmax(1) == yb).sum().item()
            run_n += len(ids)
            seen += len(ids)
            now = time.time()
            if now - last_emit > 0.4 or b == n_batches - 1:
                last_emit = now
                el = now - t0
                done_frac = (epoch - 1 + (b + 1) / n_batches) / epochs
                on_progress({"type": "progress", "epoch": epoch, "epochs": epochs, "batch": b + 1, "batches": n_batches,
                             "loss": run_l / run_n, "acc": run_c / run_n, "val_loss": val_loss, "val_acc": val_acc,
                             "ips": seen / max(el, 1e-6), "elapsed": el,
                             "eta": el * (1 - done_frac) / max(done_frac, 1e-6), "fraction": done_frac})
        val_loss, val_acc = evaluate()
        history.append({"epoch": epoch, "loss": run_l / run_n, "acc": run_c / run_n, "val_loss": val_loss, "val_acc": val_acc})
        on_progress({"type": "epoch", **history[-1], "elapsed": time.time() - t0})

    total = time.time() - t0
    report = {"model": cfg["model"], "device": str(device), "epochs": epochs, "batch_size": bs, "lr": lr,
              "images": int(len(X)), "classes": classes, "test_accuracy": val_acc, "test_loss": val_loss,
              "train_seconds": total, "images_per_second": seen / max(total, 1e-6), "history": history,
              "params": int(sum(p.numel() for p in model.parameters()))}
    state = {k: v.detach().cpu() for k, v in model.state_dict().items()}
    return state, report
