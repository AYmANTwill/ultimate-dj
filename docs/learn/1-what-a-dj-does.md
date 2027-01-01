# 1. What a DJ does

*No knowledge needed. Ten minutes.*

A DJ plays recorded music one track after another, without silence, so that a room
keeps dancing. It sounds simple. The craft is in two decisions, made every two or three
minutes:

1. **Which track next?**
2. **When and how to bring it in?**

This project tries to teach a computer both decisions, and above all the **reasons**
behind them.

## Beats, bars and phrases

Dance music is built like a wall, from identical bricks.

![Four beats make a bar, eight bars make a phrase](../images/counting.svg)

- A **beat** is one tap of your foot.
- A **bar** is four beats: *1-2-3-4*.
- A **phrase** is usually eight bars. Producers add or remove sounds at the start of a
  phrase, so dancers feel it coming even if they never count.

**BPM**, beats per minute, is the speed. House music is around 120 to 128, hard techno
around 145 to 165.

A DJ who starts a track in the middle of a phrase sounds wrong to everybody, even to
people who could not say why. So the app first finds every beat and every bar of a
track. We call that its **beat grid**.

## The parts of a track

![A real track cut into intro, drop, break, drop, outro](../images/track-structure.svg)

| Part | What you hear | What the DJ uses it for |
|---|---|---|
| **Intro** | Mostly drums | Mixing in: little can clash |
| **Groove** | The track runs, calmly | Keeping the floor moving |
| **Break** | The kick drum stops, melody or voice alone | Breathing, emotion |
| **Build** | Tension rises | Announcing something |
| **Drop** | Everything comes back at once | The moment people wait for |
| **Outro** | The track empties | Mixing out |

Not every track has all of them. Some have no drop, others have six. The app counts what
is really there instead of forcing one pattern on everything.

## Keys: which tracks sound good together

Every melody lives in a **key**, a family of notes that get along. Two tracks in
unrelated keys can sound sour when their melodies overlap. DJs use a simple map, the
**Camelot wheel**: each key gets a number and a letter, and neighbours go together.

![The Camelot wheel, with 8A and its neighbours](../images/camelot-wheel.svg)

It is advice, not a law. Techno often has little melody, and a clash can be exciting. The
DJ behind this project breaks the rule on purpose, so the app never refuses a track
because of its key.

## Moving from one track to the next

The DJ has two **decks**, one per track, and a mixer between them. For a while both play
together: that is the **transition**.

### The bass swap

![Melodies overlap but only one bass plays](../images/bass-swap.svg)

Every track has a strong bass. Two at once turn to mud. So the DJ brings in the new
track with its bass turned off, then swaps the two basses on the first beat of a phrase.

### Lining up the parts

![Two ways to line up two tracks](../images/lining-up-parts.svg)

Starting on the right beat is not enough. If the new track drops while the old one is
still in its own drop, they fight. If it drops exactly where the old one ends a part, the
energy is handed over like a baton.

### Loops

A **loop** repeats a few beats for as long as the DJ wants. It keeps a track alive while
the next one settles in, when it would otherwise run into its next part too early.

### Changing speed: three beats against four

![A loop of 3 beats at 120 lasts as long as 4 beats at 160](../images/three-against-four.svg)

How do you go from 120 to 160 BPM without stopping the room? Loop **three** beats of the
slow track. They last exactly as long as **four** beats of the fast one, so both fit
together. Remove the slow track, and the room is now dancing a third faster.

### Hot cues

A **hot cue** is a bookmark in a track: press a button and it plays from there. DJs set
them in advance at the places they like to enter.

## Reading the room

A set is a journey, not a list. The DJ raises the energy, lets people breathe, prepares a
surprise. In this project we name eight **intentions**:

| In the app | Meaning |
|---|---|
| Tenir | Hold: keep the same energy |
| Monter | Raise it |
| Reposer | Let people rest |
| Préparer un coup | Prepare something big |
| Choquer | Shock, surprise |
| Changer de style | Change style |
| Changer de tempo | Change speed |
| Finir | End the set |

The app cannot see the room. The DJ can, and tells it the intention with one button.

---

Next: [2. How a machine learns](2-how-a-machine-learns.md) · [Glossary](glossary.md)
