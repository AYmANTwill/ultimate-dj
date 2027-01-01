# 6. The data

*Where the examples come from, and how we behave. Five minutes.*

A model is only as good as its examples. Here is what this one learns from.

| Source | What it gives | How much, 1 January 2027 |
|---|---|---|
| [MixesDB](https://www.mixesdb.com) | Tracklists written by fans, mostly electronic music | about 187,000 sets |
| [MusicBrainz](https://musicbrainz.org) | Official DJ mixes, open data | about 1,100 |
| YouTube descriptions | Tracklists with the minute of each track | 757 |
| The DJ's own Rekordbox | Sets really played | 74 |
| Deezer previews | 30 public seconds of a track, to measure its sound | 47,650 tracks measured |

Together: about 189,000 sets, 151,000 of them with a tracklist, and 2.2 million moments
where one track follows another.

## From a list of names to a lesson

```mermaid
flowchart LR
    A["A tracklist<br/>(text)"] --> B["Recognise each track<br/>despite its spelling"]
    B --> C["Find its 30-second<br/>public preview"]
    C --> D["Measure speed, key,<br/>energy, mood"]
    D --> E["Throw the sound away,<br/>keep the numbers"]
    E --> F["Learn: what did B have<br/>that the others did not?"]
```

The model at the end never sees a title. It sees: *"the last six tracks felt like this;
among thirty candidates, this one was chosen"*.

If a tracklist has a hole ("unknown track"), the chain is cut there. We never pretend that
A was followed by C when something unknown sat between them.

## Behaving well on other people's websites

- **With agreement.** MixesDB allowed this project to read the site, on one condition:
  do not weigh on the server.
- **One request at a time**, with a long pause between two. When a site answers that it is
  busy, the collector waits, then waits longer, then stops for the day.
- **No locked doors.** One popular site now asks visitors to prove they are human. We do
  not work around that; we stopped using it.
- **No music is kept.** Previews are measured in memory and dropped.

We learned the second point the hard way: one night, MixesDB asked for a pause 21 times.
The collector respected each one, but the next version goes twice as slowly.

## What is not in this repository

None of the data is published here: not the collected tracklists, not the DJ's library,
history or recordings. They belong to others or are private. The code to collect your own
is in [`app/engine/sets/`](../../app/engine/sets/); please keep its slow pace, and ask the
sites first.

Downloading music is also possible in the app. Only download what you have the right to
use: the law depends on your country and on the track.

---

Previous: [5. How the app works](5-how-the-app-works.md) ·
Next: [7. What we measured](7-what-we-measured.md) · [Glossary](glossary.md)
