# Envoyer une vidéo depuis le bouton Partager de l'iPhone

Ce Raccourci ajoute « Traduire en français » dans la feuille de partage. Depuis
l'app YouTube, Instagram, Facebook ou Safari : **Partager → Traduire en
français** → la traduction s'affiche.

## Version simple (recommandée) — 2 minutes

Elle ouvre l'app avec le lien déjà rempli, et la traduction démarre toute seule.

1. Ouvre l'app **Raccourcis** → **+** (nouveau raccourci).
2. Renomme-le `Traduire en français` (touche ⌄ en haut → Renommer).
3. Toujours dans ⌄ → **Détails** → active **Afficher dans la feuille de
   partage**. Dans « Types d'entrée », ne garde que **URL** et **Texte**.
4. Ajoute l'action **Coder l'URL** (cherche « coder ») et mets **Entrée du
   raccourci** comme entrée.
5. Ajoute l'action **Ouvrir les URL**, et saisis :

   ```
   https://TON-SERVEUR/?url=[URL codée]
   ```

   où `[URL codée]` est le résultat de l'étape précédente (touche la variable
   proposée par l'app, ne tape pas le texte entre crochets).
6. **OK**. C'est prêt.

Si tu as mis une `APP_API_KEY`, saisis-la une fois dans ⚙︎ Réglages de l'app :
elle est mémorisée dans le navigateur, le raccourci n'a rien à transporter.

## Version avancée — la traduction arrive dans une fenêtre

Sans ouvrir l'app : le raccourci interroge le serveur et affiche le texte.

1. Nouveau raccourci, mêmes réglages de partage qu'au-dessus.
2. Actions à enchaîner :

   | # | Action | Réglage |
   |---|---|---|
   | 1 | **Texte** | `[Entrée du raccourci]` |
   | 2 | **Obtenir le contenu de l'URL** | URL : `https://TON-SERVEUR/api/jobs`<br>Méthode : `POST`<br>En-têtes : `X-API-Key` = ta clé (si configurée)<br>Corps de la requête : `JSON` avec le champ `url` (texte) = le résultat de l'étape 1 |
   | 3 | **Obtenir la valeur du dictionnaire** | Clé : `id` |
   | 4 | **Répéter** *(15 fois)* | contient les étapes 5 à 8 |
   | 5 | · **Attendre** | `6` secondes |
   | 6 | · **Obtenir le contenu de l'URL** | `https://TON-SERVEUR/api/jobs/[id]` avec le même en-tête |
   | 7 | · **Obtenir la valeur du dictionnaire** | Clé : `status` |
   | 8 | · **Si** `status` = `done` | → **Obtenir le contenu de l'URL** sur `https://TON-SERVEUR/api/jobs/[id]/export?format=txt` puis **Afficher le résultat**, puis **Arrêter le raccourci** |
   | 9 | **Afficher une alerte** | « Toujours en cours, ouvre l'app pour suivre » |

La boucle laisse environ 90 secondes au serveur, ce qui couvre la grande
majorité des vidéos. Au-delà, ouvre l'app : le travail continue côté serveur et
apparaît dans l'historique.

## Astuces

- **Widget** : ajoute le raccourci à l'écran d'accueil pour lancer une
  traduction en un appui.
- **Dis-le à Siri** : « Dis Siri, traduire en français » après avoir copié un
  lien.
- Le lien peut contenir du texte autour (« Regarde ça 😀 https://… ») : le
  serveur extrait l'URL tout seul.
- Une vidéo déjà traduite ressort instantanément du cache.

## En cas de souci

| Symptôme | Cause probable |
|---|---|
| « Clé d'accès invalide » | `APP_API_KEY` défini côté serveur mais absent de l'en-tête `X-API-Key` |
| « Cette vidéo est privée ou protégée » | la plateforme demande une session → configure `YTDLP_COOKIES_FILE` (voir le README) |
| Le raccourci n'apparaît pas dans Partager | l'option **Afficher dans la feuille de partage** n'est pas activée, ou le type d'entrée « URL » a été décoché |
| Rien ne se passe à l'ouverture de l'app | vérifie que l'adresse du serveur est joignable depuis le téléphone (Wi-Fi, tunnel ou hébergement) |
