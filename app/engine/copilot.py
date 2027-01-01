"""
What the small window beside Rekordbox says: three tracks for what the DJ
wants now, each with a way to bring it in.

    advise(current, played, goal, since, cues) -> [Advice]

Rekordbox only names the track that plays, about a minute late. Nobody knows
where the needle is: replayed on a real set, the best guess is 50 seconds off
half of the time. So every advice gives the next few moments to leave, and the
DJ takes the one that is still ahead.
"""
from __future__ import annotations

from typing import NamedTuple

from app.engine import planner

SHOWN = 3
_LOOKED_AT = 12              # suggestions tried until three have a plan
_EXITS = 3
# Seconds: the needle is rarely further behind the time since the track was
# named (a quarter of the moments, set of 2026-09-11).
_BEHIND_S = 40.0
_EARLIEST_S = 60.0           # nobody leaves a track just launched


class Advice(NamedTuple):
    track: dict
    score: float
    why: str
    plan: planner.Plan | None
    exits: tuple[float, ...] = ()    # other moments for the same plan


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def headline(plan: planner.Plan, exits: tuple[float, ...] = ()) -> str:
    """The plan in one line, readable at arm's length."""
    moments = " ou ".join(_clock(t) for t in exits or (plan.leave_at,))
    leave = "boucler" if plan.technique == planner.HOLD_LOOP else "sortir"
    way_in = (f"au hot cue {plan.cue}" if plan.cue
              else f"à {_clock(plan.enter_at)}")
    return (f"{leave} à {moments} · entrer {way_in} "
            f"({plan.enters_on}) · {plan.technique}")


def advise(current: dict, played: list[dict], goal: str = "hold",
           since: float = 0.0,
           cues: dict[str, dict[int, float]] | None = None) -> list[Advice]:
    """Best tracks first; those with a safe plan before those without.
    `since`: seconds since the history named the current track."""
    from app.engine.library import find_transitions, get_connection
    from app.engine.rekordbox_bridge import _norm_path
    planned, bare = [], []
    for track, score in find_transitions(get_connection(), current,
                                         _LOOKED_AT, played, goal=goal):
        ways = planner.every_plan(
            current, track, goal, max(_EARLIEST_S, since - _BEHIND_S),
            (cues or {}).get(_norm_path(track["path"])))
        plan = ways[0] if ways else None
        exits = tuple(sorted({
            w.leave_at for w in ways if (w.technique, w.enter_at)
            == (plan.technique, plan.enter_at)}))[:_EXITS] if plan else ()
        (planned if plan else bare).append(Advice(
            track, round(score, 1), track.get("why", ""), plan, exits))
        if len(planned) == SHOWN:
            break
    return (planned + bare)[:SHOWN]
