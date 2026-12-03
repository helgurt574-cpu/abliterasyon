#!/usr/bin/env python3
"""Abliteration Lab kurulumu (Linux, Windows, macOS). Doğrudan değil, şunlarla çalıştırılır:

    Linux:    ./kurulum/kur_linux.sh            Windows:  Kur.bat'a çift tıklayın
    macOS:    Kur.command'a çift tıklayın (ya da: bash kurulum/kur_mac.sh)

Program klasörünün içine kurar, sisteme dokunmaz (yalnız masaüstü/başlat menüsü kısayolu):
    .venv/              ana Python ortamı: PyTorch (NVIDIA'da CUDA, Apple Silicon'da MPS, yoksa CPU) + transformers
    .venv-gguf/         GGUF dönüştürme ortamı (llama.cpp'nin istediği transformers 4.x)
    llama.cpp/bin/      llama-server, llama-quantize (hazır derlenmiş sürüm ya da kaynaktan derleme)
    llama.cpp/kaynak/   llama.cpp kaynak kodu (convert_hf_to_gguf.py ve gguf-py için)

Yeniden çalıştırmak güvenlidir: kurulu parçalar atlanır. Baştan kurmak için ilgili klasörü silin.

Seçenekler:
    --cpu                 NVIDIA GPU olsa da CPU sürümü kur
    --torch-index URL     PyTorch paket adresi (varsayılan: sürücünün CUDA sürümüne göre seçilir)
    --llama TÜR           otomatik | cuda | vulkan | metal | cpu | derle   (llama.cpp hangi sürümü)
    --llama-surum bNNNN   llama.cpp sürümü (varsayılan: en yeni)
    --kisayol-yok         masaüstü ve menü kısayolu koyma
    --test                kurulumdan sonra küçük bir modelle (Qwen3-0.6B) birkaç dakikalık deneme yap
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
APPLE_GPU = MAC and platform.machine().lower() == "arm64"      # Apple Silicon: PyTorch MPS, llama.cpp Metal
EXE = ".exe" if WINDOWS else ""
LLAMA = KOK / "llama.cpp"
DEPO = "ggml-org/llama.cpp"
TEST_MODELI = "Qwen/Qwen3-0.6B"
AD = "Abliteration Lab"             # kısayolların adı
ESKI_AD = "Abliterasyon Lab"       # önceki sürümlerin kısayol adı: varsa kaldırılır


def yaz(s=""):
    print(s, flush=True)


def baslik(s):
    yaz(f"\n=== {s}")


def dur(mesaj):
    yaz(f"\n!! {mesaj}")
    sys.exit(1)


def calistir(k, **kw):
    yaz("   $ " + (subprocess.list2cmdline(k) if WINDOWS else " ".join(map(str, k))))
    r = subprocess.run([str(x) for x in k], **kw)
    if r.returncode:
        dur(f"Komut başarısız (çıkış {r.returncode}). Hatayı yukarıda görebilirsiniz.")
    return r


def venv_py(kok: Path) -> Path:
    return kok / ("Scripts/python.exe" if WINDOWS else "bin/python")


# ------------------------------------------------------------------ indirme
def istek(url):
    baslik_ = {"User-Agent": "abliterasyon-kurulum", "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN") and "api.github.com" in url:      # GitHub Actions'ta istek sınırı için
        baslik_["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return urllib.request.Request(url, headers=baslik_)


def json_al(url):
    for deneme in range(4):
        try:
            with urllib.request.urlopen(istek(url), timeout=60) as r:
                return json.load(r)
        except OSError as e:
            if deneme == 3:
                dur(f"İndirilemedi: {url}\n   {e}\n   İnternet bağlantısını kontrol edin.")
            time.sleep(5 * (deneme + 1))


def indir(url, hedef: Path):
    yaz(f"   ↓ {url.rsplit('/', 1)[-1]}")
    for deneme in range(4):
        try:
            with urllib.request.urlopen(istek(url), timeout=120) as r, open(hedef, "wb") as f:
                toplam = int(r.headers.get("Content-Length") or 0)
                inen, son = 0, 0.0
                while parca := r.read(1 << 20):
                    f.write(parca)
                    inen += len(parca)
                    if toplam and time.time() - son > 2:
                        son = time.time()
                        print(f"\r     {inen / 1e6:.0f} / {toplam / 1e6:.0f} MB", end="", flush=True)
            if toplam:
                print(f"\r     {inen / 1e6:.0f} / {toplam / 1e6:.0f} MB")
            return hedef
        except OSError as e:
            if deneme == 3:
                dur(f"İndirilemedi: {url}\n   {e}")
            time.sleep(5 * (deneme + 1))


def ac(arsiv: Path, hedef: Path):
    hedef.mkdir(parents=True, exist_ok=True)
    if arsiv.name.endswith(".zip"):
        with zipfile.ZipFile(arsiv) as z:
            z.extractall(hedef)
    else:
        with tarfile.open(arsiv) as t:
            try:
                t.extractall(hedef, filter="data")
            except TypeError:                         # Python < 3.12
                t.extractall(hedef)


# ------------------------------------------------------------------ GPU
def nvidia():
    """(GPU adı, sürücünün desteklediği CUDA sürümü) ya da None."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return None
    try:
        r = subprocess.run([smi], capture_output=True, text=True, timeout=30)
        ad = subprocess.run([smi, "--query-gpu=name", "--format=csv,noheader"], capture_output=True, text=True,
                            timeout=30).stdout.strip().splitlines()
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"CUDA Version:\s*([\d.]+)", r.stdout)
    if r.returncode or not m:
        return None
    return (ad[0] if ad else "NVIDIA GPU"), tuple(int(x) for x in m.group(1).split(".")[:2])


