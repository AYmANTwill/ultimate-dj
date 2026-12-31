"""Official DJ mixes from MusicBrainz (CC0 data). Their rule: at most one
request per second, and wait when they answer 503."""
from __future__ import annotations

import sqlite3

from app.engine.sets import store
from app.engine.sets.store import DjSet, SetTrack

SOURCE = "musicbrainz"
_API = "https://musicbrainz.org/ws/2/"
_TASK = "musicbrainz:releases"


def fetch_next(get, conn: sqlite3.Connection) -> int | None:
    """Store the next page of DJ-mix releases, None when done."""
    offset, done = store.cursor(conn, _TASK)
    if done:
        return None
    start = int(offset or 0)
    listing = get(_API + "release", {
        "query": 'secondarytype:"dj-mix" AND status:official',
        "fmt": "json", "limit": 25, "offset": start})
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
    store.set_cursor(conn, _TASK, str(start),
                     not listing["releases"] or start >= listing["count"])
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
