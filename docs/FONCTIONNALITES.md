# Fonctionnalités : la liste de référence

Liste de référence, à jour au 31/12/2026. Elle sert de cahier des charges à la
nouvelle interface : une fonction marquée « garder » doit s'y retrouver.
Décision du 31/12/2026 : **seul FMA est retiré** (jamais utilisé). Celles qui n'apportaient
rien sont à refaire avec une meilleure méthode ([ARCHITECTURE_AGENT.md](ARCHITECTURE_AGENT.md)).

## 1. Fonctions IA

Mesure utilisée : sur 561 enchaînements réels que le modèle n'avait pas vus,
le vrai morceau suivant est-il dans les 10 premiers proposés ?

| Fonction | Marche ? | Mesure | Décision |
|---|---|---|---|
| Suggestions apprises des sets Rekordbox | Oui | 48,5 % | **Garder**, moteur unique |
| Live : que jouer ensuite | Oui, 20/20 morceaux reconnus | même moteur | **Garder** |
| Setlist automatique | Oui | même moteur | **Garder** |
| Structure (intro, break, drops…) | Oui, 1529 / 1549 morceaux | vérifiée à l'œil sur une cinquantaine | **Garder** |
| BPM, grille, Sync | Oui | BPM à 0,1 près sur 38 / 40 ; Sync 0 à 3 ms | **Garder** |
| Discovery (Deezer) | Oui | 20 titres en 1 à 5 s | **Garder** |
| Téléchargement par recherche | Oui | vérifie la durée et la version avant de télécharger | **Garder** |
| Recherche Spotify + Deezer | Oui | fautes de frappe tolérées | **Garder** |
| Enregistreur de set (FLX4) | Oui : 49 morceaux, 449 464 gestes le 11/09 | 73 Mo pour un set, gestes en double | **Garder**, alléger |
| Votes 👍 / 👎 | Oui | 2 votes manuels à ce jour | **Garder**, un seul usage : corriger les suggestions |
| Tonalité (hors Rekordbox) | Mieux | 57 % exactes, 77 % exactes ou compatibles (175 morceaux) ; avant 49 % et 64 % | **Garder**, Rekordbox prioritaire |
| Énergie | Oui, refaite | de 0,2 à 9,6 ; suit bien les styles | **Garder** |
| Ambiance (sombre, agressif, hypnotique, voix, mélodique) | Oui | +3 points dans le top 10 quand on ignore les dossiers | **Garder** |
| L1 Empreintes audio | Faussé : du calcul de secours étiqueté CLAP | 13,0 % sans, 12,7 % avec ; vrai CLAP : aucun gain | **Refait** : `engine/mood.py` |
| L2 Co-occurrence 1001tracklists | À l'arrêt | 12,7 % avec et sans ; 62 morceaux de la bibliothèque concernés | **Remplacée** par la logique des sets, sans titres |
| L4 Modèle siamois | Oui | 0,7 % seul ; 13,0 % sans, 12,7 % avec | **Refaire** : lire tout le set, pas deux morceaux |
| Ancien score de transition | Oui | 12,7 % contre 46,7 % pour le nouveau moteur privé de l'historique | **Garder** en secours sans historique |
| Scraping 1001tracklists (page Discover, connexion) | **Non** : le site exige une vérification humaine | 0 set récupéré | **Remplacer** la source : MusicBrainz, YouTube, MixesDB |
| Pipeline d'entraînement, enrichissement auto | **Non**, dépend de 1001tracklists | | **Garder**, à brancher sur les nouvelles sources |
| setlist.fm | Oui | 4 sets, ne servait que L2 | **Garder** en complément |

Le 46,7 % utilise des poids appris sur les sets d'un seul DJ, qui range ses
morceaux par style : un autre utilisateur aura sans doute moins. Sans la notion
de dossier, le même moteur fait 15,7 %, encore devant l'ancien score.

## 2. Fonctions validées à retrouver dans la nouvelle interface

**Mixer** : bibliothèque filtrable · suggestions avec leur raison, basées au choix sur l'historique, le tempo, la clé,
le dossier ou l'ambiance · deux decks ·
ruban de structure et forme d'onde colorée · Play / Pause immédiat · cues
enregistrées, numérotées, touches 1 à 8 · Sync tempo + temps · volume par deck et
crossfader · 8 intentions qui orientent les suggestions et le plan de transition (sortie, entrée, technique, raison, gestes, hot cue) · bouton « Passer sur A » pour enchaîner sans couper le son · votes F / D / X · espace et Début.

**Live** (Record y est intégré) : petite fenêtre à côté de Rekordbox (8 intentions, 3 propositions avec leur plan) · morceau joué détecté · suggestions avec raison ·
déroulé du set · message clair quand un dossier manque à la bibliothèque · bouton
« Enregistrer le set » : morceaux + gestes du contrôleur + voix du DJ (au choix), questions après le set, fenêtre de sauvegarde
(dossier, nom, date et numéro automatiques).

**Library** : tri, filtres, recherche · BPM, clé, Camelot, kbps · Sync · édition
d'un morceau (BPM verrouillable, note, genre, tags, cues) · doublons · corbeille
30 jours · export M3U8, Rekordbox XML, Serato · réanalyse · vue « Analyser » (un
fichier ou un dossier, pause, arrêt, journal d'erreurs).

**Download** : URL YouTube, SoundCloud, Spotify, Deezer · recherche par mots-clés ·
choix des morceaux avant téléchargement · resynchronisation d'une playlist, ordre
conservé · navigateur intégré · pause et arrêt.

**Setlist** : génération, verrouillage, réordonnancement, sauvegarde, export.

**Discovery** : style libre, morceaux de départ, garder / rejeter, envoi vers
Download, écoute d'un extrait.

**Home** : compteurs et derniers imports.

**Paramètres** : dossiers, Spotify, thème, réparation de fichiers, sauvegardes.

**Transversal** : tâches de fond visibles · raccourcis clavier · édition Lite et
mises à jour · aucune écriture dans les fichiers audio lors d'un scan.

## 3. Regroupements faits le 31/12/2026

- **Record dans Live** et **Analyze dans Library** : deux pages de moins, aucune
  fonction perdue.

## 4. Prévu ensuite

- Identité des morceaux branchée partout (doublons, Discovery, sets).
- Enregistrements de set compressés.
- Agent DJ : s'appuie sur l'enregistreur, la structure et les grilles de temps.
- Interface React, en dernier, une fois la base solide.
