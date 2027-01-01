# 4. The idea

*What we are really trying to build. Ten minutes.*

## In one sentence

> An assistant that understands **why** a DJ makes each move, helps them live, and one
> day can play a whole set by itself in their style.

Think of a co-pilot: it knows every track by heart, watches the time, and whispers "this
one, in seven bars, because the room needs to breathe". The DJ still flies the plane.

## Why "why" matters

Behind every button a DJ presses there is a reason. The same gesture, repeating four
beats, can mean:

- *I need thirty more seconds to find the next track;*
- *I want the tension to rise before the drop;*
- *the old track must stay alive while the new one settles in.*

A program that only records "loop at 42:10" learns a movement. A program that knows the
reason can use it at the right moment, with other tracks, on another night.

So we store full sentences, not gestures:

```mermaid
flowchart LR
    S["<b>Situation</b><br/>what is playing,<br/>where we are in the set"] --> G
    I["<b>Intention</b><br/>raise, rest,<br/>surprise..."] --> G
    G["<b>Gesture</b><br/>which track, when,<br/>which technique"] --> E["<b>Effect</b><br/>what the music<br/>became afterwards"]
    E --> N["<b>Did it work?</b><br/>the next situation<br/>starts here"]
```

We found no published work that teaches a machine the reasons behind a DJ's gestures.
That is the original part of this project, and also the riskiest.

## Three stages

| Stage | What you get | State, January 2027 |
|---|---|---|
| **1. Co-pilot** | A small window beside the DJ software: what next, when, how, why | A first version works; not yet tried in a real set |
| **2. Rehearsal DJ** | It builds and mixes a set alone; a human listens and criticises | It can prepare and render a set; nobody has judged one by ear yet |
| **3. Autonomous DJ** | Give it a mood, a length and a style; it plays the set | Not started |

## Where the knowledge comes from

```mermaid
flowchart TD
    A["<b>Thousands of public sets</b><br/>general taste: what usually follows what, and how it sounds"] --> M
    B["<b>The DJ's own history</b><br/>personal habits"] --> M
    C["<b>Recorded sets with spoken comments</b><br/>the reasons"] --> M
    D["<b>Masterclasses and studies</b><br/>known techniques, tested on real sets"] --> M
    M(["<b>The assistant</b>"]) --> Q["Questions after each set"]
    Q --> C
```

Each source fills what the others cannot. Public sets show *what* was played, never why.
The DJ's history shows habits, not intentions. Only the DJ can say the reasons, which is
why the next three months are devoted to **commented sets**: playing while saying three
words, *"raising, loop, his drop is coming"*, then answering a few questions.

Why so few words? Research on thinking aloud suggests that saying what you are doing does
not disturb a performance, while explaining yourself in detail does
([Fox, Ericsson and Best, 2011](https://www.scilit.net/publications/fd32bf2e87168d96dc9f3d746de28f40)).
So: short words during, long explanations after.

## Rules we hold on to

1. **A reason or nothing.** A suggestion without a measured reason is not shown.
2. **Doubt is said aloud.** When the app does not know where the needle is, it gives
   several possible moments instead of inventing one.
3. **The DJ decides.** The assistant never plays anything by itself during a set.
4. **Music files are sacred.** Analysis only reads them.
5. **Private things stay home.** Voice, library and history never leave the computer.

## What it will not do

- **See the room.** A human reads the crowd and presses a button.
- **Be better than its teacher.** It learns from one DJ's sets and will sound like them.
- **Guarantee creativity.** Clean, logical sets are a realistic goal. Real surprise is an
  open question.

## How we will know

After three months of commented sets, two exams:

- does the assistant name the DJ's real reason **seven times out of ten**, on sets it has
  never seen?
- in a **blind listening test**, can people tell its mix from the DJ's?

If the answer is no, we will say so here.

---

Previous: [3. Co-occurrence](3-co-occurrence.md) ·
Next: [5. How the app works](5-how-the-app-works.md) · [Glossary](glossary.md)
