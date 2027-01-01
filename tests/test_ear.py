"""Naming a track, and the place in it, from a few seconds of sound."""
import numpy as np
import pytest
import soundfile as sf
import soxr

from app.engine import ear, library

RATE = 22050
BPM = {"a": 130.0, "b": 134.0, "c": 128.0, "far": 90.0}


def _music(seed, bpm, seconds=90):
    """Beats under a melody that never repeats."""
    rng = np.random.default_rng(seed)
    t = np.arange(seconds * RATE) / RATE
    step = 60 / bpm
    beat = (t % step)
    y = np.sin(2 * np.pi * 55 * beat) * np.exp(-beat * 20)
    notes = rng.uniform(200, 5000, (int(seconds / step) + 2, 3))
    which = (t / step).astype(int)
    for k in range(3):
        y += 0.3 * np.sin(2 * np.pi * np.cumsum(notes[which, k]) / RATE)
    return (0.3 * y).astype(np.float32)


@pytest.fixture(scope="module")
def heard(tmp_path_factory):
    """(ear, sounds, paths) of a small library."""
    folder = tmp_path_factory.mktemp("ear")
    patch = pytest.MonkeyPatch()
    patch.setattr(ear, "_FOLDER", folder / "prints")
    sounds, rows = {}, []
    for seed, (name, bpm) in enumerate(BPM.items()):
        sounds[name] = _music(seed, bpm)
        path = str(folder / f"{name}.wav")
        sf.write(path, sounds[name], RATE)
        rows.append({"path": path, "title": name, "bpm": bpm})
    patch.setattr(library, "all_tracks", lambda conn: rows)
    assert ear.learn_missing(None) == len(BPM)
    assert ear.learn_missing(None) == 0                  # only once
    yield ear.Ear(rows), sounds, {r["title"]: r["path"] for r in rows}
    patch.undo()


def _played(sound, start, seconds, speed=1.0):
    cut = sound[int(start * RATE):int((start + seconds * speed) * RATE)]
    return soxr.resample(cut, RATE * speed, RATE)


@pytest.mark.parametrize("name, start, speed", [
    ("a", 20, 1.0), ("b", 41.3, 1.04), ("c", 7.7, 0.95)])
def test_twelve_seconds_say_the_track_and_the_place(heard, name, start,
                                                    speed):
    listener, sounds, paths = heard
    found = listener.recognise(_played(sounds[name], start, 12, speed), RATE,
                               BPM[name] * speed)
    assert found.path == paths[name]
    assert found.position == pytest.approx(start + 12 * speed, abs=0.3)
    assert found.speed == pytest.approx(speed, abs=0.002)


def test_the_tempo_is_read_when_nobody_gives_it(heard):
    listener, sounds, paths = heard
    found = listener.recognise(_played(sounds["a"], 30, 15, 1.03), RATE)
    assert found and found.path == paths["a"]


def test_a_second_track_underneath_does_not_fool_it(heard):
    listener, sounds, paths = heard
    under = _played(sounds["b"], 50, 12, 130 / 134)
    both = _played(sounds["a"], 25, 12)[:len(under)]
    both = both + 0.4 * under[:len(both)]
    assert listener.recognise(both, RATE, 130).path == paths["a"]


def test_it_says_nothing_when_it_does_not_know(heard):
    listener, sounds, paths = heard
    assert listener.recognise(_music(99, 131, 12), RATE, 131) is None
    assert listener.recognise(np.zeros(12 * RATE, np.float32), RATE) is None
    assert listener.recognise(_played(sounds["a"], 20, 2), RATE, 130) is None
    only_b = listener.recognise(_played(sounds["a"], 20, 12), RATE, 130,
                                among={paths["b"], paths["c"]})
    assert only_b is None


def test_a_loop_names_the_track_but_not_the_place(heard, tmp_path,
                                                  monkeypatch):
    bars = _played(_music(7, 130), 10, 8 * 60 / 130)
    path = str(tmp_path / "loop.wav")
    sf.write(path, np.tile(bars, 12), RATE)
    monkeypatch.setattr(ear, "_FOLDER", tmp_path / "prints")
    rows = [{"path": path, "title": "loop", "bpm": 130.0}]
    monkeypatch.setattr(library, "all_tracks", lambda conn: rows)
    ear.learn_missing(None)
    middle = np.tile(bars, 4)[5 * RATE:17 * RATE]
    found = ear.Ear(rows).recognise(middle, RATE, 130)
    assert found.path == path and found.position is None


def test_an_unreadable_file_is_skipped(tmp_path, monkeypatch):
    (tmp_path / "bad.wav").write_bytes(b"not a sound")
    monkeypatch.setattr(ear, "_FOLDER", tmp_path / "prints")
    monkeypatch.setattr(library, "all_tracks", lambda conn: [
        {"path": str(tmp_path / "bad.wav"), "title": "bad", "bpm": 130.0}])
    assert ear.learn_missing(None) == 0
    assert list((tmp_path / "prints").iterdir()) == []
