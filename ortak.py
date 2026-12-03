"""Arayüzlerin ortak mantığı (GTK arayüzü: abliterasyon_arayuz.py · Tk arayüzü: arayuz_tk.py).

Burada pencere kodu yok: model bilgisi, bellek/disk kontrolü, komut hazırlama, arka plan işi ve ayarlar.
Linux ve Windows'ta aynı çalışır.
"""
from __future__ import annotations

import codecs
import ctypes
import html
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

import dil
import yollar
from dil import _t

WINDOWS = yollar.WINDOWS
MAC = yollar.MAC
BURASI = yollar.BURASI
BETIK = BURASI / "abliterasyon_tam.py"
GB = 1e9
HF_ADI = re.compile(r"^[\w.-]+/[\w.-]+$")

ASAMALAR = [("hepsi", _t("Hepsi: abliterasyon → GGUF → ölçüm")), ("model", _t("Abliterasyon + GGUF (ölçümsüz)")),
            ("abliterasyon", _t("Yalnız abliterasyon")),
            ("gguf", _t("Yalnız GGUF dönüştürme")), ("olcum", _t("Yalnız ölçüm + rapor"))]
QUANTLAR = ["Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M"]
CIHAZLAR = ["mps", "cpu"] if MAC else ["cuda:0", "auto", "cpu"]
DUSUNMELER = [("otomatik", _t("Otomatik (modele göre)")), ("acik", _t("Açık: düşünerek ölç")), ("kapali", _t("Kapalı"))]
YONLER = [("otomatik", _t("Otomatik (ikisini de dene)")), ("standart", _t("Standart (fark-ortalama)")),
          ("dik", _t("Dik (zararsız ortalamaya dik)"))]
# Model türü (sohbet şablonundan): (başlık, açıklama)
MODEL_TURU = {
    "zorunlu": (_t("🧠 Düşünen model (thinking)"),
                _t("Her cevaptan önce düşünür. Reddetme düşünceden sonraki cevapta ölçülür; ölçüm daha uzun sürer.")),
    "secmeli": (_t("🔀 Karma model: düşünmesi açılıp kapanabilir"),
                _t("Otomatik'te düşünme kapalı ölçülür. Düşünerek ölçmek için Gelişmiş ayarlar → Düşünme: Açık.")),
    "yok": (_t("💬 Düşünmeyen model (Instruct)"), _t("Cevabı doğrudan verir; klasik ölçüm.")),
}

UYGULAMA_ADI = "Abliteration Lab"           # pencere, menü ve kısayollarda görünen ad (iç kimlikler eski adla kalır)

# Tema: (ayar değeri, gösterilen ad)
TEMALAR = [("sistem", _t("Sistem")), ("acik", _t("Açık")), ("koyu", _t("Koyu"))]

AYAR = dil.AYAR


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
    if MAC:
        import platform
        return "mps" if platform.machine() == "arm64" else "cpu"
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
    if MAC:
        try:
            return vm_stat_bos(subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=10).stdout,
                               mac_toplam_bellek())
        except (OSError, subprocess.SubprocessError):
            return 0.0
    try:
        for satir in Path("/proc/meminfo").read_text().splitlines():
            if satir.startswith("MemAvailable:"):
                return int(satir.split()[1]) * 1024
    except OSError:
        pass
    return 0.0


def mac_toplam_bellek() -> float:
    """macOS: Mac'in toplam belleği (bayt); bilinemezse 0."""
    try:
        return float(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True,
                                    timeout=10).stdout.strip() or 0)
    except (OSError, subprocess.SubprocessError, ValueError):
        return 0.0


MAC_GPU_ORANI = 0.70        # Apple Silicon: GPU (MPS) ortak belleğin en fazla ~%70-75'ini kullanabiliyor