def torch_index(a, gpu):
    if a.torch_index:
        return a.torch_index
    if MAC:                                            # macOS: PyPI'deki torch (Apple Silicon'da MPS dahil)
        return None
    if not gpu or a.cpu:
        return "https://download.pytorch.org/whl/cpu"
    cuda = gpu[1]
    for esik, ad in [((13, 0), "cu130"), ((12, 8), "cu128"), ((12, 6), "cu126")]:
        if cuda >= esik:
            return f"https://download.pytorch.org/whl/{ad}"
    yaz(f"   ⚠ NVIDIA sürücüsü eski (CUDA {cuda[0]}.{cuda[1]}); PyTorch CPU sürümü kurulacak. "
        "GPU için sürücüyü güncelleyip kurulumu yeniden çalıştırın.")
    return "https://download.pytorch.org/whl/cpu"


# ------------------------------------------------------------------ Python ortamları
def ortam_kur(kok: Path, ad: str):
    if venv_py(kok).exists():
        return False
    baslik(f"{ad}: Python ortamı oluşturuluyor ({kok.name})")
    r = subprocess.run([sys.executable, "-m", "venv", str(kok)])
    if r.returncode or not venv_py(kok).exists():
        shutil.rmtree(kok, ignore_errors=True)
        if MAC:
            dur("Python ortamı oluşturulamadı. python.org'dan Python 3.12 kurup yeniden deneyin.")
        if not WINDOWS:
            dur("Python ortamı oluşturulamadı. Ubuntu/Debian'da önce şunu çalıştırın:\n"
                "     sudo apt install python3-venv")
        dur("Python ortamı oluşturulamadı.")
    calistir([venv_py(kok), "-m", "pip", "install", "-q", "--upgrade", "pip"])
    return True


