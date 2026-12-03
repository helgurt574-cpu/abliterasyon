"""Arayüz dili: Türkçe (asıl metinler kodda) ve Kurmancî (ceviri/ku.json).

Kullanım:  from dil import _t   ·   _t("Başlat")   ·   _t("Boş bellek: {0} GB").format(x)
Anahtar Türkçe metnin kendisidir; çevirisi yoksa Türkçe görünür. Dil ayar dosyasından ("dil") program açılırken
okunur; değişince program yeniden açılır (metinlerin bir kısmı modül yüklenirken hazırlanıyor).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

DILLER = [("tr", "Türkçe"), ("ku", "Kurmancî")]
KLASOR = Path(__file__).resolve().parent / "ceviri"

if os.name == "nt":
    AYAR = Path(os.environ.get("APPDATA", Path.home())) / "abliterasyon_lab.json"
else:
    AYAR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "abliterasyon_lab.json"

_dil = "tr"
_ceviri: dict[str, str] = {}


def ayardaki_dil() -> str:
    try:
        d = json.loads(AYAR.read_text(encoding="utf-8")).get("dil", "tr")
    except (OSError, ValueError, AttributeError):
        d = "tr"
    return d if d in dict(DILLER) else "tr"


def kur(dil: str | None = None):
    """Dili seç (None: ayar dosyasındaki). Çeviri dosyası yoksa ya da bozuksa Türkçe kalır."""
    global _dil, _ceviri
    _dil = dil if dil in dict(DILLER) else ayardaki_dil()
    _ceviri = {}
    if _dil != "tr":
        try:
            _ceviri = json.loads((KLASOR / f"{_dil}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _ceviri = {}


def dil() -> str:
    return _dil


def _t(metin: str) -> str:
    return _ceviri.get(metin) or metin


def kilavuz_dosyasi() -> Path:
    """Seçili dildeki kılavuz (KILAVUZ.md ya da KILAVUZ.ku.md); yoksa Türkçesi."""
    kok = Path(__file__).resolve().parent
    yol = kok / ("KILAVUZ.md" if _dil == "tr" else f"KILAVUZ.{_dil}.md")
    return yol if yol.exists() else kok / "KILAVUZ.md"


kur()
