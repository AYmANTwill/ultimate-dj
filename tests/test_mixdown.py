"""The sound of a prepared set, checked on the sound itself."""
import hashlib
import json

import numpy as np
import pytest
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

from app.config import get_ffmpeg
from app.engine import mixdown, planner
from app.engine.rehearsal import Passage

RATE = mixdown.RATE
needs_ffmpeg = pytest.mark.skipif(not get_ffmpeg(), reason="needs ffmpeg")


def _file(folder, name, bpm, click_hz, bass_hz=0.0, bars=64, first=0.02):
    """Clicks on every beat, each track at its own pitch."""
    step = 60 / bpm
    length = first + bars * 4 * step
    t = np.arange(round(length * RATE)) / RATE
    since = (t - first) % step
    # A soft attack keeps each click inside its own band.
    y = (0.9 * np.sin(2 * np.pi * click_hz * since) * np.exp(-since * 120)
         * (1 - np.exp(-since * 700)))
    y[t < first] = 0
    if bass_hz:
        y = y + 0.3 * np.sin(2 * np.pi * bass_hz * t)
    path = folder / f"{name}.wav"
    sf.write(path, y.astype(np.float32), RATE, subtype="PCM_16")
    return {"path": str(path), "title": name, "bpm": bpm, "energy": 5.0,
            "duration": length, "beat_grid": json.dumps([[first, bpm, 1]])}


def _plan(a, b, technique, leave_bar, enter_bar, bars, steps=()):
    def at(track, bar):
        return 0.02 + bar * 240 / track["bpm"]
    return planner.Plan(technique, at(a, leave_bar), at(b, enter_bar), bars,
                        planner.bridge(a["bpm"], b["bpm"]), "drop", 80.0,
                        "why", steps)


def _set(a, b, plan):
    return [Passage(a, 0.0, 0.0, "hold", "", plan),
            Passage(b, plan.leave_at, plan.enter_at, "hold", "")]


def _band(y, low, high):
    return sosfiltfilt(butter(4, (low, high), "bandpass", fs=RATE,
                              output="sos"), y.mean(axis=1))


