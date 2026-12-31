"""Energy and mood, without loading the CLAP model."""
import json
import sqlite3

import numpy as np
import pytest

from app.engine import embeddings, library, mood

SR = 22050


def _groove(distorted, level=0.8, seconds=40):
    rng = np.random.default_rng(0)
    t = np.arange(seconds * SR) / SR
    phase = t * 150 / 60 % 1.0
    kick = np.sin(2 * np.pi * 55 * t) * np.exp(-phase * 6)
    if distorted:
        y = np.tanh(6 * kick) + 0.4 * rng.standard_normal(len(t))
    else:
        y = 0.5 * kick + 0.2 * np.sin(2 * np.pi * 440 * t)
    return (level * y / np.abs(y).max()).astype(np.float32)


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    library.init_schema(c)
    library.upsert_track(c, {"path": "/a.wav", "title": "a", "bpm": 150,
                             "key": "A minor", "camelot": "8A", "energy": 5.0,
                             "duration": 40})
    yield c
    c.close()


def _row(conn):
    return dict(conn.execute("SELECT * FROM tracks").fetchone())


def test_hard_and_fast_is_more_energetic_than_soft_and_slow():
    hard = mood.measure(_groove(True), SR, [])
    soft = mood.measure(_groove(False), SR, [])
    assert mood.energy(hard, 155) > mood.energy(soft, 120) + 3
    assert mood.energy(soft, 150) > mood.energy(soft, 115)
    assert mood.energy(hard, 155, 95) > mood.energy(hard, 155, 10)
    assert 0 <= mood.energy(soft, 0) <= 10


def test_half_time_tempo_counts_double():
    sound = mood.measure(_groove(False), SR, [])
    assert mood.energy(sound, 87) == mood.energy(sound, 174)


def test_only_the_fullest_passages_are_measured():
    quiet = np.zeros(60 * SR, dtype=np.float32)
    y = np.concatenate([quiet, _groove(True, seconds=60)])
    sections = [
        {"start": 0, "end": 60, "label": "break", "energy": 0.1},
        {"start": 60, "end": 120, "label": "drop", "energy": 1.0}]
    assert mood.measure(y, SR, sections).loudness > -15
    mood.measure(np.zeros(100, dtype=np.float32), SR, [])     # no crash


def test_moods_are_ranks_against_the_reference(monkeypatch):
    middle = {n: mood.MOOD_QUANTILES[n][20] for n in mood.MOODS}
    monkeypatch.setattr(mood, "_mood_directions",
                        lambda: np.diag(list(middle.values())))
    assert set(mood.moods(np.ones(len(middle))).values()) == {50}


def test_words_keep_the_most_telling_ones():
    felt = {"dark": 96, "aggressive": 80, "hypnotic": 50, "vocal": 92,
            "melodic": 5}
    assert mood.words({"mood": json.dumps(felt)}) == \
        "sombre, avec voix, percussif"
    assert mood.words({"mood": None}) == ""


def test_missing_moods_are_filled_once_and_survive_a_rescan(
        conn, monkeypatch):
    vector = np.random.default_rng(1).normal(size=512).astype(np.float32)
    listened = []
    monkeypatch.setattr(embeddings, "list_backends", lambda: ["clap"])
    monkeypatch.setattr(embeddings, "_decode_audio",
                        lambda *a, **k: (_groove(True), SR))
    monkeypatch.setattr(mood, "listen",
                        lambda path: listened.append(path) or vector)
    monkeypatch.setattr(mood, "moods",
                        lambda v: dict.fromkeys(mood.MOODS, 90))
    assert mood.describe_missing(conn) == 1
    assert mood.describe_missing(conn) == 0
    assert listened == ["/a.wav"]
    row = _row(conn)
    assert mood.of(row)["dark"] == 90 and row["energy"] > 5
    assert np.allclose(mood.unpack(row["mood_vec"]), vector, atol=2e-3)
    library.upsert_track(conn, {**row, "energy": 1.0})
    assert _row(conn)["energy"] == row["energy"]


def test_nothing_happens_without_clap(conn, monkeypatch):
    monkeypatch.setattr(embeddings, "list_backends", lambda: ["lite"])
    assert mood.describe_missing(conn) == 0