def ana_ortam(a, gpu):
    kok = KOK / ".venv"
    py = venv_py(kok)
    ortam_kur(kok, "Ana ortam")
    hazir = subprocess.run([py, "-c", "import torch, transformers, accelerate, pandas, requests"],
                           capture_output=True).returncode == 0
    if hazir:
        yaz("   ana ortam zaten kurulu")
    else:
        idx = torch_index(a, gpu)
        baslik(f"PyTorch kuruluyor ({idx.rsplit('/', 1)[-1] if idx else 'PyPI'}; birkaç dakika sürebilir)")
        calistir([py, "-m", "pip", "install", "torch"] + (["--index-url", idx] if idx else []))
        baslik("transformers ve diğer paketler kuruluyor")
        calistir([py, "-m", "pip", "install", "-r", KOK / "requirements.txt"])
    r = subprocess.run([py, "-c", "import torch; print(torch.__version__, torch.cuda.is_available(), "
                        "torch.backends.mps.is_available())"], capture_output=True, text=True)
    surum, cuda, mps = (r.stdout.split() + ["?", "False", "False"])[:3]
    if MAC:
        yaz(f"   PyTorch {surum} · Apple GPU (MPS) kullanılabilir: {'evet' if mps == 'True' else 'hayır'}")
        if APPLE_GPU and mps != "True" and not a.cpu:
            yaz("   ⚠ Apple Silicon var ama MPS kullanılamıyor (macOS 14 ya da daha yenisi gerekir). CPU kullanılacak.")
        return "mps" if mps == "True" and not a.cpu else "cpu"
    yaz(f"   PyTorch {surum} · CUDA kullanılabilir: {'evet' if cuda == 'True' else 'hayır'}")
    if gpu and not a.cpu and cuda != "True":
        yaz("   ⚠ GPU var ama PyTorch onu kullanamıyor. Sürücüyü güncelleyin ya da --torch-index ile doğru CUDA "
            "sürümünü verin; .venv klasörünü silip kurulumu yeniden çalıştırın.")
    return "cuda:0" if cuda == "True" else "cpu"


def gguf_ortami():
    kok = KOK / ".venv-gguf"
    py = venv_py(kok)
    ortam_kur(kok, "GGUF ortamı")
    if subprocess.run([py, "-c", "import torch, transformers, sentencepiece, numpy"], capture_output=True).returncode == 0:
        yaz("   GGUF ortamı zaten kurulu")
        return
    baslik("GGUF dönüştürme paketleri kuruluyor (llama.cpp'nin listesi)")
    istek_dosyasi = LLAMA / "kaynak/requirements/requirements-convert_hf_to_gguf.txt"
    calistir([py, "-m", "pip", "install", "-r", istek_dosyasi])


# ------------------------------------------------------------------ llama.cpp
def surumler(surum):
    """Denenecek llama.cpp sürümleri (yeniden eskiye). Derlemeler bNNNN etiketli ve "prerelease" işaretli
    yayımlanıyor; GitHub'ın "latest" bağlantısı onları göstermiyor, o yüzden liste taranır."""
    if surum not in ("", "latest"):
        return [json_al(f"https://api.github.com/repos/{DEPO}/releases/tags/{surum}")]
    liste = json_al(f"https://api.github.com/repos/{DEPO}/releases?per_page=15")
    return [r for r in liste if re.fullmatch(r"b\d+", r["tag_name"]) and r.get("assets")]


def varlik_sec(rel, desen):
    ad = [x for x in rel["assets"] if re.search(desen, x["name"])]
    return ad[0] if ad else None


