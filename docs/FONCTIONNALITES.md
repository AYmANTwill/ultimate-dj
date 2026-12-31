# Fonctionnalités : ce qui reste, ce qui part

Liste de référence, à jour au 31/12/2026. Elle sert de cahier des charges à la
nouvelle interface : une fonction marquée « garder » doit s'y retrouver.
Rien n'est supprimé tant que la colonne « Décision » n'est pas validée.

## 1. Fonctions IA

Mesure utilisée : sur 561 enchaînements réels que le modèle n'avait pas vus,
le vrai morceau suivant est-il dans les 10 premiers proposés ?

| Fonction | Marche ? | Mesure | Décision proposée |
|---|---|---|---|
| Suggestions apprises des sets Rekordbox | Oui | 48,5 % | **Garder**, moteur unique |
| Live : que jouer ensuite | Oui, 20/20 morceaux reconnus | même moteur | **Garder** |
| Setlist automatique | Oui | même moteur | **Garder** |
| Structure (intro, break, drops…) | Oui, 1529 / 1549 morceaux | vérifiée à l'œil sur une cinquantaine | **Garder** |
| BPM, grille, Sync | Oui | BPM à 0,1 près sur 38 / 40 ; Sync 0 à 3 ms | **Garder** |
| Discovery (Deezer) | Oui | 20 titres en 1 à 5 s | **Garder** |
| Recherche Spotify + Deezer | Oui | fautes de frappe tolérées | **Garder** |
| Enregistreur de set (FLX4) | Oui : 49 morceaux, 449 464 gestes le 11/09 | 73 Mo pour un set, gestes en double | **Garder**, alléger |
| Votes 👍 / 👎 | Oui | 2 votes manuels à ce jour | **Garder**, un seul usage : corriger les suggestions |
| Tonalité (hors Rekordbox) | Moyen | juste environ une fois sur deux | **Garder**, Rekordbox prioritaire |
| Énergie | **Non** | 87 % des morceaux à 10 / 10 | **Refaire** à partir des niveaux par mesure |
| L1 Empreintes audio | Faussé : du calcul de secours étiqueté CLAP | 13,0 % sans, 12,7 % avec ; vrai CLAP : aucun gain | **Retirer** |
| L2 Co-occurrence 1001tracklists | À l'arrêt | 12,7 % avec et sans ; 62 morceaux de la bibliothèque concernés | **Retirer** |
| L4 Modèle siamois | Oui | 0,7 % seul ; 13,0 % sans, 12,7 % avec | **Retirer** |
| Ancien score de transition | Oui | 12,7 % contre 46,7 % pour le nouveau moteur privé de l'historique | **Retirer** |
| Scraping 1001tracklists (page Discover, connexion) | **Non** : le site exige une vérification humaine | 0 set récupéré | **Retirer** |
| Pipeline d'entraînement, enrichissement auto | **Non**, dépend de 1001tracklists | | **Retirer** |
| FMA Small | Jamais utilisé | 0 morceau | **Retirer** |
| setlist.fm | Oui | 4 sets, ne servait que L2 | **Retirer** |

Le 46,7 % utilise des poids appris sur les sets d'un seul DJ, qui range ses
morceaux par style : un autre utilisateur aura sans doute moins. Sans la notion
de dossier, le même moteur fait 15,7 %, encore devant l'ancien score.

**Effet des retraits** : environ 5 000 lignes de code sur 23 300, environ 1,4 Go de
bibliothèques (PyTorch, transformers, Playwright, Chromium), 604 fiches
d'entraînement cachées, et 6 sections de Paramètres ramenées à une.

## 2. Fonctions validées à retrouver dans la nouvelle interface

**Mixer** : bibliothèque filtrable · suggestions avec leur raison · deux decks ·
ruban de structure et forme d'onde colorée · Play / Pause immédiat · cues
enregistrées, numérotées, touches 1 à 8 · Sync tempo + temps · volume par deck et
crossfader · bouton « Passer sur A » pour enchaîner sans couper le son · votes F / D / X · espace et Début.

**Live** : morceau joué détecté · suggestions avec raison · déroulé du set ·
message clair quand un dossier manque à la bibliothèque.

**Record** : morceaux + gestes du contrôleur · fenêtre de sauvegarde (dossier,
nom, date et numéro automatiques).

**Library** : tri, filtres, recherche · BPM, clé, Camelot, kbps · Sync · édition
d'un morceau (BPM verrouillable, note, genre, tags, cues) · doublons · corbeille
30 jours · export M3U8, Rekordbox XML, Serato · réanalyse.

**Download** : URL YouTube, SoundCloud, Spotify, Deezer · recherche par mots-clés ·
choix des morceaux avant téléchargement · resynchronisation d'une playlist, ordre
conservé · navigateur intégré · pause et arrêt.

**Setlist** : génération, verrouillage, réordonnancement, sauvegarde, export.

**Discovery** : style libre, morceaux de départ, garder / rejeter, envoi vers
Download, écoute d'un extrait.

**Analyze** : analyse d'un dossier choisi.

**Home** : compteurs et derniers imports.

**Paramètres** : dossiers, Spotify, thème, réparation de fichiers, sauvegardes.

**Transversal** : tâches de fond visibles · raccourcis clavier · édition Lite et
mises à jour · aucune écriture dans les fichiers audio lors d'un scan.

## 3. Regroupements proposés

- **Live + Record** : une seule page. Les deux suivent le même set Rekordbox ;
  un bouton « Enregistrer » dans Live suffit.
- **Analyze dans Library** : Sync analyse déjà les nouveaux morceaux ; il reste
  un bouton « Analyser un dossier ».
- **Nouveau** : une liste « Sortir du dossier » à côté des suggestions
  (19 % contre 12,5 % quand le DJ change de dossier, sur 120 cas).

## 4. Prévu ensuite

- Mixer en React dans pywebview, puis les autres pages.
- Énergie refaite, enregistrements de set compressés.
- Agent DJ : s'appuie sur l'enregistreur, la structure et les grilles de temps.
