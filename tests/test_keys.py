"""The taught key detector on chords and bass lines with a known answer."""
import numpy as np
import pytest

from app.engine import analyzer, keys

SR = 22050


def _music(tonic, minor):
    """Tonic, fourth and fifth chords over their bass, 24 seconds."""
    third = 3 if minor else 4
    t = np.arange(SR * 2) / SR
    out = []
    for step in (0, 5, 7, 0) * 3:
        root = tonic + step
        chord = [root, root + third, root + 7]
        y = sum(np.sin(2 * np.pi * 440 * 2 ** ((n + 60 - 69) / 12) * t)
                for n in chord)
        y = y + 2 * np.sin(2 * np.pi * 440 * 2 ** ((root + 36 - 69) / 12) * t)
        out.append(y)
    return np.concatenate(out).astype(np.float32) * 0.1


@pytest.mark.parametrize("tonic", range(12))
def test_minor_keys_are_found_on_every_tonic(tonic):
    name, sure = analyzer.detect_key(_music(tonic, True), SR)
    assert name == f"{analyzer._PITCH_NAMES[tonic]} minor"
    assert 0 < sure <= 1


def test_transposing_the_music_transposes_the_answer():
    low = keys.detect(keys.chroma(_music(2, False), SR))[0]
    high = keys.detect(keys.chroma(_music(5, False), SR))[0]
    names = analyzer._PITCH_NAMES
    assert low.split()[1] == high.split()[1]
    assert (names.index(high.split()[0]) - names.index(low.split()[0])
            ) % 12 == 3


def test_silence_has_no_key():
    assert analyzer.detect_key(np.zeros(SR * 5, dtype=np.float32),
                               SR) == ("?", 0.0)
