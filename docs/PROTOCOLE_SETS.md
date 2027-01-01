# Protocole : tes sets commentés

But : que l'agent apprenne **pourquoi** tu fais un geste. Les gestes et les morceaux
sont déjà enregistrés ; il manque ton raisonnement.

Rythme : 4 sets de 40 à 60 min par semaine, pendant 3 mois, soit environ 52 sets.

## Avant (1 minute)

Lance l'enregistrement et dis à voix haute :
1. la date et le style,
2. le public que tu imagines (« fin de nuit, salle chaude »),
3. ton plan (« je démarre calme, pic vers 30 min »).

## Pendant : trois mots, pas une explication

**Intention, geste, raison.** Exemples :
- « Je monte. Boucle. Son drop arrive. »
- « Je repose. Break. Ils sont cuits. »
- « Raté. Trop tôt. »

- Parle juste avant de lancer le morceau suivant, ou juste après.
- Mains occupées : ne dis rien, tu le diras après le set.
- N'explique pas en détail en jouant : d'après la recherche, penser à voix haute ne
  change pas la performance, mais devoir s'expliquer la change.

Mots d'intention, toujours les mêmes : **monter, tenir, reposer, préparer, choquer,
style, tempo, finir**.

## Après (5 à 10 minutes, tout de suite)

1. Tes 3 meilleurs moments, et pourquoi.
2. Tes 2 ratés, et ce que tu aurais dû faire.
3. Les questions de l'app, 5 au plus, sur les gestes qu'elle n'a pas compris.

C'est ici que tu expliques longuement.

## La semaine

| Set | Contenu |
|---|---|
| 1 et 2 | Libres, commentés |
| 3 | À thème : une intention rare (choquer, changer de tempo, changer de style) |
| 4 | **Sans parler.** Il sert d'examen : l'agent ne s'entraîne jamais dessus. Il montre aussi si parler change ta façon de jouer |

À chaque set, au moins la moitié de morceaux différents du set précédent. Celui du
11/09 compte 49 passages mais seulement 24 titres.

## Est-ce assez ?

| Pour apprendre… | Assez ? |
|---|---|
| Tes goûts (quel morceau ensuite) | Oui, déjà : 47,3 % dans le top 10 avec 9 sets, 49,7 % avec 37 |
| Tes habitudes et leurs raisons | Oui : 850 à 1 250 passages, soit 100 à 150 par intention si elles sont équilibrées |
| Les intentions rares | Seulement avec les sets à thème |
| Un modèle entraîné uniquement sur toi | Non. Le goût général vient des sets collectés, les tiens l'adaptent |
| La réaction d'une salle | Non : chez toi, il n'y a pas de public. Il faudra quelques vraies soirées |

Calcul : le set du 11/09 donne 42 passages lisibles en 104 min, soit 24 par heure,
pour 35 à 52 heures de musique.

## Rendez-vous

- **Set 1** : 5 minutes d'essai. Entend-on ta voix malgré la musique ?
- **Semaine 2** (8 sets) : les enregistrements sont-ils exploitables ?
- **Semaine 6** (24 sets) : première version, comparée aux sets sans parole.
- **Semaine 13** : examen. Objectif : retrouver ta raison 7 fois sur 10.

Si la semaine 6 ne montre aucun progrès, on change le protocole, pas ton rythme.

## Matériel

- Tes Galaxy Buds 4 Pro : micro près de la bouche. Connecte-les **avant** d'ouvrir
  l'app, puis choisis-les dans Live. Vérifie que Rekordbox sort toujours sur le FLX4.
- Ta voix reste sur ton PC.

## À construire avant la reprise

1. ✅ Bouton « Ma voix » dans Live, éteint par défaut, calé sur les gestes. Le
   fichier son est rangé à côté du set.
2. ✅ Transcription sur le PC (`engine/commentary.py`) : commence seule une fois
   Rekordbox fermé, et range tes phrases avec leur heure dans `<set>.paroles.txt`.
   Essai avec une voix de synthèse sur de la hard techno : les 5 passages trouvés
   même à volume égal ; texte juste avec une voix plus forte que la musique
   (12 dB), une erreur à 3 dB. Environ 15 s par passage. Reste à essayer ta vraie
   voix avec les Buds.
3. ✅ Écran d'après-set : 5 questions au plus dans Live après la sauvegarde, réponses
   au clavier gardées dans le fichier du set. Réponses à la voix : plus tard.
4. Fichiers plus légers : 74 Mo pour le set du 11/09, 41 Mo écrit de façon compacte
   (✅ nouveaux sets), 3 Mo s'il est compressé.

## Sources

- Fox, Ericsson et Best (2011), 94 études : <https://www.scilit.net/publications/fd32bf2e87168d96dc9f3d746de28f40>
- Rappel juste après, sur enregistrement, chez des solistes de jazz : <https://egrove.olemiss.edu/etd/1088>
