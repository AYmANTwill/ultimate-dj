"""
Unified music search for the Download browser — Spotify + Deezer.

The user types any song / artist / "artist - title" (typos welcome). The
fuzzy matching is delegated to Spotify's and Deezer's own search engines —
verified top-tier and typo-tolerant — and this module merges, dedupes and
ranks the combined results into download-ready suggestions.

    from app.engine import music_search
    hits = music_search.search("one more tim")   # -> Daft Punk — One More Time …

Each hit is a dict::

    {"title": "One More Time", "artist": "Daft Punk", "duration": 320,
     "source": "both",          # "spotify" | "deezer" | "both"
     "query":  "Daft Punk One More Time"}   # fed to the yt-dlp downloader

Ranking: a track that appears in BOTH sources is almost certainly the one
the user meant, so it ranks first; ties break on the best position either
source gave it. No network credentials are required for Deezer; Spotify is
used only when configured (falls back to Deezer-only otherwise).
"""
from __future__ import annotations

import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from app.engine import deezer, spotify
from app.logger import log_warning

_PER_SOURCE = 12          # fetch depth per source before merge
_NONWORD_RE = re.compile(r"[^a-z0-9]+")


def _norm(s: str) -> str:
    """Lowercase + strip punctuation to build a dedupe key (never shown).
    Parenthetical parts are KEPT so remixes / radio edits stay distinct
    from the original — a DJ may want a specific version; only true
    cross-source duplicates of the SAME version merge."""
    return _NONWORD_RE.sub(" ", (s or "").lower()).strip()


def _key(artist: str, title: str) -> str:
    return f"{_norm(artist)}|{_norm(title)}"


def _spotify_hits(query: str, limit: int) -> list[dict]:
    sp = spotify._get_client()
    if sp is None:
        return []
    try:
        res = sp.search(q=query, type="track", limit=limit)
        items = res.get("tracks", {}).get("items", [])
        return [it for it in (spotify._track_item(t) for t in items) if it]
    except Exception as e:  # network / auth / rate-limit — degrade, don't crash
        log_warning(f"music_search spotify: {str(e)[:120]}")
        return []


def _deezer_hits(query: str, limit: int) -> list[dict]:
    try:
        data = deezer._get_json("search?q=" + urllib.parse.quote(query))
        items = (data.get("data") or [])[:limit]
        return [it for it in (deezer._track_item(t) for t in items) if it]
    except Exception as e:
        log_warning(f"music_search deezer: {str(e)[:120]}")
        return []


def search(query: str, *, limit: int = 25) -> list[dict]:
    """Return ranked, deduped download suggestions for a free-text query.

    Empty list when the query is blank or nothing matches. Safe to call
    from a worker thread (pure network + CPU, no Tk)."""
    query = (query or "").strip()
    if not query:
        return []

    # Query both sources in parallel — independent network I/O, so this
    # roughly halves latency vs. calling them one after the other.
    with ThreadPoolExecutor(max_workers=2) as pool:
        f_sp = pool.submit(_spotify_hits, query, _PER_SOURCE)
        f_dz = pool.submit(_deezer_hits, query, _PER_SOURCE)
        sources = (("spotify", f_sp.result()), ("deezer", f_dz.result()))

    groups: dict[str, dict] = {}
    for source, hits in sources:
        for pos, it in enumerate(hits):
            title = (it.get("title") or "").strip()
            artist = (it.get("artist") or "").strip()
            if not title:
                continue
            k = _key(artist, title)
            g = groups.get(k)
            if g is None:
                g = {"title": title, "artist": artist,
                     "duration": int(it.get("duration", 0) or 0),
                     "sources": set(), "best_pos": pos}
                groups[k] = g
            g["sources"].add(source)
            g["best_pos"] = min(g["best_pos"], pos)
            if not g["duration"] and it.get("duration"):
                g["duration"] = int(it["duration"])

    ranked = sorted(groups.values(),
                    key=lambda g: (-len(g["sources"]), g["best_pos"]))

    out: list[dict] = []
    for g in ranked[:limit]:
        srcs = g["sources"]
        source = "both" if len(srcs) == 2 else next(iter(srcs))
        out.append({
            "title": g["title"],
            "artist": g["artist"],
            "duration": g["duration"],
            "source": source,
            "query": f"{g['artist']} {g['title']}".strip(),
        })
    return out
