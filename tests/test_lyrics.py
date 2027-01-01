"""The index of sung words."""
import sqlite3

import pytest

from app.engine import library, lyrics


@pytest.fixture
def conn(monkeypatch):
    c = sqlite3.connect(":memory:")
    rows = [{"path": p, "mood": f'{{"vocal": {v}}}'}
            for p, v in (("/a", 90), ("/b", 99), ("/quiet", 20), ("/bad", 80))]
    monkeypatch.setattr(library, "all_tracks", lambda conn: rows)
    monkeypatch.setattr("app.engine.discreet.wait_until_free", lambda o: None)
    sung = {"/a": [["party", 3.0, 3.4], ["the", 4.0, 4.1], ["night", 9.0, 9.5]],
            "/b": [["party", 41.0, 41.5], ["party", 60.0, 60.4],
                   ["the", 50.0, 50.1], ["night", 70.0, 70.3]]}
    asked = []

    def listen(path):
        asked.append(path)
        if path == "/bad":
            raise OSError("unreadable")
        return "en", sung[path]
    monkeypatch.setattr(lyrics, "listen", listen)
    return c, asked


def test_reads_clear_voices_once_the_clearest_first(conn):
    c, asked = conn
    assert lyrics.collect(c, lambda: False) == 2
    assert asked == ["/b", "/a", "/bad"]
    lyrics.collect(c, lambda: False)
    assert asked[3:] == ["/bad"]                 # only the failed one again


def test_stops_when_its_time_is_over(conn):
    c, asked = conn
    assert lyrics.collect(c, lambda: True) == 0 and asked == []


def test_finds_every_moment_of_a_word(conn):
    c, _ = conn
    assert lyrics.where(c, "party") == []        # nothing read yet
    lyrics.collect(c, lambda: False)
    assert sorted((s.path, s.start) for s in lyrics.where(c, "Party!")) == [
        ("/a", 3.0), ("/b", 41.0), ("/b", 60.0)]


def test_bridges_are_telling_words_the_rarest_first(conn):
    c, _ = conn
    lyrics.collect(c, lambda: False)
    assert lyrics.shared(c, "/a", "/b") == [
        ("night", [9.0], [70.0]), ("party", [3.0], [41.0, 60.0])]
    assert lyrics.shared(c, "/a", "/quiet") == []
