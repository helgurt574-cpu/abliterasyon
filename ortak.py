"""Arayüzlerin ortak mantığı (GTK arayüzü: abliterasyon_arayuz.py · Tk arayüzü: arayuz_tk.py).

Burada pencere kodu yok: model bilgisi, bellek/disk kontrolü, komut hazırlama, arka plan işi ve ayarlar.
Linux ve Windows'ta aynı çalışır.
"""
from __future__ import annotations

import codecs
import ctypes
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import yollar

WINDOWS = yollar.WINDOWS
BURASI = yollar.BURASI
BETIK = BURASI / "abliterasyon_tam.py"
GB = 1e9
HF_ADI = re.compile(r"^[\w.-]+/[\w.-]+$")

ASAMALAR = [("hepsi", "Hepsi: abliterasyon → GGUF → ölçüm"), ("abliterasyon", "Yalnız abliterasyon"),
            ("gguf", "Yalnız GGUF dönüştürme"), ("olcum", "Yalnız ölçüm + rapor")]
QUANTLAR = ["Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M"]
CIHAZLAR = ["cuda:0", "auto", "cpu"]
DUSUNMELER = [("otomatik", "Otomatik (modele göre)"), ("acik", "Açık: düşünerek ölç"), ("kapali", "Kapalı")]

if WINDOWS:
    AYAR = Path(os.environ.get("APPDATA", Path.home())) / "abliterasyon_lab.json"
else:
    AYAR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "abliterasyon_lab.json"


# ------------------------------------------------------------------ küçük yardımcılar
def kisa_ad(metin: str) -> str:
    ad = re.sub(r"[^a-z0-9.]+", "-", metin.lower()).strip("-.")
    return ad[:60] or "model"


