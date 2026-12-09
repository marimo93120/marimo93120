# Traducteur

Tu colles le lien d'une vidéo (YouTube, Facebook, Instagram, TikTok…) en
arabe. Tu obtiens la vidéo **sous-titrée en français**, avec le **texte
français** en dessous.

**Gratuit** : la transcription (Whisper) et la traduction passent par
[Groq](https://console.groq.com), dont l'offre gratuite ne demande pas de carte
bancaire. L'appli tourne sur ton ordinateur.

## Démarrer

1. Installe [Python](https://www.python.org/downloads/) (3.10 ou plus récent ;
   sous Windows, coche « Add python.exe to PATH »).
2. Télécharge ce dossier.
3. Double-clique sur :
   - **Windows** : `lancer.bat`
   - **Mac** : `lancer.command` (la première fois : clic droit → Ouvrir)
   - **Linux** : `./lancer.sh`
4. La première fois, il te demande ta **clé Groq** :
   [console.groq.com/keys](https://console.groq.com/keys) → connexion avec
   Google → *Create API Key* → copie-colle.

La page s'ouvre toute seule. Garde la fenêtre du script ouverte tant que tu
utilises l'appli.

## Sur le téléphone

Le script affiche une adresse du type `http://192.168.1.20:8000`. Ouvre-la sur
ton téléphone, **connecté au même Wi-Fi** que l'ordinateur. Pour l'avoir comme
une app : Partager → *Sur l'écran d'accueil*.

> Hors de chez toi : [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
> (gratuit) donne une adresse publique avec
> `cloudflared tunnel --url http://localhost:8000`. Dans ce cas, mets un mot de
> passe dans `APP_API_KEY` (fichier `.env`).

## Bon à savoir

- **Limites gratuites de Groq** : largement suffisantes pour un usage
  personnel (plusieurs heures de vidéo par jour). Si tu les dépasses, l'appli
  patiente puis reprend toute seule ; au pire, réessaie un peu plus tard.
- **Facebook / Instagram** demandent souvent d'être connecté. Mets dans `.env`
  le navigateur où tu es connecté, par exemple
  `YTDLP_COOKIES_FROM_BROWSER=chrome`, puis relance.
- Les vidéos sont gardées 3 jours puis effacées. Durée maximale : 1 heure.
- La qualité dépend de l'audio : l'arabe littéraire passe mieux que certains
  dialectes.

## Avec Docker (facultatif)

```bash
cp .env.example .env   # mets ta clé Groq dedans
docker compose up -d --build
```

## Pour les curieux

```
lien → yt-dlp (vidéo MP4) → Whisper sur Groq (texte arabe minuté)
     → traduction phrase par phrase sur Groq → sous-titres WebVTT + texte
```

Tests : `pip install pytest && python -m pytest tests -q`
