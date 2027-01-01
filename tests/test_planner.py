"""Transition plans: tempo bridges proved on sound, phrases, reasons."""
import json

import numpy as np
import pytest

from app.engine import planner


def _track(bpm, energy=6.0, camelot="8A", vocal=0, labels=None):
    labels = labels or [("intro", 16), ("drop", 32), ("break", 16),
                        ("drop", 32), ("outro", 16)]
    bar, at, sections = 240 / bpm, 0.0, []
    for label, bars in labels:
        sections.append({"start": round(at, 2), "end": round(at + bars * bar,
                         2), "label": label, "bars": bars, "energy": 0.8})
        at += bars * bar
    return {"path": f"/{bpm}", "bpm": bpm, "energy": energy,
            "camelot": camelot, "duration": at,
            "sections": json.dumps(sections),
            "beat_grid": json.dumps([[0.0, bpm, 1]]),
            "mood": json.dumps({"vocal": vocal})}


@pytest.mark.parametrize("a, b, loop, beats", [
    (120, 160, 3, 4), (105, 140, 3, 4), (160, 120, 4, 3), (128, 128, 0, 4),
    (150, 75, 0, 2), (100, 150, 2, 3)])
def test_bridges(a, b, loop, beats):
    link = planner.bridge(a, b)
    assert (link.loop_a, link.beats_b) == (loop, beats)
    assert link.stretch == pytest.approx(0)
    if loop:
        assert loop * 60 / a == pytest.approx(beats * 60 / b)


def test_tempos_that_cannot_meet():
    assert planner.bridge(120, 143) is None
    assert planner.bridge(0, 120) is None


def test_three_beats_against_four_stay_together_for_sixteen_loops():
    """Render kicks: a 3-beat loop at 118 against a track near 160."""
    link = planner.bridge(118, 160)
    rate, loop = 44100, 3 * 60 / 118
    played = 160 * (1 + link.stretch)
    ones_a = np.round(np.arange(16) * loop * rate)
    ones_b = np.round(np.arange(16) * link.beats_b * 60 / played * rate)
    assert np.abs(ones_a - ones_b).max() <= 1          # one sample


def test_two_drops_only_meet_when_there_is_room_for_both():
    short = [("intro", 16), ("drop", 32), ("break", 16), ("drop", 4)]
    a, b = _track(140, labels=short), _track(140)
    found = [p for goal in planner.GOALS
             for p in planner.every_plan(a, b, goal, 0.0, None)]
    assert any(p.bars == 0 for p in found)
    for plan in found:
        if plan.bars < 8:
            assert plan.technique in ("écho puis coupe", "coupe franche")


def test_every_plan_sits_on_phrases_and_says_why():
    a, b = _track(140), _track(142, energy=7.5)
    for goal in planner.GOALS:
        found = planner.plans(a, b, goal, now=30.0)
        assert found, goal
        for plan in found:
            assert plan.leave_at >= 30 + 4 * 240 / 140
            assert (plan.leave_at / (240 / 140)) % 8 == pytest.approx(
                0, abs=0.02) or (plan.leave_at / (240 / 140)) % 8 > 7.98
            assert plan.why and plan.steps
        assert len({(p.technique, p.enters_on) for p in found}) == len(found)


def test_the_goal_changes_the_way_in():
    a, b = _track(140), _track(140)
    assert planner.plans(a, b, "lift")[0].enters_on == "drop"
    assert planner.plans(a, b, "rest")[0].enters_on == "break"
    assert planner.plans(a, b, "shock")[0].technique == "coupe franche"


def test_the_exit_loop_lasts_until_the_drop():
    short = _track(140, labels=[("intro", 16), ("drop", 32), ("break", 8),
                                ("drop", 8), ("groove", 32)])
    found = planner.plans(short, _track(140), "hold", now=60, limit=9)
    plan = next(p for p in found if p.technique == planner.HOLD_LOOP)
    assert plan.enters_on == "intro" and plan.bars == 16
    assert any("4 BEAT/EXIT" in step for step in plan.steps)
    for goal in ("rest", "shock", "end"):
        assert all(p.technique != planner.HOLD_LOOP for p in planner.plans(
            short, _track(140), goal, now=60, limit=9))


