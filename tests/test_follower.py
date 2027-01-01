"""Following the needle from the controller, live."""
import json

import pytest

from app.engine import follower as module
from app.engine import midi_recorder as mr
from app.engine.follower import Follower

ROW = {"path": "/a", "title": "A", "bpm": 120.0, "sections": json.dumps(
    [{"start": 0, "end": 200, "label": "drop", "bars": 100}])}
CUES = {module._norm_path("/a"): {1: 10.0}}


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def _raw(label):
    """The message the controller sends for a button or a fader."""
    kind, channel, number = next(k for k, v in mr._FLX4_MAP.items()
                                 if v == label)
    return {"kind": kind, "ch": channel, "num": number, "val": 127}


@pytest.fixture
def played():
    clock = Clock()
    follower = Follower(clock)
    for wait, label in ((0, "volume D1"), (1, "LOAD D1"),
                        (9, "pad hotcue1 D1")):
        clock.now += wait
        follower.feed(_raw(label))
    return follower, clock


def test_the_place_follows_the_clock(played):
    follower, clock = played
    clock.now += 60
    arrivals = [{"t": 1001 + 68, "row": ROW}]
    place = follower.place("/a", arrivals, CUES)
    assert place.position == pytest.approx(70) and place.section == "drop"
    clock.now += 5
    assert follower.place("/a", arrivals, CUES).position == pytest.approx(75)


def test_unknown_tracks_have_no_place(played):
    follower, _ = played
    assert follower.place("/a", [], CUES) is None
    assert Follower().place("/a", [{"t": 1, "row": ROW}], CUES) is None


def test_the_controller_is_held_by_one_at_a_time(monkeypatch):
    opened, closed = [], []

    class Midi:
        def __init__(self, keep):
            assert keep is False             # nothing piles up in memory

        def start(self, on_event):
            opened.append(on_event)
            return True

        def stop(self):
            closed.append(True)
    monkeypatch.setattr(module.mr, "MidiRecorder", Midi)
    monkeypatch.setattr(module.mr, "available", lambda: True)
    monkeypatch.setattr(module.mr, "find_controller", lambda: "FLX4")
    follower = Follower()
    assert follower.start() and follower.start() and len(opened) == 1
    follower.release()
    follower.release()
    assert len(closed) == 1
    assert follower.start() and len(opened) == 2


def test_without_a_controller_nothing_starts(monkeypatch):
    monkeypatch.setattr(module.mr, "find_controller", lambda: None)
    assert Follower().start() is False
