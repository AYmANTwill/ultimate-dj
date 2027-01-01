"""
What the tracks of collected sets SOUND like, so that the logic of a set can
be learned from properties instead of titles.

Deezer publishes a thirty-second preview of most tracks. Each one is fetched,
measured in memory and dropped: only numbers are stored, in `track_traits`.

    tempo, energy measures, chroma, 512-number mood vector

Checked against full files on 32 tracks of the user's library: tempo right
94 % of the time, energy correlation 0.92, mood vectors 0.93 alike.

    python -m app.engine.sets.collect traits --minutes 300
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import NamedTuple

import numpy as np

from app.config import get_ffmpeg
from app.engine import deezer, discreet, identity, keys, mood
from app.logger import log_warning

_SCHEMA = """
CREATE TABLE IF NOT EXISTS track_traits (
    recording_id INTEGER PRIMARY KEY,
    found        INTEGER NOT NULL,     -- 0 = no preview of this recording
    deezer_id    INTEGER,
    duration     REAL,
    bpm          REAL,
    sound        TEXT,                 -- JSON, engine.mood.Sound
    chroma       BLOB,                 -- 24 half floats: mids, then bass
    mood_vec     BLOB,                 -- 512 half floats, engine.mood
    measured_at  INTEGER NOT NULL);
