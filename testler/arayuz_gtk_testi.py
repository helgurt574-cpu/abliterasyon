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
from gi.repository import Gio, GLib  # noqa: E402


class SahteSohbet:
    """Sohbet sunucusu yerine: llama-server açmadan düğmelerin davranışını sınar."""
    def __init__(self):
        self.p, self.gguf, self.adres, self.hazir, self.cagri = None, None, None, False, []

    def calisiyor(self):
        return self.gguf is not None

    def baslat(self, gguf, ad, cihaz, log, hazir, hata, zamanla):
        self.cagri.append((Path(gguf), ad))
        self.gguf, self.adres, self.hazir = Path(gguf), "http://127.0.0.1:1", True

    def durdur(self):
        self.gguf = None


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


def dongu(sure):
    """Ana döngüyü bir süre çalıştırır (pencere açılsın, sinyaller işlensin)."""
    t = time.time()
    bekle(lambda: time.time() - t > sure, sure + 5, "döngü")


def cocuklar_(w):
    c = w.get_first_child()
    while c is not None:
        yield c
        c = c.get_next_sibling()


def main():
    app = gtk_arayuz.Uygulama()
    app.set_flags(app.get_flags() | Gio.ApplicationFlags.NON_UNIQUE)   # program açıkken de ayrı çalışsın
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
    assert "Düşünmeyen" in pen.model_turu.get_title(), pen.model_turu.get_title()
    assert pen.ad.get_text() == "sahte-model-7b", pen.ad.get_text()
    (model / "tokenizer_config.json").write_text(json.dumps({"chat_template": "{{ messages[0].content }}{% if add_generation_prompt %}A:<think>\n{% endif %}"}),
                                                 encoding="utf-8")
    pen._bilgi_guncelle()
    assert "Düşünen" in pen.model_turu.get_title(), pen.model_turu.get_title()
    print("✓ model bilgisi ve türü")

    model2 = GECICI / "Baska-Model-4B"                     # kısa ad modelle birlikte değişmeli
    model2.mkdir()
    for f in model.iterdir():
        (model2 / f.name).write_bytes(f.read_bytes())
    pen.model.set_text(str(model2))
    pen._bilgi_guncelle()
    assert pen.ad.get_text() == "baska-model-4b", pen.ad.get_text()
    pen.model.set_text(str(model))
    pen._bilgi_guncelle()

    pen.uyg_gguf.set_active(False)
    pen.cikti.set_text(str(GECICI / "cikti"))
    pen.ad.set_text("sahte")
    yollar_ = ortak.gguf_yollari(GECICI / "cikti/gguf", "sahte", "Q8_0")
    yollar_["abl"].parent.mkdir(parents=True)
    yollar_["abl"].write_bytes(b"0" * 1000)
    pen._gguf_guncelle()
    satir, klasor, sohbet = pen.gguf_satir["abl"]
    assert str(yollar_["abl"]) in satir.get_subtitle() and klasor.get_sensitive() and sohbet.get_sensitive()
    satir, klasor, sohbet = pen.gguf_satir["orijinal"]
    assert "Henüz yok" in satir.get_subtitle() and not sohbet.get_sensitive(), satir.get_subtitle()
    # başka bir GGUF dosyası: seç → sohbet açılır, düğme "Sohbeti kapat" olur, tekrar basınca kapanır
    gercek, pen.sohbet = pen.sohbet, SahteSohbet()
    calisan, ortak.calisan_model_var = ortak.calisan_model_var, lambda: False   # bu makinede açık model olsa da
    baska = GECICI / "baska-model-Q8_0.gguf"
    baska.write_bytes(b"0" * 10)
    pen._gguf_dosyasi_ac(str(baska))
    dsatir, dsec = pen.dosya_satir
    assert pen.sohbet.cagri == [(baska, "baska-model-Q8_0")], pen.sohbet.cagri
    assert dsec.get_label() == "⏹ Sohbeti kapat" and str(baska) in dsatir.get_subtitle(), dsatir.get_subtitle()
    pen._gguf_dosyasi_dugmesi()
    assert not pen.sohbet.calisiyor() and dsec.get_label() == "📂 Dosya seç…"
    pen.sohbet = gercek
    ortak.calisan_model_var = calisan
    print("✓ başka bir GGUF dosyasıyla sohbet")
    # tema: seçim kaydedilir ve Adwaita renk şemasına uygulanır
    from gi.repository import Adw
    for i, (tema, sema) in enumerate(((("sistem", Adw.ColorScheme.DEFAULT), ("acik", Adw.ColorScheme.FORCE_LIGHT),
                                       ("koyu", Adw.ColorScheme.FORCE_DARK)))):
        pen.tema.set_selected(i)
        assert ortak.tema_ayari() == tema and Adw.StyleManager.get_default().get_color_scheme() == sema, tema
    pen.tema.set_selected(0)
    assert pen.get_title() == ortak.UYGULAMA_ADI
    print("✓ tema")
    # dil: seçim kaydedilir; yeniden açma sorulur (burada açılmaz), geri dönünce ayar da geri döner
    pen.dil.set_selected(1)
    assert ortak.ayar_oku().get("dil") == "ku", ortak.ayar_oku()
    pen.dil.set_selected(0)
    assert ortak.ayar_oku().get("dil") == "tr"
    print("✓ dil seçimi")
    pen.kapsam.set_selected(2)                               # kurulum testi: GGUF adları -duman ile
    assert "sahte-duman-abl" in pen.gguf_satir["abl"][0].get_subtitle()
    pen.kapsam.set_selected(0)
    assert not pen.ad_durum.get_visible()
    (GECICI / "cikti/sahte").mkdir(parents=True)
    (GECICI / "cikti/sahte/rapor.md").write_text("x", encoding="utf-8")
    pen._gguf_guncelle()
    assert pen.ad_durum.get_visible() and pen.rapor_ac.get_sensitive()
    # kılavuz düğmesi: HTML üretilir ve açılır (açma komutu test sırasında taklit edilir)
    acilan = []
    eski_ac = ortak.dosya_ac
    ortak.dosya_ac = lambda y: acilan.append(Path(y)) or True
    try:
        pen.kilavuz.emit("clicked")
    finally:
        ortak.dosya_ac = eski_ac
    assert acilan and acilan[0].suffix == ".html" and "<table>" in acilan[0].read_text(encoding="utf-8"), acilan
    print("✓ GGUF satırları ve önceki sonuç uyarısı")

    # başka katman dene: tarama tablosundan bir aday seçilir, yeni adla "model" aşaması başlar
    pen.ad_elle = True                                       # döngü çalışınca ad modelden yeniden gelmesin
    assert not pen.aday_dugme.get_sensitive()
    (GECICI / "cikti/sahte/hf_model").mkdir(parents=True)
    (GECICI / "cikti/sahte/hf_model/abliteration.json").write_text(json.dumps({
        "katman": 5, "yon_yontemi": "dik", "orijinal_kaynak": None, "tarama": [
            {"katman": 5, "yon": "dik", "red": 3, "n": 8, "kl": 0.1},
            {"katman": 7, "yon": "standart", "red": 1, "n": 8, "kl": 0.6}]}), encoding="utf-8")
    pen._gguf_guncelle()
    assert pen.aday_dugme.get_sensitive()
    baslayan = []
    eski_baslat = pen._baslat
    pen._baslat = lambda *a: baslayan.append(a)
    try:
        pen.aday_dugme.emit("clicked")
        dongu(0.3)
        kutu = pen._aday_pen.get_content().get_content()
        cocuklar = list(cocuklar_(kutu))
        liste = cocuklar[2].get_child().get_child()          # ScrolledWindow → Viewport → ListBox
        ilk = liste.get_row_at_index(0)
        assert "Katman 7" in ilk.get_title() and "Standart" in ilk.get_title(), ilk.get_title()
        ilk.activate()
        dongu(0.1)
        assert "sahte-k7-standart" in cocuklar[4].get_text(), cocuklar[4].get_text()
        cikar = list(cocuklar_(cocuklar[5]))[1]
        assert cikar.get_sensitive()
        cikar.emit("clicked")
        dongu(0.1)
    finally:
        pen._baslat = eski_baslat
    assert baslayan and baslayan[0][1] == "sahte-k7-standart", baslayan
    assert baslayan[0][3] == {"asama": "model", "katman": 7, "yon": "standart", "onceki": "sahte"}, baslayan[0][3]
    assert pen.ad.get_text() == "sahte-k7-standart"
    pen.ad.set_text("sahte")
    print("✓ başka katman dene")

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
