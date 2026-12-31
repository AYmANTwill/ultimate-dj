# Vers l'agent DJ : données, identité, ambiance

But final : un agent qui choisit seul la suite d'un set, en suivant l'ambiance
créée par les morceaux déjà passés. Ce document dit de quoi il a besoin, ce qui
existe, et dans quel ordre construire le reste. Mesures du 31/12/2026.

## 1. Vocabulaire

- **Co-occurrence** : compter quels morceaux des DJ jouent dans les mêmes sets.
  Si 200 DJ enchaînent A puis B, l'agent apprend que A et B vont ensemble sans
  avoir à les écouter. C'est utile à partir de milliers de sets ; avec 57, le
  signal est nul.
- **Empreinte de contenu (embedding)** : le son d'un morceau résumé en une liste
  de nombres ; deux morceaux d'ambiance proche ont des listes proches.
- **Empreinte d'identité (Chromaprint)** : une signature qui dit si deux
  fichiers sont le même enregistrement, comme Shazam.

## 2. Pourquoi les couches L1, L2 et L4 n'apportaient rien

| Couche | Ce qui clochait | Ce qu'il faut |
|---|---|---|
| L1 ambiance | Les vecteurs « CLAP » étaient un calcul de secours : 0,98 de similarité entre morceaux au hasard | Vrais vecteurs audio, jugés sur l'ambiance |
| L2 co-occurrence | 57 sets ; 62 morceaux de la bibliothèque concernés | Des milliers de sets, bien identifiés |
| L4 séquence | Entraîné sur L1 et L2 faux, compare deux morceaux isolés | Un modèle qui lit tout le set passé |

Le vrai CLAP, testé seul avec l'historique d'un DJ, n'améliore pas ses 10
premières suggestions. Son intérêt est ailleurs : juger un morceau que personne
n'a encore joué, là où l'historique ne dit rien.

## 3. Identité d'un morceau (fait : `app/engine/identity.py`)

Trois niveaux :

    chanson          « It's That Time »
    enregistrement   original, extended, FISHER Remix, live, karaoké…
    nom              chaque façon de l'écrire, avec sa source

Pour chaque nouveau nom : nettoyage (numéros, pubs, « feat. », accents), lecture
de la version, recherche de quelques candidats par clés courtes, comparaison.
Quatre réponses : même enregistrement, autre version, différent, **à vérifier**.
Un doute n'est jamais fusionné.

Indices, du plus fort au plus faible : code ISRC, empreinte audio, puis titre,
artistes, version et durée.

| Mesure | Ancien système | Nouveau |
|---|---|---|
| Même enregistrement reconnu, Deezer / Spotify, ISRC caché (347 paires) | 97,1 % | 99,7 % |
| Versions différentes fusionnées à tort (201 paires séparées par le nouveau) | 58 % | |
| Paires « identiques » de la bibliothèque confirmées à l'écoute | | 29 / 30 |

La seconde ligne prend le nouveau système comme référence : elle montre l'écart
entre les deux, pas une vérité indépendante.

Vitesse : environ 1 ms par nom dans un catalogue de 35 000 noms.

Limites : les surnoms d'artistes (Marlon Hoffstadt = DJ Daddy Trance) et les
artistes homonymes. MusicBrainz fournit ces alias, à ajouter ensuite.

## 4. Sources de tracklists

1001tracklists exige une vérification humaine : l'app ne la contourne pas.

| Source | Contenu | Accès | Avis |
|---|---|---|---|
| Rekordbox (local) | 74 sets du DJ | Libre | Déjà utilisé, le plus précieux |
| MusicBrainz | Mixes DJ, identifiants, alias | Données principales en domaine public (CC0), téléchargement complet | **En premier** |
| MixesDB | 108 134 pages, électronique | Accord obtenu par Twill. Seule consigne : pas de requêtes trop fréquentes | **Source principale** |
| YouTube | Chapitres et descriptions, avec l'heure de chaque morceau | Par yt-dlp, texte seul | **Complément** : 4 sets sur 18 avaient une tracklist |
| NTS Radio | 1 740 émissions, parfois avec l'heure | Interface publique non documentée | Bon, mais styles variés, peu de hard techno |
| setlist.fm | Concerts et quelques sets | Clé gratuite | Garder en complément |
| djmix-dataset | 1 557 mixes étudiés, issus de 1001tracklists | Aucune licence indiquée | Recherche seulement |
| Discogs | Mixes officiels | Clé gratuite | À étudier |
| lsdb.eu | Livesets hard dance | Refuse les robots d'IA | Écarté |
| trackid.net | Morceaux reconnus dans des sets | Bloque les programmes | Écarté |

