# 5. How the app works

*Follow one track from your disk to a suggestion. Ten minutes.*

```mermaid
flowchart LR
    F["Music file<br/>(only read)"] --> L["<b>Listen</b><br/>beats, key, parts,<br/>energy, mood"]
    R["Rekordbox<br/>(only read)"] --> L
    L --> DB[("Library")]
    H["Sets already played"] --> C["<b>Choose</b><br/>which track next"]
    DB --> C
    C --> P["<b>Plan</b><br/>when, how, why"]
    DB --> P
    W["What the DJ wants"] --> C
    W --> P
    K["Controller"] --> N["<b>Follow</b><br/>where the needle is"]
    N --> P
    P --> S["Small window<br/>beside Rekordbox"]
```

**Rekordbox** is the software many DJs play with. This app does not replace it: it reads
its library and history, and advises beside it.

## Step 1. Listen

For every track, the app finds:

| What | How | File |
|---|---|---|
| Beats and bars | Taken from Rekordbox when it knows the track, otherwise measured | [`beatgrid.py`](../../app/engine/beatgrid.py) |
| Key | A detector taught with 1,439 known tracks | [`keys.py`](../../app/engine/keys.py) |
| Parts | The sound is cut into bars and four bands, from bass to highs. When the kick vanishes, it is a break. When it slams back, a drop | [`segmentation.py`](../../app/engine/segmentation.py) |
| Energy and mood | Loudness, distortion, movement... and the 512 numbers of [chapter 2](2-how-a-machine-learns.md) | [`mood.py`](../../app/engine/mood.py) |

Each track is compared with **its own** loud passages, never with a fixed level. A soft
house track and a hard techno track each get parts that fit them.

Your files are never modified. An early version did write into them, and damaged some.
Since then, analysis can only read, and an automatic test makes sure of it.

## Step 2. Recognise

The same music has many names: *"Artist - Title"*, *"Title (Original Mix)"*, *"03 - title
FREE DL"*. And two nearly identical names can be different music: a remix, a live
version, a karaoke.

[`identity.py`](../../app/engine/identity.py) separates three levels:

    song        what the crowd recognises
    recording   one precise version: original, extended, remix, live
    name        one way a website writes it

Comparing two names gives one of four answers: same recording, other version, different,
or **not sure**. When not sure, nothing is merged.

## Step 3. Choose

The model of [chapter 2](2-how-a-machine-learns.md) reads the sets the DJ played in
Rekordbox. Every transition is an example: this track was chosen among all the others. It
learns how much each clue weighs for this DJ, and learns again after new sets.

The DJ can switch each clue on or off: history, tempo, key, folder, mood. And the
**intention** bends the result. Measured on 150 tracks:

- *Raise* proposes something more energetic 9 times out of 10;
- *Rest*, something calmer almost 9 times out of 10;
- *Change speed* keeps only speeds that can really meet, like 3 beats against 4.

Each proposal carries its reason: *"energy -1.5, already played together once"*.
Code: [`recommender.py`](../../app/engine/recommender.py).

## Step 4. Plan

Knowing the next track is half the job. [`planner.py`](../../app/engine/planner.py) looks
for a moment to leave, a moment to enter, and a technique. A plan is only offered when its
conditions are **measured**:

- both tracks on the first beat of a bar, and the parts lined up;
- speeds that really match, within 8%;
- never two singers at the same time.

Example, exactly as the app writes it (in French):

> **Boucle jusqu'au drop** · boucler A à 1:25 · entrer dans B à 0:24
> *A changerait avant le drop de B : la boucle le tient en place, puis il disparaît sur le
> drop.*

In English: *loop A at 1:25, start B at 0:24; A would change before B drops, so the loop
holds it in place, then it vanishes on the drop.*

If nothing fits, it says so.

## Step 5. Follow

During a real set, where is the needle? The DJ's controller sends a message for every
button and fader. [`set_story.py`](../../app/engine/set_story.py) replays them: a hot cue
gives an exact place, then speed, jumps and loops carry it forward.

One recorded set of 104 minutes contained 449,464 messages. Only 4,053 matter for the
position; the rest is mostly the wheels turning.

When a loop seems to last too long to be true, the app admits it is unsure until the next
hot cue.

## Step 6. Ask

After a recorded set, [`debrief.py`](../../app/engine/debrief.py) picks at most five
moments nobody could explain from the buttons alone, and asks: *"At 42:10 you pressed the
same cue eleven times: playing with the sound, or finding the start?"*

If the DJ spoke during the set, [`commentary.py`](../../app/engine/commentary.py) writes
the words down with their time. This happens on the computer itself; nothing is sent
anywhere.

---

Previous: [4. The idea](4-the-idea.md) ·
Next: [6. The data](6-the-data.md) · [Glossary](glossary.md)
