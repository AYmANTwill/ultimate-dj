"""
Music discovery: new tracks close to what the DJ already loves.

Built on Deezer's public API (no key, no login). Around each seed we collect
the seed artist's radio, his own hits and the hits of related artists; a style
description pulls public playlists. A track suggested from several directions
ranks higher. Tracks already in the library or rejected before are left out.

Without a seed we start from the artists actually played in Rekordbox.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from app.config import DATA_DIR
from app.engine import deezer
from app.logger import log_warning

TASTE_DB = DATA_DIR / "taste_profile.json"

_WORKERS = 4                # Deezer allows 50 requests per 5 seconds
_MAX_SEEDS = 5
_RELATED = 5                # related artists explored per seed
_MAX_PER_ARTIST = 2         # a discovery list, not a discography
_RECENT_SESSIONS = 12


# ══════════════════════════════════════════════════════════════════
# Taste Profile — learns from user's liked/disliked tracks
# ══════════════════════════════════════════════════════════════════

def _load_taste() -> dict:
    if TASTE_DB.exists():
        try:
            return json.loads(TASTE_DB.read_text())
        except Exception as e:
            from app.logger import log_warning
            log_warning(f"discovery: taste profile corrompu, reset "
                        f"({TASTE_DB.name}): {e}")
    return {
        "liked_artists": {},       # artist -> count
        "liked_bpm_range": [120, 150],
        "liked_energy_range": [4, 9],
        "liked_keys": {},          # camelot code -> count
        "liked_titles": [],        # titles the user explicitly kept
        "disliked_titles": [],     # titles the user discarded
        "genres": {},              # genre keyword -> count
        "description": "",         # user's free-text style description
        "iterations": 0,
    }


def _save_taste(taste: dict):
    TASTE_DB.write_text(json.dumps(taste, indent=2))


def record_like(track: dict, taste: dict | None = None) -> dict:
    """Record that the user liked a track."""
    if taste is None:
        taste = _load_taste()

    artist = track.get("artist", "")
    for a in artist.split(","):
        a = a.strip()
        if a:
            taste["liked_artists"][a] = taste["liked_artists"].get(a, 0) + 1

    bpm = track.get("bpm")
    if bpm:
        lo, hi = taste["liked_bpm_range"]
        taste["liked_bpm_range"] = [min(lo, bpm - 5), max(hi, bpm + 5)]

    energy = track.get("energy")
    if energy:
        lo, hi = taste["liked_energy_range"]
        taste["liked_energy_range"] = [min(lo, energy - 0.5), max(hi, energy + 0.5)]

    cam = track.get("camelot", "")
    if cam:
        taste["liked_keys"][cam] = taste["liked_keys"].get(cam, 0) + 1

    title = track.get("title", "")
    if title and title not in taste["liked_titles"]:
        taste["liked_titles"].append(title)

    _save_taste(taste)
    return taste


def record_dislike(track: dict, taste: dict | None = None) -> dict:
    """Record that the user discarded a track."""
    if taste is None:
        taste = _load_taste()
    title = track.get("title", "")
    if title and title not in taste["disliked_titles"]:
        taste["disliked_titles"].append(title)
    _save_taste(taste)
    return taste


def set_description(text: str):
    """Save user's free-text description of their style."""
    taste = _load_taste()
    taste["description"] = text
    _save_taste(taste)


def get_taste() -> dict:
    return _load_taste()


# ══════════════════════════════════════════════════════════════════
# Deezer lookups
# ══════════════════════════════════════════════════════════════════

def _fetch(path: str) -> list[dict]:
    try:
        return deezer._get_json(path).get("data") or []
    except Exception as e:
        log_warning(f"discovery: Deezer {path.split('?')[0]}: {e}")
        return []


def _item(track: dict, source: str) -> dict | None:
    item = deezer._track_item(track)
    if item is None:
        return None
    return {**item, "source": source,
            "preview_url": track.get("preview") or "",
            "link": track.get("link")
            or f"https://www.deezer.com/track/{track['id']}"}


def search_tracks(query: str, limit: int = 20) -> list[dict]:
    """Tracks matching a free-text query."""
    found = _fetch(f"search?q={quote(query)}&limit={limit}")
    return [i for i in (_item(t, "recherche") for t in found) if i]


def _artist_of(seed: str) -> dict | None:
    """Deezer artist behind 'Artist Title' or a plain artist name."""
    found = _fetch(f"search?q={quote(seed)}&limit=1")
    if found:
        return found[0].get("artist")
    return next(iter(_fetch(f"search/artist?q={quote(seed)}&limit=1")), None)


