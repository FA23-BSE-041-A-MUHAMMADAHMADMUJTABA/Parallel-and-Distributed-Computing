"""Experiment history (used for the CPU vs GPU comparison)."""
import json
import os
import time

from ..common.runtime import app_dir

_PATH = os.path.join(app_dir(), "history.json")


def load():
    try:
        with open(_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def add(entry):
    h = load()
    entry["when"] = time.strftime("%Y-%m-%d %H:%M")
    h.append(entry)
    with open(_PATH, "w", encoding="utf-8") as f:
        json.dump(h[-200:], f, indent=1)
    return h
