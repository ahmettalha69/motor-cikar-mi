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


# Valiliklerin ortak altyapısına benzeyen sayfa: menü linkleri, çerez penceresi, .icerik gövdesi
GERCEK_LISTE = """<html><body>
<header><nav class="navbar"><div class="dropdown-menu">
  <a href="/vali-yardimcisi-mustafa-ayhan">Vali Yardımcısı Mustafa Ayhan</a>
  <a href="/kamu-hizmet-standartlari">Kamu Hizmet Standardı Belgeleri</a></div></nav></header>
<div class="modal"><a href="/cerez-politikasi-ve-gizlilik">Gizlilik ve Çerez Politikası Metni</a></div>
<div class="lefside-menu"><ul class="nav"><li class="nav-item"><a href="/basin-aciklamalari">Basın Açıklamaları</a></li></ul></div>
<div class="row"><div class="col"><div class="ministry-announcements">
  <a href="/asilsiz-yardim-talepleri-hakkinda-basin-duyurusu">Asılsız Yardım Talepleri Hakkında Basın Duyurusu</a>
  <a href="/trafik-tedbiri-basin-duyurusu-06122026">Trafik Tedbiri Basın Duyurusu !</a>
</div></div></div></body></html>"""

GERCEK_DETAY = """<html><body>
<div class="modal"><div class="modal-content"><h1>Teknik olarak web sitemizde kullanılan çerez türleri</h1>
<p>Web sitemizi ziyaret edenlerin kişisel verilerini 6698 sayılı Kanun uyarınca işlemekte ve gizliliğini korumaktayız. Çerezler küçük metin dosyalarıdır.</p></div></div>
<h2 class="page-title">Trafik Tedbiri Basın Duyurusu !</h2><span>06.12.2026</span>
<div class="icerik"><div>
<p>Meteoroloji Genel Müdürlüğü’nce yapılan son değerlendirmelere göre;</p>
<p>Kocaeli’de bugün (06.12.2026 Pazar) akşam saatlerinden sonra kuvvetli kar yağışı beklenmektedir.</p>
<p>Motosiklet, scooter, elektrikli scooter ve motokuryelerin 07.12.2026 Pazartesi 00.00 ile 08.12.2026 Salı 08.00 saatleri arasında trafiğe çıkması tedbiren yasaklanmıştır.</p>
<p>Kamuoyuna saygıyla duyurulur.</p></div></div></body></html>"""


def test_gercek_yapi_menu_ve_cerez_atlanir(monkeypatch):
    monkeypatch.setattr(kaynaklar, "_getir", _sahte_getir({
        "/basin-aciklamalari": GERCEK_LISTE, "/duyurular": GERCEK_LISTE, "/haberler": GERCEK_LISTE,
        "/trafik-tedbiri-basin-duyurusu-06122026": GERCEK_DETAY,
        "/asilsiz-yardim-talepleri-hakkinda-basin-duyurusu": "<html><body><div class='icerik'><p>Vatandaşlarımızın dikkatine, asılsız yardım talepleri hakkında.</p></div></body></html>",
    }))
    s = kaynaklar.valilik_tara(AD["Kocaeli"], set(), datetime(2026, 12, 6, 14, tzinfo=TZ))
    assert s.ok
    assert not any("vali-yardimcisi" in u or "cerez" in u or "kamu-hizmet" in u for u in s.incelenen)
    assert len(s.duyurular) == 1
    d = s.duyurular[0]
    assert d.baslik == "Trafik Tedbiri Basın Duyurusu !"
    assert d.analiz["baslangic"] == datetime(2026, 12, 7, 0, tzinfo=TZ)
    assert d.analiz["bitis"] == datetime(2026, 12, 8, 8, tzinfo=TZ)


def test_bozuk_html_kapanmamis_pencere():
    # Çerez penceresinin div'i kapanmamış: içerik pencerenin içine düşüyor gibi görünse de okunmalı.
    html = GERCEK_DETAY.replace('</p></div></div>\n<h2 class="page-title">', '</p>\n<h2 class="page-title">')
    baslik, govde, tarih = kaynaklar._icerik_ve_tarih(html, datetime(2026, 12, 8, 17, tzinfo=TZ))
    assert baslik == "Trafik Tedbiri Basın Duyurusu !"
    assert "motokuryelerin 07.12.2026" in govde
    assert tarih.date().isoformat() == "2026-12-06"


