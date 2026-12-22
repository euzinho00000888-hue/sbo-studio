#!/data/data/com.termux/files/usr/bin/bash
# Uso (no Termux, de qualquer pasta):  bash ~/storage/downloads/sbo-studio/scripts/termux-push.sh "mensagem do commit"
set -e
cd "$(dirname "$0")/.."
git add -A
git commit -m "${1:-atualização}" || echo "Nada novo para commitar."
git push
echo
echo "Enviado! Acompanhe o build com:  gh run watch"
