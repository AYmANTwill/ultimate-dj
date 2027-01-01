"""
The words sung in the library, each with its moment: to start a track on the
word another one ends with.

    collect(conn, over)       read the tracks with a clear voice, one by one
    where(conn, "party")      -> [Sung], every time it is sung
    shared(conn, a, b)        -> [(word, [moments in a], [moments in b])]
    python -m app.engine.lyrics --minutes 60

Words stay on this computer, as an index to search: nothing shows or exports
the text of a song. Read-only on audio files.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import time
from typing import Callable, NamedTuple


from app.logger import log_info, log_warning

_SCHEMA = """
CREATE TABLE IF NOT EXISTS lyrics (
    path        TEXT PRIMARY KEY,
    language    TEXT,
    words       TEXT NOT NULL,       -- JSON [[word, start, end], …]
    measured_at INTEGER NOT NULL);
"""
_RATE = 16000
_CLEAR_VOICE = 75            # of 100, engine.mood
_SURE = 0.5                  # a word less certain than this is not kept
_VOICE = 0.3                 # singing is further from speech than talking
_LONGEST_S = 28.0
_SHORTEST_WORD = 3
# Said in every song: no bridge to build on them.
_COMMON = frozenset("""
the and you that this with for are not but was his her she him they them your
our all out one can get got just like know now when what who how why will been
have has had from there here then than too very into about dont don't i'm it's
les des une est que qui pour pas sur avec dans tout mais vous nous elle ils
los las una por con como para más pero muy
""".split())


class Sung(NamedTuple):
    path: str
    word: str
    start: float


def _plain(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower()).strip("'_")


def listen(path: str) -> tuple[str, list[list]]:
    """(language, [[word, start, end]]) for one file."""
    import soundfile as sf
    import soxr
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    from app.engine import commentary
    audio, rate = sf.read(path, dtype="float32", always_2d=True)
    audio = soxr.resample(audio.mean(axis=1), rate, _RATE)
    words: list[list] = []
    language = None
    for voice in get_speech_timestamps(audio, VadOptions(
            threshold=_VOICE, min_speech_duration_ms=400, speech_pad_ms=300,
            max_speech_duration_s=_LONGEST_S)):
        heard, info = commentary._listener().transcribe(
            audio[voice["start"]:voice["end"]], language=language,
            beam_size=3, word_timestamps=True,
            condition_on_previous_text=False)
        language = language or info.language
        begins = voice["start"] / _RATE
        words += [[_plain(w.word), round(float(begins + w.start), 2),
                   round(float(begins + w.end), 2)]
                  for part in heard for w in part.words or []
                  if w.probability >= _SURE and _plain(w.word)]
    return language or "", words


def _wanted(conn: sqlite3.Connection) -> list[str]:
    """Tracks with a clear voice not read yet, the clearest first."""
    from app.engine import library, mood
    done = {r[0] for r in conn.execute("SELECT path FROM lyrics")}
    voices = [(mood.of(t).get("vocal", 0), t["path"])
              for t in library.all_tracks(conn) if t["path"] not in done]
    return [path for voice, path in sorted(voices, reverse=True)
            if voice >= _CLEAR_VOICE]


def collect(conn: sqlite3.Connection, over: Callable[[], bool]) -> int:
    """Read tracks until `over()`; each one is kept as soon as it is done."""
    from app.engine import discreet
    conn.executescript(_SCHEMA)
    done = 0
    for path in _wanted(conn):
        discreet.wait_until_free(over)
        if over():
            break
        try:
            language, words = listen(path)
        except Exception as e:
            log_warning(f"lyrics: {path}: {e}")
            continue
        with conn:
            conn.execute("INSERT OR REPLACE INTO lyrics VALUES (?,?,?,?)", (
                path, language, json.dumps(words, ensure_ascii=False),
                int(time.time())))
        done += 1
    log_info(f"lyrics: {done} tracks read")
    return done


def _words(conn: sqlite3.Connection, path: str) -> list[list]:
    conn.executescript(_SCHEMA)
    row = conn.execute("SELECT words FROM lyrics WHERE path = ?",
                       (path,)).fetchone()
    return json.loads(row[0]) if row else []


def where(conn: sqlite3.Connection, word: str) -> list[Sung]:
    """Every moment a word is sung in the library."""
    wanted = _plain(word)
    conn.executescript(_SCHEMA)
    return [Sung(path, sung, start)
            for path, words in conn.execute("SELECT path, words FROM lyrics")
            for sung, start, _ in json.loads(words) if sung == wanted]


def shared(conn: sqlite3.Connection, a: str, b: str
           ) -> list[tuple[str, list[float], list[float]]]:
    """Telling words sung in both tracks, the rarest in them first."""
    moments: list[dict[str, list[float]]] = []
    for path in (a, b):
        found: dict[str, list[float]] = {}
        for word, start, _ in _words(conn, path):
            if len(word) >= _SHORTEST_WORD and word not in _COMMON:
                found.setdefault(word, []).append(start)
        moments.append(found)
    both = moments[0].keys() & moments[1].keys()
    return sorted(((w, moments[0][w], moments[1][w]) for w in both),
                  key=lambda x: (len(x[1]) + len(x[2]), x[0]))


def main() -> None:
    from app.engine import discreet
    from app.engine.library import get_connection
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minutes", type=float, default=60)
    end = time.monotonic() + 60 * parser.parse_args().minutes
    discreet.settle(mind_heat=False)
    print({"read": collect(get_connection(), lambda: time.monotonic() > end)})


if __name__ == "__main__":
    main()
