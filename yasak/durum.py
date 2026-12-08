"""Yasak kayıtlarını tutar: yeni duyuruları mevcut kayıtlarla birleştirir.

Her il için aynı anda en fazla bir "açık" kayıt olur. Kayıt durumu (yaklaşan / aktif / bitti)
dosyaya yazılmaz; sayfa ve bildirim modülü bunu o anki saate göre hesaplar. Böylece bitiş saati
gelen yasak, tarayıcı bir sonraki turu beklemeden sayfada "bitti" görünür.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta

from .ayristir import TZ

DOGRULANMAMIS_OMUR = timedelta(hours=18)  # sadece haberde görülen yasak, teyit gelmezse bu kadar sonra düşer
BELIRSIZ_RESMI_OMUR = timedelta(hours=36)  # valilik bitiş yazmadıysa ve yeni duyuru gelmediyse bu kadar sonra düşer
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


def _acik_kayit(kayitlar, plaka, ref, pay=timedelta(hours=6)):
    """Duyurunun ait olduğu kayıt: o anda süren ya da az önce biten, ve duyurudan çok sonra başlamayan.

    pay: kaydın duyurudan ne kadar sonra başlayabileceği. Saat vermeyen haberler genelde ertesi günün
    yasağını önceki akşam duyurur; onlar için pay daha geniştir.
    """
    adaylar = [
        k for k in kayitlar
        if k["plaka"] == plaka
        and (k.get("bitis") is None or dt(k["bitis"]) >= ref - timedelta(hours=2))
        and dt(k["baslangic"]) <= ref + pay
    ]
    return max(adaylar, key=lambda k: k["baslangic"]) if adaylar else None


def _yeni_id(kayitlar, taban):
    mevcut = {k["id"] for k in kayitlar}
    if taban not in mevcut:
        return taban
    i = 2
    while f"{taban}-{i}" in mevcut:
        i += 1
    return f"{taban}-{i}"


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
    kaba = not d.resmi and not a.get("kesin", True)
    k = _acik_kayit(kayitlar, plaka, ref, timedelta(hours=18) if kaba else timedelta(hours=6))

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
        kid = _yeni_id(kayitlar, f"{plaka:02d}-{a['baslangic']:%Y%m%d%H%M}")
        kayitlar.append({
            "id": kid,
            "plaka": plaka,
            "il": d.il["ad"],
            "baslangic": iso(a["baslangic"]),
            "bitis": iso(a["bitis"]),
            "bitis_turu": a["bitis_turu"],
            "kapsam": a["kapsam"],
            "dogrulandi": d.resmi,
            "kesin": bool(a.get("kesin", True)) or d.resmi,
            "son_teyit": iso(d.ref),
            # Haberden gelen kayıtta haber sitesinin metni kopyalanmaz: sadece başlık (kaynak linki ayrıca durur)
            "ozet": a["ozet"] if d.resmi else d.baslik[:200],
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
            dogrulandi=True, kesin=True, baslangic=iso(a["baslangic"]), bitis=iso(a["bitis"]),
            bitis_turu=a["bitis_turu"], ozet=a["ozet"],
        )
        k.pop("kapanis", None)
        _degisti(k, simdi)
        return True

    kesin = bool(a.get("kesin", True))
    if not d.resmi and not k["dogrulandi"] and kesin and not k.get("kesin", True):
        # Kaba kayıt (sadece başlıktan, süre yayın saatinden tahmin) ilk kez gerçek gün/saat aldı: tamamen değiştir.
        k.update(baslangic=iso(a["baslangic"]), bitis=iso(a["bitis"]), bitis_turu=a["bitis_turu"], ozet=d.baslik[:200], kesin=True)
        k.pop("kapanis", None)
        _degisti(k, simdi)
        return True
    if not d.resmi and not kesin and k.get("kesin", True):
        # Kaba haber, saatleri belli bir kaydı değiştirmez; sadece kaynak olarak eklenir.
        if degisti:
            _degisti(k, simdi)
        return degisti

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
        elif k["dogrulandi"] and k.get("bitis") is None and k.get("bitis_turu") == "belirtilmemis":
            son = dt(k["son_teyit"]) + BELIRSIZ_RESMI_OMUR
            if son <= simdi:
                k["bitis"] = iso(son)
                k["kapanis"] = "Bitiş yazılmamıştı, 36 saattir yeni duyuru yok"
                _degisti(k, simdi)
                degisti = True
    sinir = simdi - timedelta(days=ARSIV_GUN)
    kalan = [k for k in kayitlar if not (k.get("bitis") and dt(k["bitis"]) < sinir)]
    return kalan, degisti or len(kalan) != len(kayitlar)


def manuel_anahtar(giris: dict) -> str:
    import json

    return "manuel:" + hashlib.sha1(json.dumps(giris, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


# --- Kar tatili -------------------------------------------------------------
def tatil_birlestir(tatiller: list[dict], d, simdi: datetime) -> bool:
    """Tatil duyurusunu işler. Aynı ilde, günleri çakışan ya da bitişik kayıt varsa ona eklenir."""
    t = d.tatil
    plaka = d.il["plaka"]
    gunler = {g.isoformat() for g in t["gunler"]}
    kesin = t["kesin"] or d.resmi

    def yakin(k):
        mevcut = {date.fromisoformat(g) for g in k["gunler"]}
        return any(abs((date.fromisoformat(g) - m).days) <= 1 for g in gunler for m in mevcut)

    k = next((k for k in tatiller if k["plaka"] == plaka and yakin(k)), None)
    kaynak = {"url": d.url, "baslik": d.baslik[:200], "tarih": iso(d.ref),
              "tur": "valilik" if d.resmi else "haber"}
    if getattr(d, "coklu", False):
        # Derleme haber: hangi ilin hangi gün/kapsamda olduğu karışabilir; sadece var olan kayda kaynak olur
        if k is None or any(x["url"] == d.url for x in k["kaynaklar"]):
            return False
        k["kaynaklar"].append(kaynak)
        _degisti(k, simdi)
        return True
    if k is None:
        tatiller.append({
            "id": f"{plaka:02d}-tatil-{min(gunler)}",
            "plaka": plaka, "il": d.il["ad"], "gunler": sorted(gunler), "kapsam": t["kapsam"],
            "dogrulandi": d.resmi, "kesin": kesin, "ozet": t["ozet"] if d.resmi else d.baslik[:200], "kaynaklar": [kaynak],
            "olusturma": iso(simdi), "guncelleme": iso(simdi), "surum": 1, "bildirim": {},
        })
        return True
    if any(x["url"] == d.url for x in k["kaynaklar"]):
        return False
    k["kaynaklar"].append(kaynak)
    # Kesin bilgi (gün yazan duyuru) kaba tahmini ezer; kaba bilgi kesin kaydı değiştirmez
    if kesin and not k.get("kesin"):
        k["gunler"] = sorted(gunler)
        k["kesin"] = True
    elif kesin or not k.get("kesin"):
        k["gunler"] = sorted(set(k["gunler"]) | gunler)
    if d.resmi and not k["dogrulandi"]:
        k["dogrulandi"] = True
        k["ozet"] = t["ozet"]
    # Kapsam: birden çok duyuru varsa en genişi gösterilir (ör. bir gün taşımalı, ertesi gün il geneli)
    sira = ["belirtilmedi", "taşımalı eğitim", "bazı ilçeler", "il merkezi", "il geneli"]
    if (d.resmi or not k["dogrulandi"]) and sira.index(t["kapsam"]) > sira.index(k["kapsam"]):
        k["kapsam"] = t["kapsam"]
    _degisti(k, simdi)
    return True


def tatil_temizle(tatiller: list[dict], simdi: datetime) -> list[dict]:
    sinir = (simdi - timedelta(days=ARSIV_GUN)).date().isoformat()
    return [k for k in tatiller if max(k["gunler"]) >= sinir]
