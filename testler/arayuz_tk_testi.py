"""Tk arayüzünü gerçekten açar: model bilgisi ve türü, sahte bir işin günlüğü/durumu, GGUF satırları, önceki sonuç
uyarısı, Kılavuz, Başka katman dene ve Durdur'un alt süreçleri kapatması.

    python testler/arayuz_tk_testi.py          (Linux'ta ekransız: xvfb-run -a python testler/arayuz_tk_testi.py)
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
GECICI = Path(tempfile.mkdtemp(prefix="abl-arayuz-"))
os.environ["APPDATA"] = str(GECICI)              # ayar dosyası gerçek kullanıcınınkine yazılmasın
os.environ["XDG_CONFIG_HOME"] = str(GECICI)
sys.path.insert(0, str(KOK))

import arayuz_tk  # noqa: E402
import ortak  # noqa: E402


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


def bekle(app, kosul, sure, ne):
    t = time.time()
    while not kosul():
        if time.time() - t > sure:
            raise AssertionError(f"zaman aşımı: {ne}")
        app.update()
        time.sleep(0.05)


def yasiyor_mu(pid):
    if ortak.WINDOWS:
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # zombi (ebeveyni bekliyor) ölü sayılır. Linux: /proc; macOS'ta /proc yok: ps
    if Path("/proc").is_dir():
        try:
            return Path(f"/proc/{pid}/status").read_text().find("State:\tZ") < 0
        except OSError:
            return False
    durum = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(durum) and not durum.startswith("Z")


def tum_cocuklar(w):
    for c in w.winfo_children():
        yield c
        yield from tum_cocuklar(c)


def main():
    app = arayuz_tk.Uygulama()
    app.update()

    # 0. pencere düzeni: sol sütun (model kutusu, Başlat) görünür ve yeterince geniş olmalı
    girisler = [w for w in tum_cocuklar(app) if isinstance(w, arayuz_tk.ttk.Entry)
                and str(w.cget("textvariable")) == str(app.v_model)]
    assert girisler, "model kutusu yok"
    kutu = girisler[0]
    assert kutu.winfo_viewable() and kutu.winfo_width() > 200, (kutu.winfo_viewable(), kutu.winfo_width())
    assert app.b_baslat.winfo_viewable() and app.b_baslat.winfo_width() > 80, app.b_baslat.winfo_width()
    assert app.sol_kaydirma.winfo_width() >= arayuz_tk.GENISLIK, app.sol_kaydirma.winfo_width()
    print(f"✓ pencere düzeni (sol sütun {app.sol_kaydirma.winfo_width()} px, model kutusu {kutu.winfo_width()} px)")

    # 1. model bilgisi
    model = GECICI / "Sahte-Model-7B"
    model.mkdir()
    (model / "config.json").write_text(json.dumps({"model_type": "qwen3", "num_hidden_layers": 28,
                                                   "hidden_size": 1024, "num_experts": 8}), encoding="utf-8")
    (model / "model.safetensors").write_bytes(b"0" * 2000)
    (model / "chat_template.jinja").write_text("<think>", encoding="utf-8")
    app.v_model.set(str(model))
    app._bilgi_guncelle()
    metin = app.l_bilgi.cget("text")
    assert "28 katman" in metin and "8 uzmanlı MoE" in metin, metin
    assert app.l_tur.cget("text").startswith("Düşünen"), app.l_tur.cget("text")
    assert app.v_ad.get() == "sahte-model-7b", app.v_ad.get()
    assert "Boş bellek" in app.l_kaynak.cget("text")
    app.v_model.set("Qwen/Qwen3-0.6B")
    app._bilgi_guncelle()
    assert app.v_ad.get() == "qwen3-0.6b", app.v_ad.get()          # kısa ad modelle birlikte değişir
    bekle(app, lambda: "ndirilecek" in app.l_bilgi.cget("text"), 60, "Hugging Face bilgisi gelmedi")
    print("  ", app.l_tur.cget("text"), "·", app.l_bilgi.cget("text").splitlines()[0])
    app.v_model.set(str(model))
    app._bilgi_guncelle()
    print("✓ model bilgisi")

    # 2. sahte iş: başlık satırı durumu değiştirir, \r ilerleme satırı üstüne yazar, çıkış 0 → Bitti
    cikti = GECICI / "cikti"
    betik = ("import time\nprint('=' * 70)\nprint('1a. Deneme aşaması')\nprint('=' * 70, flush=True)\n"
             "for i in range(5):\n    print(f'\\r   x: {i + 1}/5', end='', flush=True); time.sleep(0.1)\n"
             "print()\nprint('Türkçe: çğıöşü █')\n")
    asil = ortak.komutlar
    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-u", "-c", betik]], ["deneme"],
                                      dict(os.environ, PYTHONIOENCODING="utf-8"), "sahte")
    app._baslat(str(model), "sahte", cikti)
    bekle(app, lambda: app.is_ is None, 60, "sahte iş bitmedi")
    durum, gunluk = app.l_durum.cget("text"), app.t_log.get("1.0", "end")
    assert durum.startswith("✅"), durum
    assert "x: 5/5" in gunluk and "x: 1/5" not in gunluk, gunluk
    assert "Türkçe: çğıöşü █" in gunluk, gunluk
    assert "1a. Deneme aşaması" in (cikti / "sahte" / "arayuz.log").read_text(encoding="utf-8")
    print("✓ iş, günlük ve durum")

    # 3. hata: çıkış kodu 3 → Hata ile bitti
    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-c", "import sys; print('!! bozuk'); sys.exit(3)"]],
                                      ["x"], dict(os.environ), "sahte")
    app._baslat(str(model), "sahte", cikti)
    bekle(app, lambda: app.is_ is None, 60, "hatalı iş bitmedi")
    assert app.l_durum.cget("text").startswith("❌"), app.l_durum.cget("text")
    print("✓ hata durumu")

    # 4. GGUF satırları, önceki sonuç uyarısı, Kılavuz, Başka katman dene
    app.v_cikti.set(str(cikti))
    app.v_uyg.set(False)
    app.ad_elle = True
    app.v_ad.set("sahte")
    yollar_ = ortak.gguf_yollari(cikti / "gguf", "sahte", "Q8_0")
    yollar_["abl"].parent.mkdir(parents=True, exist_ok=True)
    yollar_["abl"].write_bytes(b"0" * 1000)
    app._gguf_guncelle()
    durum, v_yol, klasor, sohbet = app.gguf_satir["abl"]
    assert v_yol.get() == str(yollar_["abl"]) and "GB" in durum.cget("text"), (v_yol.get(), durum.cget("text"))
    assert str(klasor["state"]) == "normal" and str(sohbet["state"]) == "normal"
    durum, v_yol, klasor, sohbet = app.gguf_satir["orijinal"]
    assert "Henüz yok" in durum.cget("text") and str(sohbet["state"]) == "disabled", durum.cget("text")
    # başka bir GGUF dosyası: seç → sohbet açılır, düğme "Sohbeti kapat" olur, tekrar basınca kapanır
    gercek, app.sohbet = app.sohbet, SahteSohbet()
    calisan, ortak.calisan_model_var = ortak.calisan_model_var, lambda: False   # bu makinede açık model olsa da
    baska = cikti / "baska-model-Q8_0.gguf"
    baska.write_bytes(b"0" * 10)
    app._gguf_dosyasi_ac(str(baska))
    assert app.sohbet.cagri == [(baska, "baska-model-Q8_0")], app.sohbet.cagri
    assert app.b_dosya.cget("text") == "Sohbeti kapat" and str(baska) in app.l_dosya.cget("text")
    app._gguf_dosyasi_dugmesi()
    assert not app.sohbet.calisiyor() and app.b_dosya.cget("text") == "Dosya seç…"
    app.sohbet = gercek
    ortak.calisan_model_var = calisan
    print("✓ başka bir GGUF dosyasıyla sohbet")
    # tema: koyu / açık / sistem; seçim kaydedilir, günlük alanı da renk değiştirir
    for tema in ("koyu", "acik", "sistem", "koyu"):
        app.c_tema.set(dict(ortak.TEMALAR)[tema])
        app.c_tema.event_generate("<<ComboboxSelected>>")
        app.update()
        assert ortak.tema_ayari() == tema, (tema, ortak.ayar_oku())
    assert app.t_log.cget("background") == arayuz_tk.KOYU["metin_zemin"], app.t_log.cget("background")
    assert app.stil.lookup("TLabel", "foreground") == arayuz_tk.KOYU["yazi"]
    app._tema_sec("acik")
    assert app.t_log.cget("background") == arayuz_tk.ACIK["metin_zemin"]
    print("✓ tema")
    app._dil_sec("ku", sor=False)
    assert ortak.ayar_oku().get("dil") == "ku", ortak.ayar_oku()
    app._dil_sec("tr", sor=False)
    assert ortak.ayar_oku().get("dil") == "tr"
    print("✓ dil seçimi")
    app.v_kapsam.set("Kurulum testi")
    app.update()
    assert "sahte-duman-abl" in app.gguf_satir["abl"][1].get(), app.gguf_satir["abl"][1].get()
    app.v_kapsam.set("Tam ölçüm")
    app.update()
    assert not app.l_ad_durum.winfo_manager()                      # arayuz.log var ama biten aşama yok
    (cikti / "sahte/rapor.md").write_text("x", encoding="utf-8")
    app._gguf_guncelle()
    assert app.l_ad_durum.winfo_manager() and str(app.b_rapor["state"]) == "normal"

    acilan, eski_ac = [], ortak.dosya_ac
    ortak.dosya_ac = lambda y: acilan.append(Path(y)) or True
    try:
        app.b_kilavuz.invoke()
    finally:
        ortak.dosya_ac = eski_ac
    assert acilan and acilan[0].suffix == ".html" and "<table>" in acilan[0].read_text(encoding="utf-8"), acilan

    assert str(app.b_aday["state"]) == "disabled"
    (cikti / "sahte/hf_model").mkdir(parents=True)
    (cikti / "sahte/hf_model/abliteration.json").write_text(json.dumps({
        "katman": 5, "yon_yontemi": "dik", "tarama": [
            {"katman": 5, "yon": "dik", "red": 3, "n": 8, "kl": 0.1},
            {"katman": 7, "yon": "standart", "red": 1, "n": 8, "kl": 0.6, "red2": 2}]}), encoding="utf-8")
    app._gguf_guncelle()
    assert str(app.b_aday["state"]) == "normal"
    baslayan, asil_baslat = [], app._baslat
    app._baslat = lambda *a: baslayan.append(a)
    try:
        app.b_aday.invoke()
        app.update()
        agac = next(w for w in tum_cocuklar(app.aday_pen) if isinstance(w, arayuz_tk.ttk.Treeview))
        ilk = agac.item("0", "values")
        assert str(ilk[0]) == "7" and ilk[1] == "Standart" and "yeniden sınamada 2/24" in ilk[2], ilk
        assert "şu anki" in agac.item("1", "values")[4], agac.item("1", "values")
        agac.selection_set("0")
        app.update()
        cikar = next(w for w in tum_cocuklar(app.aday_pen) if isinstance(w, arayuz_tk.ttk.Button)
                     and str(w["text"]).startswith("Bu katmanla"))
        assert str(cikar["state"]) == "normal"
        cikar.invoke()
        app.update()
    finally:
        app._baslat = asil_baslat
    assert baslayan and baslayan[0][1] == "sahte-k7-standart", baslayan
    assert baslayan[0][3] == {"asama": "model", "katman": 7, "yon": "standart", "onceki": "sahte"}, baslayan[0][3]
    assert app.v_ad.get() == "sahte-k7-standart"
    app.v_ad.set("sahte")
    print("✓ GGUF satırları, önceki sonuç uyarısı, Kılavuz, Başka katman dene")

    # 5. Durdur: torun süreç (llama-server yerine) dahil hepsi kapanmalı
    pid_dosya = GECICI / "torun.pid"
    uzun = ("import subprocess, sys, time\n"
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            f"open(r'{pid_dosya}', 'w').write(str(p.pid))\n"
            "print('== uzun iş', flush=True)\ntime.sleep(120)\n")
    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-u", "-c", uzun]], ["x"], dict(os.environ), "sahte")
    app._baslat(str(model), "sahte", cikti)
    bekle(app, lambda: "uzun iş" in app.l_durum.cget("text") and pid_dosya.exists(), 60, "uzun iş başlamadı")
    torun = int(pid_dosya.read_text())
    assert yasiyor_mu(torun)
    app.is_.durdur()
    bekle(app, lambda: app.is_ is None, 60, "durdurulamadı")
    assert app.l_durum.cget("text").startswith("⏹"), app.l_durum.cget("text")
    bekle(app, lambda: not yasiyor_mu(torun), 30, f"torun süreç ({torun}) hâlâ çalışıyor")
    print("✓ durdur (alt süreçlerle birlikte)")

    ortak.komutlar = asil
    app.destroy()
    print("ARAYÜZ TESTİ TAMAM")


if __name__ == "__main__":
    main()
