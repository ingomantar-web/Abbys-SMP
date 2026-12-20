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
    data.setdefault("takimlar", {})      # sunucu id -> {takim_slug: takim}
    data.setdefault("futbolcular", {})   # kullanici id -> futbolcu
    data.setdefault("lig", {})           # sunucu id -> {takim_slug: puan tablosu}
    data.setdefault("maclar", {})        # sunucu id -> [mac ozetleri]
    data.setdefault("ayarlar", {})       # sunucu id -> {"sonuc_kanali": id, ...}
    data.setdefault("meta", {})          # profil, emoji bilgileri
    return data


def save(data):
    with DATA_FILE.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