def test_no_exit_loop_when_a_lasts_long_enough():
    steady = _track(140, labels=[("intro", 16), ("groove", 64),
                                 ("groove", 64)])
    assert all(p.technique != planner.HOLD_LOOP
               for p in planner.plans(steady, _track(140), "hold", limit=9))


def test_no_exit_loop_without_a_drop_ahead():
    flat = _track(140, labels=[("intro", 16), ("groove", 64), ("outro", 16)])
    assert all(p.technique != planner.HOLD_LOOP
               for p in planner.plans(_track(140), flat, "hold", limit=9))


def test_the_relay_drops_where_a_part_ends():
    a = _track(140, labels=[("intro", 16), ("groove", 64), ("groove", 64)])
    b = _track(140)                              # its drop comes after 16 bars
    plan = next(p for p in planner.plans(a, b, "hold", limit=9)
                if p.technique == planner.RELAY)
    bar = 240 / 140
    ends = {round(s["end"], 1) for s in json.loads(a["sections"])}
    assert round(plan.leave_at + plan.bars * bar, 1) in ends
    assert plan.enters_on == "intro" and plan.bars == 16


def test_the_loop_tightens_only_to_raise_the_tension():
    short = _track(140, labels=[("intro", 16), ("drop", 32), ("break", 8),
                                ("drop", 8), ("groove", 32)])
    for goal, tight in (("hold", False), ("lift", True)):
        plan = next(p for p in planner.plans(short, _track(140), goal, now=60,
                                             limit=9)
                    if p.technique == planner.HOLD_LOOP)
        assert any("moitié" in step for step in plan.steps) is tight


def test_the_djs_own_hot_cue_starts_the_track():
    a, b = _track(140), _track(140)
    drop = json.loads(b["sections"])[1]["start"]
    plan = planner.plans(a, b, "lift", cues={2: drop})[0]
    assert plan.cue == 2 and plan.enter_at == drop
    assert any("lancer B au hot cue 2" in step for step in plan.steps)


def test_a_cue_inside_a_part_is_a_way_in_too():
    bar = 240 / 140
    found = planner.plans(_track(140), _track(140), "hold", limit=9,
                          cues={1: 8 * bar, 3: 8.4 * bar, 7: 24 * bar})
    inside = [p for p in found if p.cue]
    assert inside and {p.cue for p in inside} == {1}     # on a bar, pads 1-3
    assert inside[0].enter_at == pytest.approx(8 * bar)


def test_a_cue_off_the_phrase_needs_a_looping_track():
    bar = 240 / 140
    short = _track(140, labels=[("intro", 16), ("drop", 32), ("break", 8),
                                ("drop", 8), ("groove", 32)])
    for a, now in ((_track(140), 0), (short, 60)):
        for goal in planner.GOALS:
            used = [p for p in planner.plans(a, _track(140), goal, now=now,
                                             limit=9, cues={1: 5 * bar})
                    if p.cue]
            assert all(p.technique == planner.HOLD_LOOP for p in used)


def test_without_a_cue_the_first_step_is_to_set_one():
    plan = next(p for p in planner.plans(_track(140), _track(140), "lift")
                if p.enter_at > 1)
    assert plan.cue is None and plan.steps[0].startswith("poser un hot cue")


def test_energy_serves_the_goal():
    a = _track(140, energy=6)
    up, down = _track(140, energy=7.5), _track(140, energy=3.5)
    assert planner.plans(a, up, "lift")[0].score > \
        planner.plans(a, down, "lift")[0].score
    assert planner.plans(a, down, "rest")[0].score > \
        planner.plans(a, up, "rest")[0].score


def test_a_tempo_change_explains_the_loop():
    plan = planner.plans(_track(120), _track(160), "tempo")[0]
    assert plan.bridge.loop_a == 3
    assert "3 temps" in plan.why
    assert "Loop In" in plan.steps[0] and "3 temps" in plan.steps[0]


def test_two_singers_are_never_layered():
    a, b = _track(140, vocal=90), _track(140, vocal=90)
    assert all(p.technique not in ("mélange long", "échange de basses",
                                   planner.HOLD_LOOP, planner.RELAY)
               for p in planner.plans(a, b, "hold", limit=9))


def test_nothing_is_invented_without_a_grid():
    assert planner.plans({**_track(140), "beat_grid": None},
                         _track(140)) == []
    with pytest.raises(ValueError):
        planner.plans(_track(140), _track(140), "dance")
