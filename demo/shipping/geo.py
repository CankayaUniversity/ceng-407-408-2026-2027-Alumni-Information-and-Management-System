"""İl ve ilçe sözlüğü. Eski ve düzensiz yazımları resmî ada çevirir."""
import json
import re
from functools import lru_cache
from pathlib import Path

ALIASES = {"afyon": "Afyonkarahisar", "maras": "Kahramanmaraş", "k maras": "Kahramanmaraş", "urfa": "Şanlıurfa",
           "antep": "Gaziantep", "izmit": "Kocaeli", "adapazari": "Sakarya", "icel": "Mersin", "antakya": "Hatay"}


@lru_cache
def provinces():
    return json.loads((Path(__file__).parent / "data" / "il_ilce.json").read_text(encoding="utf-8"))["iller"]


def fold(text):
    text = (text or "").replace("İ", "i").replace("I", "ı").lower()
    text = text.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


@lru_cache
def _province_index():
    return {fold(name): name for name in provinces()} | ALIASES


def resolve_province(text):
    return _province_index().get(fold(text))


def resolve_district(province, text):
    return next((d for d in provinces().get(province, []) if fold(d) == fold(text)), None)
