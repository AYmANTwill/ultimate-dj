# 3. Co-occurrence, and why we moved past it

*The idea most music recommenders start from. Five minutes.*

## The idea

"People who bought this also bought that." Shops count which products end up in the same
basket. **Co-occurrence** is that count: how often two things appear together.

For DJs, the basket is a **set**, the list of tracks played in one evening. If many DJs
play A and B in the same set, A and B probably go well together.

![Three sets on the left, the table of counts on the right](../images/co-occurrence.svg)

## How the app counts

Two tracks played one after the other say more than two tracks played an hour apart. So
each meeting is worth less when the distance grows:

    points = 1 / (1 + distance)

| Distance in the set | Points |
|---|---|
| Next to each other (1) | 0.50 |
| One track between (2) | 0.33 |
| Three between (4) | 0.20 |
| More than 5 apart | 0 |

Add up the points over every set and each pair of tracks gets a number. That number is
its co-occurrence weight. The code is in
[`app/engine/cooccurrence.py`](../../app/engine/cooccurrence.py).

## What it does well

- It needs no knowledge of music at all.
- It finds surprising pairs that no rule would suggest.
- It is easy to explain.

## Where it fails

**1. Most tracks are almost never seen.** We collected about 190,000 sets. Among the
210,000 recordings recognised in the part studied so far, **three out of four appear only
once**. A count of one tells you nothing.

**2. It says nothing about new music.** A track released yesterday is in no set, so its
count is zero with everything. DJs love new music.

**3. It copies, it does not understand.** "DJ X played A then B, so play B after A" is not
a reason. DJ X had an opening slot, a tired crowd, or a friend's record to play. Repeating
the gesture without its reason is how you get a soulless playlist.

In practice, our first version used only 57 sets and concerned 62 tracks of the library.
Measured honestly, it improved nothing.

## What we do instead

The DJ who leads this project put it this way: *the goal is not to learn that someone
played A with B, but to understand the logic behind the choice.*

So we kept the sets and changed the question:

| Co-occurrence asks | We now ask |
|---|---|
| **Which** track followed A? | **What was it like**, compared with what came before? |
| Remembers titles | Never sees a title, only speed, key, energy, mood |
| Useless for a new track | Works for any track it can listen to |
| Copies a choice | Learns a habit: "stay in the mood of the last few tracks" |

The counting code still exists. It serves as a small bonus in the old score, used when
somebody has no history of their own.

---

Previous: [2. How a machine learns](2-how-a-machine-learns.md) ·
Next: [4. The idea](4-the-idea.md) · [Glossary](glossary.md)
