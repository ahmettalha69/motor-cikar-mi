"""Valilik duyurusu / haber metninden motokurye yasağı bilgisini çıkarır.

Kural tabanlıdır (LLM yok, maliyet yok). Çıkardıkları:
  tur        : "yasak" ya da "kaldirma"
  baslangic  : yasağın başladığı an
  bitis      : bittiği an (yoksa None)
  bitis_turu : "saat" | "ikinci_aciklama" | "belirtilmemis"
  kapsam     : ["motokurye", "motosiklet", "scooter", "bisiklet", "agir_vasita"]
  ozet       : duyurudaki ilgili ilk cümle
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Istanbul")

AYLAR = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}


def tr_kucuk(s: str) -> str:
    return s.replace("I", "ı").replace("İ", "i").lower()


def normalle(s: str) -> str:
    s = tr_kucuk(s)
    s = re.sub(r"[’‘`´ʼ]", "'", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


# --- Kapsam ---------------------------------------------------------------
KAPSAM = {
    "motokurye": [r"moto\s?kurye", r"motorlu kurye", r"kurye"],
    "motosiklet": [r"motosiklet", r"iki tekerlekli", r"motorsiklet"],
    "scooter": [r"scooter", r"sk[uü]ter"],
    "bisiklet": [r"bisiklet"],
    "agir_vasita": [r"ağır (?:vasıta|taşıt)", r"kamyon", r"\btır\b", r"çekici"],
}
_ARAC = re.compile(r"moto\s?kurye|motorlu kurye|kurye|motosiklet|motorsiklet|scooter|sk[uü]ter|iki tekerlekli")

# --- Karar kalıpları -------------------------------------------------------
_GUCLU_YASAK = re.compile(
    r"izin verilmeyece[kğ]|izin verilmemekte|müsaade edilmeyece[kğ]|yasakla(?:n|d|mış)|yasak getiril|"
    r"kısıtlan|kısıtlama getiril|çıkamayaca[kğ]|çıkamaz|çıkmayaca[kğ]|"
    r"yasağı (?:uzatıl|devam|sürmekte|sürecek|sürüyor|başla|uygulan)|yasak (?:uzatıl|devam)"
)
_ZAYIF_YASAK = re.compile(r"yasa[kğ]|kısıtlama")
_KALDIRMA = re.compile(
    r"kaldırıl|sona er|son bul|izin verilece[kğ]|izin verilmiştir|trafiğe çıkabilece[kğ]|"
    r"yasağı (?:bitti|bitecek|bitiyor)|kalktı|kalkacak|kalkıyor|normale dön"
)
# "kaldırılıncaya kadar" gibi ifadeler kaldırma değil, yasağın süresini anlatır.
_KALDIRMA_DEGIL = re.compile(r"kaldırıl(?:ıncaya|ana|ana dek) kadar|sona erene kadar|sona erinceye kadar")
_ACIK_UCLU = re.compile(
    r"(?:ikinci|yeni|tekrar|başka) (?:bir )?(?:açıklama|duyuru|karar|talimat)\w* (?:kadar|dek|yapılıncaya|yapılana)|"
    r"aksi (?:bir )?(?:açıklama|duyuru|karar)|kaldırıl(?:ıncaya|ana) kadar"
)
_SURE = re.compile(r"(\d+|bir|iki|üç|dört)(?:\s*\(\d+\))?\s+(gün|saat)\s+(?:süreyle|boyunca|süre ile)")
_SAYI = {"bir": 1, "iki": 2, "üç": 3, "dört": 4}

# --- Zaman noktaları -------------------------------------------------------
_GUN_ADI = r"pazartesi|salı|çarşamba|perşembe|cumartesi|cuma|pazar"
_AY = "|".join(AYLAR)
_REL = r"bu gece|bu akşam|bu sabah|bugün|yarın sabah|yarın akşam|yarın gece|yarın|dün gece|dün akşam|dün"
_SON = r"(?:\s+(?P<son>itibaren|itibarıyla|itibariyle|itibari ile|kadar|sonra|başlayarak|dek))?"


def _tarih(p: str) -> str:
    """'7 Aralık [2026]', '07.12.2026' ya da 'yarın' gibi bir tarih; grup adları p ön ekli."""
    return (
        rf"(?:(?P<{p}gun>\d{{1,2}})\s+(?P<{p}ay>{_AY})(?:\s+(?P<{p}yil>20\d\d))?"
        rf"|(?<!\d)(?P<{p}sg>\d{{1,2}})[./](?P<{p}sa>\d{{1,2}})[./](?P<{p}sy>20\d\d)"
        rf"|(?P<{p}rel>{_REL}))"
    )


def _nokta(p: str) -> str:
    """İsteğe bağlı tarih + saat: '07.12.2026 Pazartesi 00.00', 'yarın saat 10.00', '22.00'."""
    return (
        rf"(?:{_tarih(p)}(?:\s*\(?(?:{_GUN_ADI})\)?)?(?:\s+günü)?\s*,?\s+(?:saat\s*:?\s*)?"
        rf"|(?<![\d.:])(?:saat\s*:?\s*)?)"
        rf"(?P<{p}hh>[01]?\d|2[0-4])[.:](?P<{p}mm>[0-5]\d)(?![.:]?\d)"
    )


_NOKTA = re.compile(
    _nokta("")
    + r"(?:'?(?P<ek>[a-zçğıöşü]{1,4})(?![a-zçğıöşü]))?"
    + _SON
)
_SADECE_TARIH = re.compile(
    _tarih("") + rf"(?:\s+(?:{_GUN_ADI}))?(?:\s+günü)?(?:\s+tarihin)?"
    rf"'?(?P<ek>[a-zçğıöşü]{{0,4}})\s+(?P<son>kadar|itibaren|dek)"
)
# "08 Aralık 2026 Salı günü" / "07.12.2026 tarihinde": saat verilmemiş, günün tamamı
_GUN_BOYU = re.compile(
    _tarih("") + rf"(?:\s+(?:{_GUN_ADI}))?\s+(?:günü|tarihinde|tarihi boyunca)(?!\s+(?:saat\s*)?\d)"
)
_ARALIK = re.compile(
    _nokta("a") + r"\s*(?:ile|-|–|ila)\s*" + _nokta("b") + r"\s+(?:saatleri\s+)?arası"
)


def _yil_sec(ay: int, gun: int, ref: datetime) -> int:
    yil = ref.year
    try:
        d = date(yil, ay, gun)
    except ValueError:
        return yil
    fark = (d - ref.date()).days
    if fark > 180:
        return yil - 1
    if fark < -180:
        return yil + 1
    return yil


def _nokta_tipi(ek: str | None, son: str | None) -> str:
    if son in ("kadar", "dek"):
        return "bit"
    if son in ("itibaren", "başlayarak", "sonra", "itibarıyla", "itibariyle", "itibari ile"):
        return "bas"
    if ek and re.fullmatch(r"[dt][ae]n", ek):
        return "bas"
    if ek and re.fullmatch(r"[dt][ae]", ek):
        return "an"
    return "?"


def _gun(m, p: str):
    """Eşleşmeden (gün, ay, yıl|None) ya da None."""
    if m[p + "gun"]:
        return int(m[p + "gun"]), AYLAR[m[p + "ay"]], int(m[p + "yil"]) if m[p + "yil"] else None
    if m[p + "sg"]:
        return int(m[p + "sg"]), int(m[p + "sa"]), int(m[p + "sy"])
    return None


def _zaman_noktalari(metin: str, ref: datetime):
    """Metindeki zaman ifadelerini sırayla [(konum, tip, datetime, ham)] olarak döndürür."""
    noktalar = []
    aralik_yerleri = []
    for m in _ARALIK.finditer(metin):
        aralik_yerleri.append((m.start(), m.end()))
        for p, tip in (("a", "bas"), ("b", "bit")):
            noktalar.append((m.start(p + "hh"), tip, (int(m[p + "hh"]), int(m[p + "mm"])), _gun(m, p), m[p + "rel"], m.group(0)))

    def aralikta(i):
        return any(a <= i < b for a, b in aralik_yerleri)

    for m in _NOKTA.finditer(metin):
        if aralikta(m.start("hh")):
            continue
        tip = _nokta_tipi(m["ek"], m["son"])
        noktalar.append((m.start(), tip, (int(m["hh"]), int(m["mm"])), _gun(m, ""), m["rel"], m.group(0)))

    for m in _SADECE_TARIH.finditer(metin):
        if aralikta(m.start()):
            continue
        tip = "bit" if m["son"] in ("kadar", "dek") else "bas"
        saat = (23, 59) if tip == "bit" else (0, 0)
        gun = _gun(m, "")
        if gun is None:
            continue
        noktalar.append((m.start(), tip, saat, gun, None, m.group(0)))

    for m in _GUN_BOYU.finditer(metin):
        if aralikta(m.start()) or m["rel"]:
            continue
        gun = _gun(m, "")
        if gun is not None:
            noktalar.append((m.start(), "gun", (0, 0), gun, None, m.group(0)))

    noktalar.sort(key=lambda n: n[0])

    sonuc = []
    onceki = None
    for konum, tip, (hh, mm), gun, rel, ham in noktalar:
        ek_gun = 0
        if hh == 24:
            hh, ek_gun = 0, 1
        if gun:
            g, a, y = gun
            y = y or _yil_sec(a, g, ref)
            try:
                d = date(y, a, g)
            except ValueError:
                continue
            tarihli = True
        elif rel:
            d = ref.date()
            if rel.startswith("yarın"):
                d += timedelta(days=1)
            elif rel.startswith("dün"):
                d -= timedelta(days=1)
            elif rel == "bu gece" and hh < 12:
                d += timedelta(days=1)
            tarihli = True
        else:
            d = onceki.date() if onceki else ref.date()
            tarihli = False
        dt = datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ) + timedelta(days=ek_gun)
        if not tarihli:
            taban = onceki or ref
            if tip == "bit" and dt <= taban:
                dt += timedelta(days=1)
            elif tip == "bas" and onceki is None and dt < ref - timedelta(hours=1):
                dt += timedelta(days=1)
        sonuc.append((konum, tip, dt, ham))
        onceki = dt
    return sonuc


def _cumleler(metin: str):
    parcalar = re.split(r"(?<=[.!?;])\s+(?=\S)|\n+|\s+[*•]\s+", metin)
    return [p.strip(" *•-\t") for p in parcalar if p and p.strip(" *•-\t")]


def ilgili_mi(metin: str) -> bool:
    n = normalle(metin)
    return bool(_ARAC.search(n)) and bool(
        _GUCLU_YASAK.search(n) or _KALDIRMA.search(n) or re.search(r"yasa[kğ]|kısıtla|trafiğe çık", n)
    )


def analiz(metin: str, ref: datetime) -> dict | None:
    """Metin motokurye yasağıyla ilgili değilse None döner."""
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=TZ)
    ham_cumleler = _cumleler(metin)
    cumleler = [normalle(c) for c in ham_cumleler]
    ilgili = [i for i, c in enumerate(cumleler) if _ARAC.search(c)]
    if not ilgili:
        return None

    ilgili_metin = " ".join(cumleler[i] for i in ilgili)
    ilgili_temiz = _KALDIRMA_DEGIL.sub(" ", ilgili_metin)

    if _GUCLU_YASAK.search(ilgili_temiz):
        tur = "yasak"
    elif _KALDIRMA.search(ilgili_temiz):
        tur = "kaldirma"
    elif _ZAYIF_YASAK.search(ilgili_temiz):
        tur = "yasak"
    else:
        return None

    # Zaman için ilgili cümleler + bir önceki cümle (ör. "Bu kapsamda saat 22.00'den itibaren;")
    secili = sorted({j for i in ilgili for j in (i - 1, i) if 0 <= j < len(cumleler)})
    zaman_metni = " ".join(cumleler[j] for j in secili)
    noktalar = _zaman_noktalari(zaman_metni, ref)
    if not noktalar:
        noktalar = _zaman_noktalari(" ".join(cumleler), ref)

    kapsam = [k for k, desenler in KAPSAM.items() if any(re.search(d, ilgili_metin) for d in desenler)]
    ozet = ham_cumleler[ilgili[0]][:300]

    if tur == "kaldirma":
        an = noktalar[0][2] if noktalar else ref
        return {"tur": "kaldirma", "an": an, "kapsam": kapsam, "ozet": ozet}

    bas = next((n[2] for n in noktalar if n[1] == "bas"), None)
    bit = next((n[2] for n in noktalar if n[1] == "bit" and (bas is None or n[2] > bas)), None)
    tam_gun = next((n[2] for n in noktalar if n[1] == "gun"), None)
    if bas is None and tam_gun is not None:
        # Saat verilmeden bir gün için yasak: o günün tamamı
        bas = tam_gun
        if bit is None and not _ACIK_UCLU.search(zaman_metni):
            bit = tam_gun + timedelta(days=1)
    # Metinde gerçek bir gün/saat var mı? Yoksa süre, duyurunun okunduğu andan tahmin edilir (kaba).
    kesin = bas is not None or bit is not None
    if bas is None:
        bas = ref
    if bit is not None and bit <= bas:
        bit = None

    if bit is not None:
        bitis_turu = "saat"
    elif _ACIK_UCLU.search(zaman_metni):
        bitis_turu = "ikinci_aciklama"
    else:
        m = _SURE.search(zaman_metni)
        if m:
            n = int(m[1]) if m[1].isdigit() else _SAYI[m[1]]
            bit = bas + (timedelta(days=n) if m[2] == "gün" else timedelta(hours=n))
            bitis_turu = "saat"
        else:
            bitis_turu = "belirtilmemis"

    return {
        "tur": "yasak",
        "baslangic": bas,
        "bitis": bit,
        "bitis_turu": bitis_turu,
        "kapsam": kapsam,
        "ozet": ozet,
        "kesin": kesin,
    }


# --- Kar tatili ------------------------------------------------------------
_OKUL = re.compile(r"eğitim|öğretim|okul|ders(?:ler)?\b|derslere|kreş|anaokul|kar tatili")
_TATIL = re.compile(
    r"ara veril|tatil edil|tatil ilan|tatil olacak|tatil oldu|kar tatili|tatile|durdurul|yapılmayacak|askıya alın"
)
_TATIL_DEGIL = re.compile(r"uzaktan eğitim(?:le| ile)? devam|telafi|tatil değil|tatil yok|normal şekilde devam")
_GUN_SAYISI = re.compile(r"(\d+|bir|iki|üç|dört)(?:\s*\(\d+\))?\s+gün(?:\s+süreyle|\s+boyunca|\s+tatil|\s+ara)?")
_TARIH_GUN = re.compile(_tarih("t"))


def tatil_analiz(metin: str, ref: datetime) -> dict | None:
    """Okul/kar tatili duyurusu: hangi günler, il geneli mi merkez mi. İlgisizse None."""
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=TZ)
    ham = _cumleler(metin)
    cumleler = [normalle(c) for c in ham]
    ilgili = [i for i, c in enumerate(cumleler) if _OKUL.search(c) and _TATIL.search(c) and not _TATIL_DEGIL.search(c)]
    if not ilgili:
        return None
    secili = sorted({j for i in ilgili for j in (i - 1, i) if 0 <= j < len(cumleler)})
    tm = " ".join(cumleler[j] for j in secili)

    gunler: set[date] = set()
    for m in _TARIH_GUN.finditer(tm):
        if m["trel"]:
            if m["trel"].startswith("yarın"):
                gunler.add(ref.date() + timedelta(days=1))
            elif m["trel"] in ("bugün",):
                gunler.add(ref.date())
            continue
        gun = _gun(m, "t")
        if gun is None:
            continue
        g, a, y = gun
        y = y or _yil_sec(a, g, ref)
        try:
            gunler.add(date(y, a, g))
        except ValueError:
            pass
    # Duyuru tarihi gibi geçmişte kalan günleri değil, tatil günlerini al
    gunler = {g for g in gunler if g >= ref.date() - timedelta(days=1)}
    kesin = bool(gunler)
    if not gunler:
        # Gün yazmıyorsa: akşamüstü/akşam yapılan duyuru ertesi gün içindir, sabah/öğle yapılan o gün
        ertesi = ref.hour >= 15 and not re.search(r"bugün|öğleden sonra", tm)
        gunler = {ref.date() + timedelta(days=1)} if ertesi else {ref.date()}
    m = _GUN_SAYISI.search(tm)
    if m:
        n = int(m[1]) if m[1].isdigit() else _SAYI.get(m[1], 1)
        if 1 < n <= 7 and len(gunler) == 1:
            ilk = min(gunler)
            gunler = {ilk + timedelta(days=i) for i in range(n)}

    if re.search(r"taşımalı", tm) and not re.search(r"tüm (?:okul|eğitim)|bütün okul", tm):
        kapsam = "taşımalı eğitim"
    elif re.search(r"il genel|tüm il|ilimiz genel|ilimizin tamam|il sınırları", tm):
        kapsam = "il geneli"
    elif re.search(r"il merkez|merkez ilçe|merkezde|merkezindeki|kent merkez", tm):
        kapsam = "il merkezi"
    elif re.search(r"ilçe", tm):
        kapsam = "bazı ilçeler"
    else:
        kapsam = "belirtilmedi"

    return {"gunler": sorted(gunler), "kapsam": kapsam, "ozet": ham[ilgili[0]][:300], "kesin": kesin}
