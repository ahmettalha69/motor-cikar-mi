"""docs/data/laflar.json bozulmasın: geçerli JSON, bilinen kategoriler, bilinen değişkenler."""

import json
import re
from pathlib import Path

from yasak.iller import PLAKA

LAFLAR = json.loads((Path(__file__).resolve().parent.parent / "docs" / "data" / "laflar.json").read_text(encoding="utf-8"))
KATEGORILER = {"tarama_yok", "gecikme", "bitiyor", "tek_il", "birkac", "cok", "yaklasan", "soylenti", "temiz", "gece"}
DEGISKEN = {
    "tarama_yok": set(), "gecikme": set(), "soylenti": set(), "temiz": set(), "gece": set(),
    "bitiyor": {"il", "il_de", "sure"}, "tek_il": {"il", "il_de"}, "birkac": {"n"}, "cok": {"n"},
    "yaklasan": {"il", "il_de", "sure"},
}


def _degiskenler(metin):
    return set(re.findall(r"\{(\w+)\}", metin))


def test_tum_kategoriler_dolu():
    for k in KATEGORILER:
        assert LAFLAR.get(k), f"{k} boş"


def test_degiskenler_kategoriye_uygun():
    for k in KATEGORILER:
        for laf in LAFLAR[k]:
            fazla = _degiskenler(laf) - DEGISKEN[k]
            assert not fazla, f"{k}: '{laf}' içinde bu kategoride olmayan değişken: {fazla}"


def test_il_ozel_laflar():
    for plaka, liste in LAFLAR.get("iller", {}).items():
        assert int(plaka) in PLAKA, f"bilinmeyen plaka: {plaka}"
        for laf in liste:
            assert _degiskenler(laf) <= {"il", "il_de"}, laf


def test_laflar_kisa():
    for k in KATEGORILER:
        for laf in LAFLAR[k]:
            assert len(laf) <= 90, f"balona sığmaz: {laf}"
