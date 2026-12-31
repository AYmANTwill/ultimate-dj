"""Finding which part of a track was used in a recorded set."""
import numpy as np
import pytest

from app.engine.sets.align import MixPrint

SR = 22050


def _track(seed, seconds, bpm=140.0):
    """Kick plus a melody that never repeats, so every place is unique."""
    rng = np.random.default_rng(seed)
    step = 60.0 / bpm / 2
    t = np.arange(int(seconds * SR)) / SR
    y = np.zeros(len(t), dtype=np.float32)
    kick_t = np.arange(int(0.1 * SR)) / SR
    kick = np.sin(2 * np.pi * 55 * kick_t) * np.exp(-kick_t * 40)
    for i in range(int(seconds / step)):
        a = int(i * step * SR)
        n = min(int(step * SR), len(y) - a)
        for _ in range(3):
            f = 220 * 2 ** (rng.integers(0, 48) / 12)
            y[a:a + n] += (0.12 * np.sin(2 * np.pi * f * t[:n])
                           * np.exp(-6 * t[:n])).astype(np.float32)
        if i % 2 == 0:
            m = min(len(kick), len(y) - a)
            y[a:a + m] += 0.6 * kick[:m].astype(np.float32)
    return y


@pytest.fixture(scope="module")
def scene():
    first, second, absent = (_track(i, 150) for i in range(3))
    # 60 s of the first from its 40th second, then the second from its 20th,
    # blended over 10 s and turned down.
    a, b = first[40 * SR:110 * SR].copy(), second[20 * SR:110 * SR].copy()
    fade = 10 * SR
    ramp = np.linspace(0, 1, fade, dtype=np.float32)
    a[-fade:] *= 1 - ramp
    b[:fade] *= ramp
    mix = np.zeros(len(a) + len(b) - fade, dtype=np.float32)
    mix[:len(a)] += a
    mix[len(a) - fade:] += b
    mix = 0.4 * mix + np.random.default_rng(9).normal(
        0, 0.003, len(mix)).astype(np.float32)
    return MixPrint(mix, SR), first, second, absent


def test_finds_when_and_which_part(scene):
    mix, first, second, _ = scene
    one = mix.locate(first, SR, 140.0)
    assert one.offset == pytest.approx(-40, abs=0.3)
    assert one.mix_start == pytest.approx(0, abs=3)
    assert one.track_start == pytest.approx(40, abs=3)
    assert one.track_end == pytest.approx(110, abs=8)
    two = mix.locate(second, SR, 140.0)
    assert two.offset == pytest.approx(40, abs=0.3)
    assert two.track_start == pytest.approx(20, abs=10)
    assert two.track_end == pytest.approx(110, abs=3)


def test_a_track_that_is_not_there_is_refused(scene):
    mix, _, _, absent = scene
    assert mix.locate(absent, SR, 140.0) is None


def test_a_short_excerpt_proves_nothing():
    track = _track(0, 150)
    mix = np.concatenate([_track(5, 60), track[50 * SR:95 * SR],
                          _track(6, 60)])
    assert MixPrint(mix, SR).locate(track, SR, 140.0) is None


def test_speeds_come_from_the_tempo_of_the_mix(scene):
    mix = scene[0]
    assert mix.tempos == [140.0]
    assert mix._speeds(140.0) == [1.0]
    assert mix._speeds(136.0) == [1.0, pytest.approx(140 / 136, abs=1e-3)]
    assert mix._speeds(70.0) == [1.0]                # double time
