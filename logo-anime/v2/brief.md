# Outro Tariqa Rajabiya — brief v2

GOAL:    En 4 s, le spectateur reçoit la marque comme une transmission : la silsila (9 noms) et l'écusson du Cheikh,
         posés avec gravité, sans effet. Dernière image : le logo complet, lisible, immobile.
OUTPUT:  HTML/SVG + renderAt(t), capture Playwright/Chromium ; 1080×1920 ; ProRes 4444 alpha (.mov) + MP4 H.264 aperçu.
TIME:    4,00 s × 50 fps = 200 frames ; pas de boucle. Son : percussion de l'intro, fenêtre 0,70→4,70 s,
         frappes à f14 · f46 · f59 · f93 · f107 · f136 · f149 (calage des temps forts).
LOOK:    fond #000 (exigé par l'usage). Logo #FFFFFF. UN accent, testé en 3 valeurs : or #EDB430 · blanc · bleu #1A77C2.
         Lockup = écusson + arc arabe, 460 px de large, centré (zone sûre 9:16 respectée), aucun texte latin.
MOTION:  Courbe signature « qalam » cubic-bezier(0.55, 0, 0.15, 1) (attaque retenue, pose décidée, arrivée douce).
         Courbe caméra cubic-bezier(0.45, 0, 0.55, 1). Unité de temps : 8 frames. Plume : bord de masque 40 unités.
         Sens de rotation unique pour tout : celui de la lecture de l'arc (droite → haut → gauche, anti-horaire).
         Poussée globale 1,000 → 1,015 sur 200 f (seule respiration autorisée pendant la tenue).
SHOTS:
  A · Silsila   f6–f93  les 9 noms s'inscrivent un par un (masque angulaire, décalage 8,5 f, chevauchement 45 %)
                f93–f150 un trait d'accent part de « ar-Rajabiyya », rejoint l'écusson et en fait le tour ;
                         le blanc naît derrière lui, toque et barbe se révèlent dans son sillage ; f150–200 tenue.
  B · Naqsh     f15–f59  un burin grave le contour (blanc, pointe d'accent 6 %) ; f46–f75 la toque est taillée
                         (droite→gauche), f59–f93 la barbe (haut→bas), chaque coupe a un fil d'accent ;
                f93–f149 l'arc se dévoile d'un seul balayage, même fil d'accent ; f149–200 tenue.
  C · Sceau     f15      impression de l'écusson : encre d'accent étalée qui se fixe en 6 f, vire au blanc en 25 f ;
                f21–f95  l'anneau de texte, décalé de +14°, tourne dans une fenêtre fixe et se verrouille
                         (ressort ζ 0,8, un seul tassement ≤ 0,3°) ; f95–200 tenue.
BANNED:  glow/halo (retiré de la v1), particules, dégradés, zoom d'entrée (retiré de la v1), fondu seul, rebond,
         tout qui entre en même temps, rotation libre. Exception C : rotation de 14° max, c'est le geste du sceau.
QA:      stills A f20 f60 f93 f110 f130 f150 f199 · B f30 f59 f75 f93 f120 f199 · C f14 f15 f18 f21 f40 f95 f199 ;
         zoom 100 % sur le départ du trait, les coutures des masques, la jonction or→blanc, la dernière frame
         (doit être identique au logo de référence, IoU de fidélité Launchfilm 0,987).
