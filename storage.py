"""Verileri data.json dosyasında saklar."""

import json
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data.json"


def load():
    if DATA_FILE.exists():
        with DATA_FILE.open(encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    data.setdefault("ekonomi", {})
    data.setdefault("tickets", {})
    data.setdefault("sunucular", {})
    data.setdefault("kayitlar", {})
    data.setdefault("etkinlikler", [])
    data.setdefault("cekilisler", {})
    return data


def save(data):
    with DATA_FILE.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
