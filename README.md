# Ultimate DJ

**A computer that learns *why* a DJ plays one track after another, to help them live, and
one day to play a whole set in their style.**

[![Tests](https://github.com/AYmANTwill/ultimate-dj/actions/workflows/ci.yml/badge.svg)](https://github.com/AYmANTwill/ultimate-dj/actions/workflows/ci.yml)
[![Python 3.11 | 3.12](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](https://python.org)
[![Windows 10 | 11](https://img.shields.io/badge/platform-Windows-lightgrey)](#install)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

Ultimate DJ is a Windows app that follows a DJ from one end to the other: **find** music,
**download** it, **analyse** it, **sort** it, **prepare** transitions and sets, then get
**advice while playing** and **record** the result. Underneath, it is a research project: can a
machine learn the *reasons* behind a DJ's choices?

![The library: every track with its speed, key and energy](docs/images/app-library.png)

## New here? Start with this

You do not need to know anything about DJing, programming or artificial intelligence. The
guide explains everything from zero, with drawings.

| | Chapter | You will understand |
|---|---|---|
| 1 | [What a DJ does](docs/learn/1-what-a-dj-does.md) | Beats, drops, keys, and how two tracks become one |
| 2 | [How a machine learns](docs/learn/2-how-a-machine-learns.md) | Examples, scores, and how not to fool yourself |
| 3 | [Co-occurrence](docs/learn/3-co-occurrence.md) | The classic recommendation idea, and why it is not enough |
| 4 | [The idea](docs/learn/4-the-idea.md) | What we are trying to build, and why the *reasons* matter |
| 5 | [How the app works](docs/learn/5-how-the-app-works.md) | The journey of a track, from your disk to a suggestion |
| 6 | [The data](docs/learn/6-the-data.md) | Where the examples come from |
| 7 | [What we measured](docs/learn/7-what-we-measured.md) | The results, including what failed |
| 8 | [Tour of the app](docs/learn/8-tour-of-the-app.md) | Every panel and every button, with screenshots |
| 9 | [The code](docs/learn/9-the-code.md) | How to read it, run it, change it |

Want to try it first? [Install it](docs/learn/install.md), then take the
[tour](docs/learn/8-tour-of-the-app.md). Lost on a word? The [glossary](docs/learn/glossary.md) has short answers.

## The idea in one minute

A DJ decides two things every few minutes: **which track next**, and **how to bring it
in**. Most software answers with two numbers, the speed and the key. Real DJs follow
something else: a mood, a story, a room.

So we give the computer examples of real choices and ask what they have in common. It never
learns "play B after A". It learns things like *"stay in the mood of the last few tracks"*,
which also works for music it has never met.

```mermaid
flowchart LR
    A["Listen<br/>to every track"] --> B["Learn<br/>from real sets"] --> C["Suggest<br/>what, when, how"] --> D["Say why"] --> E["Ask the DJ<br/>about their reasons"] --> B
```

## What is in the app

```mermaid
flowchart LR
    A["<b>1. Get</b><br/>Discover<br/>Download"] --> B["<b>2. Understand</b><br/>Analyse<br/>Library"] --> C["<b>3. Prepare</b><br/>Mixer, Setlist<br/>Export"] --> D["<b>4. Play</b><br/>Live, small window<br/>Record"]
    D -. "teaches the app" .-> C
```

Each panel is explained button by button in the [tour of the app](docs/learn/8-tour-of-the-app.md).

### Discover: find music you do not own

Describe a style, add a few songs you love, and get a playlist. Keep some, refuse others, and
generate again. Tracks you already have are left out.

### Download: get it

![Searching a misspelt title](docs/images/app-search.png)

Search by title or artist, even misspelt, or paste a link from YouTube, SoundCloud, Spotify or
Deezer. For a playlist you tick what you want, and next time only the new songs are fetched.
The app checks title, version and length, and takes nothing rather than the wrong file.

### Analyse: let the app listen

![Three tracks analysed](docs/images/app-analyse.png)

New tracks are listened to on their own: speed, key, energy, mood, and the parts of the track
(intro, break, build-up, drop). **Your files are only read.**

![One track cut into parts](docs/images/app-track.png)

### Library: sort it

Search by title, key, speed, genre or rating. Rate from the keyboard, correct a wrong speed by
tapping the beat, spot files of poor quality, remove duplicates, and export to **Rekordbox**,
**Serato** or **M3U8**.

### Mixer: try transitions

![Suggestions with their reasons, two decks and a plan](docs/images/app-mixer.png)

Pick a track: the app suggests what could follow **and says why**. Tell it what you want (raise,
rest, surprise, change style or speed...) and it plans the transition: when to leave, where to
enter, which technique. Play both tracks, beats together, and judge with your ears.

### Setlist: prepare an order

![Twelve tracks in order](docs/images/app-setlist.png)

From a first track, a whole set. Move tracks, lock your favourites, regenerate the rest, save.

### Live and the small window: advice while you play

![The small window beside Rekordbox](docs/images/app-small-window.png)

While you play in Rekordbox, a small window stays beside it: what is on, what could come next,
when and how.

### Record: keep the set

Tracks, every move on the controller, and your spoken comments if you want. Afterwards the app
asks a few questions. That is how it learns your reasons.

### Settings: folders, accounts, repair

Where your music is, optional keys, a tool to repair audio files that Rekordbox refuses, and a
log of everything that happened.

## Does it work?

![What guides the next track: mood first](docs/images/what-guides-a-dj.svg)

- Across 35,000 transitions from public sets, **mood guides DJs far more than key**.
- For one DJ, the track really played next is among the app's first ten suggestions **about
  half of the time**, against 15% when taking the closest speed.
- More data of the same kind no longer helps. **The reasons are what is missing**, and only
  a DJ can give them. That is the current work.

These are early results, mostly from one DJ's library. The
[full list](docs/learn/7-what-we-measured.md) includes the limits and the mistakes.

## Where we are

| Stage | | State |
|---|---|---|
| 1. Co-pilot | Advises beside the DJ | First version works, real-life tests to come |
| 2. Rehearsal DJ | Mixes alone, a human criticises | Prepares and renders a set; not judged by ear yet |
| 3. Autonomous DJ | Plays a whole set in the DJ's style | Not started |

| The AI parts | State |
|---|---|
| Sound fingerprints and mood | Working |
| Track structure | Working |
| Suggestions learned from real sets | Working, main engine |
| Votes 👍 👎 on suggestions | Working |
| Co-occurrence, Siamese network | Tried, no measurable gain, kept as a fallback |
| Reasons, from commented sets | Recording ready, sets to come |

**Next up**

- Three months of sets commented aloud by the DJ, to learn the reasons.
- The controller and the small window, tried in real conditions.
- A first mix made by the app alone, to be criticised.
- Words sung in the tracks, to move from one to another on the same word.
- A new interface, once the foundations are solid.

Everything already done is in the [changelog](CHANGELOG.md).

## Install

Never installed a program like this? Follow [Install, step by step](docs/learn/install.md): it
starts from an empty computer.

In short, with Windows 10 or 11 and Python 3.11 or 3.12:

```bash
git clone https://github.com/AYmANTwill/ultimate-dj.git
cd ultimate-dj
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.\UltimateDJ.bat
```

The first launch installs what is missing (FFmpeg and Node.js, through Windows' own `winget`).
Then:

1. **Settings > Paths**: choose your music folder.
2. **Library > Sync Library**: the app listens to your tracks.
3. **Mixer**: pick a track and look at the suggestions.

It works best with Rekordbox 6 or 7 on the same computer: your past sets teach it your
taste. Rekordbox's files are only read. Without it, the app uses a simpler score.

The interface is mostly in French, and so is the [user manual](GUIDE.md).

## Good to know

- **Your files are safe.** Analysis never writes into a music file.
- **Your data stays with you.** Library, history and voice never leave your computer, and
  none of it is published here.
- **Download responsibly.** Only download music you have the right to use.

## More

[All documents](docs/README.md) · [Changelog](CHANGELOG.md) · [License: MIT](LICENSE)

Ideas and corrections are welcome, above all from DJs: open an
[issue](https://github.com/AYmANTwill/ultimate-dj/issues).

Thanks to the projects this one stands on: [librosa](https://librosa.org/),
[LAION CLAP](https://github.com/LAION-AI/CLAP),
[faster-whisper](https://github.com/SYSTRAN/faster-whisper),
[pyrekordbox](https://github.com/dylanljones/pyrekordbox),
[yt-dlp](https://github.com/yt-dlp/yt-dlp),
[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter),
[sounddevice](https://python-sounddevice.readthedocs.io/),
[mutagen](https://mutagen.readthedocs.io/), [Mixxx](https://mixxx.org/) for its open
controller maps, and the communities of [MixesDB](https://www.mixesdb.com) and
[MusicBrainz](https://musicbrainz.org).
