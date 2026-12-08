"""81 il: plaka, ad, valilik alan adı ve haber başlıklarında geçebilecek diğer adlar.

Bir valiliğin sitesi farklı bir adreste ise sadece `site` alanını düzeltmeniz yeterli.
"""

import re

# (plaka, ad, kısa ad, site alanı, diğer adlar)
_ILLER = [
    (1, "Adana", "Adana", "adana", []),
    (2, "Adıyaman", "Adıyaman", "adiyaman", []),
    (3, "Afyonkarahisar", "Afyon", "afyonkarahisar", ["Afyon"]),
    (4, "Ağrı", "Ağrı", "agri", []),
    (5, "Amasya", "Amasya", "amasya", []),
    (6, "Ankara", "Ankara", "ankara", []),
    (7, "Antalya", "Antalya", "antalya", []),
    (8, "Artvin", "Artvin", "artvin", []),
    (9, "Aydın", "Aydın", "aydin", []),
    (10, "Balıkesir", "Balıkesir", "balikesir", []),
    (11, "Bilecik", "Bilecik", "bilecik", []),
    (12, "Bingöl", "Bingöl", "bingol", []),
    (13, "Bitlis", "Bitlis", "bitlis", []),
    (14, "Bolu", "Bolu", "bolu", []),
    (15, "Burdur", "Burdur", "burdur", []),
    (16, "Bursa", "Bursa", "bursa", []),
    (17, "Çanakkale", "Çanakkale", "canakkale", []),
    (18, "Çankırı", "Çankırı", "cankiri", []),
    (19, "Çorum", "Çorum", "corum", []),
    (20, "Denizli", "Denizli", "denizli", []),
    (21, "Diyarbakır", "Diyarbakır", "diyarbakir", []),
    (22, "Edirne", "Edirne", "edirne", []),
    (23, "Elazığ", "Elazığ", "elazig", []),
    (24, "Erzincan", "Erzincan", "erzincan", []),
    (25, "Erzurum", "Erzurum", "erzurum", []),
    (26, "Eskişehir", "Eskişehir", "eskisehir", []),
    (27, "Gaziantep", "Antep", "gaziantep", ["Antep"]),
    (28, "Giresun", "Giresun", "giresun", []),
    (29, "Gümüşhane", "Gümüşhane", "gumushane", []),
    (30, "Hakkari", "Hakkari", "hakkari", ["Hakkâri"]),
    (31, "Hatay", "Hatay", "hatay", []),
    (32, "Isparta", "Isparta", "isparta", []),
    (33, "Mersin", "Mersin", "mersin", ["İçel"]),
    (34, "İstanbul", "İstanbul", "istanbul", []),
    (35, "İzmir", "İzmir", "izmir", []),
    (36, "Kars", "Kars", "kars", []),
    (37, "Kastamonu", "Kastamonu", "kastamonu", []),
    (38, "Kayseri", "Kayseri", "kayseri", []),
    (39, "Kırklareli", "Kırklareli", "kirklareli", []),
    (40, "Kırşehir", "Kırşehir", "kirsehir", []),
    (41, "Kocaeli", "Kocaeli", "kocaeli", ["İzmit"]),
    (42, "Konya", "Konya", "konya", []),
    (43, "Kütahya", "Kütahya", "kutahya", []),
    (44, "Malatya", "Malatya", "malatya", []),
    (45, "Manisa", "Manisa", "manisa", []),
    (46, "Kahramanmaraş", "K.Maraş", "kahramanmaras", ["Maraş"]),
    (47, "Mardin", "Mardin", "mardin", []),
    (48, "Muğla", "Muğla", "mugla", []),
    (49, "Muş", "Muş", "mus", []),
    (50, "Nevşehir", "Nevşehir", "nevsehir", []),
    (51, "Niğde", "Niğde", "nigde", []),
    (52, "Ordu", "Ordu", "ordu", []),
    (53, "Rize", "Rize", "rize", []),
    (54, "Sakarya", "Sakarya", "sakarya", ["Adapazarı"]),
    (55, "Samsun", "Samsun", "samsun", []),
    (56, "Siirt", "Siirt", "siirt", []),
    (57, "Sinop", "Sinop", "sinop", []),
    (58, "Sivas", "Sivas", "sivas", []),
    (59, "Tekirdağ", "Tekirdağ", "tekirdag", []),
    (60, "Tokat", "Tokat", "tokat", []),
    (61, "Trabzon", "Trabzon", "trabzon", []),
    (62, "Tunceli", "Tunceli", "tunceli", []),
    (63, "Şanlıurfa", "Ş.Urfa", "sanliurfa", ["Urfa"]),
    (64, "Uşak", "Uşak", "usak", []),
    (65, "Van", "Van", "van", []),
    (66, "Yozgat", "Yozgat", "yozgat", []),
    (67, "Zonguldak", "Zonguldak", "zonguldak", []),
    (68, "Aksaray", "Aksaray", "aksaray", []),
    (69, "Bayburt", "Bayburt", "bayburt", []),
    (70, "Karaman", "Karaman", "karaman", []),
    (71, "Kırıkkale", "Kırıkkale", "kirikkale", []),
    (72, "Batman", "Batman", "batman", []),
    (73, "Şırnak", "Şırnak", "sirnak", []),
    (74, "Bartın", "Bartın", "bartin", []),
    (75, "Ardahan", "Ardahan", "ardahan", []),
    (76, "Iğdır", "Iğdır", "igdir", []),
    (77, "Yalova", "Yalova", "yalova", []),
    (78, "Karabük", "Karabük", "karabuk", []),
    (79, "Kilis", "Kilis", "kilis", []),
    (80, "Osmaniye", "Osmaniye", "osmaniye", []),
    (81, "Düzce", "Düzce", "duzce", []),
]

ILLER = [
    {"plaka": p, "ad": ad, "kisa": kisa, "site": f"www.{site}.gov.tr", "diger": diger}
    for p, ad, kisa, site, diger in _ILLER
]
PLAKA = {il["plaka"]: il for il in ILLER}
AD = {il["ad"]: il for il in ILLER}


def tr_buyuk(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


_HARF = "A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû"


def _il_deseni(il):
    adlar = [il["ad"], *il["diger"]]
    varyant = set()
    for a in adlar:
        varyant.add(re.escape(a))
        varyant.add(re.escape(tr_buyuk(a)))
    # Büyük/küçük harfe duyarlı: "Ordu" il, "ordu" kelime değil.
    return re.compile(rf"(?<![{_HARF}])(?:{'|'.join(sorted(varyant, key=len, reverse=True))})(?![{_HARF}])")


_DESENLER = [(il, _il_deseni(il)) for il in ILLER]


def metindeki_iller(metin: str):
    """Haber başlığında geçen illeri döndürür ("Bolu ve Bartın'da ..." -> [Bolu, Bartın])."""
    bulunan = []
    for il, desen in _DESENLER:
        if desen.search(metin):
            bulunan.append(il)
    return bulunan
