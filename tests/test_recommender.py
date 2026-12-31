"""Suggestions learned from Rekordbox sets."""
import json

import numpy as np
import pytest

from app.engine import library, recommender


def _tracks():
    """Two crates of 30 tracks: slow 'house' and fast 'techno'."""
    out = []
    for crate, bpm in (("house", 124), ("techno", 145)):
        for i in range(30):
            out.append({"path": f"/m/{crate}/{i}.wav", "title": f"{crate} {i}",
                        "bpm": bpm + i % 3, "camelot": f"{i % 12 + 1}A"})
    return out


def _history(tracks, sets=14, length=14):
    """A DJ who stays in one crate per set and always plays 0 then 1."""
    rng = np.random.default_rng(1)
    history = []
    for n in range(sets):
        crate = tracks[:30] if n % 2 else tracks[30:]
        order = [0, 1, *(rng.permutation(28)[:length - 2] + 2)]
        history.append({"date": str(n), "tracks": [crate[i] for i in order]})
    return history


@pytest.fixture(scope="module")
def model():
    tracks = _tracks()
    return recommender.Recommender(tracks, _history(tracks))


@pytest.fixture(autouse=True)
def no_votes(monkeypatch):
    monkeypatch.setattr(recommender, "_votes", lambda path: {})


def test_learns_the_favourite_transition(model):
    techno = model.lib.tracks[30:]
    best = model.suggest(techno[0], limit=5)
    assert best[0].track["path"] == techno[1]["path"]
    assert "déjà enchaînés 7×" in best[0].reason
    assert best[0].score > 50


def test_stays_in_the_style_being_played(model):
    house = model.lib.tracks[:30]
    found = model.suggest(house[5], played=house[6:9], limit=8)
    assert all("/house/" in s.track["path"] for s in found)


def test_never_suggests_what_was_played_or_a_copy(model):
    tracks = [*_tracks(), {"path": "/copy/techno 1.mp3", "title": "techno 1",
                           "bpm": 146, "camelot": "2A"}]
    m = recommender.Recommender(tracks, _history(tracks), model.saved())
    found = m.suggest(tracks[30], played=[tracks[31]], limit=60)
    titles = [s.track["title"] for s in found]
    assert "techno 0" not in titles and "techno 1" not in titles
    assert len(titles) == len(set(titles)) == 58


def test_a_dislike_pushes_a_track_down(model, monkeypatch):
    techno = model.lib.tracks[30:]
    before = [s.track["path"] for s in model.suggest(techno[0], limit=60)]
    target = before[3]
    monkeypatch.setattr(recommender, "_votes", lambda path: {target: -25.0})
    found = model.suggest(techno[0], limit=60)
    assert [s.track["path"] for s in found].index(target) > 3
    scores = [s.score for s in found]
    assert scores == sorted(scores, reverse=True)


def test_scores_are_bounded_and_unknown_tracks_have_none(model):
    a, b = model.lib.tracks[0], model.lib.tracks[45]
    assert 0 <= model.score(a, b) < model.score(a, model.lib.tracks[1]) <= 100
    assert model.score(a, {"path": "/unknown.mp3"}) is None
    assert model.suggest({"path": "/unknown.mp3"}) is None


def test_saved_model_is_reused_until_history_grows(model):
    tracks = model.lib.tracks
    saved = json.loads(json.dumps(model.saved()))
    same = recommender.Recommender(tracks, _history(tracks), saved)
    assert same.weights.tolist() == model.weights.tolist()
    more = recommender.Recommender(tracks, _history(tracks, sets=20), saved)
    assert more.trained_on > model.trained_on


def _gap(a, b):
    return abs(int(a["camelot"][:-1]) - int(b["camelot"][:-1])) % 12


def test_only_the_chosen_criteria_count(model):
    house, techno = model.lib.tracks[:30], model.lib.tracks[30:]
    by_key = model.suggest(house[5], limit=4, criteria=frozenset({"key"}))
    assert all(_gap(house[5], s.track) == 0 for s in by_key)
    by_tempo = model.suggest(house[5], limit=9, criteria=frozenset({"tempo"}))
    assert all("/house/" in s.track["path"] for s in by_tempo)
    by_history = model.suggest(techno[0], limit=1,
                               criteria=frozenset({"history"}))
    assert by_history[0].track["path"] == techno[1]["path"]


def test_leaving_the_folder_out_opens_other_crates():
    tracks = _tracks()
    for t in tracks[30:]:                      # same tempo everywhere
        t["bpm"] -= 21
    m = recommender.Recommender(tracks, _history(tracks))
    crates = {s.track["path"].split("/")[2] for s in m.suggest(
        tracks[5], limit=10, criteria=frozenset({"tempo", "key"}))}
    assert crates == {"house", "techno"}


def test_all_criteria_is_the_same_as_none_given(model):
    track = model.lib.tracks[3]
    everything = frozenset(recommender.CRITERIA)
    assert [s.track["path"] for s in model.suggest(track)] == [
        s.track["path"] for s in model.suggest(track, criteria=everything)]
    named = {f for group in recommender.CRITERIA.values() for f in group}
    assert named == set(recommender.FEATURES)


def test_too_little_history_is_refused():
    tracks = _tracks()
    with pytest.raises(ValueError):
        recommender.Recommender(tracks, _history(tracks, sets=2))


def test_library_falls_back_without_history(monkeypatch):
    tracks = _tracks()
    monkeypatch.setattr(recommender, "suggest", lambda *a: None)
    monkeypatch.setattr(library, "all_tracks", lambda conn: tracks)
    monkeypatch.setattr(library, "transition_score",
                        lambda a, b: 100 - abs(a["bpm"] - b["bpm"]))
    setlist = library.build_setlist_auto(None, tracks[0], 6)
    paths = [t["path"] for t, _ in setlist]
    assert len(set(paths)) == 6 and all("/house/" in p for p in paths)