def _around_artist(artist: dict) -> list[tuple[str, str]]:
    """(endpoint, reason shown to the user) to explore for one artist."""
    name, key = artist["name"], artist["id"]
    related = _fetch(f"artist/{key}/related?limit={_RELATED}")
    return [(f"artist/{key}/radio?limit=25", f"dans l'esprit de {name}"),
            (f"artist/{key}/top?limit=5", f"titre fort de {name}"),
            *((f"artist/{r['id']}/top?limit=5", f"proche de {name}")
              for r in related)]


def _around_style(style: str) -> list[tuple[str, str]]:
    playlists = _fetch(f"search/playlist?q={quote(style)}&limit=3")
    return [(f"playlist/{p['id']}/tracks?limit=40", f"playlist {p['title']}")
            for p in playlists]


def _played_artists() -> list[str]:
    """Artists most played in the DJ's latest Rekordbox sessions."""
    from app.engine import rekordbox_bridge
    plays = Counter(
        t["artist"] for session in
        rekordbox_bridge.play_history()[-_RECENT_SESSIONS:]
        for t in session["tracks"] if t["artist"])
    return [artist for artist, _ in plays.most_common(_MAX_SEEDS)]


# ══════════════════════════════════════════════════════════════════
# Playlist generation
# ══════════════════════════════════════════════════════════════════

def _identity(text: str) -> str:
    """Comparable title: no version in brackets, no 'feat.', no numbering."""
    text = re.sub(r"^\d+\s*[-_.]\s*", "", (text or "").lower())
    text = re.sub(r"[(\[].*?[)\]]|\bfeat\.?.*|\bft\.?.*", " ", text)
    return " ".join(re.findall(r"\w+", text))


def _owned_titles() -> set[str]:
    """Titles in the library, with and without the 'Artist - ' part."""
    from app.engine.library import get_connection
    owned = set()
    for (title,) in get_connection().execute(
            "SELECT title FROM tracks "
            "WHERE COALESCE(source, 'user') = 'user'").fetchall():
        owned.add(_identity(title))
        owned.add(_identity((title or "").split(" - ", 1)[-1]))
    return owned - {""}


def _seeds(seed_songs: list[str] | None, kept: list[dict],
           taste: dict, style: str) -> list[str]:
    if seed_songs:
        return seed_songs[:_MAX_SEEDS]
    if kept:
        return [f"{t.get('artist', '')} {t.get('title', '')}".strip()
                for t in kept[-_MAX_SEEDS:]]
    if style:
        return []
    liked = sorted(taste["liked_artists"], reverse=True,
                   key=taste["liked_artists"].get)
    return list(dict.fromkeys([*_played_artists(), *liked]))[:_MAX_SEEDS]


def generate_playlist(
    seed_songs: list[str] | None = None,
    style_desc: str = "",
    count: int = 20,
    kept_tracks: list[dict] | None = None,
) -> list[dict]:
    """Suggest `count` tracks the DJ does not own yet, best first.

    Each has title, artist, duration, preview_url, link and `source`, the
    reason it is there. Network-bound: call from a worker thread.
    """
    kept = kept_tracks or []
    taste = _load_taste()
    _save_taste({**taste, "description": style_desc or taste["description"],
                 "iterations": taste.get("iterations", 0) + 1})

    with ThreadPoolExecutor(_WORKERS) as pool:
        artists = {a["id"]: a for a in pool.map(
            _artist_of, _seeds(seed_songs, kept, taste, style_desc)) if a}
        places = [p for group in pool.map(_around_artist, artists.values())
                  for p in group]
        if style_desc:
            places += _around_style(style_desc)
        # The same endpoint reached twice keeps its first reason.
        places = list(dict(places[::-1]).items())[::-1]
        lists = list(pool.map(lambda p: _fetch(p[0]), places))

    known = (_owned_titles() | {_identity(t) for t in taste["disliked_titles"]}
             | {_identity(t.get("title", "")) for t in kept})
    scores: dict[tuple[str, str], float] = {}
    items: dict[tuple[str, str], dict] = {}
    for (_, reason), tracks in zip(places, lists):
        for rank, track in enumerate(tracks):
            item = _item(track, reason)
            if item is None or _identity(item["title"]) in known:
                continue
            key = (item["artist"].lower(), _identity(item["title"]))
            scores[key] = scores.get(key, 0.0) + 1.0 / (10 + rank)
            items.setdefault(key, item)

    per_artist: Counter = Counter()
    chosen = []
    for key in sorted(scores, key=scores.get, reverse=True):
        if per_artist[key[0]] < _MAX_PER_ARTIST:
            per_artist[key[0]] += 1
            chosen.append(items[key])
    return chosen[:count]
