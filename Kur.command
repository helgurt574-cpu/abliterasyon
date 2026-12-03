#!/bin/bash
# macOS: bu dosyaya çift tıklayın. Abliteration Lab'ı bu klasöre kurar (Terminal penceresinde çalışır).
cd "$(dirname "$0")" || exit 1
bash kurulum/kur_mac.sh "$@"
kod=$?
echo
read -r -p "Kapatmak için Enter'a basın… " _
exit $kod
