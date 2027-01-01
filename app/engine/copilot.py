"""
What the small window beside Rekordbox says: three tracks for what the DJ
wants now, each with a way to bring it in.

    advise(current, played, goal, position, cues) -> [Advice]

`position` is where the playing track is thought to be. Rekordbox only tells
which track is on, about a minute late, so it is a guess: used to drop the
exits already gone, never shown as a countdown.
"""
from __future__ import annotations

from typing import NamedTuple

from app.engine import planner

SHOWN = 3
_LOOKED_AT = 12              # suggestions tried until three have a plan
# Rekordbox writes a track in its history about this long after its start.
HISTORY_LAG_S = 68.0


class Advice(NamedTuple):
    track: dict
    score: float
    why: str
    plan: planner.Plan | None


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def headline(plan: planner.Plan) -> str:
    """The plan in one line, readable at arm's length."""
    leave = "boucler" if plan.technique == planner.HOLD_LOOP else "sortir"
    way_in = (f"au hot cue {plan.cue}" if plan.cue
              else f"à {_clock(plan.enter_at)}")
    return (f"{leave} à {_clock(plan.leave_at)} · entrer {way_in} "
            f"({plan.enters_on}) · {plan.technique}")


def advise(current: dict, played: list[dict], goal: str = "hold",
           position: float = 0.0,
           cues: dict[str, dict[int, float]] | None = None) -> list[Advice]:
    """Best tracks first; those with a safe plan before those without."""
    from app.engine.library import find_transitions, get_connection
    from app.engine.rekordbox_bridge import _norm_path
    planned, bare = [], []
    for track, score in find_transitions(get_connection(), current,
                                         _LOOKED_AT, played, goal=goal):
        plan = next(iter(planner.plans(
            current, track, goal, position, 1,
            (cues or {}).get(_norm_path(track["path"])))), None)
        (planned if plan else bare).append(
            Advice(track, round(score, 1), track.get("why", ""), plan))
        if len(planned) == SHOWN:
            break
    return (planned + bare)[:SHOWN]