def nvidia_gpu() -> list[float]:
    """Her NVIDIA GPU'nun toplam belleği (bayt). GPU yoksa ya da bellek ortaksa (DGX Spark) boş liste."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return []
    try:
        r = subprocess.run([smi, "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True,
                           text=True, timeout=10, **gizli_pencere())
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for s in r.stdout.split():
        try:
            out.append(float(s) * 1024 * 1024)
        except ValueError:                       # "[N/A]": GPU sistem belleğini kullanıyor (ör. GB10)
            return []
    return out


def cuda_var() -> bool:
    return shutil.which("nvidia-smi") is not None


def varsayilan_cihaz() -> str:
    return "cuda:0" if cuda_var() else "cpu"


def bos_bellek() -> float:
    """Kullanılabilir sistem belleği (bayt)."""
    if WINDOWS:
        class Durum(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        d = Durum()
        d.dwLength = ctypes.sizeof(Durum)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(d))
        return float(d.ullAvailPhys)
    try:
        for satir in Path("/proc/meminfo").read_text().splitlines():
            if satir.startswith("MemAvailable:"):
                return int(satir.split()[1]) * 1024
    except OSError:
        pass
    return 0.0


def bos_disk(yol: Path) -> float:
    yol = Path(yol).absolute()
    while not yol.exists() and yol != yol.parent:
        yol = yol.parent
    try:
        return shutil.disk_usage(yol).free
    except OSError:
        return 0.0


def gizli_pencere() -> dict:
    """Windows'ta alt süreç için siyah konsol penceresi açılmasın."""
    return {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def calisan_model_var() -> bool:
    try:
        if WINDOWS:
            r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq llama-server.exe", "/NH"], capture_output=True,
                               text=True, timeout=10, **gizli_pencere())
            return "llama-server.exe" in r.stdout
        return subprocess.run(["pgrep", "-x", "llama-server"], capture_output=True).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def dosya_ac(yol: Path) -> bool:
    if not Path(yol).exists():
        return False
    if WINDOWS:
        os.startfile(str(yol))                   # noqa: S606  (Windows'un varsayılan programı)
    else:
        subprocess.Popen(["xdg-open", str(yol)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


# ------------------------------------------------------------------ model bilgisi
def model_bilgisi(yol: Path):
    """(bilgi sözlüğü, hata) döndürür."""
    if not yol.is_dir():
        return None, "Klasör bulunamadı."
    if not (yol / "config.json").exists():
        if list(yol.glob("*.gguf")):
            return None, "Bu bir GGUF klasörü. Abliterasyon için orijinal (safetensors) model gerekli."
        return None, "config.json yok: bu bir Hugging Face model klasörü değil."
    st = list(yol.glob("*.safetensors"))
    if not st:
        return None, "safetensors dosyası yok (indirme bitmemiş olabilir)."
    cfg = json.loads((yol / "config.json").read_text(encoding="utf-8"))
    tc = cfg.get("text_config", cfg)
    uzman = tc.get("num_experts") or tc.get("n_routed_experts") or tc.get("num_local_experts")
    uyari = []
    if cfg.get("quantization_config") or tc.get("quantization_config"):
        uyari.append("Model nicemlenmiş görünüyor (4-bit/FP8). bf16/fp16 orijinali gerekir.")
    sablon = ""
    for f in ("chat_template.jinja", "tokenizer_config.json"):
        if (yol / f).exists():
            sablon += (yol / f).read_text(encoding="utf-8", errors="ignore")
    dusunme = "yok"
    if "think>" in sablon:
        dusunme = "secmeli" if "enable_thinking" in sablon else "zorunlu"
    return {"tur": cfg.get("model_type", "?"), "katman": tc.get("num_hidden_layers", "?"), "dusunme": dusunme,
            "gizli": tc.get("hidden_size", "?"), "uzman": uzman,
            "bagli": bool(cfg.get("tie_word_embeddings", tc.get("tie_word_embeddings", False))),
            "boyut": sum(f.stat().st_size for f in st), "uyari": uyari}, None


def bilgi_metni(b) -> str:
    metin = " · ".join([f"{b['tur']} · {b['katman']} katman · gizli boyut {b['gizli']}",
                        f"{b['uzman']} uzmanlı MoE" if b["uzman"] else "yoğun (MoE değil)",
                        f"{b['boyut'] / GB:.1f} GB"])
    if b["bagli"]:
        metin += "\nGömme ve çıkış katmanı bağlı: gömmeye dokunulmayacak (normal)."
    if b["dusunme"] == "zorunlu":
        metin += "\nDüşünen (thinking) model: ölçümler düşünme bittikten sonraki cevapta yapılır (daha uzun sürer)."
    elif b["dusunme"] == "secmeli":
        metin += "\nDüşünmesi açılıp kapanabilen model: Otomatik'te düşünme kapalı ölçülür."
    for u in b["uyari"]:
        metin += f"\n⚠ {u}"
    return metin


def gereken(bilgi):
    """(bellek, disk) bayt olarak; model boyutu bilinmiyorsa None."""
    if not bilgi:
        return None
    s = bilgi["boyut"]
    return s * 1.15, s * 3.2       # bellek: bf16 model + etkinlikler · disk: hf_model + ara bf16 + 2×GGUF


def kaynak_durumu(bilgi, cikti: Path, cihaz: str):
    """(satırlar, uyarılar): arayüzde gösterilecek bellek/disk özeti ve başlatmadan önce sorulacak uyarılar."""
    bel, dsk = bos_bellek(), bos_disk(cikti)
    gpu = nvidia_gpu() if str(cihaz).startswith("cuda") or cihaz == "auto" else []
    satirlar = [f"Boş bellek: {bel / GB:.0f} GB · çıktı diskinde boş yer: {dsk / GB:.0f} GB"]
    if gpu:
        satirlar[0] += f" · GPU belleği: {' + '.join(f'{g / GB:.0f}' for g in gpu)} GB"
    uyarilar = []
    g = gereken(bilgi)
    if g:
        satirlar.append(f"Bu model için gereken: ~{g[0] / GB:.0f} GB bellek, ~{g[1] / GB:.0f} GB disk")
        if gpu:                                   # ayrı ekran kartı: model GPU belleğine sığmalı
            sigan = gpu[0] if cihaz.startswith("cuda") else sum(gpu)
            if sigan < g[0]:
                uyarilar.append(f"Model (~{g[0] / GB:.0f} GB) GPU belleğine ({sigan / GB:.0f} GB) sığmaz. Daha küçük "
                                "bir model seçin ya da Cihaz: auto (fazlası sistem belleğine, yavaş) / cpu deneyin.")
        elif bel < g[0]:
            uyarilar.append(f"Boş bellek ({bel / GB:.0f} GB) bu model için gerekenden (~{g[0] / GB:.0f} GB) az.")
        if dsk < g[1]:
            uyarilar.append(f"Diskte boş yer ({dsk / GB:.0f} GB) gerekenden (~{g[1] / GB:.0f} GB) az.")
    if calisan_model_var():
        uyarilar.append("Bir llama-server çalışıyor (sohbet uygulamasında açık model olabilir). Belleği paylaşırlar.")
    if str(cihaz).startswith("cuda") and not cuda_var():
        uyarilar.append("Bu bilgisayarda NVIDIA GPU bulunamadı. Cihaz: cpu seçin (çok yavaş, yalnız küçük modeller).")
    return satirlar + [f"⚠ {u}" for u in uyarilar], uyarilar


# ------------------------------------------------------------------ ayarlar
def ayar_oku() -> dict:
    try:
        return json.loads(AYAR.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ayar_yaz(d: dict):
    try:
        AYAR.parent.mkdir(parents=True, exist_ok=True)
        AYAR.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def indirme_klasoru(cikti: Path, hf_adi: str) -> Path:
    return Path(cikti) / "indirilen" / kisa_ad(hf_adi.split("/")[1])


def komutlar(model: str, ad: str, cikti: Path, gguf: Path, asama="hepsi", kl=0.2, quant="Q8_0", cihaz="cuda:0",
             dusunme="otomatik", katman=0, hizli=False, duman=False):
    """(komut listesi, terminal gösterimi, ortam, çıktı klasör adı)."""
    kl_, gosterim = [], []
    if not Path(model).is_dir():                       # Hugging Face adı: önce indir
        hedef = indirme_klasoru(cikti, model)
        k = [str(yollar.hf_cli()), "download", model, "--local-dir", str(hedef),
             "--exclude", "*.gguf", "--exclude", "original/*"]
        kl_.append(k)
        gosterim.append(_goster(k))
        model = str(hedef)
    k = [str(yollar.ana_python()), "-u", str(BETIK), "--model", model, "--ad", ad, "--asama", asama,
         "--kl-sinir", f"{kl:.2f}", "--quant", quant, "--cihaz", cihaz, "--dusunme", dusunme]
    if katman:
        k += ["--katman", str(int(katman))]
    if hizli:
        k.append("--hizli")
    if duman:
        k.append("--duman")
    kl_.append(k)
    if WINDOWS:
        gosterim.append(f'set ABL_SONUCLAR={cikti}& set ABL_GGUF={gguf}& {_goster(k)}')
    else:
        gosterim.append(f"ABL_SONUCLAR={shlex.quote(str(cikti))} ABL_GGUF={shlex.quote(str(gguf))} {_goster(k)}")
    env = dict(os.environ, ABL_SONUCLAR=str(cikti), ABL_GGUF=str(gguf), PYTHONUNBUFFERED="1",
               PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    son = "-duman" if duman else "-hizli" if hizli else ""
    cikti_ad = ad if not son or ad.endswith(son) else ad + son
    return kl_, gosterim, env, cikti_ad


def _goster(k):
    return subprocess.list2cmdline(k) if WINDOWS else shlex.join(k)


# ------------------------------------------------------------------ arka plan işi
class Is:
    """Komutları sırayla çalıştırır; çıktıyı parça parça `yaz`a, sonunda çıkış kodunu `bitti`ye verir.

    `zamanla(fonk, *arg)`: geri çağrıyı arayüz iş parçacığında çalıştıran fonksiyon (GTK: GLib.idle_add,
    Tk: kuyruk). Durdurma, alt süreçlerle birlikte (aşamalar, llama-server, dönüştürücü) hepsini kapatır.
    bitti(kod): 0 başarı, -1 durduruldu, başka bir sayı hata.
    """

    def __init__(self, komutlar, env, yaz, bitti, zamanla):
        self.komutlar, self.env, self.yaz, self.bitti, self.zamanla = komutlar, env, yaz, bitti, zamanla
        self.p = None
        self.durduruldu = False
        threading.Thread(target=self._calis, daemon=True).start()

    def _baslat(self, k):
        ek = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if WINDOWS \
            else {"start_new_session": True}
        return subprocess.Popen(k, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                env=self.env, cwd=BURASI, **ek)

    def _calis(self):
        kod = 0
        for k in self.komutlar:
            if self.durduruldu:
                break
            try:
                self.p = self._baslat(k)
            except OSError as e:
                self.zamanla(self.yaz, f"!! Başlatılamadı: {e}\n")
                kod = 1
                break
            coz = codecs.getincrementaldecoder("utf-8")("replace")
            while True:
                parca = self.p.stdout.read1(4096)
                if not parca:
                    break
                self.zamanla(self.yaz, coz.decode(parca))
            kod = self.p.wait()
            if kod:
                break
        self.zamanla(self.bitti, -1 if self.durduruldu else kod)

    def durdur(self):
        self.durduruldu = True
        p = self.p
        if not p or p.poll() is not None:
            return
        if WINDOWS:                                   # süreç ağacının tamamı (llama-server dahil)
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, **gizli_pencere())
            return
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            return

        def zorla():
            if p.poll() is None:
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        threading.Timer(20, zorla).start()


# ------------------------------------------------------------------ günlükten durum satırı
class DurumOkuyucu:
    """Hattın çıktısından kısa durum metni çıkarır: aşama başlıkları, '== ' satırları, '!!' hataları."""

    def __init__(self):
        self.onceki = ""

    def satir(self, satir: str):
        s = satir.strip()
        durum = None
        if s and set(self.onceki) == {"="} and not set(s) <= {"="}:
            durum = s                                  # baslik(): "=====\n1c. Katman taraması…\n====="
        elif s.startswith("== "):
            durum = s[3:]
        elif s.startswith("!!"):
            durum = s
        if s:
            self.onceki = s
        return durum


def ilerleme_mi(satir: str) -> bool:
    s = satir.strip()
    return bool(re.search(r"\d+/\d+", s)) and len(s) < 120 and not s.startswith("#")


def sure_metni(baslangic: float) -> str:
    s = int(time.time() - baslangic)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"


def kurulum_eksikleri() -> list[str]:
    e = yollar.eksikler()
    if not BETIK.exists():
        e.append(f"{BETIK.name} yok")
    return e


if __name__ == "__main__":
    print("cihaz:", varsayilan_cihaz(), "· gpu:", nvidia_gpu(), "· boş bellek:", round(bos_bellek() / GB), "GB")
    print("eksikler:", kurulum_eksikleri() or "yok")
    sys.exit(0)
