# Traducteur

Tu colles le lien d'une vidéo (YouTube, Facebook, Instagram, TikTok…) en
arabe. Tu obtiens la vidéo **sous-titrée en français**, avec le **texte
français** en dessous. Sur ton iPhone, même loin de chez toi.

**Gratuit.** La transcription et la traduction passent par
[Groq](https://console.groq.com), gratuit et sans carte bancaire. Les vidéos
sont récupérées par ton ordinateur : YouTube et Instagram bloquent les serveurs
en ligne, pas les ordinateurs de particuliers.

## Démarrer (une seule fois, 3 minutes)

Sur ton **ordinateur**, colle cette ligne puis appuie sur Entrée.

**Mac** — ouvre l'app *Terminal* (Cmd + Espace, tape « Terminal ») :

```bash
curl -fsSL https://raw.githubusercontent.com/marimo93120/marimo93120/refs/heads/claude/modest-fermat-rl5v7d/installer/install.sh | bash
```

**Windows** — ouvre *PowerShell* (touche Windows, tape « PowerShell ») :

```powershell
irm https://raw.githubusercontent.com/marimo93120/marimo93120/refs/heads/claude/modest-fermat-rl5v7d/installer/install.ps1 | iex
```

Rien d'autre à installer : Python, ffmpeg et le reste arrivent tout seuls
dans un dossier `Traducteur`. Au bout de 2 à 3 minutes, une page s'ouvre avec
un **QR code**.

## Sur l'iPhone

1. Ouvre l'appareil photo, vise le QR code, touche le lien.
2. La première fois, l'appli te demande une clé Groq gratuite : touche
   « Crée ta clé ici », connecte-toi avec Google, « Create API Key », copie,
   reviens et colle.
3. Colle le lien d'une vidéo. C'est tout.

Pour la garder comme une app : Partager → *Sur l'écran d'accueil*.

## Les fois suivantes

Double-clique sur **Traducteur** sur le bureau de l'ordinateur, puis scanne le
nouveau QR code (l'adresse change à chaque lancement). Laisse la fenêtre
ouverte : l'ordinateur ne se met pas en veille tant qu'elle l'est.

## Bon à savoir

- L'adresse de l'iPhone est protégée par un mot de passe glissé dans le QR
  code : quelqu'un qui ne l'a pas ne peut rien faire.
- **Facebook / Instagram** demandent parfois d'être connecté. Dans le fichier
  `Traducteur/.env`, ajoute la ligne `YTDLP_COOKIES_FROM_BROWSER=chrome` (ou
  `safari`, `firefox`, `edge`) avec le navigateur où tu es connecté, puis relance.
- Limites gratuites de Groq : de quoi traiter plusieurs heures de vidéo par
  jour. Si elles sont atteintes, l'appli passe à un autre modèle, puis
  t'indique quand réessayer.
- Les vidéos sont effacées au bout de 3 jours. Durée maximale : 1 heure.

## Pour les curieux

```
iPhone ──https──▶ tunnel Cloudflare ──▶ ton ordinateur
                                         ├─ yt-dlp : vidéo MP4
                                         ├─ Whisper (Groq) : texte arabe minuté
                                         └─ Groq : traduction phrase par phrase
                                              → sous-titres WebVTT + texte
```

- `installer/` : les deux lignes d'installation.
- `backend/app/launch.py` : serveur + tunnel + QR code.
- Tests : `pip install pytest && python -m pytest tests -q`.
- Docker : `docker compose up -d --build` (accès en réseau local seulement).
