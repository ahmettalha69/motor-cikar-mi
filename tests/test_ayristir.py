"""Gerçek valilik/haber cümleleriyle ayrıştırıcı testleri."""

from datetime import datetime

from yasak.ayristir import TZ, analiz, ilgili_mi
from yasak.iller import metindeki_iller


def t(y, a, g, s=0, d=0):
    return datetime(y, a, g, s, d, tzinfo=TZ)


def test_tarihli_aralik():
    r = analiz(
        "Kocaeli'de beklenen kuvvetli kar yağışı nedeniyle motosiklet, scooter, elektrikli scooter ve "
        "motokuryelerin trafiğe çıkması 7 Aralık saat 00.00'dan 8 Aralık saat 08.00'e kadar yasaklandı.",
        t(2026, 12, 6, 15),
    )
    assert r["tur"] == "yasak"
    assert r["baslangic"] == t(2026, 12, 7, 0)
    assert r["bitis"] == t(2026, 12, 8, 8)
    assert set(r["kapsam"]) >= {"motokurye", "motosiklet", "scooter"}


def test_bu_gece_ve_yil_donumu():
    r = analiz(
        "Açıklamada, bu nedenle bu gece saat 22.00'den 2 Ocak saat 08.00'e kadar elektrikli skuter, "
        "motosiklet ve motokuryelerin trafiğe çıkışına yasak getirildiği ifade edildi.",
        t(2026, 12, 31, 18),
    )
    assert r["baslangic"] == t(2026, 12, 31, 22)
    assert r["bitis"] == t(2027, 1, 2, 8)


def test_yarin_saate_kadar():
    r = analiz(
        "Don tehlikesine karşı da motosiklet, elektrikli skuter ve motokuryelerin trafiğe çıkışı "
        "yarın 12.00'ye kadar kent genelinde yasaklandı.",
        t(2026, 1, 5, 20),
    )
    assert r["baslangic"] == t(2026, 1, 5, 20)
    assert r["bitis"] == t(2026, 1, 6, 12)


def test_baslangic_var_bitis_yok():
    r = analiz(
        "Kıymetli hemşehrilerim, 18.00’den itibaren ilimizde etkisini artırması beklenen fırtına, karla "
        "karışık yağmur ve kar yağışı nedeniyle; motosiklet elektrikli scooter ve motokuryelerin trafiğe "
        "çıkışlarına İZİN VERİLMEYECEKTİR.",
        t(2026, 1, 10, 15),
    )
    assert r["tur"] == "yasak"
    assert r["baslangic"] == t(2026, 1, 10, 18)
    assert r["bitis"] is None
    assert r["bitis_turu"] == "belirtilmemis"


def test_ikinci_aciklamaya_kadar():
    r = analiz(
        "Yapılan açıklamaya göre, bu gece 00.00 itibarıyla kurye ve tüm motosikletlilerin trafiğe çıkışı "
        "ikinci bir açıklamaya kadar yasaklandı.",
        t(2025, 2, 19, 21),
    )
    assert r["baslangic"] == t(2025, 2, 20, 0)
    assert r["bitis"] is None
    assert r["bitis_turu"] == "ikinci_aciklama"


def test_dun_bugun():
    r = analiz(
        "Dün saat 23.00’den bugün saat 18.00’e kadar; başta motokuryelik hizmeti yapan araçlar olmak üzere, "
        "motosiklet ve elektrikli scooter araçlarının trafiğe çıkmalarına müsaade edilmeyecektir.",
        t(2026, 11, 30, 6),
    )
    assert r["baslangic"] == t(2026, 11, 29, 23)
    assert r["bitis"] == t(2026, 11, 30, 18)


def test_gun_suresi():
    r = analiz(
        "Buna göre motosiklet, motokurye ve benzeri iki tekerlekli araçların trafiğe çıkışı 1 gün süreyle kısıtlandı.",
        t(2026, 12, 7, 9),
    )
    assert r["bitis"] == t(2026, 12, 8, 9)