def llama_secimi(rel, tur, gpu):
    """Bu sürümde istenen türün arşivleri (CUDA'da çalışma kitaplıkları dahil) ya da None."""
    os_ = "win" if WINDOWS else "macos" if MAC else "ubuntu"
    mimari = "arm64" if platform.machine().lower() in ("aarch64", "arm64") else "x64"
    uz = r"\.(zip|tar\.gz)$"
    if tur == "cuda":                                  # sürücünün çalıştırabildiği en yeni CUDA derlemesi
        adaylar = []
        for x in rel["assets"]:
            m = re.match(rf"llama-.*-bin-{os_}-cuda-([\d.]+)-{mimari}{uz}", x["name"])
            if m and gpu:
                v = tuple(int(y) for y in m.group(1).split(".")[:2])
                if v <= gpu[1]:
                    adaylar.append((v, x, m.group(1)))
        if not adaylar:
            return None
        _, x, metin = max(adaylar, key=lambda t: t[0])
        cudart = varlik_sec(rel, rf"^cudart-llama-(b\d+-)?bin-{os_}-cuda-{re.escape(metin)}-{mimari}{uz}")
        return [x] + ([cudart] if cudart else [])
    desen = {"cpu": rf"-bin-{os_}-{'cpu-' if WINDOWS else ''}{mimari}{uz}",
             "metal": rf"-bin-macos-{mimari}{uz}",          # macOS derlemesi: Apple Silicon'da Metal dahil
             "vulkan": rf"-bin-{os_}-vulkan-{mimari}{uz}"}[tur]
    x = varlik_sec(rel, desen)
    return [x] if x else None


def ikilileri_kopyala(kaynak: Path, hedef: Path):
    sunucu = next(kaynak.rglob(f"llama-server{EXE}"), None)
    if not sunucu:
        dur(f"İndirilen arşivde llama-server{EXE} yok. llama.cpp'nin dosya düzeni değişmiş olabilir.")
    hedef.mkdir(parents=True, exist_ok=True)
    for f in sunucu.parent.iterdir():
        if f.is_file():                               # bağlantılar (libx.so.1 → libx.so.1.0) kopya olarak gelir
            shutil.copy2(f, hedef / f.name)
            if not WINDOWS:
                os.chmod(hedef / f.name, 0o755)


