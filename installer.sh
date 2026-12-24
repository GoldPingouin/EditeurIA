#!/usr/bin/env bash
set -o pipefail
# Installe Ollama et les modèles, puis (Linux) ajoute l'éditeur au menu
cd "$(dirname "$0")" || exit 1
echo "1 Petit (8 Go RAM, i3/Ryzen 3)   2 Moyen (8 Go RAM, i5/Ryzen 5)"
echo "3 Bien (16 Go RAM, 2 Go VRAM)    4 Grand (16 Go RAM, 6-8 Go VRAM)"
read -rp "Ton niveau (1-4) : " n
case "$n" in
  1) modeles="qwen2.5-coder:1.5b" ;;
  2) modeles="qwen2.5-coder:3b" ;;
  3) modeles="qwen2.5-coder:7b" ;;
  4) modeles="qwen2.5-coder:7b qwen3-vl:4b" ;;
  *) echo "Choix invalide"; exit 1 ;;
esac
if ! command -v ollama >/dev/null; then
  if [ "$(uname)" = "Darwin" ]; then
    echo "Installe et lance d'abord Ollama : https://ollama.com/download puis relance ce script."; exit 1
  fi
  # Outils requis pour installer Ollama (absents d'une Debian neuve)
  manque=""
  for outil in curl zstd; do
    command -v "$outil" >/dev/null || manque="$manque $outil"
  done
  if [ -n "$manque" ]; then
    echo "Installation de :$manque"
    if command -v apt-get >/dev/null; then sudo apt-get update; sudo apt-get install -y $manque
    elif command -v dnf >/dev/null; then sudo dnf install -y $manque
    elif command -v pacman >/dev/null; then sudo pacman -S --needed --noconfirm $manque
    else echo "Installe d'abord :$manque puis relance ce script."; exit 1
    fi || exit 1
  fi
  curl -fsSL https://ollama.com/install.sh | sh
  command -v ollama >/dev/null || { echo "Ollama n'a pas pu être installé."; exit 1; }
fi
for m in $modeles; do ollama pull "$m" || exit 1; done
if [ "$(uname)" = "Linux" ] && [ -f EditeurIA ]; then
  dest="$HOME/.local/share/editeur-ia"
  mkdir -p "$dest" "$HOME/.local/share/applications"
  cp EditeurIA icone.png "$dest/" && chmod +x "$dest/EditeurIA"
  cat > "$HOME/.local/share/applications/editeur-ia.desktop" <<FIN
[Desktop Entry]
Type=Application
Name=Éditeur IA
Exec="$dest/EditeurIA"
Icon=$dest/icone.png
Categories=Development;
FIN
fi
echo "Terminé."
