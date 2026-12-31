"""Discovery on a fake Deezer, and the daily yt-dlp upgrade."""
import json
import subprocess

import pytest

from app import deps
from app.engine import discovery, downloader


def _t(key, artist, title):
    return {"id": key, "title": title, "duration": 200,
            "artist": {"id": 900 + key, "name": artist}}


FAKE = {
    "search?q=Seed": [_t(1, "Seed", "Hit")],
    "artist/901/related": [{"id": 7, "name": "Close"}],
    "artist/901/radio": [_t(2, "Close", "Both Ways"), _t(3, "Far", "Radio"),
                         _t(4, "Far", "Owned (Extended Mix)")],
    "artist/901/top": [_t(5, "Seed", f"Top {i}") | {"id": 50 + i}
                       for i in range(4)],
    "artist/7/top": [_t(2, "Close", "Both Ways"), _t(6, "Close", "Rejected")],
    "search/playlist?q=schranz": [{"id": 8, "title": "Schranz"}],
    "playlist/8/tracks": [_t(9, "Hard", "Schranz One")],
}


@pytest.fixture(autouse=True)
def fake_deezer(monkeypatch, tmp_path):
    monkeypatch.setattr(discovery, "TASTE_DB", tmp_path / "taste.json")
    monkeypatch.setattr(discovery, "_owned_titles", lambda: {"owned"})
    monkeypatch.setattr(discovery, "_played_artists", lambda: ["Seed"])
    monkeypatch.setattr(discovery, "_fetch", lambda path: next(
        (v for k, v in FAKE.items() if path.startswith(k)), []))


def test_playlist_from_a_seed():
    discovery.record_dislike({"title": "Rejected"})
    found = discovery.generate_playlist(["Seed Hit"], count=10)
    titles = [t["title"] for t in found]
    assert titles[0] == "Both Ways"             # reached from two sides
    assert "Rejected" not in titles
    assert not any("Owned" in t for t in titles)
    assert sum(t["artist"] == "Seed" for t in found) == 2
    assert all(t["link"] and t["source"] for t in found)


def test_without_seed_it_starts_from_the_artists_played():
    assert discovery.generate_playlist(count=5)


def test_style_uses_public_playlists():
    found = discovery.generate_playlist(style_desc="schranz")
    assert [t["title"] for t in found] == ["Schranz One"]
    saved = json.loads(discovery.TASTE_DB.read_text())
    assert saved["description"] == "schranz"


def test_network_failure_gives_an_empty_list(monkeypatch):
    def down(path):
        raise OSError("offline")
    monkeypatch.undo()
    monkeypatch.setattr(discovery.deezer, "_get_json", down)
    assert discovery.search_tracks("x") == []


def test_wav_downloads_never_embed_artwork():
    keys = [p["key"] for p in downloader._tag_postprocessors("wav")]
    assert keys == ["FFmpegMetadata"]
    assert "EmbedThumbnail" in [
        p["key"] for p in downloader._tag_postprocessors("mp3")]


def test_ytdlp_refresh_runs_once_a_day_and_never_when_packaged(
        monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr("app.config.DATA_DIR", tmp_path)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: (
        calls.append(cmd), subprocess.CompletedProcess(cmd, 0, "", ""))[1])
    monkeypatch.setattr(deps, "is_frozen", lambda: True)
    assert not deps.refresh_ytdlp() and not calls
    monkeypatch.setattr(deps, "is_frozen", lambda: False)
    assert deps.refresh_ytdlp()
    assert not deps.refresh_ytdlp()
    assert len(calls) == 1 and "yt-dlp[default]" in calls[0]
