"""Reading a recorded set: where each track was entered, left and worked."""
import numpy as np
import pytest

from app.engine import deck_state, mood, set_story
from app.engine.rekordbox_bridge import HotCue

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


def test_a_cue_saved_as_a_loop_turns_until_the_button_lets_it_go():
    """Cue 1 holds 4 beats (2 s). The button is the way out, not a start."""
    cues = {1: HotCue(0.0, loop=2.0), 2: 32.0}
    start = [_turn(0, "volume D1", 127), _turn(0, "crossfader", 64),
             _press(1, "LOAD D1"), _press(10, "pad hotcue1 D1")]
    track = [_track(69, cues=cues)]
    waiting = set_story.now(start, track, 25.0)[0]
    assert waiting.looping and waiting.position < 2.0
    play = set_story.read([*start, _press(30, "RELOOP D1"),
                           _turn(60, "volume D2", 0)], track)[0]
    assert [m.action for m in play.moves] == ["hot cue 1", "loop exit"]
    assert play.leave_at == pytest.approx(30, abs=2.0)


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


def _two_plays():
    return [set_story.Play("/a", "a", 1, 0, [], 0.0, 100.0),
            set_story.Play("/b", "b", 2, 0, [], 40.0, 200.0)]


def test_two_basses_are_timed_from_the_faders_and_the_knobs():
    hands = [_turn(0, "volume D1", 127), _turn(0, "volume D2", 127),
             _turn(0, "EQ low D2", 0), _turn(60, "EQ low D2", 64),
             _turn(90, "EQ low D1", 10)]
    assert set_story.double_bass(hands, _two_plays()) == [(60.0, 30.0)]


@pytest.mark.parametrize("hands, expected", [
    ([], [(40.0, 60.0)]),                                 # until A is gone
    ([_turn(0, "EQ low D1", 0)], []),
    ([_turn(70, "crossfader", 127)], [(40.0, 30.0)]),     # A is muted
    ([_turn(50, "volume D2", 0)], [(40.0, 10.0)])])
def test_two_basses_stop_when_one_track_cannot_be_heard(hands, expected):
    start = [_turn(0, "volume D1", 127), _turn(0, "volume D2", 127)]
    assert set_story.double_bass([*start, *hands], _two_plays()) == expected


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


# ── Right now ────────────────────────────────────────────────────

def _so_far(*extra):
    return [_turn(0, "volume D1", 127), _turn(0, "crossfader", 64),
            _press(1, "LOAD D1"), _press(10, "pad hotcue2 D1"), *extra]


def test_the_place_right_now():
    place, = set_story.now(_so_far(), [_track(69)], 75)
    assert (place.path, place.deck) == ("/a", 1)
    assert place.position == pytest.approx(32 + 65)
    assert place.section == "outro" and place.heard and not place.looping


def test_a_loop_right_now():
    place, = set_story.now(_so_far(_press(20, "RELOOP D1")), [_track(69)], 75)
    assert place.looping and 42 <= place.position <= 44


def test_a_loop_too_long_puts_the_place_in_doubt_until_a_hot_cue():
    looping = _so_far(_press(20, "RELOOP D1"))
    assert set_story.now(looping, [_track(69)], 45)[0].sure
    assert not set_story.now(looping, [_track(69)], 75)[0].sure
    again = [*looping, _press(70, "pad hotcue1 D1")]
    place, = set_story.now(again, [_track(69)], 75)
    assert place.sure and place.position == pytest.approx(5)


def test_no_place_before_the_history_names_the_track():
    assert set_story.now(_so_far(), [], 40) == []


def test_only_a_few_gestures_need_keeping():
    gestures = _so_far(
        _turn(30, "jog D1", 65), _turn(31, "EQ low D1", 0),
        *[_turn(32 + i / 10, "volume D1", 120 - i) for i in range(20)],
        _turn(40, "volume D1", 5), _turn(50, "volume D1", 90),
        _turn(55, "crossfader", 80), _turn(56, "volume D1 (fin)", 3))
    keeper = set_story.Keeper()
    for gesture in gestures:
        keeper.add(gesture)
    assert [g["t"] for g in keeper.kept] == [0, 0, 1, 10, 40, 50]
    for t in (35, 45, 75):
        assert set_story.now([g for g in keeper.kept if g["t"] <= t],
                             [_track(69)], t) == set_story.now(
            [g for g in gestures if g["t"] <= t], [_track(69)], t)
