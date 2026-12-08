"""Haber kaynakları: Bing RSS, haber metninden gün/saat, kaba başlık bilgisinin kesin bilgiyle birleşmesi."""

from datetime import datetime, timedelta
from types import SimpleNamespace

from yasak import kaynaklar
from yasak.ayristir import TZ
from yasak.durum import birlestir, durum

SIMDI = datetime(2026, 12, 8, 17, 30, tzinfo=TZ)

BING = """<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>
<item><title>Erzincan'da olumsuz hava koşulları nedeniyle eğitime 1 gün ara verildi</title>
<link>http://www.bing.com/news/apiclick.aspx?ref=FexRss&amp;aid=&amp;url=https%3a%2f%2fornek-haber.com%2ferzincan-egitime-ara&amp;c=1</link>
<description>Trafik güvenliği nedeniyle motosiklet, motokurye ve benzeri iki tekerlekli araçların trafiğe çıkışı da bir gün süreyle kısıtlandırılmıştır.</description>
<pubDate>Mon, 07 Dec 2026 13:10:00 GMT</pubDate></item>
<item><title>Kuryelere yasak geldi mi? 8 Aralık'ta hangi illerde kısıtlama var?</title>
<link>http://www.bing.com/news/apiclick.aspx?url=https%3a%2f%2fornek-haber.com%2fderleme</link>
<description>Kocaeli, Erzincan, Düzce, Nevşehir, Bayburt ve Malatya'da motosiklet yasağı...</description>
<pubDate>Tue, 08 Dec 2026 06:00:00 GMT</pubDate></item>
</channel></rss>"""

GOOGLE = """<?xml version="1.0"?><rss><channel>
<item><title>Erzincan’da motosiklet ve motokuryelerin trafiğe çıkışı bir gün süreyle kısıtlandı - Haber Sitesi</title>
<link>https://news.google.com/rss/articles/ABC</link><pubDate>Mon, 07 Dec 2026 13:00:00 GMT</pubDate></item>
</channel></rss>"""

MAKALE = """<html><body><nav><a href="/">Ana sayfa</a></nav>
<article><h1>Erzincan'da eğitime 1 gün ara</h1>
<p>Erzincan Valiliğinden yapılan açıklamada, öğrencilerimizin güvenliği göz önünde bulundurularak ilimiz genelinde
<strong>8 Aralık 2026 Salı günü</strong> eğitim ve öğretime bir gün süreyle ara verildiği bildirildi.</p>
<p>Ayrıca trafik güvenliği nedeniyle motosiklet, motokurye ve benzeri iki tekerlekli araçların trafiğe çıkışı bir gün süreyle kısıtlandırılmıştır.</p>
</article>
<aside class="ilgili-haberler"><p>Kocaeli'de motokuryelerin trafiğe çıkışı 10 Aralık saat 08.00'e kadar yasaklandı.</p></aside>
</body></html>"""


def _sahte(adresler):
    def getir(s, url):
        for parca, govde in adresler.items():
            if parca in url:
                return SimpleNamespace(text=govde, content=govde.encode(), url=url, headers={})
        raise RuntimeError("404")
    return getir


def test_bing_gercek_link_ve_ozet():
    sahte = _sahte({"bing.com/news/search": BING})
    haberler = kaynaklar.bing_haberleri(None, "x", SIMDI) if False else None
    kaynaklar_getir = kaynaklar._getir
    try:
        kaynaklar._getir = sahte
        haberler = kaynaklar.bing_haberleri(None, "motokurye", SIMDI)
    finally:
        kaynaklar._getir = kaynaklar_getir
    assert haberler[0].link == "https://ornek-haber.com/erzincan-egitime-ara"
    assert "iki tekerlekli" in haberler[0].ozet
    assert haberler[0].dogrudan


def test_baslikta_motor_gecmese_de_ozetten_yakalar_ve_metinden_gunu_alir(monkeypatch):
    monkeypatch.setattr(kaynaklar, "_getir", _sahte({
        "bing.com/news/search": BING, "news.google.com": GOOGLE, "ornek-haber.com/erzincan": MAKALE,
    }))
    duyurular, _, ok = kaynaklar.haber_tara(set(), SIMDI)
    assert ok
    erz = [d for d in duyurular if d.il["ad"] == "Erzincan"]
    # Derleme ("... geldi mi?") haberi atlanır; okul başlıklı haber özetten yakalanır
    assert any(d.url == "https://ornek-haber.com/erzincan-egitime-ara" for d in erz)
    kesin = next(d for d in erz if d.url.startswith("https://ornek-haber.com"))
    assert kesin.analiz["kesin"]
    assert kesin.analiz["baslangic"] == datetime(2026, 12, 8, 0, tzinfo=TZ)
    assert kesin.analiz["bitis"] == datetime(2026, 12, 9, 0, tzinfo=TZ)
    # Google'ın başlık-only haberi kaba sayılır
    kaba = next(d for d in erz if "news.google.com" in d.url)
    assert not kaba.analiz["kesin"]


def test_makale_metni_ilgili_haberleri_atlar():
    metin = kaynaklar.makale_metni(MAKALE)
    assert "8 Aralık 2026 Salı günü" in metin
    assert "Kocaeli" not in metin


def test_kaba_haber_kesin_kaydi_bozmaz_ve_kesin_bilgi_kabayi_duzeltir(monkeypatch):
    monkeypatch.setattr(kaynaklar, "_getir", _sahte({
        "bing.com/news/search": BING, "news.google.com": GOOGLE, "ornek-haber.com/erzincan": MAKALE,
    }))
    duyurular, _, _ = kaynaklar.haber_tara(set(), SIMDI)
    erz = [d for d in duyurular if d.il["ad"] == "Erzincan"]
    for sira in (erz, list(reversed(erz))):  # hangi sırayla gelirse gelsin
        kayit = []
        for d in sira:
            birlestir(kayit, d, SIMDI)
        assert len(kayit) == 1
        k = kayit[0]
        assert (k["baslangic"][:16], k["bitis"][:16]) == ("2026-12-08T00:00", "2026-12-09T00:00")
        assert durum(k, SIMDI) == "dogrulanmamis"
        assert durum(k, datetime(2026, 12, 9, 0, 1, tzinfo=TZ)) == "bitti"
