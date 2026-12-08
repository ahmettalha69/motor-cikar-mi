"""Bir tarama turu: 81 valilik + haberler + manuel girişler -> docs/data/*.json

Kullanım:
    python -m yasak.main                 # tam tur
    python -m yasak.main --il 34 41      # sadece bazı iller (deneme için)
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

from .ayristir import TZ
from .bildirim import bildirimleri_gonder, tatil_bildirimleri, telegram_gonderici
from .durum import birlestir, dt, iso, manuel_anahtar, tatil_birlestir, tatil_temizle, temizle
from .iller import AD, ILLER, PLAKA
from .kaynaklar import Duyuru, haber_tara, valilik_tara

KOK = Path(__file__).resolve().parent.parent
YAYIN = KOK / "docs" / "data"
IC = KOK / "data"
GORULDU_OMUR = timedelta(days=45)


def _oku(yol: Path, varsayilan):
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return varsayilan


def _yaz(yol: Path, veri) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(json.dumps(veri, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _manuel_duyurular(goruldu: dict, simdi: datetime) -> tuple[list[Duyuru], list[str]]:
    """data/manuel.json: valilik sitesi okunamayan iller için elle giriş / düzeltme."""
    girisler = _oku(IC / "manuel.json", [])
    sonuc, anahtarlar = [], []
    for g in girisler:
        if not isinstance(g, dict) or g.get("ornek"):
            continue
        anahtar = manuel_anahtar(g)
        if anahtar in goruldu:
            continue
        il = PLAKA.get(g.get("plaka")) or AD.get(g.get("il", ""))
        if not il:
            print(f"manuel.json: il bulunamadı: {g}", file=sys.stderr)
            continue
        try:
            if g.get("kapat"):
                a = {"tur": "kaldirma", "an": dt(g["kapat"]).replace(tzinfo=TZ), "kapsam": [], "ozet": g.get("not", "")}
            else:
                bas = dt(g["baslangic"]).replace(tzinfo=TZ)
                bit = dt(g.get("bitis")).replace(tzinfo=TZ) if g.get("bitis") else None
                a = {
                    "tur": "yasak", "baslangic": bas, "bitis": bit,
                    "bitis_turu": "saat" if bit else ("ikinci_aciklama" if g.get("ikinci_aciklama") else "belirtilmemis"),
                    "kapsam": g.get("kapsam") or ["motokurye", "motosiklet"],
                    "ozet": g.get("not", "Elle girildi"),
                }
        except (KeyError, ValueError, TypeError) as e:
            print(f"manuel.json: hatalı giriş {g}: {e}", file=sys.stderr)
            continue
        url = g.get("kaynak") or anahtar
        sonuc.append(Duyuru(il, a, simdi, url, g.get("not", "Elle girildi"), resmi=True))
        anahtarlar.append(anahtar)
    return sonuc, anahtarlar


def calistir(sadece: list[int] | None = None, haberler: bool = True) -> None:
    simdi = datetime.now(TZ).replace(second=0, microsecond=0)
    yasaklar = _oku(YAYIN / "yasaklar.json", {"kayitlar": []})
    saglik = _oku(YAYIN / "saglik.json", {"valilik": {}})
    goruldu: dict = _oku(IC / "goruldu.json", {})
    gset = set(goruldu)
    kayitlar = yasaklar["kayitlar"]
    tatiller = yasaklar.get("tatiller", [])

    iller = [il for il in ILLER if not sadece or il["plaka"] in sadece]
    duyurular: list[Duyuru] = []

    with ThreadPoolExecutor(max_workers=12) as ex:
        isler = {}
        for il in iller:
            onceki = saglik["valilik"].get(str(il["plaka"]), {})
            tercih = (onceki.get("adres") or "").split("://")[0] or None
            isler[ex.submit(valilik_tara, il, gset, simdi, tercih)] = il
        for f in as_completed(isler):
            il = isler[f]
            kayit = saglik["valilik"].setdefault(str(il["plaka"]), {"il": il["ad"]})
            try:
                s = f.result()
            except Exception as e:  # noqa: BLE001
                kayit.update(ok=False, hata=f"{type(e).__name__}: {str(e)[:120]}")
                continue
            kayit["ok"] = s.ok
            if s.ok:
                kayit.update(son_basari=iso(simdi), adres=s.adres, hata=None)
            else:
                kayit["hata"] = s.hata
            duyurular += s.duyurular
            for u in s.incelenen:
                goruldu[u] = iso(simdi)

    if haberler:
        h, incelenen, ok = haber_tara(gset, simdi)
        saglik["haber"] = {"ok": ok, "son": iso(simdi) if ok else saglik.get("haber", {}).get("son")}
        duyurular += h
        for u in incelenen:
            goruldu[u] = iso(simdi)

    m, anahtarlar = _manuel_duyurular(goruldu, simdi)
    duyurular += m
    for a in anahtarlar:
        goruldu[a] = iso(simdi)

    # Valilik duyuruları önce işlensin ki haber kaydı açmadan önce resmi kayıt oluşsun.
    yasak_d = [d for d in duyurular if d.analiz]
    yasak_d.sort(key=lambda d: (d.analiz.get("an") or d.analiz.get("baslangic"), not d.resmi))
    for d in yasak_d:
        birlestir(kayitlar, d, simdi)
        print(f"{'RESMİ' if d.resmi else 'haber'} {d.il['ad']}: {d.analiz['tur']} — {d.baslik[:80]}")
    # Tatil: önce valilik ve gün yazan duyurular
    for d in sorted((d for d in duyurular if d.tatil), key=lambda d: (not d.resmi, not d.tatil["kesin"], d.ref)):
        tatil_birlestir(tatiller, d, simdi)
        print(f"{'RESMİ' if d.resmi else 'haber'} {d.il['ad']}: tatil {d.tatil['gunler']} — {d.baslik[:70]}")

    kayitlar, _ = temizle(kayitlar, simdi)
    tatiller = tatil_temizle(tatiller, simdi)
    gonder = telegram_gonderici()
    bildirimleri_gonder(kayitlar, simdi, gonder)
    tatil_bildirimleri(tatiller, simdi, gonder)
    tatiller.sort(key=lambda k: (max(k["gunler"]), k["il"]), reverse=True)
    kayitlar.sort(key=lambda k: k["baslangic"], reverse=True)

    sinir = simdi - GORULDU_OMUR
    goruldu = {u: t for u, t in goruldu.items() if dt(t) >= sinir}

    ok_sayi = sum(1 for v in saglik["valilik"].values() if v.get("ok"))
    saglik.update(son_tarama=iso(simdi), okunan=ok_sayi, toplam=len(ILLER))

    _yaz(YAYIN / "yasaklar.json", {"guncelleme": iso(simdi), "kayitlar": kayitlar, "tatiller": tatiller})
    _yaz(YAYIN / "saglik.json", saglik)
    _yaz(IC / "goruldu.json", goruldu)
    print(f"Tarama bitti: {ok_sayi}/{len(ILLER)} valilik okundu, {len(duyurular)} ilgili duyuru, {len(kayitlar)} kayıt.")


def main() -> None:
    p = argparse.ArgumentParser(description="Motokurye yasak taraması")
    p.add_argument("--il", type=int, nargs="*", help="sadece bu plakalar")
    p.add_argument("--haber-yok", action="store_true", help="Google News taramasını atla")
    a = p.parse_args()
    calistir(a.il, haberler=not a.haber_yok)


if __name__ == "__main__":
    main()
