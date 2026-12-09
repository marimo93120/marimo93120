#!/usr/bin/env bash
# Traducteur — installe (ou met à jour) puis lance. Mac et Linux.
# Dans le Terminal :
#   curl -fsSL https://raw.githubusercontent.com/marimo93120/marimo93120/refs/heads/claude/modest-fermat-rl5v7d/installer/install.sh | bash
#
# Rien à installer avant : Python, ffmpeg et le reste sont téléchargés dans
# ~/Traducteur. Relancer cette ligne met à jour sans perdre les réglages.
set -euo pipefail

# Tout est dans une fonction : avec « curl | bash », rien ne s'exécute avant
# que le script entier soit arrivé.
main() {
  local REPO="marimo93120/marimo93120"
  local BRANCH="claude/modest-fermat-rl5v7d"
  local DIR="${TRADUCTEUR_DIR:-$HOME/Traducteur}"
  local PY_VERSION="${TRADUCTEUR_PYTHON:-3.12}"
  local TMP SRC UV TARGET LAUNCHER

  echo "Traducteur : installation dans $DIR"
  mkdir -p "$DIR"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT

  # 1. Code de l'application (réglages, vidéos et outils déjà installés conservés)
  curl -fsSL "https://codeload.github.com/$REPO/tar.gz/refs/heads/$BRANCH" | tar -xz -C "$TMP"
  SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  rm -rf "$DIR/backend" "$DIR/frontend"
  cp -R "$SRC/." "$DIR/"

  # 2. uv : installe Python et les dépendances, sans droits administrateur
  UV="$(command -v uv || true)"
  if [ -z "$UV" ]; then
    UV="$DIR/.tools/uv"
    if [ ! -x "$UV" ]; then
      echo "Téléchargement de uv (une seule fois)…"
      case "$(uname -s)-$(uname -m)" in
        Darwin-arm64) TARGET="aarch64-apple-darwin" ;;
        Darwin-*) TARGET="x86_64-apple-darwin" ;;
        Linux-aarch64 | Linux-arm64) TARGET="aarch64-unknown-linux-gnu" ;;
        Linux-*) TARGET="x86_64-unknown-linux-gnu" ;;
        *) echo "Système non pris en charge : $(uname -s)"; exit 1 ;;
      esac
      mkdir -p "$DIR/.tools"
      curl -fsSL "https://github.com/astral-sh/uv/releases/latest/download/uv-$TARGET.tar.gz" | tar -xz -C "$TMP"
      cp "$TMP/uv-$TARGET/uv" "$UV"
      chmod +x "$UV"
    fi
  fi

  cd "$DIR"
  if [ ! -x .venv/bin/python ]; then
    echo "Installation de Python $PY_VERSION (une seule fois, 1 à 2 minutes)…"
    "$UV" venv --quiet --python "$PY_VERSION" .venv
  fi
  echo "Installation des composants…"
  "$UV" pip install --quiet --python .venv/bin/python -r backend/requirements.txt

  # 3. Raccourci sur le bureau pour les fois suivantes (Mac)
  if [ "$(uname -s)" = "Darwin" ] && [ -d "$HOME/Desktop" ]; then
    LAUNCHER="$HOME/Desktop/Traducteur.command"
    printf '#!/bin/bash\ncd "%s" && exec ./.venv/bin/python -m backend.app.launch\n' "$DIR" > "$LAUNCHER"
    chmod +x "$LAUNCHER"
    echo "Raccourci créé sur le bureau : Traducteur.command"
  fi

  # 4. Lancement
  rm -rf "$TMP"
  trap - EXIT
  exec ./.venv/bin/python -m backend.app.launch
}

main "$@"
