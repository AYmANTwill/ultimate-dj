"""Storage of collected DJ sets, kept apart from the user's library."""
from __future__ import annotations

import json
import sqlite3
import time
import zlib
from pathlib import Path
from typing import Iterable, NamedTuple

from app.config import DATA_DIR
from app.engine import identity

DB_FILE = DATA_DIR / "sets.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sets (
    id         INTEGER PRIMARY KEY,
    source     TEXT NOT NULL,
    source_id  TEXT NOT NULL,
    title      TEXT NOT NULL,
    dj         TEXT NOT NULL,
    date       TEXT,                -- YYYY, YYYY-MM or YYYY-MM-DD
    styles     TEXT NOT NULL,       -- JSON list
    complete   INTEGER NOT NULL,    -- 1 = every track is listed
    links      TEXT NOT NULL,       -- JSON list of audio / video pages
    raw        BLOB,                -- zlib text, to parse again later
    fetched_at INTEGER NOT NULL,
    UNIQUE (source, source_id));
CREATE TABLE IF NOT EXISTS set_tracks (
    set_id     INTEGER NOT NULL REFERENCES sets(id) ON DELETE CASCADE,
    part       INTEGER NOT NULL,    -- several DJs can share one page
    position   INTEGER NOT NULL,
    artist     TEXT NOT NULL,
    title      TEXT NOT NULL,
    label      TEXT NOT NULL,
    minute     REAL,
    follows    INTEGER NOT NULL,    -- 1 = really played right after the
                                    -- previous row, 0 = something is missing
    song_id      INTEGER,           -- filled by identify()
    recording_id INTEGER,
    PRIMARY KEY (set_id, part, position)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_set_tracks_recording
    ON set_tracks(recording_id);
CREATE INDEX IF NOT EXISTS idx_set_tracks_song ON set_tracks(song_id);
CREATE TABLE IF NOT EXISTS collect_state (
    task TEXT PRIMARY KEY, cursor TEXT NOT NULL, done INTEGER NOT NULL,
    updated_at INTEGER NOT NULL);
"""


class SetTrack(NamedTuple):
    artist: str
    title: str
    label: str = ""
    minute: float | None = None
    follows: bool = True
    part: int = 0


class DjSet(NamedTuple):
    source: str
    source_id: str
    title: str
    dj: str
    date: str
    styles: list[str]
    complete: bool
    links: list[str]
    tracks: list[SetTrack]
    raw: str = ""


def connect(path: Path | str = DB_FILE) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    return conn


def save(conn: sqlite3.Connection, found: Iterable[DjSet]) -> int:
    """Insert or refresh sets. Returns how many tracks were written."""
    written = 0
    with conn:
        for s in found:
            conn.execute("DELETE FROM sets WHERE source = ? AND source_id = ?",
                         (s.source, s.source_id))
            key = conn.execute(
                "INSERT INTO sets (source, source_id, title, dj, date, "
                "styles, complete, links, raw, fetched_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (s.source, s.source_id, s.title, s.dj, s.date,
                 json.dumps(s.styles, ensure_ascii=False), int(s.complete),
                 json.dumps(s.links), zlib.compress(s.raw.encode("utf8"))
                 if s.raw else None, int(time.time()))).lastrowid
            conn.executemany(
                "INSERT INTO set_tracks (set_id, part, position, artist, "
                "title, label, minute, follows) VALUES (?,?,?,?,?,?,?,?)",
                [(key, t.part, i, t.artist, t.title, t.label, t.minute,
                  int(t.follows)) for i, t in enumerate(s.tracks)])
            written += len(s.tracks)
    return written


def known(conn: sqlite3.Connection, source: str) -> set[str]:
    return {r[0] for r in conn.execute(
        "SELECT source_id FROM sets WHERE source = ?", (source,))}


def cursor(conn: sqlite3.Connection, task: str) -> tuple[str, bool]:
    row = conn.execute("SELECT cursor, done FROM collect_state "
                       "WHERE task = ?", (task,)).fetchone()
    return (row[0], bool(row[1])) if row else ("", False)


def set_cursor(conn: sqlite3.Connection, task: str, value: str,
               done: bool = False) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO collect_state VALUES (?,?,?,?)",
                     (task, value, int(done), int(time.time())))


def identify(conn: sqlite3.Connection, limit: int = 20_000) -> int:
    """Link collected tracks to songs and recordings (engine.identity), so
    that every spelling of a track counts as one. Returns rows handled."""
    catalogue = identity.Catalogue(conn)
    rows = conn.execute(
        "SELECT t.set_id, t.part, t.position, t.artist, t.title, s.source, "
        "s.source_id FROM set_tracks t JOIN sets s ON s.id = t.set_id "
        "WHERE t.recording_id IS NULL LIMIT ?", (limit,)).fetchall()
    known_names: dict[tuple[str, str], identity.Resolved] = {}
    links = []
    with catalogue.bulk():
        for set_id, part, position, artist, title, source, source_id in rows:
            name = (artist, title)
            if name not in known_names:
                known_names[name] = catalogue.resolve(
                    "sets", f"{artist}\t{title}", artist, title)
            found = known_names[name]
            links.append((found.song_id, found.recording_id,
                          set_id, part, position))
        conn.executemany(
            "UPDATE set_tracks SET song_id = ?, recording_id = ? "
            "WHERE set_id = ? AND part = ? AND position = ?", links)
    return len(rows)


def stats(conn: sqlite3.Connection) -> dict:
    one = lambda q: conn.execute(q).fetchone()[0]     # noqa: E731
    return {"sets": one("SELECT COUNT(*) FROM sets"),
            "with_tracks": one("SELECT COUNT(DISTINCT set_id) "
                               "FROM set_tracks"),
            "tracks": one("SELECT COUNT(*) FROM set_tracks"),
            "transitions": one("SELECT COUNT(*) FROM set_tracks "
                               "WHERE follows = 1 AND position > 0"),
            "identified": one("SELECT COUNT(*) FROM set_tracks "
                              "WHERE recording_id IS NOT NULL"),
            "by_source": dict(conn.execute(
                "SELECT source, COUNT(*) FROM sets GROUP BY source"))}