"""
_MIN_RUN = 8                 # tracks in a row that tell the story of a set
_BATCH = 24
_FETCHERS = 4                # far below Deezer's 50 requests per 5 seconds
_RATE, _CLAP_RATE, _CLAP_S = 22050, 48000, 10

# The DJ's own styles first.
STYLES = ("Hard Techno", "Hardcore", "UK Garage", "Speed Garage", "Bassline",
          "Acid Techno", "Hard House", "Hard Trance", "Techno", "Acid",
          "Tech House", "House", "Electro", "Breakbeat", "Trance", "Minimal")


class Preview(NamedTuple):
    recording_id: int
    deezer_id: int
    duration: float
    audio: np.ndarray        # mono, _CLAP_RATE


def wanted(conn: sqlite3.Connection, limit: int) -> list[tuple]:
    """[(recording_id, artist, title)] still unknown, from the sets worth
    learning from, one style after the other in turn."""
    conn.executescript(_SCHEMA)
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS good_sets AS "
                 "SELECT DISTINCT set_id FROM (SELECT set_id FROM set_tracks "
                 "GROUP BY set_id, part HAVING SUM(follows) >= ?)",
                 (_MIN_RUN,))
    out: dict[int, tuple] = {}
    share = max(1, limit // len(STYLES))
    for style in STYLES:
        for row in conn.execute(
                "SELECT t.recording_id, MIN(t.artist), MIN(t.title) "
                "FROM set_tracks t JOIN sets s ON s.id = t.set_id "
                "WHERE t.set_id IN (SELECT set_id FROM good_sets) "
                "AND s.styles LIKE ? AND t.recording_id IS NOT NULL "
                "AND t.recording_id NOT IN "
                "(SELECT recording_id FROM track_traits) "
                "GROUP BY t.recording_id ORDER BY COUNT(*) DESC, "
                "t.recording_id LIMIT ?", (f'%"{style}"%', share)):
            out.setdefault(row[0], tuple(row))
    return list(out.values())


def _search(artist: str, title: str) -> dict | None:
    """The Deezer entry of this very recording, with a preview."""
    name = identity.parse(artist, title)
    query = urllib.parse.quote(f"{artist} {title}".replace("&", " ")[:100])
    best: tuple[float, dict] | None = None
    for entry in deezer._get_json(
            f"search?q={query}&limit=8").get("data") or []:
        match = identity.compare(name, identity.parse(
            entry["artist"]["name"], entry["title"]))
        if match.relation == identity.SAME and entry.get("preview") and (
                best is None or match.confidence > best[0]):
            best = (match.confidence, entry)
    return best[1] if best else None


def fetch(recording: tuple) -> Preview | None:
    """Preview decoded in memory. None when Deezer does not have the track."""
    recording_id, artist, title = recording
    entry = _search(artist, title)
    if entry is None:
        return None
    request = urllib.request.Request(entry["preview"],
                                     headers={"User-Agent": deezer._UA})
    with urllib.request.urlopen(request, timeout=30) as answer:
        packed = answer.read()
    done = subprocess.run(
        [get_ffmpeg(), "-v", "error", "-i", "pipe:0", "-f", "f32le",
         "-ac", "1", "-ar", str(_CLAP_RATE), "pipe:1"],
        input=packed, capture_output=True, timeout=60, check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    audio = np.frombuffer(done.stdout, dtype="<f4")
    if len(audio) < _CLAP_S * _CLAP_RATE:
        return None
    return Preview(recording_id, entry["id"], entry["duration"], audio)


def measure(preview: Preview) -> tuple:
    """(bpm, sound, chroma) as stored. Runs in the fetching threads."""
    import soxr
    from app.engine.analyzer import detect_bpm
    y = soxr.resample(preview.audio, _CLAP_RATE, _RATE)
    return (detect_bpm(y, _RATE),
            json.dumps([round(v, 5) for v in mood.measure(y, _RATE, [])]),
            keys.chroma(y, _RATE).astype(np.float16).tobytes())


def listen(previews: list[Preview]) -> list[bytes]:
    """Mood vector of each preview, from three extracts."""
    import torch
    from app.engine.embeddings import _ensure_clap
    length = _CLAP_S * _CLAP_RATE
    extracts = [p.audio[int(at):int(at) + length] for p in previews
                for at in np.linspace(0, len(p.audio) - length, 3)]
    model, processor = _ensure_clap()
    with torch.no_grad():
        heard = mood._features(model.get_audio_features(**processor(
            audio=extracts, sampling_rate=_CLAP_RATE, return_tensors="pt")))
    vectors = heard.reshape(len(previews), 3, -1).mean(axis=1)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-9
    return [mood.pack(v) for v in vectors]


def _attempt(recording: tuple) -> tuple[int, Preview | None, tuple, bool]:
    """(id, preview, measures, answered)"""
    try:
        preview = fetch(recording)
        return (recording[0], preview,
                measure(preview) if preview else (), True)
    except Exception as e:               # network: try again another day
        log_warning(f"traits: {recording[1]} - {recording[2]}: {e}")
        return recording[0], None, (), False


def _store(conn: sqlite3.Connection, answers: list[tuple]) -> int:
    now = int(time.time())
    heard = [(p, m) for _, p, m, _ in answers if p is not None]
    vectors = listen([p for p, _ in heard]) if heard else []
    rows = [(p.recording_id, 1, p.deezer_id, p.duration, *m, v, now)
            for (p, m), v in zip(heard, vectors)]
    rows += [(key, 0, *[None] * 6, now)
             for key, p, _, answered in answers if answered and p is None]
    with conn:
        conn.executemany("INSERT OR REPLACE INTO track_traits "
                         "VALUES (?,?,?,?,?,?,?,?,?)", rows)
    return len(heard)


def collect(conn: sqlite3.Connection, over) -> int:
    """Measure tracks until `over()`; returns how many were found."""
    from app.engine.sets import store
    total = 0
    failed: set[int] = set()             # not asked again in this run
    with ThreadPoolExecutor(_FETCHERS) as pool:
        while not over():
            discreet.wait_until_free(over)
            store.identify(conn, 2000)
            queue = [r for r in wanted(conn, 40 * _BATCH + len(failed))
                     if r[0] not in failed]
            batches = [queue[i:i + _BATCH]
                       for i in range(0, len(queue), _BATCH)]
            answered = False
            coming = [pool.submit(_attempt, r) for r in batches[0]] \
                if batches else []
            for following in [*batches[1:], []]:
                if not coming:
                    break
                discreet.wait_until_free(over)
                answers = [f.result() for f in coming]
                # The next batch is fetched while this one is listened to.
                coming = [] if over() else [pool.submit(_attempt, r)
                                            for r in following]
                answered = any(a[3] for a in answers) or answered
                if answered:             # else offline: nobody is to blame
                    failed |= {a[0] for a in answers if not a[3]}
                total += _store(conn, answers)
            if not answered:
                break                    # nothing left, or offline
    return total
