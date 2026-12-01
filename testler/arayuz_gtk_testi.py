"""GTK arayüzünü (Linux) açar ve Tk testindeki gibi model bilgisini, sahte bir işi ve Durdur'u dener.

    /usr/bin/python3 testler/arayuz_gtk_testi.py          (ekransız: xvfb-run -a …)
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
GECICI = Path(tempfile.mkdtemp(prefix="abl-gtk-"))
os.environ["XDG_CONFIG_HOME"] = str(GECICI)
sys.path.insert(0, str(KOK))

import abliterasyon_arayuz as gtk_arayuz  # noqa: E402
import ortak  # noqa: E402
from gi.repository import GLib  # noqa: E402


def bekle(kosul, sure, ne):
    """Gerçek uygulamadaki gibi ana döngüyü çalıştırır (elle iteration() boşta işleri aç bırakabiliyor)."""
    dongu, t = GLib.MainLoop(), time.time()

    def kontrol():
        if kosul() or time.time() - t > sure:
            dongu.quit()
            return False
        return True
    GLib.timeout_add(50, kontrol)
    dongu.run()
    if not kosul():
        raise AssertionError(f"zaman aşımı: {ne}")


def main():
    app = gtk_arayuz.Uygulama()
    app.register(None)
    pen = gtk_arayuz.Pencere(app)
    pen.present()

    model = GECICI / "Sahte-Model-7B"
    model.mkdir()
    (model / "config.json").write_text(json.dumps({"model_type": "llama", "num_hidden_layers": 32,
                                                   "hidden_size": 4096}), encoding="utf-8")
    (model / "model.safetensors").write_bytes(b"0" * 2000)
    pen.model.set_text(str(model))
    pen._bilgi_guncelle()
    metin = pen.model_bilgi.get_subtitle()
    assert "32 katman" in metin and "yoğun" in metin, metin
    assert pen.ad.get_text() == "sahte-model-7b", pen.ad.get_text()
    print("✓ model bilgisi")

    betik = ("print('=' * 70)\nprint('1a. Deneme aşaması')\nprint('=' * 70)\n"
             "import time\nfor i in range(3):\n    print(f'\\r   x: {i + 1}/3', end='', flush=True); time.sleep(0.1)\n"
             "print()\n")
    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-u", "-c", betik]], ["deneme"], dict(os.environ), "sahte")
    pen.cikti.set_text(str(GECICI / "cikti"))
    pen._baslat(str(model), "sahte", GECICI / "cikti")
    bekle(lambda: pen.is_ is None, 60, "sahte iş bitmedi")
    gunluk = pen.buf.get_text(pen.buf.get_start_iter(), pen.buf.get_end_iter(), False)
    assert pen.durum.get_text().startswith("✅"), pen.durum.get_text()
    assert "x: 3/3" in gunluk and "x: 1/3" not in gunluk, gunluk
    print("✓ iş, günlük ve durum")

    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-u", "-c", "import time; print('== uzun', flush=True); "
                                        "time.sleep(120)"]], ["x"], dict(os.environ), "sahte")
    pen._baslat(str(model), "sahte", GECICI / "cikti")
    bekle(lambda: "uzun" in pen.durum.get_text(), 30, "uzun iş başlamadı")
    pen.is_.durdur()
    bekle(lambda: pen.is_ is None, 60, "durdurulamadı")
    assert pen.durum.get_text().startswith("⏹"), pen.durum.get_text()
    print("✓ durdur")
    pen.destroy()
    print("GTK ARAYÜZ TESTİ TAMAM")


if __name__ == "__main__":
    main()