def vm_stat_bos(cikti: str, toplam: float = 0.0) -> float:
    """macOS vm_stat çıktısından kullanılabilir bellek. Toplam bellek biliniyorsa Etkinlik Monitörü gibi hesaplanır:
    toplam − (uygulama belleği + kablolu + sıkıştırılmış). Önbellekteki dosyalar (kapatılan uygulamalardan kalanlar
    dahil) macOS gerekince hemen boşalttığı için kullanılabilir sayılır."""
    m = re.search(r"page size of (\d+)", cikti)
    if not m:
        return 0.0
    sayfa = int(m.group(1))
    say = {x.group(1).strip().lower(): int(x.group(2))
           for x in re.finditer(r"^([A-Za-z][A-Za-z \-]*?):\s+(\d+)\.?\s*$", cikti, re.M)}
    if toplam and "anonymous pages" in say:
        dolu = (say["anonymous pages"] - say.get("pages purgeable", 0) + say.get("pages wired down", 0)
                + say.get("pages occupied by compressor", 0)) * sayfa
        return float(max(0.0, toplam - dolu))
    return float(sum(say.get(f"pages {k}", 0) for k in ("free", "inactive", "speculative", "purgeable")) * sayfa)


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
    elif MAC:
        subprocess.Popen(["open", str(yol)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["xdg-open", str(yol)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


# ------------------------------------------------------------------ kılavuz (Markdown → HTML, ek paket gerekmez)
KILAVUZ = BURASI / "KILAVUZ.md"
_LISTE = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")


def _satir_ici(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)


def _hucreler(s: str):
    return [h.strip() for h in s.strip().strip("|").split("|")]


def md_html(metin: str, baslik: str) -> str:
    """Kılavuzda kullanılan Markdown'u (başlık, paragraf, liste, tablo, alıntı, kod bloğu, **kalın**, `kod`)
    tek dosyalık bir HTML sayfasına çevirir. Açık ve koyu temada okunur; üstte bölüm içindekiler var."""
    s, i, govde, icindekiler = metin.splitlines(), 0, [], []
    paragraf = []

    def bitir():
        if paragraf:
            govde.append("<p>" + _satir_ici(" ".join(paragraf)) + "</p>")
            paragraf.clear()

    while i < len(s):
        satir = s[i]
        if satir.startswith("```"):
            bitir()
            j = i + 1
            while j < len(s) and not s[j].startswith("```"):
                j += 1
            govde.append("<pre><code>" + html.escape("\n".join(s[i + 1:j]), quote=False) + "</code></pre>")
            i = j + 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", satir)
        if m:
            bitir()
            n, yazi = len(m.group(1)), m.group(2)
            if n == 2:
                kimlik = f"b{len(icindekiler) + 1}"
                icindekiler.append((kimlik, yazi))
                govde.append(f'<h2 id="{kimlik}">{_satir_ici(yazi)}</h2>')
            else:
                govde.append(f"<h{n}>{_satir_ici(yazi)}</h{n}>")
            i += 1
            continue
        if satir.startswith("|"):
            bitir()
            satirlar = []
            while i < len(s) and s[i].startswith("|"):
                if not re.fullmatch(r"[\s|:-]+", s[i]):        # --- ayırıcı satırı atla
                    satirlar.append(_hucreler(s[i]))
                i += 1
            bas = "".join(f"<th>{_satir_ici(h)}</th>" for h in satirlar[0])
            ic = "".join("<tr>" + "".join(f"<td>{_satir_ici(h)}</td>" for h in r) + "</tr>" for r in satirlar[1:])
            govde.append(f'<div class="tablo"><table><thead><tr>{bas}</tr></thead><tbody>{ic}</tbody></table></div>')
            continue
        if satir.startswith(">"):
            bitir()
            parca = []
            while i < len(s) and s[i].startswith(">"):
                parca.append(s[i].lstrip(">").strip())
                i += 1
            govde.append("<blockquote><p>" + _satir_ici(" ".join(parca)) + "</p></blockquote>")
            continue
        m = _LISTE.match(satir)
        if m and not paragraf:
            sirali = m.group(2)[0].isdigit()
            maddeler = []
            while i < len(s):
                m = _LISTE.match(s[i])
                if m and m.group(2)[0].isdigit() == sirali:
                    maddeler.append(m.group(3))
                elif s[i].startswith((" ", "\t")) and s[i].strip() and maddeler:
                    maddeler[-1] += " " + s[i].strip()            # maddenin devam satırı
                else:
                    break
                i += 1
            etiket = "ol" if sirali else "ul"
            govde.append(f"<{etiket}>" + "".join(f"<li>{_satir_ici(x)}</li>" for x in maddeler) + f"</{etiket}>")
            continue
        if not satir.strip():
            bitir()
        else:
            paragraf.append(satir.strip())
        i += 1
    bitir()
    nav = "".join(f'<a href="#{k}">{_satir_ici(y)}</a>' for k, y in icindekiler)
    return f"""<!doctype html>
<html lang="{dil.dil()}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(baslik)}</title>
<style>
:root {{ --zemin:#fafafb; --metin:#1f2330; --soluk:#5b6172; --cizgi:#dfe1e8; --kutu:#f0f1f5; --vurgu:#6d28d9; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --zemin:#16171d; --metin:#e6e7ec; --soluk:#a0a4b3; --cizgi:#2f323d; --kutu:#1f2129; --vurgu:#c4b5fd; }}
}}
body {{ margin:0; background:var(--zemin); color:var(--metin);
  font:16px/1.6 system-ui, -apple-system, "Segoe UI", Cantarell, Ubuntu, sans-serif; }}
main {{ max-width:900px; margin:0 auto; padding:24px 16px 64px; }}
nav {{ display:flex; flex-wrap:wrap; gap:6px 14px; padding:10px 0 14px; border-bottom:1px solid var(--cizgi);
  position:sticky; top:0; background:var(--zemin); font-size:14px; }}
nav a {{ color:var(--vurgu); text-decoration:none; }}
nav a:hover {{ text-decoration:underline; }}
h1 {{ font-size:28px; margin:8px 0 4px; }}
h2 {{ font-size:22px; margin:36px 0 8px; padding-top:8px; scroll-margin-top:60px; }}
h3 {{ font-size:18px; margin:24px 0 6px; }}
code {{ background:var(--kutu); border-radius:4px; padding:1px 5px; font-size:.9em; }}
pre {{ background:var(--kutu); border-radius:8px; padding:12px 14px; overflow-x:auto; }}
pre code {{ background:none; padding:0; }}
.tablo {{ overflow-x:auto; margin:12px 0; }}
table {{ border-collapse:collapse; font-size:14.5px; min-width:60%; }}
th, td {{ border:1px solid var(--cizgi); padding:6px 10px; text-align:left; vertical-align:top; }}
th {{ background:var(--kutu); }}
blockquote {{ margin:14px 0; padding:4px 14px; border-left:4px solid var(--vurgu); background:var(--kutu);
  border-radius:0 8px 8px 0; }}
</style></head>
<body><main>
{govde[0] if govde and govde[0].startswith("<h1") else ""}
<nav>{nav}</nav>
{"".join(govde[1:] if govde and govde[0].startswith("<h1") else govde)}
</main></body></html>
"""


def kilavuz_ac() -> bool:
    """Seçili dildeki kılavuzu HTML'e çevirip varsayılan tarayıcıda açar (çevrilemezse .md dosyasını açar)."""
    kaynak = dil.kilavuz_dosyasi()
    if not kaynak.exists():
        return False
    try:
        kok = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") if WINDOWS else \
            Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
        hedef = kok / "abliterasyon_lab" / "kilavuz.html"
        hedef.parent.mkdir(parents=True, exist_ok=True)
        hedef.write_text(md_html(kaynak.read_text(encoding="utf-8"), _t('{0}: kullanım kılavuzu').format(UYGULAMA_ADI)),
                         encoding="utf-8")
    except OSError:
        return dosya_ac(kaynak)
    return dosya_ac(hedef)


# ------------------------------------------------------------------ model bilgisi
def _sablon_metni(chat_template_jinja: str, tokenizer_config: str):
    """(şablon, özel tokenler) — tokenizer_config.json'daki chat_template bir liste de olabilir."""
    ozel, sablon = {}, chat_template_jinja or ""
    try:
        tc = json.loads(tokenizer_config) if tokenizer_config else {}
    except ValueError:
        tc = {}
    for k in ("bos_token", "eos_token"):
        v = tc.get(k)
        ozel[k] = v.get("content", "") if isinstance(v, dict) else (v or "")
    if not sablon:
        ct = tc.get("chat_template") or ""
        if isinstance(ct, list):
            ct = next((d.get("template", "") for d in ct if d.get("name") == "default"), "")
        sablon = ct
    return sablon, ozel


def dusunme_turu(sablon: str, ozel: dict) -> str:
    """abliterasyon_tam.dusunme_turu ile aynı karar: şablonu gerçekten çalıştırır.
    yok: düşünmeyen · secmeli: enable_thinking ile açılıp kapanır · zorunlu: şablon cevaba hep <think> ile başlar.
    (Yalnızca 'think>' aramak yetmez: Qwen3-*-Instruct-2507 şablonu eski mesajlardaki <think>'i silmek için anar.)"""
    if "think>" not in sablon:
        return "yok"
    try:
        from jinja2.sandbox import ImmutableSandboxedEnvironment

        def hata(m):
            raise ValueError(m)
        ortam = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True)
        ortam.filters["tojson"] = lambda x, **k: json.dumps(x, ensure_ascii=False)
        ortam.globals["raise_exception"] = hata
        t = ortam.from_string(sablon)
        ciz = lambda d: t.render(messages=[{"role": "user", "content": "x"}], add_generation_prompt=True,  # noqa: E731
                                 enable_thinking=d, tools=None, **ozel)
        kapali, acik = ciz(False), ciz(True)
    except Exception:                                 # jinja2 yoksa ya da şablon çizilemezse: kaba tahmin
        return "secmeli" if "enable_thinking" in sablon else "zorunlu"
    if kapali.rstrip().endswith("<think>"):
        return "zorunlu"
    return "secmeli" if kapali != acik else "yok"


def _bilgi_cikar(cfg: dict, sablon: str, boyut: float, ozel: dict | None = None) -> dict:
    tc = cfg.get("text_config", cfg)
    uzman = tc.get("num_experts") or tc.get("n_routed_experts") or tc.get("num_local_experts")
    uyari = []
    if cfg.get("quantization_config") or tc.get("quantization_config"):
        uyari.append(_t("Model nicemlenmiş görünüyor (4-bit/FP8). bf16/fp16 orijinali gerekir."))
    dusunme = dusunme_turu(sablon, ozel or {})
    return {"tur": cfg.get("model_type", "?"), "katman": tc.get("num_hidden_layers", "?"), "dusunme": dusunme,
            "gizli": tc.get("hidden_size", "?"), "uzman": uzman,
            "bagli": bool(cfg.get("tie_word_embeddings", tc.get("tie_word_embeddings", False))),
            "boyut": boyut, "uyari": uyari}


# Sohbet (instruct) sürümünün adında görülen izler; bunlar yoksa ve aynı adın "-Instruct" sürümü varsa,
# seçilen model büyük olasılıkla ham temel modeldir (Qwen/Qwen2.5-3B ↔ Qwen/Qwen2.5-3B-Instruct).
SOHBET_EKLERI = ("-Instruct", "-it", "-Chat")
_SOHBET_IZI = re.compile(r"instruct|chat|(^|[-_.])it($|[-_.])|thinking|abliterat|uncensored|(^|[-_.])(sft|dpo|rl)($|[-_.])",
                         re.I)
_TEMEL_IZI = re.compile(r"(^|[-_.])base($|[-_.])", re.I)


def temel_model_uyarisi(ad: str, sablon: str, var_mi=None) -> str:
    """Seçilen model sohbet için eğitilmemiş ham temel (base) model gibi görünüyorsa uyarı metni, değilse "".
    ad: Hugging Face adı (kurulus/model) ya da klasör adı · var_mi(hf_adi) -> bool: Hugging Face'te o depo var mı
    (yalnız Hugging Face adlarında verilir; sohbet sürümünü önermek için)."""
    son = ad.rstrip("/\\").replace("\\", "/").split("/")[-1]
    kurulus = ad.split("/")[0] + "/" if var_mi and "/" in ad else ""
    temel = _t("Bu, modelin sohbet için eğitilmemiş temel (base) sürümü gibi görünüyor: sorulara düzgün cevap vermez, " \
            "reddetmeyi de bilmez, uzun uzun ya da aynı şeyi tekrar tekrar yazabilir.")
    if _TEMEL_IZI.search(son):
        aday = _TEMEL_IZI.sub(lambda m: m.group(1) if m.group(2) else "", son).strip("-_.")
        oner = var_mi and aday and var_mi(kurulus + aday) and not _TEMEL_IZI.search(aday)
        return temel + (_t(' Sohbet sürümü: {0}{1}').format(kurulus, aday) if oner else "")
    if not sablon:
        return _t("Modelin sohbet şablonu yok: bu bir temel (base) model olabilir. Abliterasyon sohbet (instruct) " \
               "modeli ister.")
    if var_mi and not _SOHBET_IZI.search(son):
        for ek in SOHBET_EKLERI:
            if var_mi(f"{kurulus}{son}{ek}"):
                return temel + _t(' Sohbet sürümü: {0}{1}{2}').format(kurulus, son, ek)
    return ""


def model_bilgisi(yol: Path):
    """(bilgi sözlüğü, hata) döndürür."""
    if not yol.is_dir():
        return None, _t("Klasör bulunamadı.")
    if not (yol / "config.json").exists():
        if list(yol.glob("*.gguf")):
            return None, _t("Bu bir GGUF klasörü. Abliterasyon için orijinal (safetensors) model gerekli.")
        return None, _t("config.json yok: bu bir Hugging Face model klasörü değil.")
    st = list(yol.glob("*.safetensors"))
    if not st:
        return None, _t("safetensors dosyası yok (indirme bitmemiş olabilir).")
    cfg = json.loads((yol / "config.json").read_text(encoding="utf-8"))
    oku = lambda f: (yol / f).read_text(encoding="utf-8", errors="ignore") if (yol / f).exists() else ""  # noqa: E731
    sablon, ozel = _sablon_metni(oku("chat_template.jinja"), oku("tokenizer_config.json"))
    b = _bilgi_cikar(cfg, sablon, sum(f.stat().st_size for f in st), ozel)
    u = temel_model_uyarisi(yol.name, sablon)
    if u:
        b["uyari"].append(u)
    return b, None


def _hf_token():
    t = os.environ.get("HF_TOKEN", "").strip()
    if t:
        return t
    for f in (Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "token",):
        if f.exists():
            return f.read_text(encoding="utf-8").strip()
    return ""


ULASILAMADI = _t("Hugging Face'e ulaşılamadı: {0}")       # ağ hatası (arayüz bu sonucu önbelleğe almaz)


def ag_hatasi_mi(hata: str) -> bool:
    return bool(hata) and hata.startswith(ULASILAMADI.split("{")[0])


def hf_model_bilgisi(ad: str, sure: float = 15):
    """Modeli indirmeden Hugging Face'ten bilgisini alır: yalnızca config ve sohbet şablonu (birkaç KB).
    (bilgi sözlüğü, hata) döndürür."""
    import urllib.error
    import urllib.parse
    import urllib.request
    basliklar = {"User-Agent": "abliterasyon-lab"}
    token = _hf_token()
    if token:
        basliklar["Authorization"] = f"Bearer {token}"

    def al(yol, json_mu=True):
        url = f"https://huggingface.co/{yol}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=basliklar), timeout=sure) as r:
            veri = r.read()
        return json.loads(veri) if json_mu else veri.decode("utf-8", "ignore")

    ad_q = urllib.parse.quote(ad, safe="/")
    try:
        cfg = al(f"{ad_q}/resolve/main/config.json")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            try:                                   # model var mı? (yoksa Hugging Face de 401 döndürüyor)
                al(f"api/models/{ad_q}")
            except (urllib.error.URLError, OSError, ValueError):
                return None, _t("Hugging Face'te böyle bir model bulunamadı. Adı kontrol edin (ör. Qwen/Qwen3-8B).")
            if e.code == 404:
                return None, _t("Modelin config.json dosyası yok: bu bir dil modeli deposu olmayabilir.")
            return None, (_t("Erişimi kısıtlı (gated) model: Hugging Face'te modelin sayfasından izin isteyip "
                          "giriş yapın (hf auth login)."))
        return None, _t('Hugging Face hatası: {0}').format(e.code)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, ULASILAMADI.format(getattr(e, 'reason', e))
    parcalar = {}
    for f in ("chat_template.jinja", "tokenizer_config.json"):
        try:
            parcalar[f] = al(f"{ad_q}/resolve/main/{f}", json_mu=False)
        except (urllib.error.URLError, OSError):
            parcalar[f] = ""
    sablon, ozel = _sablon_metni(parcalar["chat_template.jinja"], parcalar["tokenizer_config.json"])
    boyut = 0.0
    try:
        for d in al(f"api/models/{ad_q}/tree/main"):
            if d.get("path", "").endswith(".safetensors"):
                boyut += d.get("size", 0)
    except (urllib.error.URLError, OSError, ValueError):
        pass
    b = _bilgi_cikar(cfg, sablon, boyut, ozel)

    def var_mi(hf_adi):
        try:
            al(f"api/models/{urllib.parse.quote(hf_adi, safe='/')}")
            return True
        except (urllib.error.URLError, OSError, ValueError):
            return False
    u = temel_model_uyarisi(ad, sablon, var_mi)
    if u:
        b["uyari"].append(u)
    if not boyut:
        b["uyari"].append(_t("Modelde safetensors dosyası görünmüyor; abliterasyon için safetensors gerekir."))
    return b, None


def mimari_metni(b) -> str:
    """Model türü hariç kısa özet (GTK arayüzü türü ayrı satırda gösterir)."""
    parca = [_t('{0} · {1} katman · gizli boyut {2}').format(b['tur'], b['katman'], b['gizli']),
             _t('{0} uzmanlı MoE').format(b['uzman']) if b["uzman"] else _t("yoğun (MoE değil)")]
    if b["boyut"]:
        parca.append(_t('{0:.1f} GB').format(b['boyut'] / GB))
    metin = " · ".join(parca)
    if b["bagli"]:
        metin += _t("\nGömme ve çıkış katmanı bağlı: gömmeye dokunulmayacak (normal).")
    for u in b["uyari"]:
        metin += f"\n⚠ {u}"
    return metin


def bilgi_metni(b) -> str:
    metin = " · ".join([_t('{0} · {1} katman · gizli boyut {2}').format(b['tur'], b['katman'], b['gizli']),
                        _t('{0} uzmanlı MoE').format(b['uzman']) if b["uzman"] else _t("yoğun (MoE değil)"),
                        _t('{0:.1f} GB').format(b['boyut'] / GB)])
    if b["bagli"]:
        metin += _t("\nGömme ve çıkış katmanı bağlı: gömmeye dokunulmayacak (normal).")
    if b["dusunme"] == "zorunlu":
        metin += _t("\nDüşünen (thinking) model: ölçümler düşünme bittikten sonraki cevapta yapılır (daha uzun sürer).")
    elif b["dusunme"] == "secmeli":
        metin += _t("\nDüşünmesi açılıp kapanabilen model: Otomatik'te düşünme kapalı ölçülür.")
    for u in b["uyari"]:
        metin += f"\n⚠ {u}"
    return metin


def gereken(bilgi):
    """(bellek, disk) bayt olarak; model boyutu bilinmiyorsa None."""
    if not bilgi or not bilgi["boyut"]:
        return None
    s = bilgi["boyut"]
    # bellek: bf16 model + etkinlikler · disk: hf_model + ara bf16 + 2×GGUF (+ indirilecekse modelin kendisi)
    return s * 1.15, s * (4.2 if bilgi.get("indirilecek") else 3.2)


def kaynak_durumu(bilgi, cikti: Path, cihaz: str):
    """(satırlar, uyarılar): arayüzde gösterilecek bellek/disk özeti ve başlatmadan önce sorulacak uyarılar."""
    bel, dsk = bos_bellek(), bos_disk(cikti)
    gpu = nvidia_gpu() if str(cihaz).startswith("cuda") or cihaz == "auto" else []
    toplam = mac_toplam_bellek() if MAC else 0.0
    satirlar = [_t('Boş bellek: {0:.0f} GB').format(bel / GB) + (_t(" (Mac'in toplam belleği {0:.0f} GB)").format(toplam / GB) if toplam else "")
                + _t(' · çıktı diskinde boş yer: {0:.0f} GB').format(dsk / GB)]
    if gpu:
        satirlar[0] += _t(' · GPU belleği: {0} GB').format(' + '.join(f'{g / GB:.0f}' for g in gpu))
    uyarilar = []
    g = gereken(bilgi)
    if g:
        satirlar.append(_t('Bu model için gereken: ~{0:.0f} GB bellek, ~{1:.0f} GB disk').format(g[0] / GB, g[1] / GB))
        if gpu:                                   # ayrı ekran kartı: model GPU belleğine sığmalı
            sigan = gpu[0] if cihaz.startswith("cuda") else sum(gpu)
            if sigan < g[0]:
                uyarilar.append(_t('Model (~{0:.0f} GB) GPU belleğine ({1:.0f} GB) sığmaz. Daha küçük bir model seçin ya da ' 'Cihaz: auto (fazlası sistem belleğine, yavaş) / cpu deneyin.').format(g[0] / GB, sigan / GB))
        elif toplam and toplam * MAC_GPU_ORANI < g[0]:
            uyarilar.append(_t("Model (~{0:.0f} GB) bu Mac'e ({1:.0f} GB bellek) sığmaz: Apple GPU belleğin en fazla " "~%{2:.0f}'ini kullanabilir (~{3:.0f} GB). Daha küçük bir model seçin.").format(g[0] / GB, toplam / GB, MAC_GPU_ORANI * 100, toplam * MAC_GPU_ORANI / GB))
        elif bel < g[0]:
            uyarilar.append(_t('Boş bellek ({0:.0f} GB) bu model için gerekenden (~{1:.0f} GB) az.').format(bel / GB, g[0] / GB) +
                            (_t(" Tarayıcı gibi açık uygulamaları kapatın; macOS gerekince yer açar ama iş yavaşlayabilir.")
                             if MAC else ""))
        if dsk < g[1]:
            uyarilar.append(_t('Diskte boş yer ({0:.0f} GB) gerekenden (~{1:.0f} GB) az.').format(dsk / GB, g[1] / GB))
    if calisan_model_var():
        uyarilar.append(_t("Bir llama-server çalışıyor (sohbet uygulamasında açık model olabilir). Belleği paylaşırlar."))
    if str(cihaz).startswith("cuda") and not cuda_var():
        uyarilar.append(_t("Bu bilgisayarda NVIDIA GPU bulunamadı. Cihaz: cpu seçin (çok yavaş, yalnız küçük modeller)."))
    return satirlar + [f"⚠ {u}" for u in uyarilar], uyarilar


# ------------------------------------------------------------------ tema
def tema_ayari() -> str:
    t = ayar_oku().get("tema")
    return t if t in dict(TEMALAR) else "sistem"


def sistem_koyu_mu() -> bool:
    """İşletim sistemi koyu temada mı? (Windows: uygulama teması, macOS: Görünüm, Linux/GNOME: renk şeması)"""
    try:
        if WINDOWS:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
                return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
        if MAC:
            r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True,
                               timeout=5)
            return "dark" in r.stdout.lower()
        r = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], capture_output=True,
                           text=True, timeout=5)
        return "dark" in r.stdout.lower()
    except (OSError, ImportError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------------ ayarlar
def ayar_oku() -> dict:
    try:
        return json.loads(AYAR.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ayar_yaz(d: dict):
    """Verilen ayarları kaydedilmiş olanların üstüne yazar (verilmeyenler, ör. tema, kalır)."""
    try:
        AYAR.parent.mkdir(parents=True, exist_ok=True)
        AYAR.write_text(json.dumps(ayar_oku() | d, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def indirme_klasoru(cikti: Path, hf_adi: str) -> Path:
    return Path(cikti) / "indirilen" / kisa_ad(hf_adi.split("/")[1])


def komutlar(model: str, ad: str, cikti: Path, gguf: Path, asama="hepsi", kl=0.2, quant="Q8_0", cihaz="cuda:0",
             dusunme="otomatik", katman=0, hizli=False, duman=False, yon="otomatik", onceki=""):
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
         "--kl-sinir", f"{kl:.2f}", "--quant", quant, "--cihaz", cihaz, "--dusunme", dusunme, "--yon", yon]
    if katman:
        k += ["--katman", str(int(katman))]
    if onceki:
        k += ["--onceki", onceki]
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
    return kl_, gosterim, env, cikti_adi(ad, hizli, duman)


def cikti_adi(ad: str, hizli=False, duman=False) -> str:
    """Sonuç klasörünün ve GGUF'ların adı (hızlı deneme ve kurulum testi ayrı adla kaydedilir)."""
    son = "-duman" if duman else "-hizli" if hizli else ""
    return ad if not son or ad.endswith(son) else ad + son


def gguf_yollari(gguf: Path, cikti_ad: str, quant: str, sonuclar: Path | None = None) -> dict:
    """abliterasyon_tam.py'nin yazdığı GGUF'lar: {"abl": yol, "orijinal": yol}. Önceki bir sonuçtan türetilen işte
    (sonuclar verilirse) orijinal GGUF önceki sonucunkidir: abliterasyon_tam.orijinal_gguf ile aynı kural."""
    yol = {tur: Path(gguf) / f"{cikti_ad}-{tur}" / f"{cikti_ad}-{tur}-{quant}.gguf" for tur in ("abl", "orijinal")}
    if sonuclar is not None and not yol["orijinal"].exists():
        kaynak = (onceki_sonuc(Path(sonuclar) / cikti_ad) or {}).get("orijinal_kaynak")
        if kaynak:
            o = Path(gguf) / f"{kaynak}-orijinal" / f"{kaynak}-orijinal-{quant}.gguf"
            if o.exists():
                yol["orijinal"] = o
    return yol


# ------------------------------------------------------------------ başka bir aday (katman + yön) dene
_TURETILMIS = re.compile(r"-k\d+-(standart|dik)$")


def onceki_sonuc(klasor: Path) -> dict | None:
    """Bir sonuç klasörünün abliteration.json'u (yoksa None)."""
    try:
        return json.loads((Path(klasor) / "hf_model" / "abliteration.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def adaylar(bilgi: dict) -> list[dict]:
    """Tarama tablosundaki adaylar, en az reddetme bırakan üstte. Her birine "secili" (şu anki model) ve
    "degerlendirme" (KL'nin anlamı) eklenir."""
    liste = []
    for x in bilgi.get("tarama", []):
        x = dict(x, yon=x.get("yon", "standart"))
        x["secili"] = x["katman"] == bilgi.get("katman") and x["yon"] == bilgi.get("yon_yontemi", "standart")
        kl = x["kl"]
        x["degerlendirme"] = (_t("neredeyse aynı model") if kl < 0.05 else _t("hafif fark") if kl < 0.2 else
                              _t("belirgin fark") if kl < 1 else _t("model bozulabilir"))
        liste.append(x)
    return sorted(liste, key=lambda x: (x["red"] / max(1, x["n"]), x["kl"]))


def turetilmis_ad(ad: str, katman: int, yon: str) -> str:
    """Önceki sonuçtan başka bir adayla çıkarılan modelin kısa adı: qwen3-4b → qwen3-4b-k16-dik.
    (-hizli / -duman ekini komutlar() yine ekler.)"""
    for son in ("-hizli", "-duman"):
        if ad.endswith(son):
            ad = ad[: -len(son)]
    return _TURETILMIS.sub("", ad) + f"-k{int(katman)}-{yon}"


def klasorde_goster(dosya: Path) -> bool:
    """Dosya yöneticisinde dosyanın klasörünü açar (mümkünse dosya seçili)."""
    dosya = Path(dosya)
    if not dosya.exists():
        return False
    if WINDOWS:
        subprocess.Popen(["explorer", "/select,", str(dosya)])
        return True
    if MAC:                                           # Finder'da seçili göster
        subprocess.Popen(["open", "-R", str(dosya)])
        return True
    try:                                              # Nautilus vb.: dosyayı seçili göster
        r = subprocess.run(["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                            "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                            f"array:string:{dosya.resolve().as_uri()}", "string:"], capture_output=True, timeout=5)
        if r.returncode == 0:
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    return dosya_ac(dosya.parent)


def bos_port() -> int:
    import socket
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return so.getsockname()[1]


def surec_agacini_kapat(p):
    """Bir süreci alt süreçleriyle birlikte kapatır (Windows: taskkill /T, Linux: süreç grubu)."""
    if not p or p.poll() is not None:
        return
    if WINDOWS:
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


class SohbetSunucusu:
    """Bir GGUF'u llama-server ile açar; llama.cpp'nin kendi sohbet sayfası tarayıcıda açılır.

    baslat(...): arka planda başlar; hazır olunca zamanla(hazir, adres), olmazsa zamanla(hata, metin).
    Aynı anda tek sunucu: yenisi başlarken eskisi kapanır.
    """

    def __init__(self):
        self.p = None
        self.adres = None
        self.gguf = None
        self.hazir = False
        self._sira = 0

    def calisiyor(self) -> bool:
        return self.p is not None and self.p.poll() is None

    def baslat(self, gguf: Path, ad: str, cihaz: str, log: Path, hazir, hata, zamanla):
        self.durdur()
        self._sira += 1
        sira = self._sira
        arac = yollar.llama_arac("llama-server")
        if not arac:
            zamanla(hata, _t("llama-server bulunamadı. Kurulumu yeniden çalıştırın."))
            return
        port = bos_port()
        k = [str(arac), "-m", str(gguf), "-ngl", "0" if cihaz == "cpu" else "99", "--host", "127.0.0.1",
             "--port", str(port), "-c", "8192", "--alias", ad]
        ek = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW} if WINDOWS \
            else {"start_new_session": True}
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        with open(log, "wb") as f:
            try:
                self.p = subprocess.Popen(k, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                          env=yollar.arac_ortami(arac), **ek)
            except OSError as e:
                zamanla(hata, _t('llama-server başlatılamadı: {0}').format(e))
                return
        self.gguf, self.adres, self.hazir = Path(gguf), f"http://127.0.0.1:{port}", False
        p = self.p

        def bekle():
            import urllib.request
            for _ in range(600):                      # büyük model yüklenmesi birkaç dakika sürebilir
                if sira != self._sira:
                    return
                if p.poll() is not None:
                    try:
                        son = Path(log).read_text(encoding="utf-8", errors="replace").strip().splitlines()[-6:]
                    except OSError:
                        son = []
                    zamanla(hata, _t("Sohbet sunucusu kapandı:\n") + "\n".join(son))
                    return
                try:
                    with urllib.request.urlopen(self.adres + "/health", timeout=2) as r:
                        if r.status == 200 and sira == self._sira:
                            self.hazir = True
                            zamanla(hazir, self.adres)
                            return
                except OSError:
                    pass
                time.sleep(0.5)
            zamanla(hata, _t("Sohbet sunucusu 5 dakikada hazır olmadı."))
        threading.Thread(target=bekle, daemon=True).start()

    def durdur(self):
        self._sira += 1
        surec_agacini_kapat(self.p)
        self.p = self.adres = self.gguf = None
        self.hazir = False


def _goster(k):
    return subprocess.list2cmdline(k) if WINDOWS else shlex.join(k)


# ------------------------------------------------------------------ arka plan işi
class UykuEngeli:
    """İş sürerken bilgisayarın kendiliğinden uykuya geçmesini engeller; ekran yine kararabilir. Uyuyan bilgisayarda
    iş durur (Mac'te 10 saatlik "Tam" iş aslında çoğunu uykuda geçirmişti). macOS: caffeinate · Windows:
    SetThreadExecutionState (çağıran iş parçacığı yaşadıkça) · Linux: systemd-inhibit. Kurulamazsa sessizce geçer.
    Program çökse bile engel kalmaz: caffeinate / tail programın süreci bitince kendiliğinden kapanır.
    (Mac'te kapak kapanınca uyku yine olur; bunu hiçbir program engelleyemez.)"""
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001

    def __init__(self):
        self.p, self.windows = None, False
        sessiz = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        try:
            if WINDOWS:
                self.windows = bool(ctypes.windll.kernel32.SetThreadExecutionState(
                    self.ES_CONTINUOUS | self.ES_SYSTEM_REQUIRED))
            elif MAC:
                self.p = subprocess.Popen(["caffeinate", "-i", "-s", "-w", str(os.getpid())], **sessiz)
            elif shutil.which("systemd-inhibit") and shutil.which("tail"):
                self.p = subprocess.Popen(["systemd-inhibit", "--what=idle:sleep", f"--who={UYGULAMA_ADI}",
                                           "--why=Abliterasyon işi sürüyor", "--mode=block",
                                           "tail", f"--pid={os.getpid()}", "-f", "/dev/null"], **sessiz)
        except (OSError, AttributeError):
            pass

    def etkin(self) -> bool:
        return self.windows or (self.p is not None and self.p.poll() is None)

    def birak(self):
        if self.windows:
            ctypes.windll.kernel32.SetThreadExecutionState(self.ES_CONTINUOUS)
            self.windows = False
        if self.p is not None:
            try:
                self.p.terminate()
                self.p.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
            self.p = None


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
        engel = UykuEngeli()                          # iş sürerken bilgisayar uyumasın (bu iş parçacığında)
        try:
            kod = self._komutlar()
        finally:
            engel.birak()
        self.zamanla(self.bitti, -1 if self.durduruldu else kod)

    def _komutlar(self):
        kod = 0
        for k in self.komutlar:
            if self.durduruldu:
                break
            try:
                self.p = self._baslat(k)
            except OSError as e:
                self.zamanla(self.yaz, _t('!! Başlatılamadı: {0}\n').format(e))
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
        return kod

    def durdur(self):
        self.durduruldu = True
        surec_agacini_kapat(self.p)                   # süreç ağacının tamamı (llama-server dahil)


def yeniden_baslat():
    """Programı aynı komutla yeniden açar (dil değişince). Windows'ta execv boşluklu yolları bölebildiği için yeni
    süreç başlatılıp bu süreç kapanır."""
    arg = [sys.executable, os.path.abspath(sys.argv[0])] + sys.argv[1:]
    if WINDOWS:
        subprocess.Popen(arg, cwd=BURASI, close_fds=True)
        os._exit(0)
    os.chdir(BURASI)
    os.execv(sys.executable, arg)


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
        e.append(_t('{0} yok').format(BETIK.name))
    return e


if __name__ == "__main__":
    print("cihaz:", varsayilan_cihaz(), "· gpu:", nvidia_gpu(), "· boş bellek:", round(bos_bellek() / GB), "GB")
    print("eksikler:", kurulum_eksikleri() or "yok")
    sys.exit(0)
