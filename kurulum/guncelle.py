#!/usr/bin/env python3
"""Abliteration Lab'ı GitHub'daki en yeni sürüme günceller. Doğrudan değil, şunlarla çalıştırılır:

    macOS:    Guncelle.command'a çift tıklayın       Windows:  Guncelle.bat'a çift tıklayın
    Linux:    .venv/bin/python kurulum/guncelle.py

Yalnız programın kendi dosyaları değişir. Kurulu parçalar (.venv, .venv-gguf, llama.cpp) ve sonuçlar (sonuclar/:
indirilen modeller, raporlar, GGUF'lar) olduğu gibi kalır; yeniden kurulum gerekmez.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
DEPO = "helgurt574-cpu/abliteration-lab"
URL = os.environ.get("ABL_GUNCELLE_URL", f"https://github.com/{DEPO}/archive/refs/heads/main.zip")
KORU = {".venv", ".venv-gguf", "llama.cpp", "sonuclar", ".git", "__pycache__"}   # dokunulmayan klasörler


def kopyala(kaynak: Path, kok: Path) -> int:
    """ZIP'ten açılan klasördeki program dosyalarını kök klasöre yazar; değişen dosya sayısını döndürür."""
    degisen = 0
    for f in sorted(kaynak.rglob("*")):
        rel = f.relative_to(kaynak)
        if rel.parts[0] in KORU or not f.is_file():
            continue
        hedef = kok / rel
        if hedef.exists() and hedef.read_bytes() == f.read_bytes():
            continue
        hedef.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, hedef)
        if f.suffix in (".sh", ".command", ".py"):                 # çalıştırılabilir kalsın (macOS / Linux)
            try:
                hedef.chmod(hedef.stat().st_mode | 0o111)
            except OSError:
                pass
        print(f"   ✓ {rel.as_posix()}")
        degisen += 1
    return degisen


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    print(f"Abliteration Lab güncelleniyor · {KOK}")
    if (KOK / ".git").exists():
        print("Bu klasör bir git deposu: güncellemek için  git pull  kullanın.")
        return 0
    with tempfile.TemporaryDirectory(prefix="abl-guncelle-") as g:
        g = Path(g)
        arsiv = g / "main.zip"
        print(f"   ↓ {URL}")
        for deneme in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(
                        URL, headers={"User-Agent": "abliterasyon-guncelle"}), timeout=120) as r, open(arsiv, "wb") as f:
                    shutil.copyfileobj(r, f)
                break
            except OSError as e:
                if deneme == 2:
                    print(f"!! İndirilemedi: {e}\n   İnternet bağlantısını kontrol edin.")
                    return 1
                time.sleep(3)
        with zipfile.ZipFile(arsiv) as z:
            z.extractall(g / "acik")
        kaynak = next((g / "acik").iterdir())
        degisen = kopyala(kaynak, KOK)
    print(f"\n✓ Güncel. {degisen} dosya yenilendi." if degisen else "\n✓ Zaten en yeni sürüm.")
    if degisen:
        # kısayollar yeni sürümün adıyla yenilensin (kurulumda kısayol konmadıysa dokunulmaz)
        import subprocess
        subprocess.run([sys.executable, str(KOK / "kurulum/kur.py"), "--yalniz-kisayol"])
        print("Program açıksa kapatıp yeniden açın.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
