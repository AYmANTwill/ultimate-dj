"""Offline tests for app.engine.music_search — merge / dedupe / rank.

The live source calls (Spotify/Deezer) are monkeypatched so these run with
no network and stay deterministic. The live fuzzing check lives in the
Phase-2 spike and was validated manually."""
from app.engine import music_search as ms


def test_merge_dedupe_rank(monkeypatch):
    sp = [
        {"title": "One More Time", "artist": "Daft Punk", "duration": 320},
        {"title": "Starboy", "artist": "The Weeknd, Daft Punk", "duration": 230},
    ]
    dz = [
        {"title": "One More Time", "artist": "Daft Punk", "duration": 0},
        {"title": "Instant Crush", "artist": "Daft Punk", "duration": 337},
    ]
    monkeypatch.setattr(ms, "_spotify_hits", lambda q, n: list(sp))
    monkeypatch.setattr(ms, "_deezer_hits", lambda q, n: list(dz))

    out = ms.search("daft punk")
    titles = [o["title"] for o in out]

    # "One More Time" is in BOTH sources → ranks first, source=both,
    # duration backfilled from the source that had it (320, not 0).
    assert out[0]["title"] == "One More Time"
    assert out[0]["source"] == "both"
    assert out[0]["duration"] == 320
    assert out[0]["query"] == "Daft Punk One More Time"
    # no duplicate, and the single-source tracks are still present
    assert titles.count("One More Time") == 1
    assert "Starboy" in titles and "Instant Crush" in titles


def test_blank_query_returns_empty(monkeypatch):
    monkeypatch.setattr(ms, "_spotify_hits", lambda q, n: [])
    monkeypatch.setattr(ms, "_deezer_hits", lambda q, n: [])
    assert ms.search("") == []
    assert ms.search("   ") == []


def test_remix_variant_kept_distinct(monkeypatch):
    # A DJ may want a specific version → a remix must NOT be merged into
    # the original.
    sp = [{"title": "Blinding Lights", "artist": "The Weeknd", "duration": 200}]
    dz = [{"title": "Blinding Lights (Remix)", "artist": "The Weeknd",
           "duration": 210}]
    monkeypatch.setattr(ms, "_spotify_hits", lambda q, n: list(sp))
    monkeypatch.setattr(ms, "_deezer_hits", lambda q, n: list(dz))

    out = ms.search("weeknd blinding")
    titles = [o["title"] for o in out]
    assert "Blinding Lights" in titles
    assert "Blinding Lights (Remix)" in titles
    assert len(out) == 2


def test_deezer_only_when_spotify_unconfigured(monkeypatch):
    # Spotify returns nothing (no creds) → Deezer-only results still flow.
    monkeypatch.setattr(ms, "_spotify_hits", lambda q, n: [])
    monkeypatch.setattr(ms, "_deezer_hits", lambda q, n: [
        {"title": "Piece Of Your Heart", "artist": "Meduza", "duration": 150}])
    out = ms.search("meduza piece")
    assert len(out) == 1
    assert out[0]["source"] == "deezer"
    assert out[0]["title"] == "Piece Of Your Heart"
