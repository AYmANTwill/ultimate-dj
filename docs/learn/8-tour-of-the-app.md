# 8. Tour of the app

*Every panel, in the order you would use them. Twenty minutes.*

Not installed yet? See [Install, step by step](install.md). The interface is mostly in French,
with some English: this page translates the labels as it goes.

```mermaid
flowchart LR
    A["<b>Discover</b><br/>find music"] --> B["<b>Download</b><br/>get it"] --> C["<b>Analyse</b><br/>listen to it"] --> D["<b>Library</b><br/>sort it"]
    D --> E["<b>Mixer</b><br/>try transitions"] --> F["<b>Setlist</b><br/>prepare an order"] --> G["<b>Export</b><br/>to Rekordbox"] --> H["<b>Live</b><br/>play, with advice"]
    H --> I["<b>Record</b><br/>keep the set"] -. "teaches the app" .-> E
```

| Panel | In one line |
|---|---|
| [Home](#home) | Where things stand |
| [Discover](#discover) | Find music you do not own yet |
| [Download](#download) | Search, or paste a link, and get the files |
| [Analyse](#analyse) | Speed, key, energy and parts of each track |
| [Library](#library) | Search, sort, rate, clean |
| [The track sheet](#the-track-sheet) | Everything about one track |
| [Mixer](#mixer) | What goes well after this, and how to get there |
| [Setlist](#setlist) | A whole order, ready to play |
| [Export](#export) | Send it to Rekordbox, Serato or any player |
| [Live](#live) | Advice while you play |
| [The small window](#the-small-window) | The same advice, beside Rekordbox |
| [Recording a set](#recording-a-set) | Tracks, moves and voice |
| [Settings](#settings) | Folders, accounts, repair |

## Finding your way

The menu on the left opens each panel. **Ctrl + 1 to 9** does the same from the keyboard, and
**Ctrl + ,** opens the settings. Long jobs, such as a download or an analysis, continue while
you visit other panels. Their progress shows in a strip at the edge of the window.

## Home

![Home: counters, quick actions and latest tracks](../images/app-home.png)

- **Four counters:** tracks, tracks without a rating (*non notés*), duplicates (*doublons*)
  and the music folder.
- **Actions rapides:** shortcuts to the usual tasks.
- **Derniers imports:** the latest tracks added.

## Discover

![Discover: describe a style, choose tracks you like](../images/app-discover.png)

To find music you do **not** own.

1. Describe a style in your own words, for example *hard techno, dark, 145 BPM*.
2. Add a few songs you like. Results appear as you type.
3. Choose how many tracks, then **Generate Playlist**.
4. Judge each one. **▶** and **YT** open it in your browser so that you can listen, **Keep**
   keeps it, **X** refuses it, and **↓** sends it to the Download panel.
5. Generate again. With **Garder mes likes** ticked, the tracks you kept stay and only the
   others are replaced.

What you keep and refuse builds a small *taste profile*, shown in the panel. Tracks you already
own are left out.

**How it works.** It starts from the artists you chose and asks Deezer's public catalogue for
similar artists and their best tracks.

**What no longer works.** The import from 1001tracklists, at the bottom: that site now asks for
a human check, which the app does not get around.

## Download

To bring music into your folders. Two ways in.

### By name

![Search results for a misspelt title](../images/app-search.png)

1. Type a title, an artist, or both, in the field with the magnifying glass. Spelling mistakes
   are fine: here, *one more tim daft punk*.
2. Click **Rechercher**. Spotify and Deezer are asked together. The **src** column says who
   knows the track: **S+D** means both, and those come first.
3. Tick the ones you want and click **Télécharger**.

### By link

Paste the address of a track, an album or a playlist from **YouTube, SoundCloud, Spotify or
Deezer**, then **Télécharger**. You can also browse those sites in the lower half of the panel
and send the address up with one click.

For a playlist, you choose before anything is downloaded:

![Choosing the tracks of a playlist](../images/app-choose.png)

### Where it goes, and how

- **Dossier** is the destination. Click a folder to enter it, **Nouveau** to create one.
- **Format** is MP3 (320 kbps) or WAV. *Fallback* means: try the other one if the first fails.
- **Pause** and **Stop** work at any moment. Each track shows whether it succeeded.

### What the app does for you

- **It looks for the right recording.** Spotify and Deezer only give names, so the sound is
  searched on YouTube. The app compares the title, the version and the length. If nothing fits,
  it takes nothing: better no file than a two-hour set under the name of a track.
- **It never downloads twice.** Paste the same playlist next month with the same folder: only
  the new songs are fetched. If some have left the playlist, it asks before touching them.

> Only download music you have the right to use. Buying it, or getting it from the artists, is
> also how they live.

## Analyse

This is where the app *listens*. In **Library**, the switch at the top goes from **Morceaux**
(tracks) to **Analyser**.

![Three tracks analysed: speed, key and energy](../images/app-analyse.png)

Most of the time you never come here, because new tracks are analysed on their own:

- each time the app **starts**,
- and when you click **Sync Library**.

Use this view for one file (**Analyze File**) or one folder (**Scan Folder**) in particular.
**Pause** and **Stop** are safe: what is done is kept.

| What it finds | In plain words | How |
|---|---|---|
| **BPM** | The speed, in beats per minute | From Rekordbox if it knows the track, otherwise measured |
| **Key**, **Camelot** | The family of notes, and its simple code | Same |
| **Energy** | 0 calm, 10 intense | Loudness, density and movement, compared with other tracks |
| **Parts** | Intro, groove, break, build-up, drop, outro | The sound is cut into bars; when the kick goes, it is a break; when it slams back, a drop |
| **Mood** | Dark, aggressive, hypnotic, melodic, with vocals | A network trained to link sounds and words (optional) |
| **Real quality** | Whether a "320 kbps" file really is one | It looks for the highest notes left in the sound |

Everything goes into the app's own library. **Your files are only read.** The details are in
[chapter 5](5-how-the-app-works.md).

## Library

![Library: a table of tracks](../images/app-library.png)

All your music in one table.

| Column | Meaning |
|---|---|
| **BPM** | Speed. A padlock means you fixed it yourself |
| **Key**, **Cam** | Key, and its Camelot code |
| **E** | Energy, 0 to 10 |
| **Rating**, **Genre** | Yours to fill in |
| **kbps** | Sound quality. ⚠ means it looks lower than claimed |
| **Dur** | Length |

### Find

Type part of a title, or narrow down by key (*8A* or *C minor*), by speed (min and max), by
genre or by rating, then **Search**. Click a column title to sort by it.

*Example:* 128 to 134 BPM, key 8A, 4 stars and more: everything that could follow your opening
track, among those you love.

### Sort and rate

- **Double-click** a track to open its [sheet](#the-track-sheet).
- Select one or several (Ctrl or Shift + click), then press **1 to 5** to rate them, 0 to
  clear.
- **Right-click** for the rest: genre, export, analyse again, remove.
- **Non notés** shows only the tracks you have not rated yet.

### Keep it clean

**Sync Library** adds new files and forgets those that have disappeared.

**Doublons** shows tracks you own twice. **Résoudre…** helps you choose:

![Choosing which copy to keep](../images/app-duplicates.png)

Green is kept, red is removed. Click a line to change your mind. *Auto* keeps the heavier file,
often the better one. Nothing happens until you confirm.

**Removing is careful.** A track taken out of the library waits 30 days in the app's own bin.
Deleting the *file* from your disk is a separate choice, with a confirmation.

## The track sheet

![One track: its parts, rating, genre, speed and key](../images/app-track.png)

Double-click a track anywhere in the library.

- **The coloured strip** shows its parts, above the shape of the sound. Click to jump there.
- **▶ Play** to listen. **+ cue** marks a place you want to find again.
- **Rating, Genre, Tags**: your own sorting.
- **BPM**: wrong by half or double? **÷2** and **×2**. Otherwise press **TAP** on the beat, at
  least four times. *Verrouiller* stops later analyses from changing it.
- **Key**, with how sure the app is. In red, trust your ears.

## Mixer

![Mixer: suggestions with reasons, two decks and a plan](../images/app-mixer.png)

To find what goes well after a track, and hear it.

1. **Pick a track** on the left. It loads on **Deck A**.
2. **Best Transitions** lists what could follow. *Pourquoi* (why) gives the reason: *already
   played one after the other, same speed, friendly key...*
3. **Choose what counts** with the round buttons: **Historique** (your past sets), **Tempo**,
   **Clé** (key), **Dossier** (folder), **Ambiance** (mood).
4. **Click one.** It loads on **Deck B**.
5. **Listen.** Play both, press **SYNC** to put the beats together, and move the slider at the
   bottom from A to B.
6. **← Passer sur A** makes the second track the current one, and the search goes on.

### Say what you want

The menu under the decks holds eight intentions. They change the tracks proposed **and** the
way to bring them in.

| Label | You want to |
|---|---|
| **Tenir** | Hold: keep the floor where it is |
| **Monter** | Raise the energy |
| **Reposer** | Let people breathe |
| **Préparer un coup** | Build tension before something big |
| **Choquer** | Surprise |
| **Changer de style** | Leave this kind of music |
| **Changer de tempo** | Move to another speed |
| **Finir** | Bring it down and end |

Next to the menu, the plan says when to leave A, where to enter B, with which technique, why,
and the gestures in order. If nothing works, it says so.

### Teach it

👍 (**F**) or 👎 (**D**) on a suggestion, **X** to undo. A refused pair sinks in the list.

## Setlist

![Setlist: twelve tracks in order](../images/app-setlist.png)

To prepare a whole order.

1. Choose a first track and a length, then **Generate Setlist**.
2. Move tracks with the arrows.
3. **Lock** the ones you are sure of, then **Regenerate**: only the others change. Handy to fix
   the big moment first and fill in around it.
4. **Save…** keeps it under a name, **Load…** brings it back.

## Export

![Export: M3U8, Rekordbox XML or Serato](../images/app-export.png)

From the Library or a setlist.

| Format | For |
|---|---|
| **Rekordbox XML** | Rekordbox, with speed and key |
| **Serato crate** | Serato DJ |
| **M3U8** | Nearly any other player |

## Live

![Live: what is playing, suggestions, and the set so far](../images/app-live.png)

For when you are really playing, in Rekordbox.

1. Open Rekordbox and start your set.
2. Click **Démarrer la session**.
3. The panel shows what is on, what could come next, and the set so far.

Rekordbox writes down a track **about a minute** after you load it, so the app is a minute late
too. It only reads what Rekordbox writes, and never plays anything itself.

## The small window

![Eight intentions and three suggestions](../images/app-small-window.png)

From Live, **Petite fenêtre** opens the co-pilot. It stays above the other windows, beside
Rekordbox. Click an intention; get three suggestions. In the picture the DJ asked to raise the
energy (*Monter*). The first one reads:

> Leave at 1:39, 3:46 or 5:22. Enter at 0:17, on the drop. Drop on drop.
> Because: energy +1.9, already played in the same set, +4 BPM, friendly key.

Several moments to leave are given because the app does not know exactly where you are in the
track. With a controller connected (tried with a Pioneer DDJ-FLX4) it can often tell, and then
counts the bars for you.

## Recording a set

Still in Live, **Enregistrer le set** keeps:

- the **tracks**, in order,
- every **move** on the controller: faders, loops, cues, effects,
- your **voice**, if you turn on **Ma voix** and choose a microphone.

At the end, give it a name. The date is added for you.

![Saving a set](../images/app-save-set.png)

Then the app asks a few short questions about moments it did not understand. Those answers, and
what you said while playing, are the most precious data of this project: the **reasons**. See
[chapter 4](4-the-idea.md). Voice is written down on your own computer and never sent anywhere.

## Settings

| Section | What for |
|---|---|
| **Appearance**, **Paths** | Colours and folders |
| **Spotify API**, **setlist.fm API** | Optional keys, kept in Windows' safe |
| **Interop…** | Allow a speed *you* corrected to be written into the file. Off by default |
| **System** | Whether FFmpeg and Node.js were found |
| **Réparation des fichiers audio** | Repair files that Rekordbox refuses |
| **AI · …** | The earlier AI engines, useful mostly without Rekordbox |
| **Journal** | Every message and error |

![Repairing audio files](../images/app-repair.png)

An early version of this app damaged some WAV, FLAC and M4A files by writing in the wrong
place. That can no longer happen, and this tool repairs them: **Diagnostiquer** only counts,
**Réparer** fixes, and what it removes is kept.

## A first evening, from start to finish

1. **Download** a playlist you like into a new folder.
2. **Library > Sync Library**. Have a coffee.
3. Sort by energy and rate what you hear: **1 to 5**.
4. **Mixer**: pick your favourite, try three transitions, vote.
5. **Setlist**: start from it, 12 tracks, lock the best moment, regenerate the rest.
6. **Export** to Rekordbox XML.
7. Play it, with the **small window** beside you, and **record** the set.

Next time, the app knows you a little better.

---

Previous: [7. What we measured](7-what-we-measured.md) ·
Next: [9. The code](9-the-code.md) · [Glossary](glossary.md)
