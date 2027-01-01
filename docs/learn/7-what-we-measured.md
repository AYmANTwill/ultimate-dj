# 7. What we measured

*Results, including the bad ones. Ten minutes.*

A project like this is easy to oversell. This page lists what was really tested, on how
much data, and what turned out to be wrong. If some words are new, see
[chapter 2](2-how-a-machine-learns.md).

## What guides a DJ?

![Mood is the strongest clue, key the weakest](../images/what-guides-a-dj.svg)

*35,224 transitions from 7,378 public sets. Each time, the track really played is hidden
among 30 others of the same style and speed.*

- **Mood is the strongest clue**, far ahead of key.
- What matters is the mood of **the last 6 to 12 tracks**, more than that of the current
  one. DJs follow a thread.
- The same logic holds in the ten styles we looked at, from hard techno to UK garage
  (63% to 72%).

Be careful with this chart: 65% is well above chance, and still far from reading a DJ's
mind.

## Does the app guess the next track?

![48.5% for the learned model, 15% for the closest speed](../images/top-ten.svg)

*One DJ, 561 transitions, sets played after the ones used for learning.*

About one time out of two, the track really played is among the ten proposed. Two
warnings:

- This DJ sorts tracks by style in folders, and the model uses that. **Without folders, it
  drops to 29%**, or 32% with mood. Somebody with messy folders should expect less.
- When the DJ leaves the current folder, the app is clearly weaker.

## How many examples are needed?

![The score barely moves between 500 and 26,599 examples](../images/how-many-examples.svg)

This is the most important result of the project. We spent a night collecting more data,
and it taught the model **nothing new**. What is missing is not more examples of *what*
was played, but the *reasons*. Hence the commented sets of [chapter 4](4-the-idea.md).

## Do DJs follow what masterclasses teach?

We read twenty masterclasses, then checked the advice on 1,289 real sets, compared with
the same sets shuffled.

| Advice | Real sets | Shuffled | |
|---|---|---|---|
| Keep the energy close from one track to the next (gap out of 10) | 1.60 | 1.72 | confirmed, small |
| Avoid jumps in speed (over 8%) | 15% | 24% | confirmed |
| Start calm, peak after the middle | yes | no | confirmed |
| Let people breathe after three strong tracks | 56% stay high | 54% | **not visible** |

The last one may still be true: breathing may happen inside tracks, in the breaks, which
30-second previews do not show.

## The building blocks

| Part | Result | Tested on |
|---|---|---|
| Speed, when Rekordbox does not know the track | right within 0.1 BPM, 38 times out of 40 | 40 tracks |
| Key, same case | 57% exact, 77% exact or friendly | 175 tracks |
| Recognising the same recording on two services | 99.7% | 347 pairs |
| Keeping two tracks in time | 0 to 3 thousandths of a second of error | 6 tracks |
| Finding which part of a track was played in a mix | 7 out of 7 | a mix made for the test |
| Understanding spoken French over hard techno | correct when the voice is clearly louder; a few errors otherwise | 5 sentences, synthetic voice |
| Knowing where the needle is, from the controller | a place 74% of the time, a sure one 32% | one recorded set, replayed |

Small tests are marked as such. Several still wait for a real evening.

## What went wrong

Mistakes teach more than successes, so here are ours.

- **Fake fingerprints.** For months, the "AI" descriptions of sound were silently replaced
  by a much simpler calculation, because of a hidden error. An improvement we had announced
  was not real. Now the app reports such a failure instead of hiding it.
- **A neural network that learned nothing useful.** A *Siamese network* compared pairs of
  tracks. Judged on real sets, results were the same with it (12.7%) and without it
  (13.0%). The small readable model replaced it.
- **Counting pairs.** See [chapter 3](3-co-occurrence.md).
- **A confident window.** The first version of the small window guessed where the DJ was in
  a track. Replayed on a real set, the guess was **70 seconds wrong** half of the time. It
  now gives several possible moments, or counts bars only when the controller tells.
- **A habit we imagined.** We believed the DJ left most tracks on a loop. Checking showed
  that only 3 of 13 long loops could be proved. The question is open again.
- **Damaged files.** An old version wrote inside music files and broke some. They were
  repaired, and the app lost the right to write during an analysis.
- **A silent crash.** Adding new music stopped after five files without a message. It was
  found while writing this documentation, and a test now guards it.

## Do DJs copy each other?

We took two tracks played side by side in one set, and looked at other sets holding both. Are
they side by side again?

| The other set is played by | Side by side again | By chance |
|---|---|---|
| The same DJ | 26% | 7% |
| Another DJ | 9% | 7% |

DJs keep their own combinations, and nobody repeats those of others. This is the best argument
for the whole project: *play B after A* cannot be learned from other people. Reasons can.

## What does a real transition look like?

We put the original tracks beside the recording of a real set and measured how loud the DJ had
the bass and the highs of each, second by second.

![The highs of track B arrive two minutes before its bass, which lands exactly on its drop](../images/real-swap.svg)

*Klangkuenstler, Berlin, 2024.* The new track slides in by its highs, without bass, while the old
one fades. Then its bass arrives all at once, on the exact bar of its drop. Courses teach this
move. Here it is, in front of a real crowd.

Not every lesson survived. Teachers say to let people breathe after three strong tracks: real
DJs go on more often than chance. The full study, in French, is
[ETUDE_SETS.md](../ETUDE_SETS.md).

## Do the beats really fall together?

We stretched 40 real tracks by 2 to 6% and compared the beats before and after: they moved by
2 thousandths of a second, and 95% of them by less than 3.5. Nobody can hear that.

The weak point is elsewhere: the **beat grid**, the list of where each beat falls. Among 450
tracks with a kick clear enough to judge, 36 have a grid that misses it, often by exactly half a
beat. On those, a perfect tool still sounds wrong. The app now warns about them. The DJ checks
by ear and corrects in Rekordbox, and the app takes the corrected grid.

---

Previous: [6. The data](6-the-data.md) ·
Next: [8. Tour of the app](8-tour-of-the-app.md) · [Glossary](glossary.md)
