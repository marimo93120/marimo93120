#!/usr/bin/env bash
# Traducteur — installe (ou met à jour) puis lance. Mac et Linux.
# Dans le Terminal :
#   curl -fsSL https://raw.githubusercontent.com/marimo93120/marimo93120/refs/heads/claude/modest-fermat-rl5v7d/installer/install.sh | bash
#
# Rien à installer avant : Python, ffmpeg et le reste sont téléchargés dans
# ~/Traducteur. Relancer cette ligne met à jour sans perdre les réglages.
set -euo pipefail

REPO="marimo93120/marimo93120"
BRANCH="claude/modest-fermat-rl5v7d"
UV_VERSION="0.11.32"
PY_VERSION="3.12"
TMP=""

cleanup() {
  if [ -n "$TMP" ]; then rm -rf "$TMP"; fi
}

# Tout est dans une fonction : avec « curl | bash », rien ne s'exécute avant
# que le script entier soit arrivé.
main() {
  local dir="${TRADUCTEUR_DIR:-$HOME/Traducteur}"
  local src uv target launcher

  echo "Traducteur : installation dans $dir"
  mkdir -p "$dir"
  TMP="$(mktemp -d)"
  trap cleanup EXIT

  # 1. Code de l'application (réglages, vidéos et outils déjà installés conservés)
  curl -fsSL "https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH" | tar -xz -C "$TMP"
  src="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  rm -rf "$dir/backend" "$dir/frontend"
  cp -R "$src/." "$dir/"

  # 2. uv (version fixe) : installe Python et les dépendances, sans droits administrateur
  uv="$dir/.tools/uv-$UV_VERSION"
  if [ ! -x "$uv" ]; then
    echo "Téléchargement de uv (une seule fois)…"
    case "$(uname -s)-$(uname -m)" in
      Darwin-arm64) target="aarch64-apple-darwin" ;;
      Darwin-*) target="x86_64-apple-darwin" ;;
      Linux-aarch64 | Linux-arm64) target="aarch64-unknown-linux-gnu" ;;
      Linux-*) target="x86_64-unknown-linux-gnu" ;;
      *) echo "Système non pris en charge : $(uname -s)"; exit 1 ;;
    esac
    mkdir -p "$dir/.tools"
    curl -fsSL "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$target.tar.gz" \
      | tar -xz -C "$TMP"
    cp "$TMP/uv-$target/uv" "$uv"
    chmod +x "$uv"
  fi

  cd "$dir"
  if [ ! -x .venv/bin/python ]; then
    echo "Installation de Python $PY_VERSION (une seule fois, 1 à 2 minutes)…"
    rm -rf .venv
    "$uv" venv --quiet --python "$PY_VERSION" .venv
  fi
  echo "Installation des composants…"
  "$uv" pip install --quiet --python .venv/bin/python -r backend/requirements.txt

  # 3. Raccourci sur le bureau pour les fois suivantes (Mac). Facultatif : si
  #    macOS refuse l'accès au Bureau, on continue sans.
  if [ "$(uname -s)" = "Darwin" ]; then
    launcher="$HOME/Desktop/Traducteur.command"
    if printf '#!/bin/bash\ncd "%s" && exec ./.venv/bin/python -m backend.app.launch\n' "$dir" \
         > "$launcher" 2>/dev/null && chmod +x "$launcher" 2>/dev/null; then
      echo "Raccourci créé sur le bureau : Traducteur.command"
    else
      echo "(Raccourci sur le bureau non créé : pour relancer, recolle la même ligne.)"
    fi
  fi

  # 4. Lancement
  cleanup
  trap - EXIT
  exec ./.venv/bin/python -m backend.app.launch
}

main "$@"
