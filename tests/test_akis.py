"""Uçtan uca akış: sahte valilik sayfaları + haber RSS -> kayıtlar -> bildirimler."""

from datetime import datetime, timedelta
from types import SimpleNamespace

from yasak import kaynaklar
from yasak.ayristir import TZ, analiz
from yasak.bildirim import bildirimleri_gonder
from yasak.durum import birlestir, durum, temizle
from yasak.iller import AD
from yasak.kaynaklar import Duyuru

SIMDI = datetime(2026, 12, 8, 16, 30, tzinfo=TZ)

LISTE = """<html><body><nav><a href="/duyurular">Duyurular</a></nav>
<div class="liste">
 <a href="/motokuryelerin-trafige-cikisi-hakkinda-basin-duyurusu">Motokuryelerin Trafiğe Çıkışı Hakkında Basın Duyurusu</a>
 <a href="/valimiz-sehit-ailelerini-ziyaret-etti">Valimiz Şehit Ailelerini Ziyaret Etti</a>
</div></body></html>"""

DETAY = """<html><head><meta property="article:published_time" content="2026-12-08T15:10:00+03:00"></head>
<body><header>Kocaeli Valiliği</header><h1>Motokuryelerin Trafiğe Çıkışı Hakkında Basın Duyurusu</h1>
<div class="icerik"><span>08.12.2026</span>
<p>Meteoroloji Genel Müdürlüğünden alınan son bilgilere göre ilimizde kuvvetli kar yağışı beklenmektedir.</p>
<p>Bu nedenle bu gece saat 22.00'den 9 Aralık saat 08.00'e kadar motosiklet, elektrikli scooter ve
motokuryelerin trafiğe çıkışına izin verilmeyecektir.</p>
<p>Kamuoyuna saygıyla duyurulur.</p></div><footer>© 2026</footer></body></html>"""


def _sahte_getir(adresler):
    def getir(s, url):
        for parca, govde in adresler.items():
            if url.endswith(parca):
                return SimpleNamespace(text=govde, url=url, headers={"Content-Type": "text/html"})
        raise RuntimeError("404")
    return getir


def test_valilik_tarama(monkeypatch):
    monkeypatch.setattr(kaynaklar, "_getir", _sahte_getir({
        "/duyurular": LISTE, "/haberler": LISTE,
        "/motokuryelerin-trafige-cikisi-hakkinda-basin-duyurusu": DETAY,
    }))
    s = kaynaklar.valilik_tara(AD["Kocaeli"], set(), SIMDI)
    assert s.ok
    assert len(s.duyurular) == 1
    d = s.duyurular[0]
    assert d.analiz["baslangic"] == datetime(2026, 12, 8, 22, tzinfo=TZ)
    assert d.analiz["bitis"] == datetime(2026, 12, 9, 8, tzinfo=TZ)
    # Ziyaret haberi ön filtreye takılır, detayına girilmez ama görüldü sayılır
    assert len(s.incelenen) == 2


def test_site_erisilemez(monkeypatch):
    monkeypatch.setattr(kaynaklar, "_getir", _sahte_getir({}))
    s = kaynaklar.valilik_tara(AD["Kocaeli"], set(), SIMDI)
    assert not s.ok and s.hata


def _d(il, metin, ref, resmi=True, url=None):
    return Duyuru(AD[il], analiz(metin, ref), ref, url or f"https://x/{hash(metin)}", metin[:50], resmi)


def test_haber_sonra_valilik_teyidi_ve_kaldirma():
    kayit = []
    t0 = SIMDI
    birlestir(kayit, _d("İstanbul", "İstanbul'da motokuryelerin trafiğe çıkışı yasaklandı", t0, resmi=False), t0)
    assert len(kayit) == 1 and durum(kayit[0], t0) == "dogrulanmamis"

    t1 = t0 + timedelta(minutes=15)
    birlestir(kayit, _d("İstanbul",
        "Motosiklet ve motokuryelerin trafiğe çıkışı ikinci bir açıklamaya kadar yasaklanmıştır.", t1), t1)
    assert len(kayit) == 1
    k = kayit[0]
    assert k["dogrulandi"] and durum(k, t1) == "aktif" and k["bitis_turu"] == "ikinci_aciklama"

    t2 = t1 + timedelta(hours=20)
    birlestir(kayit, _d("İstanbul",
        "Motokuryelere yönelik trafiğe çıkış kısıtlaması yarın saat 08.00 itibarıyla kaldırılmıştır.", t2), t2)
    assert k["bitis"] is not None
    assert durum(k, t2) == "aktif"
    assert durum(k, t2 + timedelta(days=1)) == "bitti"


def test_dogrulanmamis_haber_suresi_dolar():
    kayit = []
    birlestir(kayit, _d("Bolu", "Bolu'da motosikletlerin trafiğe çıkması yasaklandı", SIMDI, resmi=False), SIMDI)
    kayit, _ = temizle(kayit, SIMDI + timedelta(hours=19))
    assert durum(kayit[0], SIMDI + timedelta(hours=19)) == "bitti"


def test_uzatma():
    kayit = []
    birlestir(kayit, _d("Sakarya", "Motokuryelerin trafiğe çıkışı yarın 10.00'a kadar yasaklandı.", SIMDI), SIMDI)
    t1 = SIMDI + timedelta(hours=12)
    birlestir(kayit, _d("Sakarya", "Motokurye yasağı uzatıldı; 10 Aralık saat 08.00'e kadar trafiğe çıkamayacaklar.", t1), t1)
    assert len(kayit) == 1
    assert kayit[0]["bitis"].startswith("2026-12-10T08:00")


def test_bildirimler():
    giden = []
    kayit = []
    birlestir(kayit, _d("Kocaeli", "Motokuryelerin trafiğe çıkışı yarın 08.00'e kadar yasaklandı.", SIMDI), SIMDI)
    bildirimleri_gonder(kayit, SIMDI, lambda m: giden.append(m) or True)
    bildirimleri_gonder(kayit, SIMDI + timedelta(minutes=15), lambda m: giden.append(m) or True)
    assert len(giden) == 1 and "yasak başladı" in giden[0]
    bildirimleri_gonder(kayit, SIMDI + timedelta(days=1), lambda m: giden.append(m) or True)
    assert len(giden) == 2 and "yasak bitti" in giden[1]