def calisiyor_mu(bin_: Path) -> str | None:
    try:
        env = dict(os.environ)
        if not WINDOWS:                                # hazır derlemenin .so / .dylib dosyaları yanında
            env["LD_LIBRARY_PATH"] = str(bin_) + os.pathsep + env.get("LD_LIBRARY_PATH", "")
            if MAC:
                env["DYLD_LIBRARY_PATH"] = str(bin_) + os.pathsep + env.get("DYLD_LIBRARY_PATH", "")
        r = subprocess.run([bin_ / f"llama-server{EXE}", "--version"], capture_output=True, text=True, timeout=60,
                           env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    cikti = (r.stdout + r.stderr).strip()
    return cikti.splitlines()[-1] if r.returncode == 0 and cikti else None


def llama_derle(kaynak: Path, hedef: Path, cuda: bool):
    if not shutil.which("cmake"):
        dur("llama.cpp derlemek için cmake gerekli:\n     " +
            ("brew install cmake  (ve: xcode-select --install)" if MAC else "sudo apt install cmake build-essential"))
    baslik(f"llama.cpp derleniyor ({'CUDA' if cuda else 'CPU'}; 10-30 dakika sürebilir)")
    build = kaynak / "build"
    ayar = ["-DBUILD_SHARED_LIBS=OFF", "-DLLAMA_CURL=OFF", "-DCMAKE_BUILD_TYPE=Release", "-DLLAMA_BUILD_TESTS=OFF"]
    if cuda:
        ayar += ["-DGGML_CUDA=ON", "-DCMAKE_CUDA_ARCHITECTURES=native"]
    calistir(["cmake", "-S", kaynak, "-B", build, *ayar])
    calistir((["nice", "-n", "10"] if not WINDOWS and shutil.which("nice") else []) +
             ["cmake", "--build", build, "--config", "Release", "-j", str(os.cpu_count() or 4),
              "--target", "llama-server", "llama-quantize"])
    ikilileri_kopyala(build / "bin", hedef)


def kaynak_indir(etiket, kaynak: Path, gecici: Path):
    surum_dosyasi = kaynak / ".etiket"
    if (kaynak / "convert_hf_to_gguf.py").exists() and surum_dosyasi.exists() and \
            surum_dosyasi.read_text(encoding="utf-8").strip() == etiket:
        return
    baslik(f"llama.cpp kaynak kodu indiriliyor ({etiket})")
    arsiv = indir(f"https://github.com/{DEPO}/archive/refs/tags/{etiket}.tar.gz", gecici / "kaynak.tar.gz")
    ac(arsiv, gecici / "kaynak")
    ust = next((gecici / "kaynak").iterdir())
    if kaynak.exists():
        shutil.rmtree(kaynak)
    shutil.move(str(ust), str(kaynak))
    surum_dosyasi.write_text(etiket, encoding="utf-8")


def llama_kur(a, gpu):
    bin_, kaynak = LLAMA / "bin", LLAMA / "kaynak"
    if (bin_ / f"llama-server{EXE}").exists() and (bin_ / f"llama-quantize{EXE}").exists() and \
            (kaynak / "convert_hf_to_gguf.py").exists():
        surum = (LLAMA / "SURUM.txt").read_text(encoding="utf-8").strip() if (LLAMA / "SURUM.txt").exists() else "?"
        yaz(f"   llama.cpp zaten kurulu: {surum}")
        return
    baslik("llama.cpp sürümü bulunuyor")
    if a.llama != "otomatik":
        sira = [a.llama]
    elif MAC:                                          # hazır macOS derlemesi; olmazsa kaynaktan derlenir
        sira = ["metal"] + (["derle"] if shutil.which("cmake") else [])
    elif a.cpu or not gpu:
        sira = ["cpu"]
    else:                                              # çalışmazsa bir sonrakine geçilir
        sira = ["cuda"] + (["derle"] if not WINDOWS and shutil.which("nvcc") and shutil.which("cmake") else []) \
            + ["vulkan", "cpu"]
    liste = surumler(a.llama_surum)
    if not liste:
        dur("llama.cpp sürüm listesi alınamadı.")

    with tempfile.TemporaryDirectory(prefix="abl-llama-") as gecici:
        gecici = Path(gecici)
        for tur in sira:
            if tur == "derle":
                rel = liste[0]
                kaynak_indir(rel["tag_name"], kaynak, gecici)
                llama_derle(kaynak, bin_, cuda=bool(gpu) and not a.cpu and bool(shutil.which("nvcc")))
            else:
                rel, parcalar = next(((r, p) for r in liste if (p := llama_secimi(r, tur, gpu))), (None, None))
                if not parcalar:
                    yaz(f"   {tur}: bu sistem için hazır derleme yok")
                    continue
                kaynak_indir(rel["tag_name"], kaynak, gecici)
                baslik(f"llama.cpp {rel['tag_name']} ({tur}) indiriliyor")
                shutil.rmtree(bin_, ignore_errors=True)
                klasorler = []
                for x in parcalar:
                    k = gecici / re.sub(r"\.(zip|tar\.gz)$", "", x["name"])
                    ac(indir(x["browser_download_url"], gecici / x["name"]), k)
                    klasorler.append(k)
                ikilileri_kopyala(klasorler[0], bin_)
                for k in klasorler[1:]:                 # cudart: CUDA çalışma kitaplıkları
                    for f in k.rglob("*"):
                        if f.is_file() and (f.suffix == ".dll" or ".so" in f.name):
                            shutil.copy2(f, bin_ / f.name)
            surum = calisiyor_mu(bin_)
            if surum:
                (LLAMA / "SURUM.txt").write_text(f"{rel['tag_name']} · {tur}\n", encoding="utf-8")
                yaz(f"   llama-server çalışıyor: {surum}")
                return
            yaz(f"   ⚠ {tur} sürümü bu bilgisayarda çalışmadı.")
        if not WINDOWS and "derle" not in sira:
            yaz("   Hazır derlemeler çalışmadı; kaynaktan derlenecek.")
            kaynak_indir(liste[0]["tag_name"], kaynak, gecici)
            llama_derle(kaynak, bin_, cuda=bool(gpu) and not a.cpu and bool(shutil.which("nvcc")))
            if calisiyor_mu(bin_):
                (LLAMA / "SURUM.txt").write_text(f"{liste[0]['tag_name']} · derle\n", encoding="utf-8")
                return
    dur(f"llama.cpp kurulamadı ({bin_}). https://github.com/ggml-org/llama.cpp/releases adresine bakın.")


# ------------------------------------------------------------------ kısayollar
def kisayol_linux():
    gtk = subprocess.run(["/usr/bin/python3", "-c", "import gi; gi.require_version('Gtk', '4.0'); "
                          "gi.require_version('Adw', '1'); from gi.repository import Adw"],
                         capture_output=True).returncode == 0 if Path("/usr/bin/python3").exists() else False
    if gtk:
        komut = f'/usr/bin/python3 "{KOK / "abliterasyon_arayuz.py"}"'
        yaz("   arayüz: GTK (abliterasyon_arayuz.py)")
    else:
        komut = f'"{venv_py(KOK / ".venv")}" "{KOK / "arayuz_tk.py"}"'
        tk = subprocess.run([venv_py(KOK / ".venv"), "-c", "import tkinter"], capture_output=True).returncode == 0
        yaz("   arayüz: Tk (arayuz_tk.py)")
        if not tk:
            yaz("   ⚠ Tkinter eksik. Arayüzün açılması için:  sudo apt install python3-tk")
    girdi = f"""[Desktop Entry]
Type=Application
Name={AD}
Comment=Modelden reddetme yönünü sil, GGUF yap, ölç
Exec={komut}
Path={KOK}
Icon=lab.abliterasyon.Arayuz
Terminal=false
Categories=Development;Science;
StartupWMClass=lab.abliterasyon.Arayuz
"""
    # simge: dock ve menü .desktop'taki Icon= adıyla bulur
    simge = Path.home() / ".local/share/icons/hicolor/scalable/apps/lab.abliterasyon.Arayuz.svg"
    simge.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(KOK / "simge/lab.abliterasyon.Arayuz.svg", simge)
    subprocess.run(["gtk-update-icon-cache", "-q", "-t", str(Path.home() / ".local/share/icons/hicolor")],
                   capture_output=True)
    # dosya adı uygulama kimliğiyle aynı olmalı: GNOME dock'u açık pencereyi bu adla kısayola bağlar
    menu = Path.home() / ".local/share/applications/lab.abliterasyon.Arayuz.desktop"
    menu.parent.mkdir(parents=True, exist_ok=True)
    eski = menu.parent / "abliterasyon-lab.desktop"          # önceki sürümün adı
    if eski.exists() and str(KOK) in eski.read_text(encoding="utf-8", errors="ignore"):
        eski.unlink()
    menu.write_text(girdi, encoding="utf-8")
    menu.chmod(0o755)
    yaz(f"   menü: {menu}")
    try:
        masaustu = Path(subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True).stdout.strip())
    except OSError:
        masaustu = Path.home() / "Desktop"
    if masaustu.is_dir() and masaustu != Path.home():
        hedef = masaustu / "abliterasyon-lab.desktop"
        hedef.write_text(girdi, encoding="utf-8")
        hedef.chmod(0o755)
        subprocess.run(["gio", "set", str(hedef), "metadata::trusted", "true"], capture_output=True)
        yaz(f"   masaüstü: {hedef}")


