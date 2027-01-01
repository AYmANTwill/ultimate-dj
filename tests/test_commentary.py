"""Finding the DJ's words in a recording."""
import numpy as np
import pytest

from app.engine import commentary

RATE = 16000


def _recording(talks, seconds=30, music=0.02):
    rng = np.random.default_rng(0)
    audio = music * rng.standard_normal(seconds * RATE)
    for start, end in talks:
        t = np.arange(int((end - start) * RATE)) / RATE
        audio[int(start * RATE):int(start * RATE) + len(t)] += 0.4 * np.sin(
            2 * np.pi * 180 * t)
    return audio.astype(np.float32)


def test_finds_when_someone_talks():
    found = commentary.speech(_recording([(5, 7), (15, 18)]), RATE)
    assert len(found) == 2
    assert found[0] == pytest.approx((4.7, 7.3), abs=0.1)
    assert found[1] == pytest.approx((14.7, 18.3), abs=0.1)


def test_a_breath_does_not_cut_a_sentence():
    assert len(commentary.speech(_recording([(5, 7), (7.5, 9)]), RATE)) == 1


def test_music_alone_says_nothing():
    assert commentary.speech(_recording([]), RATE) == []
    assert commentary.speech(np.zeros(10, np.float32), RATE) == []


def test_only_passages_with_a_voice_are_written_down(tmp_path, monkeypatch):
    import soundfile as sf
    heard = []
    monkeypatch.setattr(commentary, "_write_down", lambda audio: (
        heard.append(len(audio) / RATE), "je monte")[1])
    sf.write(tmp_path / "v.flac", _recording([(5, 7), (15, 18)]), RATE)
    remarks = commentary.transcribe(tmp_path / "v.flac")
    assert [r.text for r in remarks] == ["je monte"] * 2
    assert sum(heard) < 8 and remarks[0].start == pytest.approx(4.7, abs=0.1)
