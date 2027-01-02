# Jarvis du DJ : philosophie et architecture

Vision de Twill (31/12/2026) : une petite fenêtre ouverte à côté de Rekordbox. Le
DJ dit où il veut emmener la salle ; elle répond **quel morceau, à partir d'où,
avec quelle technique, à quel moment, et pourquoi**. Le DJ garde les mains.

## 1. Le principe : une raison derrière chaque geste

Un bouton n'a pas de sens seul. Une boucle peut servir à gagner du temps, à faire
monter la tension ou à changer de tempo. L'unité à apprendre n'est donc pas la
technique, mais la phrase complète :

    SITUATION  +  INTENTION  ->  GESTE  ->  EFFET
    « le drop est passé, la salle fatigue »  +  « reposer sans vider la piste »
      ->  sortir sur le break, morceau mélodique au même tempo, sans kick 16 temps
      ->  énergie 8 -> 5, prête à remonter

Conséquences :

1. On n'apprend jamais « A puis B ». On apprend ce que B change par rapport à A
   et au set, et pourquoi c'était le moment.
2. Une suggestion sans raison ne s'affiche pas.
3. Quand la raison n'est pas claire, l'agent la **demande** au lieu de l'inventer.

Les recherches publiées décrivent *ce que* font les DJ (tempo, points d'entrée,
[analyse de 1 557 mixes](https://arxiv.org/abs/2008.10267)) ou imitent leurs
faders ([réseau entraîné sur des mixes](https://arxiv.org/abs/2110.06525v1)). Aucun
travail trouvé sur le *pourquoi* des gestes : c'est notre terrain.

## 2. La boucle

    ÉCOUTER         SITUER            VOULOIR          PLANIFIER         PROPOSER
    quel morceau,   énergie, élan,    ce que le DJ     3 plans complets  1 ligne
    quelle mesure   fatigue, style    demande          vérifiés          lisible
         ^                                                                 |
         +-------- APPRENDRE : qu'a-t-il fait, pourquoi, quel effet <------+

## 3. Les intentions

Huit boutons, pas un clavier : on ne tape pas en jouant.

| Intention | Ce qui change dans le set | Morceau cherché | Techniques naturelles |
|---|---|---|---|
| **Monter** | énergie +1 à +2 | plus dense, même ambiance | drop sur drop, échange de basses |
| **Tenir** | rien | proche des 5 derniers | long mélange, clé compatible |
| **Reposer** | énergie -2 à -3, tempo gardé | mélodique, peu de kick | sortie sur break, écho |
| **Préparer un coup** | creux court, puis pic | break long + gros drop | boucle qui raccourcit, silence |
| **Choquer** | rupture nette | contraste fort, mot ou riff connu | coupe franche, jeu de mots, faux drop |
| **Changer de style** | ambiance et famille | pont entre deux styles | rapport de tempo, percussion seule |
| **Changer de tempo** | +33 %, -25 %, x2 | tempo lié par un rapport | boucle 3 contre 4 |
| **Finir** | descente en paliers | mélodique, connu | long mélange, fin naturelle |

Les guides de DJ se rejoignent sur un point : enchaîner montée, pic et repos
([deux ou trois morceaux pour récupérer](https://dj.studio/blog/anatomy-great-dj-mix-structure-energy-flow-transition-logic)),
et éviter la montée sans fin. Nos données vont dans ce sens (énergie proche du
niveau du set, qui monte au début et redescend à la fin), sur un petit échantillon.
La recherche sur le « groove » ajoute que l'envie de bouger est la plus forte pour
une complexité rythmique **moyenne**
([courbe en U inversé](https://pmc.ncbi.nlm.nih.gov/articles/PMC4165312)) :
une mesure de syncope rejoindra la fiche des morceaux.

## 4. Les techniques, avec leur raison

Chaque technique est une fiche vérifiable : conditions, gestes, moment, raison,
risque. L'agent n'en propose une que si ses conditions sont **mesurées** vraies.

| Technique | Quand (conditions) | Pourquoi | Risque |
|---|---|---|---|
| Mélange long | tempo à 3 %, clé proche, outro et intro de 16+ mesures | garder l'élan | ennui si répété |
| Échange de basses | deux kicks calés, début de phrase | un seul grave, choc net | trou si raté d'un temps |
| Drop sur drop | deux drops alignés à la mesure | surprise et puissance | clés qui se heurtent |
| Sortie sur break | A en break, B entre avec son kick | relance sans effort | B trop faible |
| **Prêt en boucle** | B a un hot cue en boucle et un drop à 32 mesures au plus | attendre le moment idéal, drop à la fin d'une partie de A | attente trop longue si la salle l'entend |
| Boucle qui raccourcit (4, 2, 1, 1/2) | 8 à 16 mesures avant un drop | tension | lasse après deux fois |
| Écho puis coupe | fin de phrase, clés incompatibles | cacher un changement brutal | perte d'énergie |
| Coupe franche | premier temps d'une phrase | choquer | perd la piste si gratuit |
| **Boucle 3 contre 4** | B = 4/3 du tempo de A | changer de vitesse sans casser la danse | hors temps si la boucle glisse |
| Moitié / double | B = 2 fois A | ouvrir vers la bass music | énergie qui chute |
| **Jeu de mots** | un même mot chanté dans A et B | faire crier la salle | tempo et clé à respecter |

### Le changement de tempo, démontré

Trois temps à la vitesse V durent 3 x 60 / V. Quatre temps à 4V/3 durent
4 x 60 x 3 / (4V) = 3 x 60 / V. **C'est la même durée** : une boucle de 3 temps du
morceau lent tient exactement dans une mesure du rapide.

| Depuis | + un tiers | - un quart | + moitié |
|---|---|---|---|
| 105 | 140 | | 157,5 |
| 120 | **160** | 90 | 180 |
| 128 | 170,7 | 96 | |
| 150 | | 112,5 | |
| 160 | | **120** | |

Déroulé : 1) poser la boucle de 3 temps sur A, premier temps de phrase ; 2) lancer B
à son tempo, son « un » sur le « un » de la boucle ; 3) laisser 4 mesures, l'oreille
adopte le nouveau rythme ; 4) couper le grave de A, puis A. Les DJ appellent cela
un morceau pivot ; un
[article sur la boucle comme pivot](https://www.cambridge.org/core/product/0B4FE501A63DF7B5D6B5D01167795990/core-reader)
décrit la même idée. Une boucle de 3 temps longtemps superposée devient un effet
gênant : elle doit rester courte.

Dans ta bibliothèque, à 3 % près : **50 %** des morceaux ont au moins 5 partenaires
à + un tiers, **92 %** à - un quart, 18 % à + moitié. La technique est donc presque
toujours disponible pour redescendre, une fois sur deux pour accélérer.

Sur le FLX4, Twill pose la boucle de 3 temps à la main : **Loop In, puis Loop Out
3 temps plus tard**. Quantize activé la garde juste.

## 5. Phrases et paroles

Deux sens de « phrasing », les deux comptent.

**Les phrases musicales** : 8, 16 ou 32 mesures. Un bon enchaînement fait tomber le
début de phrase de B sur celui de A. Nous avons déjà les mesures, les sections et
les micro-coupures : reste à en déduire la longueur de phrase et à calculer « lance
B dans 12 mesures ».

**Les paroles** (jeu de mots) : connaître chaque mot, son instant et son poids.

    morceau -> partie avec voix -> mots datés -> accroche, refrain, mots forts
      -> index de la bibliothèque : « où chante-t-on "party" ? »
      -> ponts possibles : A finit par « everybody », B commence par « everybody »

Constat de la recherche : Whisper date mal les mots seul ;
[WhisperX](https://www.arxiv.org/pdf/2303.00747) les recale au phonème, et une
étude de 2025 montre que [séparer la voix aide surtout à trouver où elle est](https://arxiv.org/html/2506.15514v1).
626 de tes 1 549 morceaux ont une voix marquée : c'est le corpus à traiter, avec la
carte graphique (GTX 1660 Ti). Les paroles restent sur ta machine.

## 6. La fiche d'un morceau

| Connaissance | État |
|---|---|
| Tempo, grille, mesures | fait |
| Clé | fait (Rekordbox, sinon 57 % exacte) |
| Sections, drops, micro-coupures | fait |
| Énergie, ambiance, vecteur | fait |
| Longueur de phrase, points d'entrée et de sortie classés | fait dans le planificateur, avec tes hot cues 1 à 3 comme entrées |
| Énergie **par section** (un morceau n'est pas un seul niveau) | à faire |
| Syncope, présence du kick, grave seul, percussion seule | à faire |
| Mots datés, accroche, refrain | à faire |
| Comment les autres DJ s'en servent (moment, durée, partie) | en collecte |
| Comment **toi** tu t'en sers (gestes, boucles, cues) | données présentes |

## 7. Le cerveau : trois étages

**Choix comparés**

| Approche | Pour | Contre |
|---|---|---|
| Règles seules | sûres, explicables | rigides, ne connaissent pas ton goût |
| Un grand réseau de bout en bout | souple | données trop rares, raisons invisibles |
| Un modèle de langage qui décide | parle bien, comprend une demande | trop lent en direct, invente des faits |
| Apprentissage par récompense | apprend l'effet réel | il faudrait des milliers de soirées |
| **Mélange en étages** (choisi) | chaque étage se teste seul | plus de pièces |

1. **Le goût** : un modèle appris note chaque morceau pour un but donné. Logique
   générale venue des sets des autres, puis réglage sur les tiens.
2. **Le plan** : un planificateur combine morceau, point d'entrée et technique, et
   **vérifie** chaque plan sur les grilles (durée, phrase, clé, voix sur voix).
   [DJustify](https://arxiv.org/pdf/2610.33434) suit la même idée : proposer,
   puis vérifier sur des ancres musicales.
3. **La parole** : une phrase courte construite à partir des faits mesurés. Un
   modèle de langage peut servir **avant** ou **après** le set (préparer,
   débriefer), pas pendant.

## 8. Savoir ce qui joue, à la mesure près

| Voie | Précision | Verdict |
|---|---|---|
| Historique Rekordbox | morceau, environ 1 min de retard | déjà là, trop lent seul |
| Gestes MIDI du FLX4 | instant exact de chaque bouton | déjà là |
| **Écouter la sortie du PC** | morceau **et** position, en quelques secondes | **choisi** : `align.py` sait déjà le faire |
| Lire la mémoire de Rekordbox ([rkbx_link](https://github.com/grufkork/rkbx_link)) | parfaite | licence payante, casse à chaque version : plan B |
| Pro DJ Link | parfaite | matériel de club, pas le FLX4 |

Le son dit *quoi et où*, le MIDI dit *ce que tu viens de faire*. Ensemble ils
donnent l'état des deux platines sans toucher à Rekordbox.

## 9. Apprendre les raisons

1. **Situation** : pour chaque geste d'un set enregistré, noter la section, la
   place dans la phrase, l'énergie du set, son élan, le temps depuis le dernier pic.
2. **Effet** : ce que la musique est devenue 8, 16 et 32 mesures après.
3. **Regrouper** : les gestes de même situation et de même effet forment une
   *raison* candidate (« boucle courte + 8 mesures avant un drop = tension »).
4. **Demander** : après le set, 5 questions au plus, sur les gestes ambigus. « À
   42:10 tu as bouclé 4 temps pendant 16 mesures : tension, attente, ou tu
   cherchais le suivant ? » Tes réponses valent plus que mille exemples devinés.
5. **Chez les autres** : le son de quelques centaines de sets donne la partie
   jouée et la durée ; il est supprimé après mesure.

### Ce que dit déjà le set du 11/09 (42 passages lus sur 49)

`app/engine/set_story.py` suit l'aiguille : chaque hot cue donne une place exacte,
puis tempo, sauts et boucles la font avancer. Un seul set : ce sont des pistes.

- **Une longue boucle garde le morceau suivant prêt**, jusqu'au bon moment : « comme
  une sauce préparée à l'avance » (Twill, 01/01). L'app lisait l'inverse : 802 de ses
  1 144 hot cues sont des boucles enregistrées (4 à 32 temps, surtout au début), donc
  le pad lance la boucle et le bouton en sort. Relecture corrigée : basses coupées à
  la sortie 15 fois, rendues dans les 15 s 13 fois. Reste flou : 22 passages sur 43
  semblent encore finir boucle active.
  Mesuré sur 26 cas : l'attente dure 9 à 44 s (18 en général, 107 au plus), la boucle
  fait surtout 8 ou 32 temps, puis l'ancien morceau reste encore 11 à 40 s.
  **Fait** : « prêt en boucle » dans les plans, le set préparé et le son. B tourne au
  moins 8 mesures, basses coupées, puis est libéré pour que son drop tombe à la fin
  d'une partie de A. 279 morceaux ont une boucle qui le permet. A n'est plus figé
  plus de 16 mesures. À juger à l'oreille.
- **Effets = mélange.** 93 % de ceux que la salle entend tombent quand les deux
  morceaux jouent.
- **Sauts = morceau qui part.** 85 % dans sa dernière minute ; la salle en entend
  environ la moitié. Raison à demander.
- **Sortie près d'un changement de B** : 11 sorties sur 29 à moins de 8 temps d'une
  nouvelle partie de B (38 %, contre 22 % au hasard), 8 fois sur 11 un drop.
  Trop peu de cas pour conclure.
- **Hot cues de la bibliothèque** (538 morceaux) : pad 1 au début ; pad 7 vers 58 %
  du morceau, près d'une fois sur deux dans un break. Réponse de Twill : chaque
  cue est posé pour une raison propre au morceau, aucun pad n'a de sens fixe.
  L'usage de chaque cue s'apprendra morceau par morceau.

**Suivre l'aiguille en direct** : 4 053 gestes utiles sur 449 464, 16 ms par calcul.
Place connue 67 % du temps si les boucles sont bien lues, 23 % si l'on se méfie de
celles de plus de 30 s. Sans contrôleur, la meilleure estimation se trompe de 50 s
une fois sur deux : la petite fenêtre propose donc plusieurs moments de sortie.

« Entendu » vient du volume et du crossfader, pas des EQ ni du filtre.

## 10. La fenêtre

    +-----------------------------------------------+
    | JOUE  Computerula   mes. 96/216   énergie 8,2 |
    | [Monter][Tenir][Reposer][Préparer][Choquer]   |
    | [Style][Tempo][Finir]                         |
    |-----------------------------------------------|
    | 1  Putin Drop            dans 12 mesures      |
    |    entre à 1:41 (drop) · échange de basses    |
    |    parce que : énergie +1, même ambiance      |
    | 2  ...                                        |
    | 3  ...                                        |
    +-----------------------------------------------+

Règles : toujours au-dessus, jamais devant ; trois propositions au plus ; lisible à
un mètre dans le noir ; aucun son ; rien ne se lance seul ; si elle doute, elle se
tait. Une seule touche pour « pas ça ».

## 11. Comment savoir si c'est bon

| Brique | Mesure | Seuil pour avancer |
|---|---|---|
| Goût | vrai suivant parmi des intrus du même style et tempo | mieux que 63 % (premier essai) |
| Points d'entrée | à la bonne phrase face à tes cues et aux sets | 80 % |
| Plans | calage vérifié sur le son rendu | 95 % à moins de 20 ms |
| Position en direct | erreur de mesure | moins d'une mesure, en 10 s |
| Raisons | accord avec tes réponses | 70 % |
| Utilité | propositions suivies pendant un vrai set | tu décides |

**Calage, mesuré le 01/01.** L'outil : 40 vrais morceaux étirés de 2 à 6 %, erreur
médiane 2 ms, 95 % sous 3,5 ms. Les grilles : sur 450 morceaux au kick assez net pour
juger, 36 (8 %) ne tombent pas dessus, la plupart d'un demi-temps, presque toutes
venues de Rekordbox. C'est là que SYNC et les plans sonneraient faux. Liste :
`python tools/check_grids.py`. Les 1 093 autres ne sont pas jugés (kick trop flou).
L'app s'en sert (`engine/grids.py`) : alerte dans le Mixer et la petite fenêtre, et ces
morceaux sont évités dans un set préparé. Une grille corrigée dans Rekordbox est reprise
au démarrage ou à Sync Library : avant, l'app gardait pour toujours celle du premier jour.

## 12. Étapes

1. **Planificateur** : moteur fait (`app/engine/planner.py`), testé ; affiché
   dans le Mixer avec les 8 intentions ; reste à le faire juger à l'oreille.
2. **Intentions** : fait dans le Mixer. Elles choisissent aussi les morceaux
   proposés : sur 150 morceaux, Monter donne +1,1 d'énergie (bon sens 91 %),
   Reposer -1,5 (87 %). Changer de style quitte le dossier, Changer de tempo ne
   garde que les tempos qui se rejoignent. Dosage à juger par Twill.
3. **Tes raisons** : set du 11/09 lu (`app/engine/set_story.py`), premières
   habitudes mesurées ; questions posées, réponses attendues.
4. **Goût général** : plafond atteint avec les extraits de 30 s (01/01, 9 106
   enchaînements de 2 525 sets) : ambiance seule 61,2 %, tout ensemble 62,3 %,
   comparaison apprise 62,2 %. Mémoire utile : 6 à 12 morceaux (60,4 % avec un seul,
   62,5 % avec 12, rien de plus au-delà). Plus d'extraits n'apporteront rien : il
   faut savoir quelle partie est jouée, et pourquoi. Confirmé sur 35 544
   enchaînements : apprendre sur 1 500 donne 65,1 %, sur 26 600 donne 65,2 %, et la
   même logique vaut pour dix styles (63 à 72 %). Trois mois de sets commentés
   suffiront donc pour apprendre celle de Twill.
   Étude des 219 010 sets et de deux enregistrements : [ETUDE_SETS.md](ETUDE_SETS.md). Les
   paires sont personnelles (26 % chez le même DJ, 9 % chez un autre, 7 % au hasard), et
   les basses de B arrivent sur son drop. Six changements proposés, à faire juger. Twill,
   lui, rend les basses plus tôt et laisse les deux jouer 65 % du temps : question
   ajoutée au bilan d'après-set (`debrief`).
5. **Oreille en direct** : MIDI relié à la petite fenêtre (`engine/follower.py`),
   qui compte alors les mesures avant la sortie. Set du 11/09 rejoué : place donnée
   74 % du temps, sûre 32 % (doute sur les boucles). À essayer avec le vrai FLX4.
   **Oreille** (`engine/ear.py`, 01/01) : 12 secondes de son suffisent pour nommer le
   morceau et l'endroit, sans connaître le tempo. Examen sur toute la bibliothèque (1 543
   morceaux), joués de -5 à +5 %, environ une seconde de calcul :

   | 60 extraits de chaque | Juste | Muette | Faux |
   |---|---|---|---|
   | Un morceau seul (59) | 54 | 5 | 0 |
   | Deux morceaux ensemble (59) | 39 (l'un des deux) | 20 | 0 |
   | Morceau jamais appris (60) | 3 (même titre, autre fichier) | 56 | 1 |

   Place dans le morceau, sur les 54 : 37 justes à 1 s près, 16 non dites (passages qui
   se répètent), 1 fausse.

   En direct elle écoutera sans arrêt : se taire un instant ne coûte rien. Reste :
   capter le son du PC (un petit outil à
   ajouter, avec l'accord de Twill), essayer avec le vrai FLX4.
6. **Fenêtre** : version simple faite (`ui/copilot_window.py`, bouton « Petite
   fenêtre » dans Live) : morceau joué, 8 intentions, 3 propositions avec sortie,
   entrée et raison. La place dans le morceau est inconnue tant que l'écoute en
   direct manque : trois moments de sortie sont donnés. À essayer avec Rekordbox. React ensuite.
7. **Paroles** : outil écrit (`engine/lyrics.py`) : mots datés, recherche d'un mot,
   mots communs à deux morceaux. Pas encore lancé : 394 morceaux à voix claire,
   environ une nuit de calcul. Limite vue : le détecteur, fait pour la parole, rate
   une partie du chant (8 s trouvées sur 228 dans « Hot In Here ») ; séparer la voix
   d'abord sera sans doute nécessaire.
8. **Agent** : il enchaîne seul en répétition, jugé à l'oreille, avant tout public.
   Première moitié faite : `engine/rehearsal.py` prépare un set entier sur le papier
   (morceaux, moments, techniques, raisons) en interrogeant le copilote de proche en
   proche ; une impasse est défaite. Essai sur 3 départs : 20 minutes en 11 ou 12
   morceaux, 81 à 177 s chacun. L'arc (tenir, monter, reposer, monter, finir) est un
   choix de départ, à juger par Twill.
   Seconde moitié : `engine/mixdown.py` en fait un fichier son neuf. Chaque morceau
   entre au tempo de l'autre, hauteur gardée, puis revient au sien en 16 mesures ; une
   seule basse à la fois ; boucles, coupes et échos suivent les étapes du plan. Calage
   mesuré sur le son de morceaux fabriqués : moins de 20 ms. Pas encore essayé sur de
   vrais morceaux : attend l'accord, puis l'oreille, de Twill. Les
   boucles de 111 s vues au premier essai n'existent plus : c'est B qui attend.

## 13. Risques

- **Copier la moyenne** : le goût général reste un départ, tes sets priment.
- **Fausse assurance** : chaque fait affiché est mesuré ; sinon la ligne disparaît.
- **La salle** : le système ne la voit pas. C'est toi qui la lis, l'intention passe
  par ton bouton. Un micro ou une caméra viendrait plus tard, avec ton accord.
- **Droits** : usage personnel, son des autres supprimé après mesure. À revoir
  avant toute vente, y compris pour les paroles et les données des sites.
