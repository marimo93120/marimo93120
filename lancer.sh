#!/usr/bin/env bash
# Lance le traducteur (Mac / Linux). Double-clic sur « lancer.command » sur Mac.
set -euo pipefail
cd "$(dirname "$0")"

PORT="${PORT:-8000}"

# 1. Python 3.10 ou plus récent
PY=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$candidate"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.10+ est nécessaire : https://www.python.org/downloads/"
  exit 1
fi

# 2. Dépendances (seulement la première fois, ou quand elles changent)
if [ ! -d .venv ]; then
  echo "Première installation (une ou deux minutes)…"
  "$PY" -m venv .venv
fi
VPY=".venv/bin/python"
if ! cmp -s backend/requirements.txt .venv/.installed 2>/dev/null; then
  "$VPY" -m pip install --quiet --upgrade pip
  "$VPY" -m pip install --quiet -r backend/requirements.txt
  cp backend/requirements.txt .venv/.installed
fi

# 3. Clé Groq gratuite (demandée une seule fois)
if ! grep -qE '^GROQ_API_KEY=.+' .env 2>/dev/null; then
  echo
  echo "Il faut une clé Groq, gratuite et sans carte bancaire :"
  echo "  1. va sur https://console.groq.com/keys"
  echo "  2. connecte-toi (Google suffit) puis « Create API Key »"
  echo
  read -r -p "Colle ta clé ici puis Entrée : " KEY
  [ -f .env ] || cp .env.example .env
  grep -v '^GROQ_API_KEY=' .env > .env.tmp || true
  echo "GROQ_API_KEY=${KEY}" >> .env.tmp
  mv .env.tmp .env
fi

# 4. Adresse à ouvrir sur le téléphone
IP="$("$VPY" - <<'EOF'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("10.255.255.255", 1))
    print(s.getsockname()[0])
except OSError:
    print("")
finally:
    s.close()
EOF
)"

echo
echo "────────────────────────────────────────────"
echo "  Sur cet ordinateur : http://localhost:${PORT}"
[ -n "$IP" ] && echo "  Sur ton téléphone  : http://${IP}:${PORT}   (même Wi-Fi)"
echo "  Pour arrêter : ferme cette fenêtre"
echo "────────────────────────────────────────────"
echo

( sleep 2; (command -v open >/dev/null && open "http://localhost:${PORT}") ||
           (command -v xdg-open >/dev/null && xdg-open "http://localhost:${PORT}") ) >/dev/null 2>&1 &

exec "$VPY" -m uvicorn backend.app.main:app --host 0.0.0.0 --port "$PORT" --log-level warning
