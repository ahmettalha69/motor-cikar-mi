"""81 ilin sınırlarından sayfadaki SVG haritayı üretir -> docs/data/harita.json

Bir kez çalıştırılır; çıktısı repoda durur. Sınırlar Natural Earth'ün 1:10m
"admin 1" katmanından gelir (kamu malı, https://www.naturalearthdata.com).

1) Türkiye'yi ayıkla, komşu illerin ortak sınırları kopmadan sadeleştir ve izdüşür:
   (ne_10m_admin_1_states_provinces.geojson içinden adm0_a3 == "TUR" olanlar -> tr.geojson)
   npx mapshaper tr.geojson -simplify 10% keep-shapes \
       -proj '+proj=lcc +lat_1=37 +lat_2=41 +lat_0=39 +lon_0=35.5 +datum=WGS84' \
       -o tr_lcc.json format=geojson
2) python araclar/il_haritasi.py tr_lcc.json
"""

import json
import sys
from pathlib import Path

from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.ops import polylabel

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from yasak.iller import ILLER  # noqa: E402

GENISLIK = 1000          # viewBox genişliği
KENAR = 6                # çerçeve boşluğu
KUCUK_ADA = 0.0004       # ilin alanına oranla bundan küçük adalar çizilmez
YAZI = 11.5              # sayfadaki il adı yazı boyu (viewBox birimi)
YAZI_KUCUK = 9           # küçük illerde

kaynak = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
geo = {}
for f in kaynak["features"]:
    kod = f["properties"]["iso_3166_2"]          # "TR-34"
    geo[int(kod.split("-")[1])] = shape(f["geometry"])
assert sorted(geo) == list(range(1, 82)), "81 il eksiksiz gelmeli"

minx = min(g.bounds[0] for g in geo.values()); maxx = max(g.bounds[2] for g in geo.values())
miny = min(g.bounds[1] for g in geo.values()); maxy = max(g.bounds[3] for g in geo.values())
olcek = (GENISLIK - 2 * KENAR) / (maxx - minx)
yukseklik = round((maxy - miny) * olcek + 2 * KENAR)


def nokta(x, y):
    return (round((x - minx) * olcek + KENAR, 1), round((maxy - y) * olcek + KENAR, 1))


def halka(koordlar):
    pts = [nokta(x, y) for x, y in koordlar]
    temiz = [pts[0]]
    for p in pts[1:]:
        if p != temiz[-1]:
            temiz.append(p)
    if len(temiz) < 4:
        return ""
    parca = [f"M{temiz[0][0]:g} {temiz[0][1]:g}"]
    onceki = temiz[0]
    for p in temiz[1:-1]:
        parca.append(f"l{round(p[0] - onceki[0], 1):g} {round(p[1] - onceki[1], 1):g}")
        onceki = p
    return "".join(parca) + "z"


def yol(g):
    parcalar = list(g.geoms) if isinstance(g, MultiPolygon) else [g]
    en_buyuk = max(p.area for p in parcalar)
    d = []
    for p in parcalar:
        if p.area < en_buyuk * KUCUK_ADA:
            continue
        d.append(halka(p.exterior.coords))
        d.extend(halka(i.coords) for i in p.interiors)
    return "".join(d).replace(" -", "-")


cikti = []
for il in ILLER:
    g = geo[il["plaka"]]
    ana = max(g.geoms, key=lambda p: p.area) if isinstance(g, MultiPolygon) else g
    merkez = polylabel(ana, tolerance=200)
    lx, ly = nokta(merkez.x, merkez.y)
    yaricap = ana.exterior.distance(merkez) * olcek     # ilin içine sığan en büyük çemberin yarıçapı
    # Ad, çevresindeki koyu kenarla birlikte ilin biraz dışına taşabilir; sığmazsa küçük puntoyla, o da olmazsa plaka.
    def sigar(boy):
        return yaricap * 3.6 >= len(il["kisa"]) * boy * 0.5 and yaricap >= boy * 0.55
    etiket = "ad" if sigar(YAZI) else "adk" if sigar(YAZI_KUCUK) else "no"
    cikti.append({"plaka": il["plaka"], "ad": il["ad"], "kisa": il["kisa"],
                  "lx": lx, "ly": ly, "etiket": etiket, "d": yol(g)})

hedef = Path(__file__).resolve().parent.parent / "docs" / "data" / "harita.json"
hedef.write_text(json.dumps({"genislik": GENISLIK, "yukseklik": yukseklik, "iller": cikti},
                            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"{hedef}: {hedef.stat().st_size // 1024} KB, {yukseklik=}, "
      f"adı yazan il {sum(x['etiket'] != 'no' for x in cikti)}")
