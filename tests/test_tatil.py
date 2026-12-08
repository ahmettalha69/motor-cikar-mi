from datetime import date, datetime

from yasak.ayristir import TZ, tatil_analiz


def t(y, a, g, s=12):
    return datetime(y, a, g, s, tzinfo=TZ)


def test_kayseri_iki_gun_merkez_ilce():
    # kayseri.gov.tr "Kamuoyu Duyurusu" 07.12.2026
    r = tatil_analiz(
        "Meteorolojik verilere göre; ilimiz genelinde 07 Aralık 2026 Pazartesi günü yer yer yoğun kar yağışı olduğu "
        "değerlendirilmektedir. Muhtemel olumsuzlukları önlemek amacıyla il genelindeki kreşler, anaokulları, ilkokullar, "
        "ortaokullar, liseler valiliğimiz kararıyla 07 Aralık 2026 Pazartesi öğleden sonra başlamak üzere ve "
        "08 Aralık 2026 Salı günü eğitime ara verilmiştir.",
        t(2026, 12, 7, 10),
    )
    assert r["gunler"] == [date(2026, 12, 7), date(2026, 12, 8)]
    assert r["kapsam"] == "il geneli"
    assert r["kesin"]


def test_elazig_merkez():
    r = tatil_analiz(
        "İlimiz merkezinde devam eden olumsuz hava koşulları nedeniyle; il merkezimizde tüm eğitim ve öğretim "
        "faaliyetlerine 8 Aralık 2026 Salı günü 1 gün süreyle ara verilmiştir.",
        t(2026, 12, 7, 18),
    )
    assert r["gunler"] == [date(2026, 12, 8)]
    assert r["kapsam"] == "il merkezi"


def test_yarin_ve_iki_gun():
    r = tatil_analiz("Malatya'da okullar 2 gün tatil edildi.", t(2026, 12, 7, 20))
    assert r["gunler"] == [date(2026, 12, 8), date(2026, 12, 9)]
    assert not r["kesin"]


def test_tatil_degil():
    assert tatil_analiz("Okullarda eğitim normal şekilde devam edecek, tatil yok.", t(2026, 12, 7)) is None
    assert tatil_analiz("Motokuryelerin trafiğe çıkışı yasaklandı.", t(2026, 12, 7)) is None


from types import SimpleNamespace  # noqa: E402

from yasak import kaynaklar  # noqa: E402
from yasak.durum import tatil_birlestir  # noqa: E402
from yasak.iller import AD  # noqa: E402
from yasak.kaynaklar import Duyuru  # noqa: E402

KAYSERI_LISTE = """<html><body><div class="ministry-announcements">
<a href="/kamuoyuduyurusu07122026">Kamuoyu Duyurusu</a></div></body></html>"""
KAYSERI_DETAY = """<html><body><h2 class="page-title">Kamuoyu Duyurusu</h2><span>07.12.2026</span>
<div class="icerik"><p>Meteorolojik verilere göre; ilimiz genelinde 07 Aralık 2026 Pazartesi günü yer yer yoğun kar yağışı olduğu değerlendirilmektedir.</p>
<p>Muhtemel olumsuzlukları önlemek amacıyla il genelindeki kreşler, anaokulları, ilkokullar, ortaokullar, liseler valiliğimiz kararıyla
<strong>07 Aralık 2026 Pazartesi öğleden sonra başlamak üzere ve 08 Aralık 2026 Salı günü</strong> eğitime ara verilmiştir.</p></div></body></html>"""


def test_valilik_sadece_tatil_duyurusu(monkeypatch):
    def getir(s, url):
        for parca, govde in {"/basin-aciklamalari": KAYSERI_LISTE, "/kamuoyuduyurusu07122026": KAYSERI_DETAY}.items():
            if url.endswith(parca):
                return SimpleNamespace(text=govde, url=url, headers={"Content-Type": "text/html; charset=utf-8"})
        raise RuntimeError("404")
    monkeypatch.setattr(kaynaklar, "_getir", getir)
    s = kaynaklar.valilik_tara(AD["Kayseri"], set(), t(2026, 12, 7, 15))
    assert len(s.duyurular) == 1
    d = s.duyurular[0]
    assert d.analiz is None  # motor yasağı yok
    assert d.tatil["gunler"] == [date(2026, 12, 7), date(2026, 12, 8)]


def _tatil(il, metin, ref, resmi, url):
    return Duyuru(AD[il], None, ref, url, metin[:40], resmi, tatil=tatil_analiz(metin, ref))


def test_haber_once_valilik_sonra_tek_kayit():
    tatiller = []
    tatil_birlestir(tatiller, _tatil("Malatya", "Malatya'da okullar 2 gün tatil edildi.", t(2026, 12, 7, 20), False, "h1"), t(2026, 12, 7, 21))
    tatil_birlestir(tatiller, _tatil("Malatya", "İl genelinde 8 Aralık 2026 Salı günü eğitime ara verilmiştir.", t(2026, 12, 7, 21), True, "v1"), t(2026, 12, 7, 21))
    assert len(tatiller) == 1
    k = tatiller[0]
    assert k["dogrulandi"] and k["kapsam"] == "il geneli"
    assert k["gunler"] == ["2026-12-08"]  # kesin bilgi kaba "2 gün" tahminini ezer


def test_tasimali_egitim_kapsami():
    r = tatil_analiz("Tunceli'de kar nedeniyle taşımalı eğitime yarın ara verildi.", t(2026, 12, 7, 9))
    assert r["kapsam"] == "taşımalı eğitim"


def test_derleme_haber_kayit_acmaz():
    tatiller = []
    d = _tatil("Bingöl", "Birçok il ve ilçede eğitime ara verildi.", t(2026, 12, 8, 2), False, "d1")
    d.coklu = True
    assert not tatil_birlestir(tatiller, d, t(2026, 12, 8, 3))
    assert tatiller == []