def test_kalin_yazilmis_tarihler_cumleyi_bolmez():
    html = GERCEK_DETAY.replace(
        "motokuryelerin 07.12.2026 Pazartesi 00.00 ile 08.12.2026 Salı 08.00 saatleri",
        "motokuryelerin <strong>07.12.2026 Pazartesi 00.00</strong> ile <span><b>08.12.2026 Salı 08.00</b></span> saatleri",
    )
    _, govde, ref = kaynaklar._icerik_ve_tarih(html, datetime(2026, 12, 8, 17, tzinfo=TZ))
    r = analiz(govde, ref)
    assert r and r["tur"] == "yasak"
    assert r["baslangic"] == datetime(2026, 12, 7, 0, tzinfo=TZ)
    assert r["bitis"] == datetime(2026, 12, 8, 8, tzinfo=TZ)


def test_sabahki_ve_aksamki_yasak_karismaz():
    kayit = []
    sabah = datetime(2026, 12, 8, 1, 21, tzinfo=TZ)
    aksam = datetime(2026, 12, 8, 15, 44, tzinfo=TZ)
    birlestir(kayit, _d("Samsun", "Motokuryelerin trafiğe çıkışı saat 13.00'e kadar yasaklandı", sabah, resmi=False, url="u1"), aksam)
    birlestir(kayit, _d("Samsun", "Motokuryelerin trafiğe çıkışı ikinci duyuruya kadar kısıtlandı", aksam, resmi=False, url="u2"), aksam)
    # Aynı haberler tekrar işlense bile (ör. görülen listesi sıfırlanınca) kopya oluşmaz
    birlestir(kayit, _d("Samsun", "Motokuryelerin trafiğe çıkışı saat 13.00'e kadar yasaklandı", sabah, resmi=False, url="u3"), aksam)
    birlestir(kayit, _d("Samsun", "Motokuryelerin trafiğe çıkışı ikinci duyuruya kadar kısıtlandı", aksam, resmi=False, url="u4"), aksam)
    assert len(kayit) == 2
    assert len({k["id"] for k in kayit}) == 2
    sabahki = min(kayit, key=lambda k: k["baslangic"])
    assert sabahki["bitis"].startswith("2026-12-08T13:00")


def test_bitissiz_resmi_yasak_36_saatte_duser():
    kayit = []
    birlestir(kayit, _d("Gümüşhane", "Motokuryelerin trafiğe çıkışı yasaklanmıştır.", SIMDI), SIMDI)
    kayit, _ = temizle(kayit, SIMDI + timedelta(hours=37))
    assert durum(kayit[0], SIMDI + timedelta(hours=37)) == "bitti"


def test_malatya_art_arda_iki_gunluk_yasak():
    kayit = []
    m7 = ("Bu kapsamda, 7 Aralık 2026 Pazartesi günü il genelinde motosiklet, motorlu bisiklet (mobilet) ve motorlu kurye "
          "faaliyetlerinin can ve mal güvenliğini tehlikeye düşürebileceği değerlendirilerek bir (1) gün süreyle trafiğe "
          "çıkışları yasaklanmıştır.")
    m8 = m7.replace("7 Aralık 2026 Pazartesi", "08 Aralık 2026 Salı")
    duyurular = [
        _d("Malatya", m7, datetime(2026, 12, 7, 12, tzinfo=TZ), url="v7"),
        _d("Malatya", "Malatya'da eğitime ara verildi, motokuryelere trafik yasağı geldi", datetime(2026, 12, 7, 22, 6, tzinfo=TZ), resmi=False, url="h1"),
        _d("Malatya", m8, datetime(2026, 12, 8, 17, 7, tzinfo=TZ), url="v8"),
        _d("Malatya", "Malatya'da motokuryelere trafik yasağı", datetime(2026, 12, 8, 0, 47, tzinfo=TZ), resmi=False, url="h2"),
    ]
    duyurular.sort(key=lambda d: (d.analiz["baslangic"], not d.resmi))
    for d in duyurular:
        birlestir(kayit, d, SIMDI)
    # Art arda iki tam gün yasağı: arada açık an olmadığı için tek kesintisiz yasak, iki duyuru da kaynakta
    assert len(kayit) == 1
    k = kayit[0]
    assert (k["baslangic"][:16], k["bitis"][:16]) == ("2026-12-07T00:00", "2026-12-09T00:00")
    assert {"v7", "v8"} <= {x["url"] for x in k["kaynaklar"]}


def test_robots_txt_engeline_uyulur(monkeypatch):
    from yasak.kaynaklar import RobotsEngeli, _ROBOTS, _getir, oturum

    class Cevap:
        status_code = 200
        headers = {"Content-Type": "text/plain"}
        text = "User-agent: *\nDisallow: /gizli\n"

    s = oturum()
    monkeypatch.setattr(s, "get", lambda url, **k: Cevap())
    _ROBOTS.clear()
    try:
        _getir(s, "https://ornek.gov.tr/gizli/sayfa")
        assert False, "robots.txt engeli uygulanmadı"
    except RobotsEngeli:
        pass
    _ROBOTS.clear()
