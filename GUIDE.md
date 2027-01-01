# Guide d'utilisation

Comment se servir de l'application, page par page. Pour comprendre l'idée derrière et les
mots du métier (en anglais), commence par
[le guide pour débutants](docs/learn/1-what-a-dj-does.md).

- [Premier lancement](#premier-lancement)
- [Home](#home) · [Library](#library) · [Mixer](#mixer) · [Live](#live) ·
  [La petite fenêtre](#la-petite-fenêtre) · [Setlist](#setlist) · [Discover](#discover) ·
  [Download](#download) · [Settings](#settings)
- [Fiche d'un morceau](#fiche-dun-morceau)
- [Enregistrer un set commenté](#enregistrer-un-set-commenté)
- [Raccourcis](#raccourcis)
- [En cas de problème](#en-cas-de-problème)

## Premier lancement

Il faut Windows 10 ou 11 et Python 3.11 ou 3.12.

```bash
python -m pip install -r requirements.txt
python run.py
```

L'application installe seule ce qui manque (FFmpeg, Node.js). Ensuite :

1. **Settings > Paths** : choisis ton dossier de musique.
2. **Library > Sync Library** : elle écoute tes morceaux. La première fois, compte quelques
   secondes par morceau.
3. **Mixer** : choisis un morceau et regarde les suggestions.

Si Rekordbox 6 ou 7 est sur le même PC, ses BPM, ses clés, ses grilles et ton historique
sont utilisés. **Rien n'est jamais écrit dans Rekordbox.**

> **Tes fichiers audio ne sont pas modifiés par l'analyse.** Tout va dans la bibliothèque de
> l'application.

## Home

![Page Home](docs/images/app-home.png)

Nombre de morceaux, morceaux sans note, doublons, dossier de musique, raccourcis et derniers
ajouts.

## Library

![Page Library](docs/images/app-library.png)

### Le tableau

| Colonne | Sens |
|---|---|
| BPM | Vitesse. Un cadenas indique que tu l'as verrouillée |
| Key, Cam | Clé, et son code Camelot |
| E | Énergie, de 0 à 10 |
| Rating, Genre | Ta note, ton genre |
| kbps | Qualité du fichier. ⚠ : la qualité réelle semble plus basse qu'annoncée |
| Dur | Durée |

Clic sur un titre de colonne pour trier, double-clic pour ouvrir la
[fiche](#fiche-dun-morceau), Ctrl ou Maj + clic pour en choisir plusieurs.

### En haut

- **Morceaux / Analyser** : la vue *Analyser* traite un fichier ou un dossier précis.
- **Sync Library** : ajoute les nouveaux fichiers et oublie ceux qui ont disparu.
- **Doublons**, **Non notés** : filtres. **Résoudre…** aide à choisir quel double garder.
- **Export…** : Rekordbox XML, Serato ou M3U8.
- Recherche par titre, clé (`8A` ou `C minor`), BPM, genre, note.

### Clic droit

Modifier, noter, définir le genre, exporter, réanalyser, retirer de la bibliothèque, ou
supprimer.

Un morceau retiré reste 30 jours dans la corbeille de l'application. **Supprimer fichier(s) ET
DB** efface aussi le fichier du disque : une confirmation est demandée.

## Mixer

![Page Mixer](docs/images/app-mixer.png)

1. Choisis un morceau à gauche : il se charge sur le **Deck A**.
2. À droite, **Best Transitions** propose la suite, avec la raison dans *Pourquoi*.
3. Clique une ligne : elle se charge sur le **Deck B**.

### Choisir ce qui compte

Les boutons **Historique, Tempo, Clé, Dossier, Ambiance** allument ou éteignent chaque
critère. *Ambiance* est surtout utile quand *Dossier* est éteint.

### Dire ce que tu veux

Le menu sous les decks change les morceaux proposés **et** la façon de les amener : Tenir,
Monter, Reposer, Préparer un coup, Choquer, Changer de style, Changer de tempo, Finir.

Le texte à côté donne le plan : quand sortir, où entrer, la technique, la raison, puis les
gestes dans l'ordre. Si rien ne tombe juste, il le dit.

### Écouter

- Le ruban de couleur montre les parties : intro, groove, break, montée (M), drop, outro.
- Clic sur la forme d'onde pour s'y rendre. **+ cue** pose un repère, gardé d'une fois sur
  l'autre.
- **SYNC** met les deux morceaux à la même vitesse, temps sur temps.
- Le curseur du bas passe de A à B.
- **← Passer sur A** : le morceau du deck B devient le morceau en cours, sans couper le son.

### Voter

**F** (👍) ou **D** (👎) sur une suggestion, **X** pour annuler. Un 👎 fait descendre ce
morceau après celui-ci.

## Live

![Page Live](docs/images/app-live.png)

1. Ouvre Rekordbox et joue.
2. **Démarrer la session** : la page affiche le morceau en cours, la suite possible et le set.

Rekordbox annonce un morceau **environ une minute** après son lancement.

**Enregistrer le set** garde les morceaux, tous les gestes du contrôleur (essayé avec un
DDJ-FLX4) et ta voix si tu actives **Ma voix**. À la fin, choisis le nom et le dossier, puis
réponds aux quelques questions.

## La petite fenêtre

![La petite fenêtre](docs/images/app-small-window.png)

Dans Live, clique **Petite fenêtre**. Elle reste au-dessus de Rekordbox : morceau en cours, 8
intentions, 3 propositions avec où sortir, où entrer et pourquoi.

- **Sans contrôleur**, elle donne plusieurs moments de sortie : prends celui qui est encore
  devant toi.
- **Avec le contrôleur branché**, elle compte les mesures, quand elle est sûre de ta place
  dans le morceau.

## Setlist

![Page Setlist](docs/images/app-setlist.png)

Choisis un premier morceau et une longueur, puis **Generate Setlist**. Déplace avec les
flèches, **Lock** pour fixer un morceau, **Regenerate** pour refaire le reste. *Save*, *Load*,
*Export*.

## Discover

![Page Discover](docs/images/app-discover.png)

Décris un style ou ajoute des morceaux que tu aimes, puis **Generate Playlist**. Les titres
que tu possèdes déjà sont écartés. Tes ✓ et ✗ affinent la suite.

L'import depuis 1001tracklists ne marche plus : le site demande désormais une vérification
humaine.

## Download

![Page Download](docs/images/app-download.png)

- **Chercher** par titre ou artiste, même mal écrit, cocher, télécharger.
- **Coller un lien** YouTube, SoundCloud, Spotify ou Deezer. Pour une playlist, tu choisis
  les morceaux avant.
- Si le dossier existe déjà, seuls les nouveaux titres sont pris.

L'application vérifie la durée et la version, et ne prend rien plutôt que de prendre un
mauvais fichier. Ne télécharge que ce que tu as le droit d'utiliser.

Les playlists Spotify demandent un identifiant gratuit :
[developer.spotify.com](https://developer.spotify.com/), à coller dans **Settings**.

## Settings

| Section | Pour quoi faire |
|---|---|
| Appearance, Paths | Thème, dossiers de musique et de téléchargement |
| Spotify API, setlist.fm API | Identifiants, gardés dans le coffre de Windows |
| Interop avec Rekordbox / Serato / Engine | Autoriser l'écriture du BPM dans tes fichiers. **Éteint par défaut** |
| AI · … | Calculs des anciens moteurs, utiles surtout sans historique Rekordbox |
| Réparation des fichiers audio | **Diagnostiquer** compte sans rien changer ; **Réparer** corrige les fichiers que Rekordbox refuse |
| Journal | Messages et erreurs, pour comprendre un problème |

## Fiche d'un morceau

Double-clic dans Library.

- **Note, genre, tags.**
- **BPM** : corrige, divise ou multiplie par 2, ou tape le rythme avec **TAP**. *Verrouiller*
  empêche les prochaines analyses de le changer.
- **Repères** sur la forme d'onde.

Enregistrer écrit dans la bibliothèque. Le fichier audio n'est touché que si tu l'as autorisé
dans Settings.

## Enregistrer un set commenté

C'est ce qui apprendra à l'application **pourquoi** tu fais un geste. Le détail est dans
[PROTOCOLE_SETS.md](docs/PROTOCOLE_SETS.md).

1. Connecte tes écouteurs avec micro, **puis** ouvre l'application.
2. Live : active **Ma voix** et choisis le micro.
3. **Enregistrer le set**, et joue. Trois mots suffisent : « Je monte. Boucle. Son drop
   arrive. »
4. Arrête, sauve, réponds aux questions.
5. Ferme Rekordbox : tes phrases s'écrivent dans un fichier à côté du set.

La voix reste sur ton PC. La transcription demande un modèle à préparer une fois
(`data/models/whisper-turbo-int8`) ; sans lui, le son est simplement gardé.

## Raccourcis

| Touche | Où | Effet |
|---|---|---|
| Ctrl + 1 à 9 | Partout | Aller à une page |
| Ctrl + , | Partout | Settings |
| F, D, X | Mixer | 👍, 👎, annuler |
| 1 à 8 | Deck, après un clic dessus | Aller à un repère |
| Espace, Début | Deck | Lecture ou pause, retour au début |
| Entrée | Recherche | Lancer la recherche |

## En cas de problème

**Une suggestion n'a pas de raison affichée.** L'historique Rekordbox est trop court : un score
plus simple est utilisé.

**Live ne trouve pas mon morceau.** Son dossier n'est pas dans la bibliothèque : ajoute-le dans
Settings > Paths, puis lance Sync Library.

**Un BPM est faux.** Double-clic sur le morceau, ÷2 ou ×2, puis *Verrouiller*.

**SYNC sonne décalé, ou ⚠ « grille à vérifier ».** La grille vient de Rekordbox : corrige-la
là-bas, puis lance Sync Library. L'application reprend la nouvelle.

**Rekordbox refuse un fichier.** Settings > Réparation : *Diagnostiquer*, puis *Réparer*.

**« Spotify error ».** Vérifie tes identifiants dans Settings. Les playlists créées par Spotify
doivent d'abord être ajoutées à ta bibliothèque Spotify.

**Autre chose.** Settings > Journal, puis ouvre une
[issue](https://github.com/AYmANTwill/ultimate-dj/issues) avec le message.
