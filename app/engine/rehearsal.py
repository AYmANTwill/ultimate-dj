"""
A whole set prepared on paper: which tracks, when each one comes in, how and
why. The sound is made by engine.mixdown. See docs/JARVIS_DJ.md, step 8.

    prepare(first, minutes)  -> [Passage]
    python -m app.engine.rehearsal "title" --minutes 20 [--sound new.wav]

It is the co-pilot asked again and again, each time from where the previous
advice leaves us. A track nobody can leave is undone and the next idea tried.
"""
from __future__ import annotations

from typing import NamedTuple

from app.engine import copilot, grids, planner

HEARD_S = 75.0               # a track is heard this long before we leave it
ALONE_S = 30.0               # of which this long without the previous one
SAME_TRICK = 2               # a third time in a row, another way is tried first
MOST_TRIES = 150             # asking the co-pilot, dead ends included
# Share of the set done -> what to do next. Real sets start near their usual
# energy, rise, and come down at the end (docs/JARVIS_DJ.md); the rest in the
# middle is a choice, for the DJ to judge.
ARC = ((0.15, "hold"), (0.45, "lift"), (0.55, "rest"), (0.85, "lift"),
       (1.0, "end"))


class Passage(NamedTuple):
    track: dict
    starts: float            # seconds since the set began
    enter_at: float          # seconds into the track
    goal: str                # what the DJ wanted when it came in
    why: str                 # why this track
    plan: planner.Plan | None = None    # how it gives way, None for the last
    late: float = 0.0        # seconds lost turning in its loop, if it waited


def goal_at(done: float, arc: tuple = ARC) -> str:
    return next((goal for until, goal in arc if done < until), arc[-1][1])


def late_by(previous: dict, track: dict, plan: planner.Plan) -> float:
    """Seconds a waiting track is behind one that would have run straight on:
    its loop goes round several times, the place in the track does not move."""
    return (plan.waits * 240.0 / float(previous["bpm"])
            - plan.loop_b * 60.0 / float(track["bpm"]))


def free_from(previous: dict, plan: planner.Plan, late: float = 0.0
              ) -> float:
    """Seconds into the new track before it can be left: the previous one is
    gone, and the new one was heard."""
    shared = plan.bars * 240.0 / float(previous["bpm"])
    return plan.enter_at - late + max(
        HEARD_S + late, shared * (1 + plan.bridge.stretch) + ALONE_S)


def _varied(ideas: list[copilot.Advice], done: list[Passage]
            ) -> list[copilot.Advice]:
    """Ideas repeating the last technique once more come after the others."""
    last = [p.plan.technique for p in done if p.plan][-SAME_TRICK:]
    worn = last[0] if len(last) == SAME_TRICK and len(set(last)) == 1 else None
    return sorted(ideas, key=lambda i: i.plan is not None
                  and i.plan.technique == worn)


def prepare(first: dict, minutes: float, arc: tuple = ARC,
            cues: dict[str, dict[int, float]] | None = None
            ) -> list[Passage]:
    """The set, or the longest one found if the library runs dry."""
    if minutes <= 0:
        raise ValueError("a set needs a length")
    wanted = minutes * 60
    best: list[Passage] = []
    tries = 0

    def follow(done: list[Passage], ready: float) -> bool:
        """Extend the set; False when this way leads nowhere."""
        nonlocal best, tries
        last = done[-1]
        if not best or last.starts > best[-1].starts:
            best = done
        if last.starts + HEARD_S >= wanted:
            return True
        if tries >= MOST_TRIES:
            return False
        tries += 1
        goal = goal_at(last.starts / wanted, arc)
        played = [p.track for p in done[:-1]]
        known = {p.track["path"] for p in done}
        ideas = copilot.advise(last.track, played, goal, cues=cues,
                               position=ready)
        for advice in _varied(ideas, done):
            if (advice.plan is None or advice.track["path"] in known
                    or grids.is_suspect(advice.track)):
                continue
            starts = (last.starts + last.late + advice.plan.leave_at
                      - last.enter_at)
            late = late_by(last.track, advice.track, advice.plan)
            if follow([*done[:-1], last._replace(plan=advice.plan),
                       Passage(advice.track, starts, advice.plan.enter_at,
                               goal, advice.why, late=late)],
                      free_from(last.track, advice.plan, late)):
                return True
        return False

    follow([Passage(first, 0.0, 0.0, "hold", "premier morceau")], HEARD_S)
    return best


def as_text(passages: list[Passage]) -> str:
    names = {goal: name for name, goal in planner.GOAL_NAMES.items()}
    lines = []
    for p in passages:
        energy = f"{float(p.track.get('energy') or 0):.1f}".replace(".", ",")
        lines.append(
            f"{copilot.clock(p.starts)}  {p.track['title']}  "
            f"({float(p.track['bpm']):.0f} BPM, énergie {energy})")
        lines.append(f"      {names[p.goal]} : {p.why}")
        if p.plan:
            lines.append(f"      puis {copilot.headline(p.plan)}")
            lines.append(f"      parce que : {p.plan.why}")
    return "\n".join(lines)


def main() -> None:
    import argparse
    from app.engine.library import all_tracks, get_connection
    from app.engine.rekordbox_bridge import hot_cues
    parser = argparse.ArgumentParser(description="Prepare a set on paper.")
    parser.add_argument("title", help="part of the first track's title")
    parser.add_argument("--minutes", type=float, default=20)
    parser.add_argument("--sound", help="also write the mix to this new file")
    args = parser.parse_args()
    first = next((t for t in all_tracks(get_connection())
                  if args.title.lower() in (t["title"] or "").lower()), None)
    if first is None:
        parser.error(f"no track called {args.title!r}")
    passages = prepare(first, args.minutes, cues=hot_cues())
    print(as_text(passages))
    if args.sound:
        from app.engine import mixdown
        seconds = mixdown.render(passages, args.sound)
        print(f"{args.sound}: {copilot.clock(seconds)}")


if __name__ == "__main__":
    main()
