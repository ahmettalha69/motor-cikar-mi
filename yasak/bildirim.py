"""İsteğe bağlı Telegram bildirimi. TELEGRAM_BOT_TOKEN ve TELEGRAM_CHAT_ID tanımlı değilse sessiz kalır."""

from __future__ import annotations

import html
import os
from datetime import datetime

import requests

from .durum import durum, dt

AYLAR_KISA = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
KAPSAM_AD = {
    "motokurye": "motokurye", "motosiklet": "motosiklet", "scooter": "scooter",
    "bisiklet": "bisiklet", "agir_vasita": "ağır vasıta",
}


def _t(s: str | None) -> str:
    d = dt(s)
    return f"{d.day} {AYLAR_KISA[d.month - 1]} {d:%H:%M}" if d else "-"


def _bitis(k) -> str:
    if k["bitis_turu"] == "ikinci_aciklama":
        return "İkinci bir açıklamaya kadar"
    if k.get("bitis"):
        return _t(k["bitis"])
    return "Belirtilmedi"


def _kaynak(k) -> str:
    if not k["kaynaklar"]:
        return ""
    u = k["kaynaklar"][-1]["url"]
    return f'\n<a href="{html.escape(u)}">Kaynak</a>' if u.startswith("http") else ""


def _sayfa() -> str:
    u = os.environ.get("SAYFA_URL")
    return f'\n<a href="{html.escape(u)}">Tüm iller</a>' if u else ""


def mesaj_yeni(k, st) -> str:
    bas = {"aktif": "🔴", "yaklasan": "🟠", "dogrulanmamis": "🟡"}[st]
    etiket = {"aktif": "yasak başladı", "yaklasan": "yasak geliyor", "dogrulanmamis": "yasak haberi (valilik teyidi yok)"}[st]
    kapsam = ", ".join(KAPSAM_AD.get(x, x) for x in k["kapsam"]) or "-"
    return (
        f"{bas} <b>{html.escape(k['il'])}</b> — {etiket}\n"
        f"Başlangıç: {_t(k['baslangic'])}\nBitiş: {_bitis(k)}\nKapsam: {kapsam}"
        f"{_kaynak(k)}{_sayfa()}"
    )


def mesaj_bitti(k) -> str:
    neden = f" ({html.escape(k['kapanis'])})" if k.get("kapanis") else ""
    return f"🟢 <b>{html.escape(k['il'])}</b> — yasak bitti: {_t(k['bitis'])}{neden}{_sayfa()}"


def mesaj_guncel(k, st) -> str:
    teyit = " Valilik teyit etti." if st in ("aktif", "yaklasan") and k["dogrulandi"] else ""
    return (
        f"🟠 <b>{html.escape(k['il'])}</b> — yasak güncellendi.{teyit}\n"
        f"Başlangıç: {_t(k['baslangic'])}\nBitiş: {_bitis(k)}{_kaynak(k)}{_sayfa()}"
    )


def telegram_gonderici():
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return lambda m: True

    def gonder(m: str) -> bool:
        try:
            r = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat, "text": m, "parse_mode": "HTML", "disable_web_page_preview": True},
                timeout=15,
            )
            return r.ok
        except Exception:  # noqa: BLE001
            return False

    return gonder


def bildirimleri_gonder(kayitlar: list[dict], simdi: datetime, gonder) -> bool:
    degisti = False
    for k in kayitlar:
        b = k.setdefault("bildirim", {})
        st = durum(k, simdi)
        if not b.get("yeni"):
            if st == "bitti":  # daha önce hiç duyurulmamış ve çoktan bitmiş: sessizce arşive
                b.update(yeni=True, bitti=True, surum=k["surum"])
                degisti = True
            elif gonder(mesaj_yeni(k, st)):
                b.update(yeni=True, surum=k["surum"])
                degisti = True
        elif st == "bitti":
            if not b.get("bitti") and gonder(mesaj_bitti(k)):
                b["bitti"] = True
                degisti = True
        elif k["surum"] > b.get("surum", 0) and gonder(mesaj_guncel(k, st)):
            b["surum"] = k["surum"]
            degisti = True
    return degisti


def _gunler(gunler: list[str]) -> str:
    from datetime import date

    return ", ".join(f"{date.fromisoformat(g).day} {AYLAR_KISA[date.fromisoformat(g).month - 1]}" for g in gunler)


def tatil_bildirimleri(tatiller: list[dict], simdi: datetime, gonder) -> None:
    """Bugün ya da ileride olan tatil için bir kez, günler değişirse bir kez daha haber verir."""
    bugun = simdi.date().isoformat()
    for k in tatiller:
        b = k.setdefault("bildirim", {})
        if max(k["gunler"]) < bugun:
            b.setdefault("surum", k["surum"])
            continue
        if b.get("surum") == k["surum"]:
            continue
        teyit = "" if k["dogrulandi"] else " (haberlere göre)"
        m = (f"❄️ <b>{html.escape(k['il'])}</b> — kar tatili{teyit}: {_gunler(k['gunler'])}\n"
             f"Kapsam: {html.escape(k['kapsam'])}{_kaynak(k)}{_sayfa()}")
        if gonder(m):
            b["surum"] = k["surum"]
