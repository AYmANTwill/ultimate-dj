"""Reading a recorded set: where each track was entered, left and worked."""
import numpy as np
import pytest

from app.engine import deck_state, mood, set_story

BPM = 120.0                     # one beat = 0.5 s
SECTIONS = [{"start": 0, "end": 32, "label": "intro"},
            {"start": 32, "end": 96, "label": "drop"},
            {"start": 96, "end": 200, "label": "outro"}]


def _press(t, ctrl):
    return {"t": t, "kind": "note_on", "val": 127, "ctrl": ctrl}


def _turn(t, ctrl, val):
    return {"t": t, "kind": "cc", "val": val, "ctrl": ctrl}


def _track(t, name="a", bpm=BPM, cues=None):
    return {"t": t, "path": f"/{name}", "title": name, "bpm": bpm,
            "sections": SECTIONS, "cues": cues or {1: 0.0, 2: 32.0}}


def _one(*extra, until=60.0):
    start = [_turn(0, "volume D1", 127), _turn(0, "crossfader", 64),
             _press(1, "LOAD D1"), _press(10, "pad hotcue1 D1")]
    return set_story.read([*start, *extra, _turn(until, "volume D2", 0)],
                          [_track(69)])


def test_a_hot_cue_gives_the_place_and_time_carries_it():
    play = _one()[0]
    assert play.enter_at == pytest.approx(0) and play.enter_on == "intro"
    assert play.leave_at == pytest.approx(50) and play.leave_on == "drop"


@pytest.mark.parametrize("pad, beats", [(1, -1), (2, 1), (7, -8), (8, 8)])
def test_jump_pads_go_back_then_forward(pad, beats):
    play = _one(_press(40, f"pad beatjump{pad} D1"))[0]
    assert play.moves[-1].action == f"jump {beats:+d}"
    assert play.leave_at == pytest.approx(50 + beats * 0.5)
    timeline = deck_state.reconstruct(
        [_press(1, f"pad beatjump{pad} D1")])["timeline"]
    assert timeline[0]["action"] == f"beatjump{beats:+d}"


def test_a_loop_holds_the_place_until_it_is_left():
    play = _one(_press(20, "RELOOP D1"), _press(40, "RELOOP D1"))[0]
    assert [m.action for m in play.moves] == ["hot cue 1", "loop 4",
                                              "loop exit"]
    assert 10 <= play.moves[-1].position <= 12          # four beats = 2 s
    assert play.leave_at == pytest.approx(play.moves[-1].position + 20)


def test_a_loop_never_moves_before_the_start():
    play = _one(_press(12, "RELOOP D1"), *[
        _press(13 + i, "pad beatjump7 D1") for i in range(4)],
        _press(20, "RELOOP D1"))[0]
    assert min(m.position for m in play.moves) >= 0
    assert play.leave_at == pytest.approx(play.moves[-1].position + 40)


def test_a_finished_track_stops():
    play = _one(until=400)[0]
    assert play.leave_at is None or play.leave_at <= 200


def test_what_the_room_cannot_hear_is_not_an_entry():
    play = _one(_turn(10, "volume D1", 0), _turn(45, "volume D1", 127))[0]
    assert play.enter_at == pytest.approx(35) and play.enter_on == "drop"
    assert play.moves[0].action == "hot cue 1"


def test_the_crossfader_mutes_the_far_side():
    play = _one(_turn(30, "crossfader", 127))[0]
    assert play.heard_until == pytest.approx(30)


def test_sync_changes_how_fast_the_track_runs():
    gestures = [
        _turn(0, "volume D1", 127), _turn(0, "volume D2", 127),
        _turn(0, "crossfader", 64), _press(1, "LOAD D1"),
        _press(2, "pad hotcue1 D1"), _press(3, "LOAD D2"),
        _press(10, "SYNC D2"), _press(10, "pad hotcue1 D2"),
        _turn(50, "filter D1", 1)]
    plays = set_story.read(gestures, [_track(69), _track(71, "b", bpm=100)])
    assert plays[1].leave_at == pytest.approx(40 * 120 / 100)


def test_no_place_is_invented_without_a_hot_cue():
    gestures = [_turn(0, "volume D1", 127), _press(1, "LOAD D1"),
                _press(5, "PLAY D1"), _press(20, "RELOOP D1"),
                _turn(60, "filter D1", 1)]
    assert set_story.read(gestures, [_track(69)]) == []


def test_loads_are_paired_with_the_history():
    assert set_story.pair_loads([0, 100, 130], [68, 199]) == {0: 0, 2: 1}
    assert set_story.pair_loads([0], [900]) == {}


def test_mood_references_are_computed_once(tmp_path, monkeypatch):
    monkeypatch.setattr(mood, "DATA_DIR", tmp_path)
    monkeypatch.setattr(mood, "_directions", None)
    saved = np.ones((len(mood.MOODS), 512), np.float32)
    mood._save_directions(saved)
    monkeypatch.setattr("app.engine.embeddings._ensure_clap",
                        lambda: pytest.fail("model loaded for nothing"))
    assert np.array_equal(mood._mood_directions(), saved)
    assert [f.suffix for f in tmp_path.iterdir()] == [".npy"]


def test_a_damaged_reference_file_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(mood, "DATA_DIR", tmp_path)
    mood._directions_file().write_bytes(b"broken")
    assert mood._saved_directions() is None


def test_a_recording_is_linked_to_the_library_whatever_the_numbering():
    rows = [{"path": "/m/16 - Sammy Virji - If U Need It.wav", "bpm": 135.0,
             "title": "If U Need It", "artist": "Sammy Virji",
             "sections": SECTIONS}]
    recording = {"tracks": [
        {"t_offset_s": 69, "title": "16 - Sammy Virji - If U Need It"},
        {"t_offset_s": 99, "title": "If U Need It", "artist": "Sammy Virji"},
        {"t_offset_s": 150, "title": "Unknown", "bpm": 128.0}]}
    found = set_story.tracks_of(recording, rows, {rows[0]["path"]: {1: 0.1}})
    assert [t["path"] == rows[0]["path"] for t in found] == [True, True, False]
    assert found[0]["cues"] == {1: 0.1} and found[2]["bpm"] == 128.0
    assert found[2]["sections"] == [] and found[2]["cues"] == {}