def test_tarihe_kadar():
    r = analiz(
        "Yalova'da olumsuz hava koşulları nedeniyle skuter, motokurye ve motosikletlilerin 24 Şubat'a kadar "
        "trafiğe çıkışı yasaklandı.",
        t(2026, 2, 20, 10),
    )
    assert r["bitis"] == t(2026, 2, 24, 23, 59)


def test_saat_araligi():
    r = analiz(
        "Motokuryelerin 22.00 ile 06.00 saatleri arasında trafiğe çıkışına izin verilmeyecektir.",
        t(2026, 1, 3, 17),
    )
    assert r["baslangic"] == t(2026, 1, 3, 22)
    assert r["bitis"] == t(2026, 1, 4, 6)


def test_kaldirma_tarihli():
    r = analiz(
        "Olumsuz hava koşulları nedeniyle uygulanan her türlü motosiklet ve motokurye araçlarına yönelik trafiğe "
        "çıkma kısıtlaması, yapılan değerlendirmeler sonucunda 23 Şubat Pazar günü saat 08.00 itibarıyla kaldırılmıştır.",
        t(2025, 2, 22, 19),
    )
    assert r["tur"] == "kaldirma"
    assert r["an"] == t(2025, 2, 23, 8)


def test_kaldirma_sona_erecek():
    r = analiz(
        "Yarın saat 08.00’den itibaren motosiklet, elektrikli scooter ve motokuryelerin trafiğe çıkış yasağı sona erecektir.",
        t(2022, 1, 27, 20),
    )
    assert r["tur"] == "kaldirma"
    assert r["an"] == t(2022, 1, 28, 8)


def test_kaldirma_izin_verilecek():
    r = analiz(
        "BUGÜN 13.30’dan itibaren Motosiklet, Elektrikli scooter ve Motokuryelerin trafiğe çıkışlarına izin verilecektir.",
        t(2023, 2, 9, 11),
    )
    assert r["tur"] == "kaldirma"
    assert r["an"] == t(2023, 2, 9, 13, 30)


def test_karisik_kamyon_ve_kurye():
    r = analiz(
        "İstanbul'da kamyonların trafiğe çıkış yasağının saat 16.00'da sona ereceği, kuryelerin ise yarın "
        "saat 10.00'a kadar trafiğe çıkamayacağı ikinci duyuruyla bildirildi.",
        t(2026, 1, 19, 13),
    )
    assert r["tur"] == "yasak"
    assert r["bitis"] == t(2026, 1, 20, 10)


def test_suruyor():
    r = analiz(
        "Kıymetli İstanbullular, özellikle ara sokaklarda; Buzlanma ve Kar temizleme çalışmaları devam ettiğinden "
        "motosiklet, elektrikli scooter ve motokuryelerin TRAFİĞE ÇIKIŞ YASAĞI SÜRMEKTEDİR",
        t(2026, 1, 20, 9),
    )
    assert r["tur"] == "yasak"


def test_kaldirilincaya_kadar_yasak_sayilir():
    r = analiz(
        "Motokuryelerin trafiğe çıkışı yasak kaldırılıncaya kadar yasaklanmıştır.",
        t(2026, 1, 20, 9),
    )
    assert r["tur"] == "yasak"
    assert r["bitis_turu"] == "ikinci_aciklama"


def test_ilgisiz():
    assert analiz("Valimiz şehit ailelerini ziyaret etti. Ziyarette 15.00'te basın açıklaması yapıldı.", t(2026, 1, 1)) is None
    assert not ilgili_mi("Kar yağışı nedeniyle okullar tatil edildi.")


def test_buyuk_harf_baslik():
    assert ilgili_mi("KURYELERE YARIN 10.00'A KADAR TRAFİK YASAĞI")
    r = analiz("KURYELERE YARIN 10.00'A KADAR TRAFİK YASAĞI", t(2026, 1, 19, 14))
    assert r["tur"] == "yasak"
    assert r["bitis"] == t(2026, 1, 20, 10)


def test_tarih_rakamlari_saat_sanilmaz():
    # "19.01" saat sanılmamalı; tarih saat vermeden geçtiği için günün tamamı sayılır
    r = analiz("19.01.2026 tarihinde motokuryelerin trafiğe çıkışı yasaklanmıştır.", t(2026, 1, 19, 9))
    assert r["baslangic"] == t(2026, 1, 19, 0)
    assert r["bitis"] == t(2026, 1, 20, 0)


