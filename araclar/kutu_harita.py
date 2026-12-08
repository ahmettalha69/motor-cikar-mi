"""81 ili coğrafi konumlarına yakın bir kutu ızgarasına yerleştirir -> docs/data/iller.json

Bir kez çalıştırılır; çıktısı repoda durur. İl merkezlerinin yaklaşık koordinatlarını,
ızgara hücrelerine toplam uzaklık en küçük olacak şekilde atar (Macar algoritması).
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from yasak.iller import ILLER  # noqa: E402

KOORD = {
    1: (37.00, 35.32), 2: (37.76, 38.28), 3: (38.76, 30.54), 4: (39.72, 43.05), 5: (40.65, 35.83),
    6: (39.93, 32.86), 7: (36.89, 30.71), 8: (41.18, 41.82), 9: (37.85, 27.85), 10: (39.65, 27.89),
    11: (40.14, 29.98), 12: (38.88, 40.50), 13: (38.40, 42.11), 14: (40.74, 31.61), 15: (37.72, 30.29),
    16: (40.19, 29.06), 17: (40.15, 26.41), 18: (40.60, 33.61), 19: (40.55, 34.95), 20: (37.78, 29.09),
    21: (37.91, 40.24), 22: (41.68, 26.56), 23: (38.68, 39.22), 24: (39.75, 39.49), 25: (39.90, 41.27),
    26: (39.78, 30.52), 27: (37.07, 37.38), 28: (40.91, 38.39), 29: (40.46, 39.48), 30: (37.58, 43.74),
    31: (36.20, 36.16), 32: (37.76, 30.55), 33: (36.81, 34.64), 34: (41.01, 28.98), 35: (38.42, 27.14),
    36: (40.60, 43.10), 37: (41.39, 33.78), 38: (38.73, 35.48), 39: (41.74, 27.23), 40: (39.15, 34.16),
    41: (40.77, 29.92), 42: (37.87, 32.48), 43: (39.42, 29.98), 44: (38.35, 38.31), 45: (38.61, 27.43),
    46: (37.58, 36.94), 47: (37.31, 40.74), 48: (37.22, 28.36), 49: (38.75, 41.51), 50: (38.62, 34.71),
    51: (37.97, 34.68), 52: (40.98, 37.88), 53: (41.02, 40.52), 54: (40.78, 30.40), 55: (41.29, 36.33),
    56: (37.93, 41.94), 57: (42.03, 35.15), 58: (39.75, 37.02), 59: (40.98, 27.51), 60: (40.31, 36.55),
    61: (41.00, 39.72), 62: (39.11, 39.55), 63: (37.16, 38.79), 64: (38.68, 29.41), 65: (38.49, 43.38),
    66: (39.82, 34.81), 67: (41.45, 31.79), 68: (38.37, 34.03), 69: (40.26, 40.23), 70: (37.18, 33.22),
    71: (39.85, 33.51), 72: (37.89, 41.13), 73: (37.52, 42.46), 74: (41.63, 32.34), 75: (41.11, 42.70),
    76: (39.92, 44.04), 77: (40.65, 29.27), 78: (41.20, 32.62), 79: (36.72, 37.12), 80: (37.07, 36.25),
    81: (40.84, 31.16),
}

SUTUN, SATIR = 19, 7
LON0, LON1, LAT0, LAT1 = 26.2, 44.3, 36.1, 42.1

noktalar = np.array([
    ((KOORD[i["plaka"]][1] - LON0) / (LON1 - LON0) * (SUTUN - 1),
     (LAT1 - KOORD[i["plaka"]][0]) / (LAT1 - LAT0) * (SATIR - 1))
    for i in ILLER
])
hucreler = np.array([(c, r) for r in range(SATIR) for c in range(SUTUN)], dtype=float)
maliyet = ((noktalar[:, None, :] - hucreler[None, :, :]) ** 2).sum(-1)
satir_ind, hucre_ind = linear_sum_assignment(maliyet)

cikti = []
for i, h in zip(satir_ind, hucre_ind):
    il = ILLER[i]
    c, r = hucreler[h]
    cikti.append({"plaka": il["plaka"], "ad": il["ad"], "kisa": il["kisa"], "x": int(c), "y": int(r)})
cikti.sort(key=lambda x: x["plaka"])

hedef = Path(__file__).resolve().parent.parent / "docs" / "data" / "iller.json"
hedef.write_text(json.dumps({"sutun": SUTUN, "satir": SATIR, "iller": cikti}, ensure_ascii=False, indent=0), encoding="utf-8")

izgara = [["  .  "] * SUTUN for _ in range(SATIR)]
for x in cikti:
    izgara[x["y"]][x["x"]] = f"{x['kisa'][:5]:<5}"
print("\n".join(" ".join(r) for r in izgara))
