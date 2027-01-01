# Install, step by step

*From nothing to your first suggestion. No programming needed.*

You need a computer with **Windows 10 or 11** and a folder of music. Rekordbox 6 or 7 is not
required, but the app is much better with it: it learns your taste from your past sets.

## 1. Install Python

Python is the language the app is written in.

1. Download **Python 3.12** from [python.org](https://www.python.org/downloads/windows/).
   Versions 3.11 and 3.12 work.
2. Start the installer and tick **Add python.exe to PATH** before clicking *Install Now*.

## 2. Get the app

**Without any tool:** on the [project page](https://github.com/AYmANTwill/ultimate-dj), click
the green **Code** button, then **Download ZIP**. Extract the ZIP wherever you like.

**With Git:**

```bash
git clone https://github.com/AYmANTwill/ultimate-dj.git
```

## 3. Install what it needs

Open the app's folder, click in the address bar of the window, type `cmd` and press Enter. In
the black window, paste these two lines one after the other:

```bash
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

The first line makes a private corner for the app, so that it cannot disturb other programs.
The second one downloads the libraries it uses. It takes a few minutes.

## 4. Start it

Double-click **`UltimateDJ.bat`**.

On the first launch a small *Setup* window may appear: it installs two free tools the app
relies on, **FFmpeg** (reads and converts sound) and **Node.js** (needed for YouTube). Windows
may ask for your permission.

## 5. Say where your music is

![Settings: theme, folders and accounts](../images/app-settings.png)

Open **Settings**.

| Setting | What to put |
|---|---|
| **Music library folder** | The folder that holds your music. Its sub-folders count too |
| **Sources musique secondaires** | Other music folders, if you have some: **+ Ajouter** |
| **Download folder** | Where new music goes. Best inside your music folder |
| **FFmpeg path** | Found by itself. Leave it |
| **Spotify API** | Optional, see below |

Click **Save Settings** at the bottom.

**The Spotify key** lets the app read Spotify playlists and search its catalogue. It is free:
sign in on [developer.spotify.com](https://developer.spotify.com/), create an app, and copy its
*Client ID* and *Client Secret*. They are kept in Windows' own safe. Without it, Deezer,
YouTube and SoundCloud still work.

## 6. Let it listen

Open **Library** and click **Sync Library**. The app listens to every track, one by one, and
shows how long is left. Count a few seconds per track: for a large collection, leave it running
while you do something else. You only wait once. Later, only new tracks are listened to.

**Nothing is written into your music files.**

## 7. Try it

Open **Mixer**, click a track on the left, and read the suggestions on the right. Then follow
the [tour of the app](8-tour-of-the-app.md).

## Optional extras

| To get | Install | Size |
|---|---|---|
| The **mood** of each track | `.venv\Scripts\python -m pip install torch transformers` | about 2 GB |
| Your **spoken comments** written down | see [chapter 9](9-the-code.md) | about 1.6 GB |

## If something goes wrong

- **"Python not found"**: run the Python installer again and tick *Add python.exe to PATH*.
- **A tool is missing**: Settings > *System* shows FFmpeg and Node.js, in green when found.
- **Anything else**: Settings > *Journal* keeps every message. Copy it into an
  [issue](https://github.com/AYmANTwill/ultimate-dj/issues).

To remove the app, delete its folder. Your library, settings and recordings are in its `data`
folder: keep that one if you plan to come back.

---

Next: [Tour of the app](8-tour-of-the-app.md) · [Glossary](glossary.md)
