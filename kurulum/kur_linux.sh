#!/usr/bin/env bash
# Abliteration Lab: Linux kurulumu. Program klasöründe çalıştırın:
#
#   ./kurulum/kur_linux.sh            (seçenekler için: ./kurulum/kur_linux.sh --help)
#
# Uygun bir Python (3.10+) bulur, eksik sistem paketi varsa söyler (Ubuntu/Debian'da kurmayı önerir),
# sonra asıl kurulumu kurulum/kur.py yapar. Her şey program klasörünün içine kurulur.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

PY=""
for c in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY=$(command -v "$c"); break
  fi
done

eksik=()
if [ -z "$PY" ]; then
  eksik+=(python3)
else
  "$PY" -c 'import venv, ensurepip' 2>/dev/null || eksik+=("python3-venv")
  # GTK arayüzü yoksa Tk arayüzü kullanılır; Tk için python3-tk gerekir
  if ! /usr/bin/python3 -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")' 2>/dev/null &&
     ! "$PY" -c 'import tkinter' 2>/dev/null; then
    eksik+=("python3-tk")
  fi
fi

if [ ${#eksik[@]} -gt 0 ]; then
  echo "Eksik sistem paketleri: ${eksik[*]}"
  if command -v apt-get >/dev/null 2>&1; then
    case " $* " in
      *" --evet "*) cevap=e ;;
      *) read -r -p "sudo apt-get install ${eksik[*]} ile kurulsun mu? [E/h] " cevap ;;
    esac
    if [ "${cevap:-e}" != "h" ] && [ "${cevap:-e}" != "H" ]; then
      sudo apt-get update -qq && sudo apt-get install -y "${eksik[@]}" || { echo "!! Paketler kurulamadı."; exit 1; }
      [ -n "$PY" ] || PY=$(command -v python3)
    elif [[ " ${eksik[*]} " != *" python3-tk "* ]] || [ ${#eksik[@]} -gt 1 ]; then
      exit 1
    fi
  else
    echo "Bu paketleri sisteminizin paket yöneticisiyle kurup tekrar çalıştırın (Fedora: python3-tkinter)."
    [[ " ${eksik[*]} " == *" python3-tk "* ]] && [ ${#eksik[@]} -eq 1 ] || exit 1
  fi
fi

args=()
for x in "$@"; do [ "$x" = "--evet" ] || args+=("$x"); done
exec "$PY" -u kurulum/kur.py "${args[@]}"
