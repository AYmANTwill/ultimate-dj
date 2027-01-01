"""
The few questions worth asking the DJ after a set.

    questions(plays) -> [Question], five at most, in the order of the set

Only moves whose reason the controller cannot tell: each pattern below has at
least two good explanations. The most striking case of each pattern is asked
first, so five answers teach five different things.
"""
from __future__ import annotations

import re
from typing import NamedTuple

from app.engine.set_story import Move, Play

LIMIT = 5
_BURST_GAP_S = 3.0
_BURST_MOVES = 4
_LONG_LOOP_S = 45.0
_MISREAD_LOOP_S = 150.0      # longest real wait measured: 107 s
_SHORT_PLAY_S = 75.0
_LONG_PLAY_S = 240.0
_TWO_BASSES_S = 30.0         # courses allow a few bars, 30 s is a choice


_LABELS = re.compile(r"\s*(\[[^\]]*\]|\([^)]*(free|download|dl)[^)]*\))\s*",
                     re.IGNORECASE)


class Question(NamedTuple):
    t: float                 # seconds in the set
    kind: str
    title: str
    text: str
    weight: float            # how striking, within its kind


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _bursts(moves: list[Move], start: str) -> list[list[Move]]:
    """Runs of the same kind of move the room heard, close together."""
    runs: list[list[Move]] = []
    for move in moves:
        if not move.action.startswith(start) or not move.heard:
            continue
        if runs and move.t - runs[-1][-1].t <= _BURST_GAP_S:
            runs[-1].append(move)
        else:
            runs.append([move])
    return [r for r in runs if len(r) >= _BURST_MOVES]


def _short(title: str) -> str:
    """Without playlist or catalogue numbers, nor the shops' mentions."""
    title = re.sub(r"^\s*\d+\s*-\s*", "", title)
    return _LABELS.sub(" ", title).strip() or title


def _about(play: Play) -> list[Question]:
    found = []

    def ask(t: float, kind: str, text: str, weight: float) -> None:
        found.append(Question(t, kind, play.title, f"À {_clock(t)}, sur "
                              f"« {_short(play.title)} », {text}", weight))

    for run in _bursts(play.moves, "jump"):
        ask(run[0].t, "jumps", f"tu sautes {len(run)} fois de suite : faire "
            "durer le passage, créer un effet, ou retrouver ta place ?",
            len(run))
    for run in _bursts(play.moves, "hot cue"):
        ask(run[0].t, "cue drumming", f"tu frappes le même hot cue {len(run)} "
            "fois : jouer avec le son, ou caler le départ ?", len(run))
    loops = [m for m in play.moves if m.action.startswith("loop")]
    if loops and loops[-1].action != "loop exit":
        held = play.heard_until - loops[-1].t
        if _LONG_LOOP_S <= held <= _MISREAD_LOOP_S:
            ask(loops[-1].t, "exit loop", f"ta boucle tourne {held:.0f} s "
                "avant que le morceau parte : attendre le drop du suivant, "
                "garder l'élan, ou chercher le morceau d'après ?", held)
    lasted = play.heard_until - play.heard_from
    if lasted <= _SHORT_PLAY_S:
        ask(play.heard_from, "short play", f"il ne reste que {lasted:.0f} s : "
            "c'était prévu, ou ça ne marchait pas ?", _SHORT_PLAY_S - lasted)
    if lasted >= _LONG_PLAY_S:
        ask(play.heard_from, "long play", f"tu le gardes {_clock(lasted)} : il "
            "portait la salle, ou tu préparais la suite ?", lasted)
    return found


def _about_basses(stretches: list[tuple[float, float]],
                  plays: list[Play]) -> list[Question]:
    found = []
    for t, lasted in stretches:
        arriving = max((p for p in plays if p.heard_from <= t),
                       key=lambda p: p.heard_from, default=None)
        if lasted >= _TWO_BASSES_S and arriving:
            found.append(Question(
                t, "two basses", arriving.title, f"À {_clock(t)}, quand "
                f"« {_short(arriving.title)} » arrive, les deux basses jouent "
                f"ensemble {lasted:.0f} s : tu voulais ce poids, ou tu ne "
                "l'as pas remarqué ?", lasted))
    return found


def of_recording(recording: dict) -> list[Question]:
    """Questions about a set just saved. Reads the library and Rekordbox's
    hot cues; slow enough to be called from a thread."""
    from app.engine import library, rekordbox_bridge, set_story
    rows = [{**row, "sections": library.get_sections(row)}
            for row in library.all_tracks(library.get_connection())]
    stored = rekordbox_bridge.hot_cues()
    cues = {row["path"]: stored.get(rekordbox_bridge._norm_path(row["path"]),
                                    {}) for row in rows}
    gestures = recording["gestures"]
    plays = set_story.read(
        gestures, set_story.tracks_of(recording, rows, cues))
    return questions(plays, basses=set_story.double_bass(gestures, plays))


def questions(plays: list[Play], limit: int = LIMIT,
              basses: list[tuple[float, float]] = ()) -> list[Question]:
    """One per pattern first, then the next most striking ones. `basses`:
    the stretches with two basses, (start, seconds)."""
    by_kind: dict[str, list[Question]] = {}
    if heavy := _about_basses(basses, plays):
        by_kind["two basses"] = heavy
    for play in plays:
        for question in _about(play):
            by_kind.setdefault(question.kind, []).append(question)
    ranked = [sorted(asked, key=lambda q: -q.weight)
              for asked in by_kind.values()]
    chosen: list[Question] = []
    turn = 0
    while len(chosen) < limit and any(len(asked) > turn for asked in ranked):
        for asked in ranked:
            if len(asked) > turn and len(chosen) < limit:
                chosen.append(asked[turn])
        turn += 1
    return sorted(chosen, key=lambda q: q.t)
