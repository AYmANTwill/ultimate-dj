"""Finding the DJ's words in a recording."""
import json

import numpy as np
import pytest

from app.engine import commentary

RATE = 16000


def _noise(seconds):
    return (0.1 * np.random.default_rng(0).standard_normal(
        seconds * RATE)).astype(np.float32)


def test_noise_and_silence_say_nothing():
    pytest.importorskip("faster_whisper")
    assert commentary.speech(_noise(10)) == []
    assert commentary.speech(np.zeros(10, np.float32)) == []


def test_close_sentences_stay_together():
    assert commentary._together([(1, 2), (3.5, 4), (9, 10)]) == [
        (1, 4), (9, 10)]


def test_a_passage_never_outgrows_what_whisper_hears():
    found = commentary._together([(0, 15), (16, 27), (28, 40)])
    assert found == [(0, 27), (28, 40)]


def test_only_passages_with_a_voice_are_written_down(tmp_path, monkeypatch):
    import soundfile as sf
    heard = []
    monkeypatch.setattr(commentary, "_write_down", lambda audio: (
        heard.append(len(audio) / RATE), "je monte")[1])
    monkeypatch.setattr(commentary, "speech",
                        lambda audio: [(4.7, 7.3), (14.7, 18.3)])
    sf.write(tmp_path / "v.flac", _noise(30), RATE)
    remarks = commentary.transcribe(tmp_path / "v.flac")
    assert [r.text for r in remarks] == ["je monte"] * 2
    assert sum(heard) < 8 and remarks[0].start == 4.7


def test_remarks_are_written_on_the_clock_of_the_gestures(tmp_path,
                                                         monkeypatch):
    saved = tmp_path / "Set-2027-01-04.json"
    saved.write_text(json.dumps(
        {"voice": {"file": "Set-2027-01-04.flac", "offset_s": 0.5}}), "utf8")
    monkeypatch.setattr(commentary, "transcribe", lambda path: [
        commentary.Remark(724.8, 726.0, "Je monte.")])
    written = commentary.write_beside(saved)
    assert written.read_text(encoding="utf8") == "725.3 | 12:05 | Je monte.\n"
    assert sorted(f.suffix for f in tmp_path.iterdir()) == [".json", ".txt"]


def test_a_silent_set_needs_no_transcription(tmp_path):
    saved = tmp_path / "Set.json"
    saved.write_text("{}", "utf8")
    assert commentary.write_beside(saved) is None


def test_without_whisper_the_sound_is_simply_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(commentary, "_MODEL_DIR", tmp_path)
    assert commentary.write_later(tmp_path / "Set.json") is False