### Collecte (fait : `app/engine/sets/`)

    python -m app.engine.sets.collect mixesdb --minutes 600
    python -m app.engine.sets.collect musicbrainz youtube

- Tout va dans `data/sets.db`, à part de la bibliothèque, avec le texte d'origine
  pour pouvoir le relire autrement plus tard.
- Une seule requête à la fois ; 50 mixes par requête chez MixesDB ; au moins 10 s
  de pause, ou deux fois le temps de réponse si le serveur ralentit ; au premier
  refus, 2 minutes d'attente, puis le double ; au cinquième d'affilée, arrêt.
- Reprise là où ça s'est arrêté. Texte seulement, aucun son.
- Un morceau inconnu entre deux titres coupe l'enchaînement : on n'apprend jamais
  un « A puis B » qui n'a pas eu lieu.

### Moment et partie utilisée (`app/engine/sets/align.py`)

- **Moment d'entrée** : écrit dans 49 % des lignes MixesDB (à la minute), et
  toujours sur YouTube et MusicBrainz. Un morceau reste 3 minutes en médiane.
- **Partie utilisée** : écrite nulle part. Il faut le son du set et celui du
  morceau ; `MixPrint.locate()` rend le moment, la partie et la vitesse.
- Mix fabriqué (réponses connues) : 7 morceaux sur 7, à 0,05 s près, 3 absents
  sur 3 refusés. Trois vrais sets : avec la règle « 60 s et score 0,5 », 7
  détections dont 6 sont des morceaux du DJ dans son propre set. Le nombre de
  morceaux manqués n'est pas connu.
- Reste à décider : d'où vient le son des sets. Rien n'est téléchargé.

## 5. Ambiance (fait : `app/engine/mood.py`)

- **Énergie** 0-10 : distorsion, mouvement, brillance, densité, niveau, tempo.
  Médianes : Cloud Techno 0,5, French Touch 1,7, Speedy Garage 5,2, Free Party
  7,6, NIKOLINA 9,6 (l'ancienne donnait 10 partout).
- **Profil** 0-100 : sombre, agressif, hypnotique, avec voix, mélodique, lu par
  le vrai CLAP. **Vecteur** de 512 nombres par morceau.

Test sur les choix réels du DJ, face à des intrus du même tempo :

| Intrus | Hasard | Vecteur seul | Habitudes + clé | + vecteur |
|---|---|---|---|---|
| Même dossier | 50 % | 52 % | 78 % | 76 % |
| Toute la bibliothèque | 50 % | 67 % | 77 % | **81 %** |

L'ambiance remplace le rangement en dossiers, elle ne l'améliore pas. Dans
l'app, sans « Dossier », elle fait passer le top 10 de 29,4 % à 32,4 % ; avec, rien
ne change : elle est donc désactivée par défaut. Reste l'état du set (monte,
tient, redescend), à apprendre avec le modèle de séquence.

## 6. Modèle de séquence

Lit les derniers morceaux (vecteurs, tempo, clé, structure, état du set) et
prédit la suite. Appris sur les milliers de sets, puis réglé sur ceux du DJ : le
style général vient des autres, le goût vient de lui.

## 7. Étapes

1. **Identité** : fait. Reste à l'utiliser dans les doublons, Discovery, la
   co-occurrence et l'import des sets.
2. **Collecte** : en cours (MixesDB, YouTube, MusicBrainz). Entraînement relancé quand assez de nouveaux sets arrivent.
3. **Ambiance** : fait, à vérifier à l'oreille par Twill.
4. **Co-occurrence** refaite sur enregistrements identifiés, tous sites confondus.
5. **Modèle de séquence**, comparé au moteur actuel ; il ne le remplace que s'il
   fait mieux.
6. **Agent** : propose, puis enchaîne seul avec Sync, la structure et les gestes
   appris par l'enregistreur.
