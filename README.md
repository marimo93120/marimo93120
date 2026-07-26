# Traducteur vidéo → français

Tu envoies un lien **YouTube, Facebook ou Instagram**, tu reçois la **traduction
écrite en français** : texte au propre, version horodatée, transcription
d'origine et petit résumé.

Utilisable depuis l'iPhone comme une app (PWA à installer sur l'écran d'accueil)
ou directement depuis le bouton **Partager** de Safari via un Raccourci iOS.

<table>
  <tr>
    <td><img src="docs/accueil.png" alt="Écran d'accueil" width="320"></td>
    <td><img src="docs/resultat.png" alt="Traduction obtenue" width="320"></td>
  </tr>
</table>

## Comment ça marche

```
lien → yt-dlp ──┬─ sous-titres publiés (rapide, gratuit)
                └─ bande son → ffmpeg → Whisper (Groq/OpenAI)
                                              ↓
                                   traduction Claude → français
                                              ↓
                        texte · horodaté · original · résumé · SRT
```

Quand une vidéo a déjà des sous-titres officiels, ils sont utilisés
directement : c'est instantané et ça ne coûte rien. Sinon la bande son est
téléchargée, convertie en Opus mono 16 kHz, découpée en tranches de 10 minutes
et transcrite. Une vidéo déjà en français n'est pas traduite mais mise au propre
(ponctuation, paragraphes).

## Installation

Il te faut **deux clés d'API** :

| Service | À quoi ça sert | Où | Coût indicatif |
|---|---|---|---|
| [Groq](https://console.groq.com) | transcription (Whisper) | `GROQ_API_KEY` | ~0,04 $ / heure d'audio |
| [Anthropic](https://console.anthropic.com) | traduction (Claude) | `ANTHROPIC_API_KEY` | ~0,05–0,20 $ / heure de vidéo |

Compte donc quelques centimes par vidéo, et **zéro** quand les sous-titres
officiels suffisent.

### Avec Docker (recommandé)

```bash
git clone <ce-dépôt> && cd marimo93120
cp .env.example .env       # puis renseigne tes clés
docker compose up -d --build
```

L'app est sur `http://localhost:8000`.

### Sans Docker

Il faut Python 3.11+ et **ffmpeg** (`brew install ffmpeg` ou `apt install ffmpeg`).

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env        # puis renseigne tes clés
uvicorn backend.app.main:app --reload --port 8000
```

## Pour l'utiliser depuis l'iPhone

Le serveur doit être joignable depuis ton téléphone. Trois options :

1. **Même réseau Wi-Fi** — ouvre `http://<ip-de-ton-ordi>:8000`.
2. **Tunnel rapide** — `cloudflared tunnel --url http://localhost:8000`
   te donne une URL HTTPS publique en une commande.
3. **Hébergement** — n'importe quel service qui accepte un Dockerfile
   (Railway, Render, Fly.io, un VPS…). Le volume `/data` garde l'historique.

> Dès que l'URL est publique, **mets une clé** dans `APP_API_KEY` : sinon
> n'importe qui peut consommer tes crédits d'API. Tu la saisiras une fois dans
> ⚙︎ Réglages de l'app.

### Installer l'app sur l'écran d'accueil

Safari → bouton Partager → **Sur l'écran d'accueil**. L'app s'ouvre alors en
plein écran, sans barre d'adresse, avec son icône.

### Envoyer un lien depuis le bouton Partager

Un Raccourci iOS permet de partager une vidéo directement vers l'app depuis
YouTube, Instagram ou Safari, sans copier-coller.
👉 **[docs/RACCOURCI_IOS.md](docs/RACCOURCI_IOS.md)**

## Réglages utiles

Tout se passe dans `.env` (voir `.env.example` pour la liste complète) :

| Variable | Effet |
|---|---|
| `TRANSCRIPT_SOURCE` | `auto` (défaut), `subtitles` (gratuit, rapide), `audio` (meilleure qualité) |
| `TRANSLATION_MODEL` | `claude-sonnet-5` par défaut ; `claude-opus-5` pour une traduction plus soignée |
| `MAX_DURATION_SECONDS` | longueur maximale acceptée (90 min par défaut) |
| `MAKE_SUMMARY` | `false` pour supprimer le résumé et aller un peu plus vite |
| `APP_API_KEY` | protège le serveur |
| `YTDLP_COOKIES_FILE` | accès aux contenus qui exigent une session (voir plus bas) |

## Contenus privés et vidéos bloquées

C'est la principale limite, et elle ne vient pas du code :

- **Instagram et Facebook** exigent souvent une session connectée, même pour du
  contenu public.
- **YouTube** bloque fréquemment les adresses IP de serveurs (« Sign in to
  confirm you're not a bot »). En hébergement cloud, c'est courant ; sur ta
  machine ou ton réseau domestique, beaucoup plus rare.

La solution dans les deux cas : fournir des cookies. Exporte-les depuis ton
navigateur avec une extension type « Get cookies.txt » (format Netscape), puis :

```bash
YTDLP_COOKIES_FILE=/app/cookies.txt   # et monte le fichier dans le conteneur
```

En local, `YTDLP_COOKIES_FROM_BROWSER=chrome` suffit souvent.

Ce que ça ne débloque pas : les vidéos supprimées, géobloquées, ou les comptes
privés auxquels tu n'as pas accès. Et forcément, seules les vidéos qui
contiennent de la parole peuvent être transcrites.

## API

Tous les appels acceptent l'en-tête `X-API-Key` (ou `?key=`) si `APP_API_KEY`
est défini.

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/api/health` | état du serveur, clés et modèles détectés |
| `POST` | `/api/jobs` | `{"url": "...", "force": false}` → `{"id": "..."}` |
| `GET` | `/api/jobs/{id}` | statut, progression et résultat |
| `GET` | `/api/jobs` | historique |
| `DELETE` | `/api/jobs/{id}` | supprime (ou annule) une traduction |
| `GET` | `/api/jobs/{id}/export?format=` | `txt`, `md`, `srt`, `vtt`, `timecoded`, `original` |

Exemple :

```bash
curl -X POST http://localhost:8000/api/jobs \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://www.youtube.com/watch?v=…"}'
# → {"id":"a1b2c3d4e5f6","cached":false}

curl "http://localhost:8000/api/jobs/a1b2c3d4e5f6/export?format=txt"
```

Le même lien renvoyé deux fois ressort du cache instantanément (`force: true`
pour refaire le travail).

## Tests

```bash
pip install pytest
python -m pytest tests/ -q
```

31 tests couvrent le parsing des sous-titres (VTT, SRT, json3, déduplication des
sous-titres « en rouleau » de YouTube), le découpage en blocs, les exports et
l'orchestration complète avec API simulées.

## Structure

```
backend/app/
  main.py         API FastAPI + service de la PWA
  pipeline.py     enchaînement lien → transcription → traduction
  media.py        yt-dlp, sous-titres, audio, ffmpeg
  stt.py          transcription Whisper (Groq / OpenAI)
  translate.py    traduction et résumé par Claude
  jobs.py         file d'attente, progression, persistance
  transcript.py   modèle de transcription et parseurs de sous-titres
frontend/         PWA (HTML/CSS/JS, sans dépendance)
docs/             mode d'emploi du Raccourci iOS
```

## Note

Cet outil sert à comprendre des vidéos dans une langue que tu ne parles pas.
Les traductions produites restent soumises aux droits de leurs auteurs :
garde-les pour ton usage personnel, ou obtiens l'accord avant de les
republier.
