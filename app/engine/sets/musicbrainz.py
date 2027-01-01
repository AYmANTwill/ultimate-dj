"""Official DJ mixes from MusicBrainz (CC0 data). Their rule: at most one
request per second, and wait when they answer 503."""
from __future__ import annotations

import sqlite3

from app.engine.sets import store
from app.engine.sets.store import DjSet, SetTrack
from app.logger import log_warning

SOURCE = "musicbrainz"
_API = "https://musicbrainz.org/ws/2/"
_TASK = "musicbrainz:releases"
_PAGE = 25
# One search never gives more than this: asking beyond is refused (HTTP 400),
# so each quarter is a search of its own (a year holds up to 900 mixes).
_MOST = 500
_QUARTERS = tuple(
    f"[{year}-{first} TO {year}-{last}]" for year in range(2026, 1989, -1)
    for first, last in (("10-01", "12-31"), ("07-01", "09-30"),
                        ("04-01", "06-30"), ("01-01", "03-31")))


def fetch_next(get, conn: sqlite3.Connection) -> int | None:
    """Store the next page of DJ-mix releases, None when done."""
    for dates in _QUARTERS:
        task = f"{_TASK}:{dates}"
        offset, done = store.cursor(conn, task)
        if not done:
            break
    else:
        return None
    start = int(offset or 0)
    listing = get(_API + "release", {
        "query": 'secondarytype:"dj-mix" AND status:official '
                 f"AND date:{dates}",
        "fmt": "json", "limit": _PAGE, "offset": start})
    already = store.known(conn, SOURCE)
    seen_groups = {r[0] for r in conn.execute(
        "SELECT json_extract(links, '$[0]') FROM sets WHERE source = ?",
        (SOURCE,))}
    found = 0
    for release in listing["releases"]:
        group = release.get("release-group", {}).get("id", "")
        if release["id"] in already or group in seen_groups:
            continue                      # same mix pressed in another country
        seen_groups.add(group)
        detail = get(_API + f"release/{release['id']}", {
            "inc": "recordings+artist-credits+tags", "fmt": "json"})
        # Saved one by one: a refusal later on the page loses nothing.
        store.save(conn, [parse(detail, group)])
        found += 1
    start += len(listing["releases"])
    if start >= _MOST and listing["count"] > _MOST:
        log_warning(f"sets: musicbrainz {dates}: {listing['count']} mixes, "
                    f"only {_MOST} can be listed")
    store.set_cursor(conn, task, str(start), not listing["releases"]
                     or start >= min(listing["count"], _MOST))
    return found


def _credit(entity: dict) -> str:
    return "".join(c["name"] + c.get("joinphrase", "")
                   for c in entity.get("artist-credit", []))


def parse(release: dict, group: str) -> DjSet:
    tracks = []
    for part, medium in enumerate(release.get("media", [])):
        played = 0.0
        for i, track in enumerate(medium.get("tracks", [])):
            artist, title = _credit(track), track["title"]
            if artist and title and title != "[untitled]":
                tracks.append(SetTrack(artist, title, "", played / 60000,
                                       i > 0, part))
            played += track.get("length") or 0
    return DjSet(SOURCE, release["id"], release["title"], _credit(release),
                 release.get("date", ""),
                 [t["name"] for t in release.get("tags", [])], True,
                 [group], tracks)
