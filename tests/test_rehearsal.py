"""Preparing a whole set on paper."""
import pytest

from app.engine import copilot, planner, rehearsal


def _plan(leave_at, enter_at=10.0, bars=16, **changes):
    plan = planner.Plan("échange de basses", leave_at, enter_at, bars,
                        planner.bridge(120, 120), "drop", 80.0, "élan", ())
    return plan._replace(**changes)


def _row(name, duration=300.0):
    return {"path": f"/{name}", "title": name, "bpm": 120.0, "energy": 5.0,
            "duration": duration}


@pytest.fixture
def library(monkeypatch):
    """name -> tracks that can follow it, best first."""
    follows, asked = {}, []

    def advise(current, played, goal="hold", since=0.0, cues=None,
               position=None):
        asked.append((current["title"], goal, position,
                      [t["title"] for t in played]))
        return [copilot.Advice(_row(n), 90.0, "why",
                               _plan(position + 30) if way else None)
                for n, way in follows.get(current["title"], ())]
    monkeypatch.setattr(copilot, "advise", advise)
    return follows, asked


def test_each_track_starts_when_the_plan_says(library):
    follows, _ = library
    follows.update(a=[("b", True)], b=[("c", True)], c=[("d", True)])
    passages = rehearsal.prepare(_row("a"), minutes=5)
    assert [p.track["title"] for p in passages][:3] == ["a", "b", "c"]
    first, second = passages[:2]
    assert second.starts == pytest.approx(first.plan.leave_at)
    assert passages[2].starts == pytest.approx(
        second.starts + second.plan.leave_at - 10.0)
    assert passages[-1].plan is None


def test_a_track_is_heard_alone_before_the_next_one(library):
    follows, asked = library
    follows.update(a=[("b", True)], b=[("c", True)])
    rehearsal.prepare(_row("a"), minutes=4)
    # 16 bars at 120 are 32 s: b entered at 0:10 is alone from 0:42 on.
    assert asked[1][2] == pytest.approx(10 + rehearsal.HEARD_S)
    assert asked[1][2] > 42


def test_a_track_is_alone_for_a_while_after_a_long_overlap():
    # 64 bars at 120 last 128 s
    assert rehearsal.free_from(_row("a"), _plan(60.0, bars=64)
                               ) == pytest.approx(10 + 128 + rehearsal.ALONE_S)


def test_a_track_that_waited_is_behind_the_clock():
    """8 bars in a 4-beat loop at 120: 16 s pass, the track moves by 2."""
    plan = _plan(60.0, bars=16, waits=8, loop_b=4)
    late = rehearsal.late_by(_row("a"), _row("b"), plan)
    assert late == pytest.approx(14)
    # Shared 32 s, of which 14 did not move the track, then 30 s alone.
    assert rehearsal.free_from(_row("a"), plan, late) == pytest.approx(
        10 + max(rehearsal.HEARD_S, 32 - 14 + rehearsal.ALONE_S))


def test_the_same_technique_is_not_used_three_times_in_a_row(monkeypatch):
    def advise(current, played, goal="hold", since=0.0, cues=None,
               position=None):
        n = current["title"]
        return [copilot.Advice(_row(n + k), 90.0, "why",
                               _plan(position + 30, technique=k))
                for k in ("x", "y")]
    monkeypatch.setattr(copilot, "advise", advise)
    used = [p.plan.technique
            for p in rehearsal.prepare(_row("a"), minutes=12) if p.plan]
    assert used[:4] == ["x", "x", "y", "x"]


def test_a_dead_end_is_undone(library):
    follows, _ = library
    follows.update(a=[("stuck", True), ("b", True)], b=[("c", True)],
                   stuck=[("x", False)])
    passages = rehearsal.prepare(_row("a"), minutes=5)
    assert [p.track["title"] for p in passages] == ["a", "b", "c"]


def test_the_longest_way_is_kept_when_none_is_long_enough(library):
    follows, _ = library
    follows.update(a=[("b", True)], b=[("c", True)])
    passages = rehearsal.prepare(_row("a"), minutes=60)
    assert [p.track["title"] for p in passages] == ["a", "b", "c"]


def test_no_track_comes_back(library):
    follows, _ = library
    follows.update(a=[("b", True)], b=[("a", True), ("c", True)])
    titles = [p.track["title"]
              for p in rehearsal.prepare(_row("a"), minutes=30)]
    assert titles == ["a", "b", "c"]


def test_the_search_gives_up_in_reasonable_time(library):
    follows, asked = library
    for i in range(40):
        follows[str(i)] = [(str(i + 1), True), (str(i + 2), True),
                           (str(i + 3), True)]
    rehearsal.prepare(_row("0"), minutes=600)
    assert len(asked) <= rehearsal.MOST_TRIES


def test_the_arc_gives_a_goal_to_every_moment():
    assert rehearsal.goal_at(0.0) == "hold"
    assert rehearsal.goal_at(0.99) == "end"
    assert {rehearsal.goal_at(i / 50) for i in range(51)} <= set(planner.GOALS)


@pytest.mark.parametrize("minutes", [0, -5])
def test_a_set_needs_a_length(minutes):
    with pytest.raises(ValueError):
        rehearsal.prepare(_row("a"), minutes=minutes)


def test_the_set_reads_as_a_list(library):
    follows, _ = library
    follows.update(a=[("b", True)], b=[("c", True)])
    text = rehearsal.as_text(rehearsal.prepare(_row("a"), minutes=4))
    assert text.splitlines()[0].startswith("0:00  a")
    assert "échange de basses" in text and "élan" in text
