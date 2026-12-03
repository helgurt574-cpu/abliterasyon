#!/usr/bin/env bash
# Abliteration Lab: macOS kurulumu. Program klasöründe Kur.command'a çift tıklayın ya da Terminal'de:
#
#   bash kurulum/kur_mac.sh            (seçenekler için: bash kurulum/kur_mac.sh --help)
#
# Tkinter'lı bir Python 3.10+ bulur (macOS'un kendi python3'ü 3.9 ve eski). Yoksa python.org'dan Python 3.12'yi
# indirip kurmayı önerir (yönetici şifresi istenir). Sonra asıl kurulumu kurulum/kur.py yapar.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

PY_SURUM="3.12.10"
PY_PAKET="https://www.python.org/ftp/python/${PY_SURUM}/python-${PY_SURUM}-macos11.pkg"

uygun() {   # $1: python yolu → 3.10+ ve tkinter varsa 0
  "$1" -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}

adaylar=()
for v in 3.13 3.12 3.11 3.10; do
  adaylar+=("/Library/Frameworks/Python.framework/Versions/$v/bin/python$v"   # python.org (Tk dahil)
            "/opt/homebrew/bin/python$v" "/usr/local/bin/python$v")
  command -v "python$v" >/dev/null 2>&1 && adaylar+=("$(command -v "python$v")")
done
command -v python3 >/dev/null 2>&1 && adaylar+=("$(command -v python3)")

PY=""
for c in "${adaylar[@]}"; do
  if [ -x "$c" ] && uygun "$c"; then PY="$c"; break; fi
done

if [ -z "$PY" ]; then
  echo "Tkinter'lı Python 3.10+ bulunamadı (macOS'un kendi python3'ü bu iş için eski)."
  for c in "${adaylar[@]}"; do
    if [ -x "$c" ] && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      echo "  Not: $c var ama Tkinter'ı yok. Homebrew Python'u ise: brew install python-tk@$("$c" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
      break
    fi
  done
  case " $* " in
    *" --evet "*) cevap=e ;;
    *) read -r -p "python.org'dan Python ${PY_SURUM} indirilip kurulsun mu? (yönetici şifresi istenir) [E/h] " cevap ;;
  esac
  if [ "${cevap:-e}" = "h" ] || [ "${cevap:-e}" = "H" ]; then
    echo "Python 3.12'yi https://www.python.org/downloads/macos/ adresinden kurup tekrar çalıştırın."
    exit 1
  fi
  paket="$(mktemp -d)/python.pkg"
  echo "↓ $PY_PAKET"
  curl -fL --progress-bar -o "$paket" "$PY_PAKET" || { echo "!! Python indirilemedi."; exit 1; }
  sudo installer -pkg "$paket" -target / || { echo "!! Python kurulamadı."; exit 1; }
  PY="/Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12"
  uygun "$PY" || { echo "!! Python kuruldu ama çalışmadı: $PY"; exit 1; }
fi

# python.org Python'u kendi sertifikalarını kurmadan HTTPS indiremez ("CERTIFICATE_VERIFY_FAILED")
if ! "$PY" -c 'import urllib.request; urllib.request.urlopen("https://api.github.com", timeout=20)' >/dev/null 2>&1; then
  v=$("$PY" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')
  sertifika="/Applications/Python $v/Install Certificates.command"
  if [ -x "$sertifika" ]; then
    echo "Python'un HTTPS sertifikaları kuruluyor…"
    "$sertifika" >/dev/null 2>&1 || true
  fi
fi

echo "Python: $PY"
args=()
for x in "$@"; do [ "$x" = "--evet" ] || args+=("$x"); done
exec "$PY" -u kurulum/kur.py ${args[@]+"${args[@]}"}
