"""
MixesDB reader (www.mixesdb.com), used with the site's agreement.

Their one request: do not hit the server too often. So there is a single
connection, fifty pages per call instead of one, a pause after every answer
that grows when the server slows down, `maxlag` so the wiki can turn us away
when it is busy, and a full stop when it insists (see collect.Pacer).
"""
from __future__ import annotations

import re
import sqlite3
from typing import Iterator

from app.engine.sets import store
from app.engine.sets.store import DjSet, SetTrack

SOURCE = "mixesdb"
_API = "https://www.mixesdb.com/w/api.php"
PAGES_PER_CALL = 50

# Closest to the DJ's own music first; the big general styles come last.
CATEGORIES = (
    "Hard Techno", "Hardcore", "Hard Trance", "Hard House", "UK Garage",
    "Acid", "Acid Techno", "Electro", "Breakbeat", "Bassline", "Speed Garage",
    "Techno", "Trance", "Tech House", "Minimal", "House")

_HEADER_RE = re.compile(r"^==\s*Tracklist.*?==\s*$", re.I | re.M)
_LIST_RE = re.compile(r"<list>(.*?)</list>", re.S | re.I)
_CATEGORY_RE = re.compile(r"\[\[Category:([^\]|]+)", re.I)
_LINK_RE = re.compile(r"https?://[^\s|}\]]+")
_TITLE_RE = re.compile(r"^(\d{4}(?:-\d{2}){0,2})(?:-?x*)*\s*-\s*(.+)$")
_CUE_RE = re.compile(r"^\[?\(?((?:\d{1,2}:)?\d{1,3}(?::\d{2})?|\?+)\)?\]\s*")
_LABEL_RE = re.compile(r"\s*\[([^\[\]]+)\]\s*$")
_NOT_STYLES = re.compile(r"^(?:Tracklist: |\d{4}$)")


def list_pages(get, conn: sqlite3.Connection, category: str) -> Iterator[int]:
    """Yield after each call; ids are queued in collect_state as we go."""
    task = f"mixesdb:list:{category}"
    position, done = store.cursor(conn, task)
    while not done:
        answer = get(_API, {
            "action": "query", "format": "json", "maxlag": 5,
            "list": "categorymembers", "cmtitle": f"Category:{category}",
            "cmnamespace": 0, "cmlimit": 500, "cmprop": "ids",
            **({"cmcontinue": position} if position else {})})
        ids = [p["pageid"] for p in answer["query"]["categorymembers"]]
        with conn:
            conn.execute("CREATE TABLE IF NOT EXISTS mixesdb_queue "
                         "(pageid INTEGER PRIMARY KEY, rank INTEGER)")
            conn.executemany(
                "INSERT OR IGNORE INTO mixesdb_queue VALUES (?, ?)",
                [(i, CATEGORIES.index(category)) for i in ids])
        position = answer.get("continue", {}).get("cmcontinue", "")
        done = not position
        store.set_cursor(conn, task, position, done)
        yield len(ids)


def fetch_next(get, conn: sqlite3.Connection) -> int | None:
    """Download and store the next fifty queued mixes, None when done."""
    ids = [r[0] for r in conn.execute(
        "SELECT pageid FROM mixesdb_queue WHERE rank >= 0 "
        "ORDER BY rank, pageid DESC LIMIT ?", (PAGES_PER_CALL,))]
    if not ids:
        return None
    answer = get(_API, {
        "action": "query", "format": "json", "maxlag": 5,
        "prop": "revisions", "rvprop": "content", "rvslots": "main",
        "pageids": "|".join(map(str, ids))})
    found = []
    for key, page in answer["query"]["pages"].items():
        for revision in page.get("revisions", [])[:1]:
            text = (revision.get("slots", {}).get("main", {}).get("*")
                    or revision.get("*") or "")
            found.append(parse(key, page["title"], text))
    store.save(conn, found)
    with conn:
        conn.executemany("UPDATE mixesdb_queue SET rank = -1 "
                         "WHERE pageid = ?", [(i,) for i in ids])
    return len(found)


def parse(page_id: str, title: str, text: str) -> DjSet:
    """Read one wiki page."""
    dated = _TITLE_RE.match(title)
    date, rest = dated.groups() if dated else ("", title)
    categories = [c.strip() for c in _CATEGORY_RE.findall(text)]
    dj = re.split(r"\s+-\s+|\s+@\s+", rest)[0].strip()
    header = _HEADER_RE.search(text)
    body = text[header.end():] if header else ""
    body = re.split(r"^==[^=]", body, maxsplit=1, flags=re.M)[0]
    return DjSet(
        SOURCE, str(page_id), title, dj, date,
        [c for c in categories if not _NOT_STYLES.match(c) and c != dj],
        "Tracklist: complete" in categories,
        _LINK_RE.findall(text[:header.start()] if header else text)[:6],
        _read_tracks(body), text)


def _read_tracks(body: str) -> list[SetTrack]:
    lists = _LIST_RE.findall(body)
    lines = "\n;\n".join(lists).splitlines() if lists else [
        line for line in body.splitlines()
        if line.startswith(("#", ";", "'''"))]
    tracks: list[SetTrack] = []
    part, follows = 0, False
    for line in lines:
        line = line.strip()
        if line.startswith(";") or (line.startswith("'''")
                                    and line.endswith("'''")):
            part += bool(tracks)        # another DJ or another hour begins
            follows = False
            continue
        line = re.sub(r"^#+\s*|^\+\s*", "", line)
        line = re.sub(r"'''.*?'''|<[^>]+>|\{\{.*?\}\}", "", line).strip()
        line = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", line)
        cue = _CUE_RE.match(line)
        if cue:
            line = line[cue.end():]
        track = _read_name(line)
        if track is None:
            follows = follows and not line       # "...", "?" or an ID
            continue
        tracks.append(SetTrack(*track, _minutes(cue.group(1) if cue else ""),
                               follows, part))
        follows = True
    return tracks


def _read_name(line: str) -> tuple[str, str, str] | None:
    """(artist, title, label), None for a gap or an unknown track."""
    label = _LABEL_RE.search(line)
    if label:
        line = line[:label.start()]
    artist, dash, title = line.partition(" - ")
    artist, title = artist.strip(" ?"), title.strip()
    if not dash or not artist or not title.strip(" ?") \
            or artist.upper() in ("ID", "UNKNOWN") \
            or title.upper() in ("ID", "UNKNOWN"):
        return None
    return artist, title, label.group(1).strip() if label else ""


def _minutes(cue: str) -> float | None:
    """'021' and '21' are minutes, '1:02:30' is h:m:s, '62:30' is m:s."""
    if not cue or "?" in cue:
        return None
    pieces = [int(p) for p in cue.split(":")]
    if len(pieces) == 1:
        return float(pieces[0])
    if len(pieces) == 2:
        return pieces[0] + pieces[1] / 60
    return pieces[0] * 60 + pieces[1] + pieces[2] / 60
