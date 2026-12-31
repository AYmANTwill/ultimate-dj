"""Tracklists written by hand under YouTube sets: chapters or descriptions,
with the time of every track. Text only, no audio or video is downloaded."""
from __future__ import annotations

import re
import sqlite3

from app.engine.sets import store
from app.engine.sets.store import DjSet, SetTrack

SOURCE = "youtube"
_MIN_SECONDS = 25 * 60
_MIN_TRACKS = 6

_LINE_RE = re.compile(
    r"^\W*(?:\d{1,3}[.)]\s+)?\W*((?:\d{1,2}:)?\d{1,2}:\d{2})\W+(.+)$")
_TAIL_TIME_RE = re.compile(r"^(.+?)\W+((?:\d{1,2}:)?\d{1,2}:\d{2})\W*$")
_UNKNOWN_RE = re.compile(r"^(?:id|unknown|unreleased|\?+)$", re.I)


class _Silent:
    debug = info = warning = error = lambda *args: None


def _ydl(**options):
    import yt_dlp
    return yt_dlp.YoutubeDL({"quiet": True, "logger": _Silent(),
                             "skip_download": True, **options})


def search(query: str, count: int = 15) -> list[str]:
    """Ids of videos long enough to be a set. One request."""
    with _ydl(extract_flat="in_playlist") as y:
        found = y.extract_info(f"ytsearch{count}:{query}", download=False)
    return [e["id"] for e in found.get("entries", [])
            if (e.get("duration") or 0) >= _MIN_SECONDS]


def fetch(video_id: str) -> DjSet:
    with _ydl(ignore_no_formats_error=True) as y:
        video = y.extract_info(
            f"https://www.youtube.com/watch?v={video_id}", download=False)
    return parse(video)


def parse(video: dict) -> DjSet:
    tracks = read_tracks(video.get("chapters") or [],
                         video.get("description") or "")
    date = video.get("upload_date") or ""
    if len(date) == 8:
        date = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    title = video.get("title") or ""
    return DjSet(SOURCE, video["id"], title,
                 re.split(r"\s[-|@]\s|\s*\|\s*", title)[0].strip(), date,
                 video.get("tags") or [], False,
                 [f"https://www.youtube.com/watch?v={video['id']}"], tracks)


def _seconds(text: str) -> int:
    total = 0
    for piece in text.split(":"):
        total = total * 60 + int(piece)
    return total


def read_tracks(chapters: list[dict], description: str) -> list[SetTrack]:
    """The better of the two places people write tracklists in."""
    rows = [(c["start_time"], c["title"]) for c in chapters]
    written = []
    for line in description.splitlines():
        if (m := _LINE_RE.match(line.strip())):
            written.append((_seconds(m.group(1)), m.group(2)))
        elif (m := _TAIL_TIME_RE.match(line.strip())):
            written.append((_seconds(m.group(2)), m.group(1)))
    best = max((_to_tracks(rows), _to_tracks(written)), key=len)
    return best if len(best) >= _MIN_TRACKS else []


def _to_tracks(rows: list[tuple[float, str]]) -> list[SetTrack]:
    tracks, follows, last = [], False, -1.0
    for start, text in rows:
        text = text.replace("–", "-").replace("—", "-").strip(" -|")
        artist, dash, title = text.partition(" - ")
        artist, title = artist.strip(), title.strip()
        if start < last:
            return []                      # not a timeline of this video
        last = start
        if not dash or _UNKNOWN_RE.match(artist) or _UNKNOWN_RE.match(title):
            follows = False
            continue
        tracks.append(SetTrack(artist, title, "", start / 60, follows))
        follows = True
    return tracks


def collect(conn: sqlite3.Connection, query: str, pause) -> int:
    """Store the sets one search leads to. `pause` runs after each request."""
    task = f"youtube:{query}"
    if store.cursor(conn, task)[1]:
        return 0
    ids = search(query)
    pause()
    already, kept = store.known(conn, SOURCE), 0
    for video_id in ids:
        if video_id in already:
            continue
        found = fetch(video_id)
        store.save(conn, [found])          # also when empty: never asked twice
        kept += bool(found.tracks)
        pause()
    store.set_cursor(conn, task, "", True)
    return kept
