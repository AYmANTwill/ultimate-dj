# 9. The code

*For people who want to read, run or change it.*

Python 3.11 or 3.12, Windows 10 or 11. The interface uses CustomTkinter, the data SQLite.

## Two halves that do not mix

```mermaid
flowchart TD
    UI["<b>app/ui</b><br/>windows and buttons"] --> EN["<b>app/engine</b><br/>all the thinking, no window code"]
    EN --> D[("data/<br/>library, sets, caches<br/>never published")]
    EN -. reads only .-> RB["Rekordbox"]
    EN -. reads only .-> MU["Music files"]
    CLI["Commands"] --> EN
```

`engine` knows nothing about windows, so it can be tested and used alone. `ui` only shows
what `engine` answers.

## Where is what

| You want to understand... | Open |
|---|---|
| **Listening** | |
| Finding beats and bars | [`beatgrid.py`](../../app/engine/beatgrid.py), [`analyzer.py`](../../app/engine/analyzer.py) |
| Cutting a track into parts | [`segmentation.py`](../../app/engine/segmentation.py) |
| Key | [`keys.py`](../../app/engine/keys.py) |
| Energy and mood | [`mood.py`](../../app/engine/mood.py), [`embeddings.py`](../../app/engine/embeddings.py) |
| Sung words | [`lyrics.py`](../../app/engine/lyrics.py) |
| **Choosing and planning** | |
| The learned suggestions | [`recommender.py`](../../app/engine/recommender.py) |
| When and how to mix | [`planner.py`](../../app/engine/planner.py) |
| Hearing which track is on, and where in it | [`ear.py`](../../app/engine/ear.py) |
| Preparing a whole set on paper | [`rehearsal.py`](../../app/engine/rehearsal.py) |
| Turning it into sound | [`mixdown.py`](../../app/engine/mixdown.py) |
| The small window's advice | [`copilot.py`](../../app/engine/copilot.py) |
| **Live** | |
| Reading Rekordbox | [`rekordbox_bridge.py`](../../app/engine/rekordbox_bridge.py), [`live.py`](../../app/engine/live.py) |
| The controller | [`midi_recorder.py`](../../app/engine/midi_recorder.py), [`follower.py`](../../app/engine/follower.py), [`set_story.py`](../../app/engine/set_story.py) |
| Voice and questions | [`commentary.py`](../../app/engine/commentary.py), [`debrief.py`](../../app/engine/debrief.py) |
| Playing two synced decks | [`player.py`](../../app/engine/player.py) |
| **Data** | |
| The library | [`library.py`](../../app/engine/library.py) |
| Same music, other name | [`identity.py`](../../app/engine/identity.py) |
| Collecting sets | [`sets/`](../../app/engine/sets/) |
| Finding and fetching music | [`discovery.py`](../../app/engine/discovery.py), [`music_search.py`](../../app/engine/music_search.py), [`downloader.py`](../../app/engine/downloader.py) |
| Repairing damaged files | [`repair.py`](../../app/engine/repair.py) |
| **Earlier experiments**, kept as a fallback | |
| Counting pairs | [`cooccurrence.py`](../../app/engine/cooccurrence.py) |
| The Siamese network | [`transition_model.py`](../../app/engine/transition_model.py), [`training_pipeline.py`](../../app/engine/training_pipeline.py) |
| Reading 1001tracklists | [`tracklists.py`](../../app/engine/tracklists.py) |

Every file starts with a short text that says what it does and why.

## Run it

```bash
git clone https://github.com/AYmANTwill/ultimate-dj.git
cd ultimate-dj
python -m pip install -r requirements.txt
python run.py
```

It works without Rekordbox, without a controller and without the heavy AI packages, with
fewer features:

- **Mood** needs `pip install torch transformers` (about 2 GB).
- **Writing down spoken comments** needs a speech model, prepared once (about 1.6 GB to
  download, 0.8 GB kept):

  ```bash
  pip install torch transformers faster-whisper
  ct2-transformers-converter --model openai/whisper-large-v3-turbo \
      --output_dir data/models/whisper-turbo-int8 --quantization int8 \
      --copy_files tokenizer.json preprocessor_config.json
  ```

## Test it

```bash
python -m pytest tests/ -q        # everything, no internet needed
python tests/smoke_full.py        # builds every page
ruff check . --select E4,E7,E9,F,W --ignore E701
```

The same checks run on GitHub for every change, and block it when they fail.

Tests describe behaviour. To learn what a module promises, read its test:
[`test_planner.py`](../../tests/test_planner.py) is a good start.

## Useful commands

```bash
python -m app.engine.sets.collect mixesdb --minutes 60   # ask the site first
python -m app.engine.lyrics --minutes 60                 # index of sung words
python tools/make_figures.py                             # redraw these diagrams
python tools/midi_probe.py                               # what does my controller send?
```

## Rules for changes

1. **Never write into a music file** outside `repair.py` and the explicit tag option.
2. **Measure before claiming.** A new idea is judged on sets it has never seen, against a
   simple baseline.
3. **No silent failure.** An error is shown or logged, never swallowed.
4. **A bug gets a test** that fails first.
5. **Be gentle** with other people's servers.

---

Previous: [8. Tour of the app](8-tour-of-the-app.md) · [Glossary](glossary.md) ·
[All documents](../README.md)