def test_haber_basligindan_il():
    iller = [i["ad"] for i in metindeki_iller("Bolu ve Bartın'da motosikletlerin trafiğe çıkması yasaklandı")]
    assert iller == ["Bolu", "Bartın"]
    assert [i["ad"] for i in metindeki_iller("KOCAELİ'DE MOTOKURYE YASAĞI")] == ["Kocaeli"]
    assert metindeki_iller("ordu birlikleri tatbikat yaptı") == []
    assert metindeki_iller("İstanbullular sabırlı olsun") == []


def test_kocaeli_gercek_duyuru_sayisal_tarih():
    # kocaeli.gov.tr, "Trafik Tedbiri Basın Duyurusu !", 06.12.2026
    metin = (
        "Trafik Tedbiri Basın Duyurusu !.\n"
        "Meteoroloji Genel Müdürlüğü’nce yapılan son değerlendirmelere göre;\n"
        "Kocaeli’de bugün (06.12.2026 Pazar) akşam saatlerinden sonra kuvvetli kar yağışı beklenmektedir.\n"
        "Motosiklet, scooter, elektrikli scooter ve motokuryelerin 07.12.2026 Pazartesi 00.00 ile "
        "08.12.2026 Salı 08.00 saatleri arasında trafiğe çıkması tedbiren yasaklanmıştır.\n"
        "Kamuoyuna saygıyla duyurulur."
    )
    r = analiz(metin, t(2026, 12, 6, 12))
    assert r["tur"] == "yasak"
    assert r["baslangic"] == t(2026, 12, 7, 0)
    assert r["bitis"] == t(2026, 12, 8, 8)
    assert set(r["kapsam"]) >= {"motokurye", "motosiklet", "scooter"}


def test_sayisal_tarihe_kadar():
    r = analiz("Motokuryelerin trafiğe çıkışı 10.12.2026 tarihine kadar yasaklanmıştır.", t(2026, 12, 8, 9))
    assert r["bitis"] == t(2026, 12, 10, 23, 59)


def test_ikinci_duyuruya_kadar():
    r = analiz("Samsun'da motosiklet ve motokuryelerin trafiğe çıkışı ikinci duyuruya kadar kısıtlandı", t(2026, 12, 8, 15))
    assert r["bitis_turu"] == "ikinci_aciklama"


def test_gumushane_parantezli_gun():
    r = analiz(
        "Ayrıca trafik güvenliği nedeniyle motosiklet, motokurye ve benzeri iki tekerlekli araçların trafiğe çıkışı "
        "bir (1) gün süreyle kısıtlandırılmıştır.",
        t(2026, 12, 6, 12),
    )
    assert r["bitis"] == t(2026, 12, 7, 12)


def test_malatya_tam_gun():
    # malatya.gov.tr "08 Aralık 2026 Basın Duyurusu" (akşam okundu)
    r = analiz(
        "Bugün gece saatlerinden itibaren ilimizde etkili olması beklenen don ve buzlanma nedeniyle, trafik güvenliğinin "
        "sağlanması amacıyla, 08 Aralık 2026 Salı günü il genelinde motosiklet, motorlu bisiklet (mobilet) ve motorlu kurye "
        "faaliyetlerinin can ve mal güvenliğini tehlikeye düşürebileceği değerlendirilerek bir (1) gün süreyle trafiğe "
        "çıkışları yasaklanmıştır.",
        t(2026, 12, 8, 17, 7),
    )
    assert r["baslangic"] == t(2026, 12, 8, 0)
    assert r["bitis"] == t(2026, 12, 9, 0)


def test_gun_adi_ve_saat_varsa_saat_kazanir():
    r = analiz("Motokuryelerin 9 Aralık Çarşamba günü saat 06.00'dan itibaren trafiğe çıkışı yasaklanmıştır.", t(2026, 12, 8, 17))
    assert r["baslangic"] == t(2026, 12, 9, 6)
