#!/bin/bash
# macOS: bu dosyaya çift tıklayın. Programı GitHub'daki en yeni sürüme günceller (kurulum ve sonuçlar kalır).
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python
[ -x "$PY" ] || { echo "Önce Kur.command ile kurun."; read -r -p "Kapatmak için Enter'a basın… " _; exit 1; }
"$PY" kurulum/guncelle.py
kod=$?
echo
read -r -p "Kapatmak için Enter'a basın… " _
exit $kod