def _clicks(y, hz):
    """Moment of each click of one pitch, in seconds."""
    band = np.abs(_band(y, hz * 0.8, hz * 1.25))
    size = 44
    level = band[:len(band) // size * size].reshape(-1, size).max(axis=1)
    loud = level > 0.2 * level.max()
    edges = np.flatnonzero(loud[1:] & ~loud[:-1]) + 1
    kept = []
    for e in edges * size / RATE:
        if not kept or e - kept[-1] > 0.15:
            kept.append(e)
    return np.array(kept)


def test_the_two_pitches_are_not_confused(tmp_path):
    """The checks below mean nothing if one click can pass for the other."""
    a = sf.read(_file(tmp_path, "a", 120, 1000)["path"], always_2d=True)[0]
    b = sf.read(_file(tmp_path, "b", 120, 4000)["path"], always_2d=True)[0]
    for y, own, other in ((a, 1000, 4000), (b, 4000, 1000)):
        heard, leaked = (np.abs(_band(y, hz * 0.8, hz * 1.25)).max()
                         for hz in (own, other))
        assert leaked < 0.1 * heard


@needs_ffmpeg
@pytest.mark.parametrize("bpm_b", [140, 145.5, 133])
def test_beats_land_together_while_both_play(tmp_path, bpm_b):
    a = _file(tmp_path, "a", 140, 1000)
    b = _file(tmp_path, "b", bpm_b, 4000)
    plan = _plan(a, b, "mélange long", 16, 8, 16)
    y = mixdown.mix(_set(a, b, plan))
    start = plan.leave_at
    # Between the two fades both are loud.
    window = (start + 5 * 240 / 140, start + 10 * 240 / 140)
    of_a = [t for t in _clicks(y, 1000) if window[0] < t < window[1]]
    of_b = np.array([t for t in _clicks(y, 4000)])
    assert len(of_a) >= 18
    gaps = [np.abs(of_b - t).min() for t in of_a]
    assert np.percentile(gaps, 95) < 0.020
    assert max(gaps) < 0.020


@needs_ffmpeg
def test_the_new_track_goes_back_to_its_own_tempo(tmp_path):
    a = _file(tmp_path, "a", 140, 1000)
    b = _file(tmp_path, "b", 146, 4000)
    y = mixdown.mix(_set(a, b, _plan(a, b, "échange de basses", 16, 0, 8)))
    steps = np.diff(_clicks(y, 4000))
    assert np.median(steps[-20:]) == pytest.approx(60 / 146, abs=0.002)
    assert steps.max() < 0.45 and steps.min() > 0.39        # no hole, no jump


@needs_ffmpeg
def test_three_beats_against_four_meet_on_every_loop(tmp_path):
    a = _file(tmp_path, "a", 118, 1000, bars=32)
    b = _file(tmp_path, "b", 160, 4000, bars=80)
    plan = _plan(a, b, "boucle de 3 temps contre 4", 16, 0, 8)
    y = mixdown.mix(_set(a, b, plan))
    of_b = _clicks(y, 4000)
    ones = plan.leave_at + np.arange(1, 5) * 3 * 60 / 118
    of_a = _clicks(y, 1000)
    for one in ones:
        assert np.abs(of_a - one).min() < 0.012
        assert np.abs(of_b - one).min() < 0.020


def _bass(y, hz, start, end):
    part = _band(y[round(start * RATE):round(end * RATE)], hz - 8, hz + 8)
    return float(np.sqrt((part ** 2).mean()))


@pytest.mark.parametrize("technique, swap", [
    ("échange de basses", 0.5), (planner.HOLD_LOOP, 1.0),
    (planner.RELAY, 1.0)])
def test_only_one_bass_at_a_time(tmp_path, technique, swap):
    a = _file(tmp_path, "a", 120, 1000, bass_hz=50)
    b = _file(tmp_path, "b", 120, 4000, bass_hz=90)
    plan = _plan(a, b, technique, 16, 8, 16)
    y = mixdown.mix(_set(a, b, plan))
    start, shared = plan.leave_at, 32.0
    before = (start + 1, start + swap * shared - 1)
    after = (start + swap * shared + 1, start + swap * shared + 6)
    assert _bass(y, 50, *before) > 10 * _bass(y, 90, *before)
    assert _bass(y, 90, *after) > 10 * _bass(y, 50, *after)


def test_a_cut_leaves_nothing_of_the_old_track(tmp_path):
    a = _file(tmp_path, "a", 120, 1000)
    b = _file(tmp_path, "b", 120, 4000)
    plan = _plan(a, b, "coupe franche", 16, 8, 16)
    y = mixdown.mix(_set(a, b, plan))
    assert _clicks(y, 1000).max() < plan.leave_at + 0.01
    assert np.abs(_clicks(y, 4000) - plan.leave_at).min() < 0.005


def test_the_loop_is_halved_before_the_drop_when_asked(tmp_path):
    a = _file(tmp_path, "a", 120, 1000)
    b = _file(tmp_path, "b", 120, 4000)
    plan = _plan(a, b, planner.HOLD_LOOP, 16, 8, 8,
                 ("2 mesures avant le drop : réduire la boucle de moitié",))
    out = mixdown.schedule(_set(a, b, plan))[0].pieces
    loops = [round(p.lasts / 0.5) for p in out if p.start == pytest.approx(
        plan.leave_at)][1 if out[0].start == plan.leave_at else 0:]
    assert loops == [4] * 6 + [2, 2] + [1] * 4


@pytest.mark.parametrize("bpm_b", [
    120, pytest.param(124, marks=needs_ffmpeg)])
def test_a_waiting_track_is_let_go_on_time(tmp_path, bpm_b):
    """B turns 8 bars in its first bar, then runs 8 bars to its drop."""
    a = _file(tmp_path, "a", 120, 1000, bass_hz=50)
    b = _file(tmp_path, "b", bpm_b, 4000, bass_hz=90)
    plan = _plan(a, b, planner.READY_LOOP, 16, 8, 16)._replace(
        waits=8, loop_b=4)
    passages = _set(a, b, plan)
    first, second = mixdown.schedule(passages)
    assert second.starts == pytest.approx(plan.leave_at)
    bar = 240 / bpm_b
    turning = [p for p in second.pieces if p.start == pytest.approx(
        plan.enter_at)]
    assert len(turning) == 8
    assert sum(p.lasts for p in turning) == pytest.approx(16.0)
    run = second.pieces[8]
    assert run.start == pytest.approx(plan.enter_at + bar)
    assert run.end == pytest.approx(plan.enter_at + 9 * bar)
    assert first.ends == pytest.approx(plan.leave_at + 32.0)
    y = mixdown.mix(passages)
    drop = plan.leave_at + 32.0
    assert _bass(y, 50, drop - 8, drop - 1) > 10 * _bass(y, 90, drop - 8,
                                                         drop - 1)
    assert _bass(y, 90, drop + 1, drop + 8) > 10 * _bass(y, 50, drop + 1,
                                                         drop + 8)
    of_a, of_b = _clicks(y, 1000), _clicks(y, 4000)
    both = [t for t in of_a if plan.leave_at + 18 < t < drop - 1]
    assert len(both) > 20
    assert max(np.abs(of_b - t).min() for t in both) < 0.020


def test_nothing_clips_and_loudness_is_even(tmp_path):
    a = _file(tmp_path, "a", 120, 1000, bass_hz=50)
    b = _file(tmp_path, "b", 120, 4000, bass_hz=90)
    quiet, _ = sf.read(b["path"])
    (tmp_path / "b.wav").unlink()
    sf.write(tmp_path / "b.wav", quiet * 0.2, RATE, subtype="PCM_16")
    plan = _plan(a, b, "mélange long", 16, 8, 16)
    y = mixdown.mix(_set(a, b, plan))
    assert np.abs(y).max() <= 0.98
    alone_a = np.sqrt((y[5 * RATE:15 * RATE] ** 2).mean())
    late = round((plan.leave_at + 40) * RATE)
    alone_b = np.sqrt((y[late:late + 10 * RATE] ** 2).mean())
    assert alone_b == pytest.approx(alone_a, rel=0.25)


def test_tracks_are_only_read_and_nothing_is_replaced(tmp_path):
    a = _file(tmp_path, "a", 120, 1000)
    b = _file(tmp_path, "b", 120, 4000)
    before = [hashlib.md5(open(t["path"], "rb").read()).digest()
              for t in (a, b)]
    passages = _set(a, b, _plan(a, b, "écho puis coupe", 16, 8, 0))
    target = tmp_path / "out" / "mix.wav"
    seconds = mixdown.render(passages, target)
    assert sf.info(target).duration == pytest.approx(seconds)
    with pytest.raises(FileExistsError):
        mixdown.render(passages, target)
    with pytest.raises(FileExistsError):
        mixdown.render(passages, a["path"])
    assert before == [hashlib.md5(open(t["path"], "rb").read()).digest()
                      for t in (a, b)]
