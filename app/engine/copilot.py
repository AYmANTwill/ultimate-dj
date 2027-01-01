"""
What the small window beside Rekordbox says: three tracks for what the DJ
wants now, each with a way to bring it in.

    advise(current, played, goal, since, cues, position) -> [Advice]

Rekordbox only names the track that plays, about a minute late. Nobody knows
where the needle is: replayed on a real set, the best guess is 50 seconds off
half of the time. So every advice gives the next few moments to leave, and the
DJ takes the one that is still ahead. With the controller (engine.follower)
the position is known, and the advice counts the bars left.
"""
from __future__ import annotations

from typing import NamedTuple

from app.engine import grids, planner

SHOWN = 3
_LOOKED_AT = 12              # suggestions tried until three have a plan
_EXITS = 3
# Seconds: the needle is rarely further behind the time since the track was
# named (a quarter of the moments, set of 2026-09-11).
_BEHIND_S = 40.0
_EARLIEST_S = 60.0           # nobody leaves a track just launched
_STEADY = 2.0                # energy points: beyond, the floor is not held


class Advice(NamedTuple):
    track: dict
    score: float
    why: str
    plan: planner.Plan | None
    exits: tuple[float, ...] = ()    # other moments for the same plan


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def headline(plan: planner.Plan, exits: tuple[float, ...] = (),
             position: float | None = None, bpm: float = 0.0) -> str:
    """The plan in one line, readable at arm's length."""
    if position is not None and bpm:
        left = max(0, round((plan.leave_at - position) * bpm / 240))
        exits = (plan.leave_at,)
        wait = f" (dans {left} mesures)"
    else:
        wait = ""
    moments = " ou ".join(clock(t) for t in exits or (plan.leave_at,))
    leave = planner.leave_verb(plan)
    way_in = (f"au hot cue {plan.cue}" if plan.cue
              else f"à {clock(plan.enter_at)}")
    return (f"{leave} à {moments}{wait} · entrer {way_in} "
            f"({plan.enters_on}) · {plan.technique}")


def _against(goal: str, a: dict, b: dict) -> bool:
    """Whether b takes the energy away from what was asked. Habits can
    outweigh the goal in the ranking: a calm track after "raise"."""
    step = float(b.get("energy") or 0) - float(a.get("energy") or 0)
    if goal == "lift":
        return step < 0
    if goal in ("rest", "end"):
        return step > 0
    return goal == "hold" and abs(step) > _STEADY


def advise(current: dict, played: list[dict], goal: str = "hold",
           since: float = 0.0,
           cues: dict[str, dict[int, float]] | None = None,
           position: float | None = None) -> list[Advice]:
    """Best tracks first; those with a safe plan before those without, and
    those that go against the goal only when nothing else is left.
    `since`: seconds since the history named the current track; `position`:
    seconds into it, when the controller tells."""
    from_here = (position if position is not None
                 else max(_EARLIEST_S, since - _BEHIND_S))
    from app.engine.library import find_transitions, get_connection
    from app.engine.rekordbox_bridge import _norm_path
    planned, against, bare = [], [], []
    for track, score in find_transitions(get_connection(), current,
                                         _LOOKED_AT, played, goal=goal):
        ways = planner.every_plan(
            current, track, goal, from_here,
            (cues or {}).get(_norm_path(track["path"])))
        plan = ways[0] if ways else None
        exits = tuple(sorted({
            w.leave_at for w in ways if (w.technique, w.enter_at)
            == (plan.technique, plan.enter_at)}))[:_EXITS] if plan else ()
        kind = (bare if plan is None
                else against if _against(goal, current, track) else planned)
        why = track.get("why", "")
        if grids.is_suspect(track):
            why = f"{why} · {grids.WARNING}".strip(" ·")
        kind.append(Advice(track, round(score, 1), why, plan, exits))
        if len(planned) == SHOWN:
            break
    return (planned + against + bare)[:SHOWN]
