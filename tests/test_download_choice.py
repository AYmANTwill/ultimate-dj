"""The right video for a track: not a set, not another version."""
import pytest

from app.engine import downloader

TRACK = {"artist": "In Verruf", "title": "Drown", "duration": 290}


def _v(title, duration, channel="x", key="id"):
    return {"id": key, "title": title, "duration": duration,
            "channel": channel}


@pytest.mark.parametrize("video", [
    _v("In Verruf - Drown", 290),
    _v("Drown", 291, "In Verruf - Topic"),
    _v("In Verruf - Drown (Official Audio)", 300),
])
def test_accepts_the_track(video):
    assert downloader._fit(video, TRACK) > 2


@pytest.mark.parametrize("video", [
    _v("In Verruf - Drown | Full DJ Set", 5400),       # what really happened
    _v("In Verruf - Drown (Live at Verknipt)", 420),
    _v("In Verruf - Drown (Someone Remix)", 340),
    _v("Bring Me The Horizon - Drown", 292),
    _v("In Verruf - Drown", 0),                        # a live stream
])
def test_refuses_anything_else(video):
    assert downloader._fit(video, TRACK) == 0


def test_without_a_known_length_only_a_clear_name_will_do():
    track = {"artist": "In Verruf", "title": "Drown"}
    assert downloader._fit(_v("In Verruf - Drown", 290), track) > 2
    assert downloader._fit(_v("In Verruf - Drown", 5400), track) == 0
    assert downloader._fit(_v("Drown", 290), track) == 0


def _search(monkeypatch, entries):
    class Fake:
        def __init__(self, options):
            assert options["extract_flat"]             # nothing downloaded

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, query, download):
            assert not download
            return {"entries": entries}
    monkeypatch.setattr(downloader, "YoutubeDL", Fake)
    return downloader._find_video("q", TRACK, {})


def test_picks_the_best_of_the_results(monkeypatch):
    chosen = _search(monkeypatch, [
        _v("In Verruf - Drown | Teletech Set", 5400, key="set"),
        _v("In Verruf - Drown (Sped Up)", 250, key="fast"),
        _v("In Verruf - Drown", 312, key="video"),
        _v("Drown", 290, "In Verruf - Topic", key="exact")])
    assert chosen.endswith("v=exact")
    assert _search(monkeypatch, [_v("Mix", 5400)]) is None
