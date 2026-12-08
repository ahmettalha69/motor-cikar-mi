"""Yasak kayıtlarını tutar: yeni duyuruları mevcut kayıtlarla birleştirir.

Her il için aynı anda en fazla bir "açık" kayıt olur. Kayıt durumu (yaklaşan / aktif / bitti)
dosyaya yazılmaz; sayfa ve bildirim modülü bunu o anki saate göre hesaplar. Böylece bitiş saati
gelen yasak, tarayıcı bir sonraki turu beklemeden sayfada "bitti" görünür.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from .ayristir import TZ

DOGRULANMAMIS_OMUR = timedelta(hours=18)  # sadece haberde görülen yasak, teyit gelmezse bu kadar sonra düşer
ARSIV_GUN = 60


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(TZ).isoformat(timespec="minutes") if dt else None


def dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def durum(k: dict, simdi: datetime) -> str:
    bitis = dt(k.get("bitis"))
    if bitis and bitis <= simdi:
        return "bitti"
    if not k.get("dogrulandi"):
        return "dogrulanmamis"
    if dt(k["baslangic"]) > simdi:
        return "yaklasan"
    return "aktif"


def _acik_kayit(kayitlar, plaka, ref):
    adaylar = [
        k for k in kayitlar
        if k["plaka"] == plaka and (k.get("bitis") is None or dt(k["bitis"]) >= ref - timedelta(hours=2))
    ]
    return max(adaylar, key=lambda k: k["baslangic"]) if adaylar else None


def _kaynak_ekle(k, d):
    if any(x["url"] == d.url for x in k["kaynaklar"]):
        return False
    k["kaynaklar"].append({
        "url": d.url,
        "baslik": d.baslik[:200],
        "tarih": iso(d.ref),
        "tur": "valilik" if d.resmi and not d.url.startswith("manuel:") else ("manuel" if d.resmi else "haber"),
    })
    return True


def _degisti(k, simdi):
    k["surum"] = k.get("surum", 0) + 1
    k["guncelleme"] = iso(simdi)


def birlestir(kayitlar: list[dict], d, simdi: datetime) -> bool:
    """Bir duyuruyu kayıtlara işler. Bir şey değiştiyse True döner."""
    a = d.analiz
    plaka = d.il["plaka"]
    ref = a["an"] if a["tur"] == "kaldirma" else a["baslangic"]
    k = _acik_kayit(kayitlar, plaka, ref)

    if a["tur"] == "kaldirma":
        if not k:
            return False
        _kaynak_ekle(k, d)
        if d.resmi or not k["dogrulandi"]:
            yeni_bitis = max(a["an"], dt(k["baslangic"]))
            if k.get("bitis") != iso(yeni_bitis):
                k["bitis"] = iso(yeni_bitis)
                k["bitis_turu"] = "saat"
                k["kapanis"] = "Valilik açıklaması" if d.resmi else "Haber: yasak kalktı"
            _degisti(k, simdi)
        else:
            # Resmi kayıt + haberde "kalktı": değiştirmeyiz, sayfada uyarı gösterilir.
            k["kalkti_haberi"] = {"url": d.url, "baslik": d.baslik[:200], "tarih": iso(d.ref)}
            _degisti(k, simdi)
        return True

    if k is None:
        kid = f"{plaka:02d}-{a['baslangic']:%Y%m%d%H%M}"
        kayitlar.append({
            "id": kid,
            "plaka": plaka,
            "il": d.il["ad"],
            "baslangic": iso(a["baslangic"]),
            "bitis": iso(a["bitis"]),
            "bitis_turu": a["bitis_turu"],
            "kapsam": a["kapsam"],
            "dogrulandi": d.resmi,
            "son_teyit": iso(d.ref),
            "ozet": a["ozet"],
            "kaynaklar": [],
            "olusturma": iso(simdi),
            "guncelleme": iso(simdi),
            "surum": 1,
            "bildirim": {},
        })
        _kaynak_ekle(kayitlar[-1], d)
        return True

    degisti = _kaynak_ekle(k, d)
    k["kapsam"] = sorted(set(k["kapsam"]) | set(a["kapsam"]))
    k["son_teyit"] = max(k.get("son_teyit") or "", iso(d.ref))

    if d.resmi and not k["dogrulandi"]:
        # Haberden açılan kayıt valilik duyurusuyla teyit edildi: resmi saatleri al.
        k.update(
            dogrulandi=True, baslangic=iso(a["baslangic"]), bitis=iso(a["bitis"]),
            bitis_turu=a["bitis_turu"], ozet=a["ozet"],
        )
        k.pop("kapanis", None)
        _degisti(k, simdi)
        return True

    if d.resmi or not k["dogrulandi"]:
        # Uzatma / güncelleme: bitiş bilgisi varsa yenisini al.
        if a["bitis_turu"] != "belirtilmemis":
            yeni = (iso(a["bitis"]), a["bitis_turu"])
            if (k.get("bitis"), k.get("bitis_turu")) != yeni:
                k["bitis"], k["bitis_turu"] = yeni
                k.pop("kapanis", None)
                degisti = True
        if a["baslangic"] < dt(k["baslangic"]):
            k["baslangic"] = iso(a["baslangic"])
            degisti = True
    if degisti:
        _degisti(k, simdi)
    return degisti


def temizle(kayitlar: list[dict], simdi: datetime) -> tuple[list[dict], bool]:
    """Teyit gelmeyen haber kayıtlarını düşürür, eski arşivi siler."""
    degisti = False
    for k in kayitlar:
        if not k["dogrulandi"] and k.get("bitis") is None:
            son = dt(k["son_teyit"]) + DOGRULANMAMIS_OMUR
            if son <= simdi:
                k["bitis"] = iso(son)
                k["kapanis"] = "Valilikten teyit gelmedi, süre doldu"
                _degisti(k, simdi)
                degisti = True
    sinir = simdi - timedelta(days=ARSIV_GUN)
    kalan = [k for k in kayitlar if not (k.get("bitis") and dt(k["bitis"]) < sinir)]
    return kalan, degisti or len(kalan) != len(kayitlar)


def manuel_anahtar(giris: dict) -> str:
    import json

    return "manuel:" + hashlib.sha1(json.dumps(giris, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
