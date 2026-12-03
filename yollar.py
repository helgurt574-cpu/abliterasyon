"""Programın kullandığı dış araçların yerleri (Linux, Windows, macOS).

Her yol şu sırayla aranır:
  1. ortam değişkeni (ABL_PYTHON, ABL_GGUF_PYTHON, ABL_LLAMA_BIN, ABL_LLAMA_KAYNAK, ABL_SONUCLAR, ABL_GGUF)
  2. kurulum betiklerinin kurduğu düzen: bu dosyanın yanındaki .venv, .venv-gguf, llama.cpp/bin, llama.cpp/kaynak
  3. elle kurulmuş eski düzen: ~/abliteration_lab/heretic_env, ~/gguf_env, ~/llama.cpp (KURULUM_ELLE.md)
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dil import _t

WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
EXE = ".exe" if WINDOWS else ""
BURASI = Path(__file__).resolve().parent
EV = Path.home()
ESKI_LAB = EV / "abliteration_lab"


def _ortam(ad):
    d = os.environ.get(ad, "").strip()
    return Path(d).expanduser() if d else None


def _ilk(*adaylar):
    for a in adaylar:
        if a is not None and Path(a).exists():
            return Path(a)
    return None


def venv_python(kok: Path) -> Path:
    return kok / ("Scripts/python.exe" if WINDOWS else "bin/python")


def ana_python() -> Path:
    """torch + transformers olan ortam (abliterasyon ve ölçüm)."""
    return _ortam("ABL_PYTHON") or _ilk(venv_python(BURASI / ".venv"), venv_python(ESKI_LAB / "heretic_env")) \
        or Path(sys.executable)


def hf_cli() -> Path:
    py = ana_python()
    return _ilk(py.parent / f"hf{EXE}") or Path(shutil.which("hf") or f"hf{EXE}")


def gguf_python() -> Path:
    """convert_hf_to_gguf.py'yi çalıştıracak ortam (llama.cpp transformers 4.x istiyor, ayrı ortam)."""
    return _ortam("ABL_GGUF_PYTHON") or _ilk(venv_python(BURASI / ".venv-gguf"), venv_python(EV / "gguf_env")) \
        or ana_python()


def llama_kaynak() -> Path | None:
    """convert_hf_to_gguf.py'nin bulunduğu llama.cpp kaynak klasörü."""
    for k in (_ortam("ABL_LLAMA_KAYNAK"), BURASI / "llama.cpp/kaynak", EV / "llama.cpp"):
        if k is not None and (k / "convert_hf_to_gguf.py").exists():
            return k
    return None


def llama_arac(ad: str) -> Path | None:
    """llama-server, llama-quantize: kurulumun bin klasörü, ~/llama.cpp/build/bin ya da PATH."""
    for k in (_ortam("ABL_LLAMA_BIN"), BURASI / "llama.cpp/bin", EV / "llama.cpp/build/bin",
              EV / "llama.cpp/build/bin/Release"):
        if k is not None and (k / f"{ad}{EXE}").exists():
            return k / f"{ad}{EXE}"
    w = shutil.which(ad)
    return Path(w) if w else None


def arac_ortami(arac: Path | str) -> dict:
    """llama.cpp araçları için ortam: Linux/macOS'ta hazır derlemenin kitaplıkları (libggml…) yanında durur."""
    env = dict(os.environ)
    if not WINDOWS:
        k = str(Path(arac).parent)
        env["LD_LIBRARY_PATH"] = k + (os.pathsep + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
        if MAC:
            env["DYLD_LIBRARY_PATH"] = k + (os.pathsep + env["DYLD_LIBRARY_PATH"] if env.get("DYLD_LIBRARY_PATH")
                                            else "")
    return env


def sonuclar() -> Path:
    return _ortam("ABL_SONUCLAR") or BURASI / "sonuclar"


def sohbet_gguf() -> Path | None:
    """Spark'taki sohbet uygulamasının model klasörü (varsa). Başka makinelerde yok."""
    k = ESKI_LAB / "gguf"
    return k if k.is_dir() and (ESKI_LAB / "gui").is_dir() else None


def gguf_klasoru() -> Path:
    return _ortam("ABL_GGUF") or sohbet_gguf() or sonuclar() / "gguf"


def eksikler() -> list[str]:
    """Kurulumda eksik olan parçalar (boşsa her şey yerinde)."""
    e = []
    if not ana_python().exists():
        e.append(_t('Python ortamı yok: {0}').format(ana_python()))
    if not llama_kaynak():
        e.append(_t("llama.cpp kaynak klasörü (convert_hf_to_gguf.py) bulunamadı"))
    for ad in ("llama-server", "llama-quantize"):
        if not llama_arac(ad):
            e.append(_t('{0}{1} bulunamadı').format(ad, EXE))
    return e


if __name__ == "__main__":
    for ad, d in [("ana python", ana_python()), ("gguf python", gguf_python()), ("hf", hf_cli()),
                  ("llama kaynak", llama_kaynak()), ("llama-server", llama_arac("llama-server")),
                  ("llama-quantize", llama_arac("llama-quantize")), ("sonuçlar", sonuclar()),
                  ("gguf", gguf_klasoru())]:
        print(f"{ad:>15}: {d}")
    for x in eksikler():
        print("!!", x)
