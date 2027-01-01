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
    key = recommender.DEFAULT_CRITERIA
    assert same.weights[key].tolist() == model.weights[key].tolist()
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
    everything = recommender.DEFAULT_CRITERIA
    assert [s.track["path"] for s in model.suggest(track)] == [
        s.track["path"] for s in model.suggest(track, criteria=everything)]
    named = {f for group in recommender.CRITERIA.values() for f in group}
    assert named == set(recommender.FEATURES)


def test_mood_brings_tracks_that_sound_alike():
    """Two sounds spread over both crates; sets stay in one sound."""
    from app.engine import mood
    rng = np.random.default_rng(0)
    sounds = rng.normal(size=(2, 512))
    tracks = _tracks()
    for i, t in enumerate(tracks):
        t["bpm"], t["camelot"] = 130, "8A"
        t["mood_vec"] = mood.pack(sounds[i % 2] + rng.normal(
            size=512) * 0.4)
    history = []
    for n in range(16):
        pool = [t for i, t in enumerate(tracks) if i % 2 == n % 2]
        history.append({"date": str(n), "tracks": [
            pool[i] for i in rng.permutation(30)[:14]]})
    m = recommender.Recommender(tracks, history)
    found = m.suggest(tracks[4], limit=10, criteria=frozenset({"mood"}))
    assert all(tracks.index(s.track) % 2 == 0 for s in found)
    assert "ambiance proche" in found[0].reason


def test_each_choice_of_criteria_is_trained_once_and_saved(model):
    chosen = frozenset({"tempo", "history"})
    model.suggest(model.lib.tracks[0], criteria=chosen)
    first = model.weights[chosen]
    model.suggest(model.lib.tracks[1], criteria=chosen)
    assert model.weights[chosen] is first
    assert "history+tempo" in model.saved()["weights"]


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


# ── What the DJ wants to do with the floor ───────────────────────

@pytest.fixture(scope="module")
def lively():
    """Energy from 2 to 7.8 inside each crate; a third crate at 4/3 of the
    house tempo."""
    tracks = [{**t, "energy": 2 + 0.2 * (i % 30)}
              for i, t in enumerate(_tracks())]
    tracks += [{"path": f"/m/dnb/{i}.wav", "title": f"dnb {i}",
                "bpm": 124 * 4 / 3, "camelot": "1A", "energy": 5.0}
               for i in range(5)]
    return recommender.Recommender(tracks, _history(tracks))


def _steps(model, goal):
    now = model.lib.tracks[45]                       # techno, energy 5
    return [s.track["energy"] - now["energy"]
            for s in model.suggest(now, limit=5, goal=goal)]


def test_the_wish_moves_the_energy(lively):
    plain = np.mean(_steps(lively, "hold"))
    assert np.mean(_steps(lively, "lift")) > max(0.5, plain)
    assert np.mean(_steps(lively, "rest")) < min(-1, plain)


def test_holding_is_the_plain_ranking(lively):
    now = lively.lib.tracks[45]
    assert lively.suggest(now) == lively.suggest(now, goal="hold")


def test_changing_style_leaves_the_crate(lively):
    found = lively.suggest(lively.lib.tracks[45], limit=8, goal="style")
    assert found and all("/techno/" not in s.track["path"] for s in found)
    assert all("autre dossier" in s.reason for s in found)


def test_changing_tempo_only_offers_tempos_that_meet(lively):
    found = lively.suggest(lively.lib.tracks[0], goal="tempo")
    assert found and all("/dnb/" in s.track["path"] for s in found)
    assert found[0].reason.startswith("boucle de 3 temps contre 4")


def test_the_reason_says_what_was_asked(lively):
    now = lively.lib.tracks[45]
    assert lively.suggest(now, goal="rest")[0].reason.startswith("énergie -")
    assert "énergie" not in lively.suggest(now)[0].reason


@pytest.mark.parametrize("goal", ["hold", "lift", "rest", "tease", "shock",
                                  "style", "tempo", "end"])
def test_tracks_without_energy_or_mood_still_work(model, goal):
    found = model.suggest(model.lib.tracks[0], goal=goal)
    assert all(0 <= s.score <= 100 for s in found)
