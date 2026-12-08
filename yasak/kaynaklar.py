"""Veri toplama: 81 valilik sitesinin duyuru/haber sayfaları ve Google News RSS."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, quote_plus, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from .ayristir import AYLAR, TZ, analiz, ilgili_mi, normalle, tatil_analiz
from .iller import metindeki_iller

UA = "motor-cikar-mi/1.0 (+https://github.com/ahmettalha69/motor-cikar-mi; valilik duyurusu takip botu)"
ZAMAN_ASIMI = 20
# Valiliklerin ortak altyapısında yasaklar çoğunlukla "Basın Açıklamaları"nda, bazen "Duyurular"da çıkıyor.
LISTE_YOLLARI = ["/basin-aciklamalari", "/duyurular", "/haberler"]
SAYFA_BASINA_LINK = 15
# Menü, çerez penceresi gibi her sayfada tekrar eden kısımlar: link ve metin toplarken atlanır.
_GURULTU = (
    "nav, header, footer, form, noscript, .modal, .navbar, .dropdown-menu, .mm-menu, .mm-panels, "
    ".lefside-menu, .yanmenualani, .share-buttons, .breadcrumb, [class*=cookie], [id*=cookie]"
)
ESKI_DUYURU_GUN = 10

# Liste sayfasındaki başlıkta bunlardan biri yoksa detayına hiç girilmez.
_ON_FILTRE = re.compile(
    r"kurye|motosiklet|scooter|skuter|trafi|kar |kar$|kar yağ|fırtına|lodos|tedbir|yasa[kğ]|kısıtla|"
    r"meteoroloji|buzlanma|olumsuz hava|uyarı|duyuru|basın açıklama|açıklama|tatil|eğitim|okul"
)


@dataclass
class Duyuru:
    il: dict
    analiz: dict
    ref: datetime
    url: str
    baslik: str
    resmi: bool
    tatil: dict | None = None
    coklu: bool = False  # birden çok ili anlatan derleme haber


@dataclass
class ValilikSonucu:
    il: dict
    ok: bool = False
    hata: str | None = None
    adres: str | None = None
    duyurular: list = field(default_factory=list)
    incelenen: list = field(default_factory=list)


def oturum() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"})
    return s


_ROBOTS: dict[str, RobotFileParser | None] = {}
_ROBOTS_KILIT = threading.Lock()


class RobotsEngeli(Exception):
    """Sitenin robots.txt dosyası bu sayfanın otomatik okunmasına izin vermiyor."""


def _izinli(s: requests.Session, url: str) -> bool:
    """Sitenin robots.txt kuralına uyar. robots.txt okunamazsa (yok, hata) izinli sayılır."""
    u = urlparse(url)
    kok = f"{u.scheme}://{u.netloc}"
    with _ROBOTS_KILIT:
        if kok not in _ROBOTS:
            rp = None
            try:
                r = s.get(kok + "/robots.txt", timeout=10)
                if r.status_code == 200 and "text" in r.headers.get("Content-Type", "text"):
                    rp = RobotFileParser()
                    rp.parse(r.text.splitlines())
            except Exception:  # noqa: BLE001
                rp = None
            _ROBOTS[kok] = rp
        rp = _ROBOTS[kok]
    return rp is None or rp.can_fetch(UA, url)


def _getir(s: requests.Session, url: str) -> requests.Response:
    if not _izinli(s, url):
        raise RobotsEngeli(url)
    r = s.get(url, timeout=ZAMAN_ASIMI, allow_redirects=True)
    r.raise_for_status()
    if "charset" not in r.headers.get("Content-Type", "").lower():
        try:
            r.content.decode("utf-8")
            r.encoding = "utf-8"
        except UnicodeDecodeError:
            r.encoding = r.apparent_encoding
    return r


def _detay_linki_mi(url: str, site: str) -> bool:
    u = urlparse(url)
    if not u.netloc.endswith(site.removeprefix("www.")):
        return False
    son = u.path.rstrip("/").rsplit("/", 1)[-1]
    if son.lower().endswith((".jpg", ".png", ".jpeg", ".doc", ".docx", ".xls", ".xlsx", ".zip")):
        return False
    return son.count("-") >= 2 or bool(re.search(r"\d{3,}", son))


_TARIH_SAYISAL = re.compile(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](20\d\d)(?:\s*[-,]?\s*(\d{1,2})[:.](\d{2}))?")
_TARIH_YAZI = re.compile(rf"(?<!\d)(\d{{1,2}})\s+({'|'.join(AYLAR)})\s+(20\d\d)")


def _tarih_bul(metin: str) -> datetime | None:
    m = _TARIH_SAYISAL.search(metin)
    if m:
        g, a, y = int(m[1]), int(m[2]), int(m[3])
        hh, mm = (int(m[4]), int(m[5])) if m[4] else (12, 0)
        try:
            return datetime(y, a, g, hh, mm, tzinfo=TZ)
        except ValueError:
            pass
    m = _TARIH_YAZI.search(normalle(metin))
    if m:
        try:
            return datetime(int(m[3]), AYLAR[m[2]], int(m[1]), 12, 0, tzinfo=TZ)
        except ValueError:
            pass
    return None


def _bloklar(el) -> str:
    """Paragrafları satır satır birleştirir; paragraf içindeki <strong>, <span> gibi biçimler cümleyi bölmez."""
    for br in el.find_all("br"):
        br.replace_with("\n")
    bloklar = el.find_all(["p", "li", "h3", "h4", "h5"])
    if not bloklar:
        return el.get_text(" ", strip=True)
    satirlar = []
    for b in bloklar:
        if b.find_parent(["p", "li"]) is not None:
            continue
        for satir in b.get_text(" ", strip=False).split("\n"):
            satir = " ".join(satir.split())
            if satir:
                satirlar.append(satir)
    return "\n".join(satirlar)


def _icerik_ve_tarih(html: str, simdi: datetime) -> tuple[str, str, datetime]:
    # html5lib bozuk HTML'i tarayıcıyla aynı biçimde onarır; basit okuyucular iç içe etiketleri farklı kurabiliyor.
    soup = BeautifulSoup(html, "html5lib")
    for etiket in soup(["script", "style"]):
        etiket.decompose()

    # Valiliklerin ortak altyapısı: başlık .page-title, metin .icerik. Temizlikten önce alınır.
    pt = soup.select_one(".page-title")
    icerik = soup.select_one(".icerik")
    if icerik and len(icerik.get_text(strip=True)) > 40:
        baslik = pt.get_text(" ", strip=True) if pt else ""
        govde = _bloklar(icerik)
        tarih = _tarih_bul((pt.parent.get_text(" ", strip=True) if pt and pt.parent else "")) or _tarih_bul(govde)
        if tarih is None or tarih.date() == simdi.date() or tarih > simdi:
            tarih = simdi
        return baslik, govde, tarih

    for etiket in soup.select(_GURULTU):
        etiket.decompose()
    baslik = ""
    h = soup.select_one(".page-title") or soup.find("h1") or soup.find("h2")
    if h:
        baslik = h.get_text(" ", strip=True)

    # En çok paragraf metni barındıran blok = duyurunun gövdesi
    en_iyi, puan = None, 0
    for el in soup.find_all(["article", "main", "section", "div"]):
        p = sum(len(x.get_text(" ", strip=True)) for x in el.find_all(["p", "li"], recursive=False))
        if p > puan:
            en_iyi, puan = el, p
    if en_iyi is not None and puan >= 40:
        govde = "\n".join(x.get_text(" ", strip=True) for x in en_iyi.find_all(["p", "li"], recursive=False))
        cevre = (en_iyi.parent or en_iyi).get_text(" ", strip=True)
    else:
        govde = soup.get_text("\n", strip=True)
        cevre = govde

    tarih = None
    for meta in ("article:published_time", "og:updated_time", "article:modified_time"):
        m = soup.find("meta", attrs={"property": meta}) or soup.find("meta", attrs={"name": meta})
        if m and m.get("content"):
            try:
                tarih = datetime.fromisoformat(m["content"].replace("Z", "+00:00")).astimezone(TZ)
                break
            except ValueError:
                pass
    tarih = tarih or _tarih_bul(cevre) or _tarih_bul(soup.get_text(" ", strip=True))

    if tarih is None or tarih.date() == simdi.date() or tarih > simdi:
        tarih = simdi  # bugün yayımlandıysa ya da tarih bulunamadıysa: şimdi
    return baslik, govde, tarih


def valilik_tara(il: dict, goruldu: set, simdi: datetime, tercih: str | None = None) -> ValilikSonucu:
    sonuc = ValilikSonucu(il=il)
    s = oturum()
    semalar = [tercih] if tercih else []
    semalar += [x for x in ("https", "http") if x not in semalar]

    adaylar: dict[str, str] = {}
    hata = None
    for sema in semalar:
        taban = f"{sema}://{il['site']}"
        basarili = False
        for yol in LISTE_YOLLARI:
            try:
                r = _getir(s, taban + yol)
            except Exception as e:  # noqa: BLE001
                hata = f"{yol}: {type(e).__name__}: {str(e)[:120]}"
                continue
            basarili = True
            soup = BeautifulSoup(r.text, "html5lib")
            liste = soup.select(".ministry-announcements")
            if liste:  # ortak altyapı: sadece duyuru listesinin içindeki linkler
                linkler = [a for kutu in liste for a in kutu.find_all("a", href=True)]
            else:
                for etiket in soup.select(_GURULTU):
                    etiket.decompose()
                linkler = soup.find_all("a", href=True)
            n = 0
            for a in linkler:
                metin = a.get_text(" ", strip=True)
                url = urljoin(r.url, a["href"]).split("#")[0]
                if len(metin) < 12 or not _detay_linki_mi(url, il["site"]):
                    continue
                if url not in adaylar and urlparse(url).path.rstrip("/") not in LISTE_YOLLARI:
                    adaylar[url] = metin
                    n += 1
                if n >= SAYFA_BASINA_LINK:
                    break
        if basarili:
            sonuc.ok = True
            sonuc.adres = taban
            break
    if not sonuc.ok:
        sonuc.hata = hata
        return sonuc

    for url, baslik in adaylar.items():
        if url in goruldu:
            continue
        if not _ON_FILTRE.search(normalle(baslik)):
            sonuc.incelenen.append(url)
            continue
        try:
            r = _getir(s, url)
        except Exception:  # noqa: BLE001 - bir dahaki turda tekrar denenir
            continue
        sonuc.incelenen.append(url)
        if "pdf" in r.headers.get("Content-Type", ""):
            metin, ref, sayfa_baslik = baslik, simdi, baslik
        else:
            sayfa_baslik, govde, ref = _icerik_ve_tarih(r.text, simdi)
            metin = f"{sayfa_baslik or baslik}.\n{govde}"
        if ref < simdi - timedelta(days=ESKI_DUYURU_GUN):
            continue
        a = analiz(metin, ref) if ilgili_mi(metin) else None
        tt = tatil_analiz(metin, ref)
        if a or tt:
            sonuc.duyurular.append(Duyuru(il, a, ref, url, sayfa_baslik or baslik, resmi=True, tatil=tt))
    return sonuc


HABER_SORGULARI = [
    "motokurye yasağı",
    "motokuryelerin trafiğe çıkışı",
    "motosiklet trafiğe çıkışı kısıtlandı",
    "iki tekerlekli araçların trafiğe çıkışı",
    "motosiklet motokurye valilik kar",
    "eğitime ara motosiklet motokurye",
    "kar tatili valilik",
    "eğitime ara verildi valilik",
    "okullar tatil edildi kar",
]
HABER_GECERLILIK_SAAT = 36
HABER_METNI_SINIRI = 45  # bir turda en fazla kaç haberin metni okunur
_SORU = re.compile(r"\?|\s(?:mı|mi|mu|mü)(?:\s|$|,)|\s(?:mıydı|miydi|mısın)")


@dataclass
class Haber:
    baslik: str
    ozet: str
    link: str
    ref: datetime
    dogrudan: bool  # link haberin kendisine mi gidiyor (Google News linkleri yönlendirme)


def _tarih_coz(metin: str | None, simdi: datetime) -> datetime:
    try:
        return parsedate_to_datetime(metin).astimezone(TZ)
    except Exception:  # noqa: BLE001
        return simdi


def _etiketsiz(metin: str) -> str:
    return " ".join(BeautifulSoup(metin or "", "html.parser").get_text(" ").split())


def google_haberleri(s, q: str, simdi: datetime) -> list[Haber]:
    url = f"https://news.google.com/rss/search?q={quote_plus(q + ' when:2d')}&hl=tr&gl=TR&ceid=TR:tr"
    kok = ET.fromstring(_getir(s, url).content)
    sonuc = []
    for item in kok.iter("item"):
        baslik = re.sub(r"\s+-\s+[^-]+$", "", (item.findtext("title") or "").strip())  # "Başlık - Kaynak"
        link = (item.findtext("link") or "").strip()
        if baslik and link:
            sonuc.append(Haber(baslik, "", link, _tarih_coz(item.findtext("pubDate"), simdi), dogrudan=False))
    return sonuc


def _bing_gercek_link(link: str) -> str:
    u = urlparse(link)
    if "bing.com" in u.netloc:
        hedef = parse_qs(u.query).get("url")
        if hedef:
            return hedef[0]
    return link


def bing_haberleri(s, q: str, simdi: datetime) -> list[Haber]:
    """Bing News RSS: gerçek haber linki ve kısa özet verir (Google News vermez)."""
    url = f"https://www.bing.com/news/search?q={quote_plus(q)}&format=rss&setlang=tr&cc=TR&mkt=tr-TR"
    kok = ET.fromstring(_getir(s, url).content)
    sonuc = []
    for item in kok.iter("item"):
        baslik = (item.findtext("title") or "").strip()
        link = _bing_gercek_link((item.findtext("link") or "").strip())
        if baslik and link:
            sonuc.append(Haber(baslik, _etiketsiz(item.findtext("description")), link,
                               _tarih_coz(item.findtext("pubDate"), simdi), dogrudan=True))
    return sonuc


def makale_metni(html: str) -> str:
    """Haber sayfasından ana metin: menü, yan kutular ve 'ilgili haberler' dışarıda."""
    soup = BeautifulSoup(html, "html5lib")
    for etiket in soup(["script", "style", "aside", "figure"]):
        etiket.decompose()
    for etiket in soup.select(_GURULTU + ", [class*=related], [class*=ilgili], [class*=sidebar], [class*=comment]"):
        etiket.decompose()
    en_iyi, puan = None, 0
    for el in soup.find_all(["article", "main", "section", "div"]):
        p = sum(len(x.get_text(" ", strip=True)) for x in el.find_all("p", recursive=False))
        if p > puan:
            en_iyi, puan = el, p
    if en_iyi is None or puan < 80:
        return ""
    return _bloklar(en_iyi)[:6000]


def haber_tara(goruldu: set, simdi: datetime) -> tuple[list[Duyuru], list[str], bool]:
    s = oturum()
    haberler: list[Haber] = []
    ok = False
    for q in HABER_SORGULARI:
        for kaynak in (bing_haberleri, google_haberleri):
            try:
                haberler += kaynak(s, q, simdi)
                ok = True
            except Exception:  # noqa: BLE001
                continue

    # Önce özeti ve gerçek linki olanlar (Bing), sonra Google; aynı başlık bir kez
    haberler.sort(key=lambda h: (not h.dogrudan, h.ref))
    duyurular, incelenen, basliklar = [], [], set()
    okunan_metin = 0
    for h in haberler:
        anahtar = normalle(h.baslik)
        if h.link in goruldu or h.link in incelenen or anahtar in basliklar:
            continue
        incelenen.append(h.link)
        basliklar.add(anahtar)
        if h.ref < simdi - timedelta(hours=HABER_GECERLILIK_SAAT):
            continue
        if _SORU.search(normalle(h.baslik)):
            continue  # "Kuryelere yasak geldi mi?" türü derleme haberleri
        kisa = f"{h.baslik}.\n{h.ozet}" if h.ozet else h.baslik
        motor = ilgili_mi(kisa)
        tatil_var = tatil_analiz(kisa, h.ref) is not None
        if not motor and not tatil_var:
            continue
        iller = metindeki_iller(h.baslik) or metindeki_iller(h.ozet)
        if not iller:
            continue
        metin = kisa
        # Tek ili anlatan haberde metni oku: valiliğin verdiği gün ve saatler orada yazar
        if len(iller) == 1 and h.dogrudan and okunan_metin < HABER_METNI_SINIRI:
            okunan_metin += 1
            try:
                govde = makale_metni(_getir(s, h.link).text)
            except Exception:  # noqa: BLE001
                govde = ""
            if govde and (ilgili_mi(govde) or tatil_analiz(govde, h.ref)):
                metin = f"{h.baslik}.\n{govde}"
        a = (analiz(metin, h.ref) or analiz(kisa, h.ref)) if (motor or ilgili_mi(metin)) else None
        tt = tatil_analiz(metin, h.ref) or tatil_analiz(kisa, h.ref)
        if not a and not tt:
            continue
        for il in iller:
            duyurular.append(Duyuru(il, a, h.ref, h.link, h.baslik, resmi=False, tatil=tt, coklu=len(iller) > 1))
    return duyurular, incelenen, ok