def kisayol_mac():
    """~/Applications/Abliteration Lab.app (Launchpad ve Spotlight'ta çıkar) + masaüstüne bağlantı."""
    eski = Path.home() / f"Applications/{ESKI_AD}.app"      # önceki adla kurulmuş uygulama (bu klasörünkiyse)
    calistirici = eski / "Contents/MacOS/abliterasyon"
    if calistirici.exists() and str(KOK) in calistirici.read_text(encoding="utf-8", errors="ignore"):
        shutil.rmtree(eski, ignore_errors=True)
    if (Path.home() / f"Desktop/{ESKI_AD}.app").is_symlink():
        (Path.home() / f"Desktop/{ESKI_AD}.app").unlink()
    uyg = Path.home() / f"Applications/{AD}.app"
    icerik = uyg / "Contents"
    (icerik / "MacOS").mkdir(parents=True, exist_ok=True)
    (icerik / "Resources").mkdir(parents=True, exist_ok=True)
    py = venv_py(KOK / ".venv")
    calistirici = icerik / "MacOS/abliterasyon"
    calistirici.write_text(f'#!/bin/bash\ncd "{KOK}"\nexec "{py}" "{KOK / "arayuz_tk.py"}"\n', encoding="utf-8")
    calistirici.chmod(0o755)
    simge = _icns(icerik / "Resources")
    (icerik / "Info.plist").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>{AD}</string>
  <key>CFBundleDisplayName</key><string>{AD}</string>
  <key>CFBundleIdentifier</key><string>lab.abliterasyon.Arayuz</string>
  <key>CFBundleExecutable</key><string>abliterasyon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>1</string>
  {"<key>CFBundleIconFile</key><string>simge</string>" if simge else ""}
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
""", encoding="utf-8")
    yaz(f"   uygulama: {uyg}")
    masaustu = Path.home() / f"Desktop/{AD}.app"
    if (Path.home() / "Desktop").is_dir():
        if masaustu.is_symlink():                       # eski bağlantıyı yenile (gerçek bir klasöre dokunma)
            masaustu.unlink()
        if not masaustu.exists():
            masaustu.symlink_to(uyg)
            yaz(f"   masaüstü: {masaustu}")


def kisayol_var() -> bool:
    """Bu kurulumun bir kısayolu var mı (eski ya da yeni adla)? Güncellemede yalnız varsa yenilenir."""
    ev = Path.home()
    if WINDOWS:
        masa = Path(os.environ.get("USERPROFILE", ev)) / "Desktop"
        menu = Path(os.environ.get("APPDATA", ev)) / "Microsoft/Windows/Start Menu/Programs"
        return any((d / f"{a}.lnk").exists() for d in (masa, menu) for a in (AD, ESKI_AD))
    if MAC:
        return any((ev / f"Applications/{a}.app").exists() for a in (AD, ESKI_AD))
    return (ev / ".local/share/applications/lab.abliterasyon.Arayuz.desktop").exists()


def _icns(hedef: Path) -> bool:
    """Uygulamanın simgesi: depodaki hazır .icns kopyalanır."""
    kaynak = KOK / "simge/lab.abliterasyon.Arayuz.icns"
    if not kaynak.exists():
        return False
    shutil.copyfile(kaynak, hedef / "simge.icns")
    return True


def kisayol_windows():
    pyw = KOK / ".venv/Scripts/pythonw.exe"
    betik = KOK / "arayuz_tk.py"
    ps = ("$s = New-Object -ComObject WScript.Shell; "
          "foreach ($d in @([Environment]::GetFolderPath('Desktop'), "
          "(Join-Path ([Environment]::GetFolderPath('Programs')) '')) ) { "
          f"Remove-Item -LiteralPath (Join-Path $d '{ESKI_AD}.lnk') -ErrorAction SilentlyContinue; "
          f"$k = $s.CreateShortcut((Join-Path $d '{AD}.lnk')); "
          f"$k.TargetPath = '{pyw}'; $k.Arguments = '\"{betik}\"'; $k.WorkingDirectory = '{KOK}'; "
          f"$k.IconLocation = '{KOK / 'simge' / 'lab.abliterasyon.Arayuz.ico'},0'; "
          f"$k.Description = '{AD}'; $k.Save(); Write-Output $k.FullName }}")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, text=True)
    for satir in r.stdout.split("\n"):
        if satir.strip():
            yaz(f"   kısayol: {satir.strip()}")
    if r.returncode:
        yaz(f"   ⚠ Kısayol oluşturulamadı: {r.stderr.strip()[:300]}")


# ------------------------------------------------------------------ deneme
def deneme(cihaz):
    baslik(f"Kurulum testi: {TEST_MODELI} ile birkaç dakikalık deneme")
    py = venv_py(KOK / ".venv")
    model = KOK / "sonuclar/indirilen/qwen3-0.6b"
    if not (model / "config.json").exists():
        hf = py.parent / f"hf{EXE}"
        calistir([hf, "download", TEST_MODELI, "--local-dir", model, "--exclude", "*.gguf"])
    # deneme GGUF'ları program klasöründe kalsın (Spark'taki sohbet uygulamasının model listesine düşmesin)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", ABL_SONUCLAR=str(KOK / "sonuclar"),
               ABL_GGUF=str(KOK / "sonuclar/gguf"))
    calistir([py, "-u", KOK / "abliterasyon_tam.py", "--model", model, "--ad", "kurulum-testi", "--duman",
              "--cihaz", cihaz], env=env)
    rapor = KOK / "sonuclar/kurulum-testi-duman/rapor.md"
    if not rapor.exists():
        dur("Deneme bitti ama rapor oluşmadı.")
    yaz(f"   ✓ rapor: {rapor}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--torch-index", default="")
    ap.add_argument("--llama", default="otomatik", choices=["otomatik", "cuda", "vulkan", "metal", "cpu", "derle"])
    ap.add_argument("--llama-surum", default="latest")
    ap.add_argument("--kisayol-yok", action="store_true")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--yalniz-kisayol", action="store_true",
                    help="yalnız kısayolları yenile (güncellemeden sonra; kısayol hiç yoksa dokunmaz)")
    a = ap.parse_args()
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if a.yalniz_kisayol:
        if kisayol_var():
            baslik("Kısayol")
            kisayol_windows() if WINDOWS else kisayol_mac() if MAC else kisayol_linux()
        return

    yaz(f"{AD} kurulumu · {KOK}")
    yaz(f"Python {platform.python_version()} · {platform.system()} {platform.machine()}")
    if sys.version_info < (3, 10):
        dur("Python 3.10 ya da daha yenisi gerekli.")
    gpu = None if a.cpu or MAC else nvidia()
    if MAC:
        yaz("GPU: Apple Silicon (PyTorch MPS + llama.cpp Metal)" if APPLE_GPU and not a.cpu else
            "GPU: Intel Mac ya da --cpu → CPU (yalnız küçük modeller için uygun, yavaş)")
    else:
        yaz(f"GPU: {gpu[0]} (sürücü CUDA {gpu[1][0]}.{gpu[1][1]})" if gpu else
            "GPU: NVIDIA GPU yok ya da --cpu seçildi → CPU sürümü (yalnız küçük modeller için uygun, yavaş)")
    bos = shutil.disk_usage(KOK).free / 1e9
    yaz(f"Boş disk: {bos:.0f} GB (kurulum ~{8 if gpu else 4} GB; modeller için ayrıca yer gerekir)")
    if bos < 10:
        yaz("   ⚠ Disk yeri az.")

    cihaz = ana_ortam(a, gpu)
    llama_kur(a, gpu)
    gguf_ortami()
    if not a.kisayol_yok:
        baslik("Kısayol")
        kisayol_windows() if WINDOWS else kisayol_mac() if MAC else kisayol_linux()

    baslik("Kontrol")
    r = subprocess.run([venv_py(KOK / ".venv"), KOK / "yollar.py"], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"), encoding="utf-8")
    yaz(r.stdout.rstrip())
    if "!!" in r.stdout:
        dur("Bazı parçalar eksik (yukarıda !! ile başlayan satırlar).")
    if a.test:
        deneme(cihaz)
    yaz(f"\n✓ Kurulum tamam. Masaüstündeki '{AD}' kısayolu ile açın" +
        (" (ya da Launchpad'den)." if MAC else ".") if not a.kisayol_yok else
        "\n✓ Kurulum tamam.")


if __name__ == "__main__":
    main()
