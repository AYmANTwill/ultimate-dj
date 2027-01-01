# 2. How a machine learns

*No maths needed. Ten minutes.*

## Rules or examples

There are two ways to make a program choose music.

- **Write the rules.** "Prefer the same speed, then a friendly key." This is what most DJ
  software does, and what this app did at first. It is easy to understand, and quickly
  limited: nobody can write down everything a DJ feels.
- **Show examples.** "Here are thousands of moments where a DJ chose one track among
  many others. Find what those choices have in common." This is **machine learning**.

The second way does not invent anything by magic. It looks for regularities in the
examples. If the examples are poor, so is the result.

## Turning music into numbers

A computer compares numbers, not feelings. So every track becomes a small card of
measurements, called **features**:

| Feature | How we get it |
|---|---|
| Speed (BPM) | By finding the regular kicks in the sound |
| Key | By measuring which of the twelve notes are strongest |
| Energy, 0 to 10 | Loudness, density, distortion, movement, brightness, speed |
| Mood | See below |

### Mood, or a map of sounds

Words like "dark" are hard to measure. We use a ready-made model called **CLAP**, which
its authors trained on a huge number of sounds paired with written descriptions. Give it
a track, it answers with 512 numbers. Nobody can read them one by one, but they have a
precious property: **tracks that sound alike get similar numbers**.

Such a list of numbers is called an **embedding**. Think of it as an address on a map.

![Tracks placed on a map by their sound: styles gather on their own](../images/mood-map.svg)

Nobody told the machine which track belongs to which style. They gathered by themselves.
(The real map has 512 directions; this drawing keeps the two most telling ones.)

To know whether two tracks feel alike, we measure how close their addresses are. The
usual ruler is called **cosine similarity**: 1 means the same direction, 0 means nothing
in common.

Because CLAP also understands text, we can ask how close a track is to "dark sinister
techno" rather than "bright happy dance music". That gives five readable moods: dark,
aggressive, hypnotic, vocal, melodic.

## Learning what matters

Our main model is small and honest. It gives each feature a **weight**: how much it
counts.

    score of a candidate = weight 1 x closeness in speed
                         + weight 2 x closeness in key
                         + weight 3 x closeness in mood
                         + ...

At first the weights mean nothing. Then, for each real choice of a DJ, the program checks
whether the track really played got the best score. If not, it nudges the weights a
little so that it would do better. After thousands of nudges, the weights describe how
this DJ chooses. Statisticians call this a *conditional logit*.

Why not a big neural network? We tried one (see
[chapter 7](7-what-we-measured.md)). On this amount of data it learned nothing more, and
nobody could say why it proposed a track. Here, every suggestion comes with its reason.

## Never grade your own homework

A model can learn its examples by heart and understand nothing, like a student who
memorised last year's exam. To catch that, we hide some sets while it learns, and judge it
on those only.

![Fifteen sets to learn from, five to be judged on](../images/train-and-test.svg)

When this documentation gives a score, it was measured on **sets the model had never
seen**. We keep whole sets apart, never single tracks: two tracks of the same evening are
too similar to be a fair exam.

## Ask a hard question

Finding "a techno track after a techno track" proves nothing. So the exam is hard on
purpose.

![One real next track hidden among thirty of the same style and speed](../images/the-question.svg)

The 30 others have the same style and almost the same speed. What is left is the part
that interests us: the taste.

A score only makes sense next to what **pure chance** would get. Here chance gives 50%.
So 65% is a modest but real result, and 51% means "nothing learned".

## Three words to remember

- **Baseline**: the simple method you must beat, such as "take the closest speed".
- **Overfitting**: learning by heart instead of understanding.
- **Ceiling**: the point where more of the same examples teaches nothing new. We hit one,
  and it changed the whole project.

---

Previous: [1. What a DJ does](1-what-a-dj-does.md) ·
Next: [3. Co-occurrence](3-co-occurrence.md) · [Glossary](glossary.md)
