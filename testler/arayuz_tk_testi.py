"""Tk arayüzünü gerçekten açar: model bilgisi, sahte bir işin günlüğü/durumu ve Durdur'un alt süreçleri kapatması.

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


def main():
    app = arayuz_tk.Uygulama()
    app.update()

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
    assert "28 katman" in metin and "8 uzmanlı MoE" in metin and "Düşünen" in metin, metin
    assert app.v_ad.get() == "sahte-model-7b", app.v_ad.get()
    assert "Boş bellek" in app.l_kaynak.cget("text")
    app.v_model.set("Qwen/Qwen3-0.6B")
    app._bilgi_guncelle()
    assert "indirilecek" in app.l_bilgi.cget("text"), app.l_bilgi.cget("text")
    print("✓ model bilgisi")

    # 2. sahte iş: başlık satırı durumu değiştirir, \r ilerleme satırı üstüne yazar, çıkış 0 → Bitti
    cikti = GECICI / "cikti"
    betik = ("import time\nprint('=' * 70)\nprint('1a. Deneme aşaması')\nprint('=' * 70, flush=True)\n"
             "for i in range(5):\n    print(f'\\r   x: {i + 1}/5', end='', flush=True); time.sleep(0.1)\n"
             "print()\nprint('Türkçe: çğıöşü █')\n")
    asil = ortak.komutlar
    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-u", "-c", betik]], ["deneme"],
                                      dict(os.environ, PYTHONIOENCODING="utf-8"), "sahte")
    app._baslat(str(model), "sahte", cikti, 0, 0.2)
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
    app._baslat(str(model), "sahte", cikti, 0, 0.2)
    bekle(app, lambda: app.is_ is None, 60, "hatalı iş bitmedi")
    assert app.l_durum.cget("text").startswith("❌"), app.l_durum.cget("text")
    print("✓ hata durumu")

    # 4. Durdur: torun süreç (llama-server yerine) dahil hepsi kapanmalı
    pid_dosya = GECICI / "torun.pid"
    uzun = ("import subprocess, sys, time\n"
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            f"open(r'{pid_dosya}', 'w').write(str(p.pid))\n"
            "print('== uzun iş', flush=True)\ntime.sleep(120)\n")
    ortak.komutlar = lambda *a, **k: ([[sys.executable, "-u", "-c", uzun]], ["x"], dict(os.environ), "sahte")
    app._baslat(str(model), "sahte", cikti, 0, 0.2)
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
