"""
How to go from one track to the next: where to leave, where to enter, with
which technique, and why. See docs/JARVIS_DJ.md.

    plans(a, b, goal, now)   -> [Plan], best first
    bridge(bpm_a, bpm_b)     -> how two tempos can meet, or None

A plan is only offered when its conditions are measured on the beat grids:
both sides on the first beat of a phrase, tempos that really line up, no two
voices at once. Every plan says why; without a reason there is no plan.
"""
from __future__ import annotations

from typing import NamedTuple

from app.engine import beatgrid, mood
from app.engine.library import get_grid, get_sections

# What the DJ wants, as shown, and as the engine calls it.
GOAL_NAMES = {"Tenir": "hold", "Monter": "lift", "Reposer": "rest",
              "Préparer un coup": "tease", "Choquer": "shock",
              "Changer de style": "style", "Changer de tempo": "tempo",
              "Finir": "end"}
GOALS = tuple(GOAL_NAMES.values())

_PITCH_RANGE = 0.08          # beyond, a stretched track sounds wrong
_COMFORT = 0.03
_PHRASE_BARS = 8
_LEAD_BARS = 4               # time the DJ needs to get ready
# A way out SPFDJ teaches and Twill uses: A turns on a four-beat loop until B
# drops. How often he does is not settled (docs/JARVIS_DJ.md, part 9).
HOLD_LOOP = "boucle jusqu'au drop"
_HOLD_BARS = (8, 16)         # a longer loop is for the track that waits
_HOLD_GOALS = ("hold", "lift", "tease")
# Lining up phrases is not enough: B drops where a part of A ends, so that
# neither drops over the other nor leaves a hole (docs/METHODES_MIXAGE.md).
RELAY = "passage de relais"
# Twill's own way, "a sauce prepared in advance": B turns in the loop saved
# with its hot cue until the right moment. Measured on the set of 2026-09-11:
# it waits 9 to 44 s, then A stays 11 to 40 s more.
READY_LOOP = "prêt en boucle"
_WAIT_BARS = 8
_AFTER_BARS = 32             # at most, from the release to B's drop
# Twill starts nearly every track from a hot cue, set track by track:
# no pad has a fixed meaning: 1 to 3 are used here because they fall early in
# the tracks. What each cue is for will come from the commented sets.
_ENTRY_PADS = (1, 2, 3)
_OWN_CUE = 6.0               # points: settles close calls, never more
_SAME_PLACE_S = 0.15
_LATER = 0.8                 # a drop that comes later serves a little less


class Bridge(NamedTuple):
    ratio: float             # tempo of B heard against A
    loop_a: int              # beats looped on A, 0 = none needed
    beats_b: int             # beats of B lasting exactly as long
    stretch: float           # how much B is sped up, 0.02 = 2 %
    name: str


class Plan(NamedTuple):
    technique: str
    leave_at: float          # seconds in A, first beat of a phrase
    enter_at: float          # seconds in B
    bars: int                # length of the overlap, in bars of A
    bridge: Bridge
    enters_on: str           # section of B
    score: float             # 0-100, how well it serves the goal
    why: str
    steps: tuple[str, ...]
    cue: int | None = None   # the DJ's own hot cue that starts B there
    waits: int = 0           # bars B turns in its saved loop first
    loop_b: int = 0          # beats of that loop


# (tempo of B / tempo of A, beats looped on A, beats of B, name)
_BRIDGES = (
    (1.0, 0, 4, "même tempo"),
    (4 / 3, 3, 4, "boucle de 3 temps contre 4"),
    (3 / 4, 4, 3, "boucle de 4 temps contre 3"),
    (2.0, 0, 8, "double"),
    (0.5, 0, 2, "moitié"),
    (3 / 2, 2, 3, "boucle de 2 temps contre 3"),
    (2 / 3, 3, 2, "boucle de 3 temps contre 2"),
)


def bridge(bpm_a: float, bpm_b: float) -> Bridge | None:
    """The simplest way both tempos share their beats.

    Three beats at 120 last as long as four at 160: looped, the first track
    becomes one bar of the second.
    """
    if bpm_a <= 0 or bpm_b <= 0:
        return None
    for ratio, loop, beats, name in _BRIDGES:
        stretch = bpm_a * ratio / bpm_b - 1
        if abs(stretch) <= _PITCH_RANGE:
            return Bridge(ratio, loop, beats, stretch, name)
    return None


class _Track:
    """Phrases and sections of one library row."""

    def __init__(self, row: dict) -> None:
        self.row = row
        self.bpm = float(row.get("bpm") or 0)
        self.energy = float(row.get("energy") or 0)
        self.vocal = mood.of(row).get("vocal", 0)
        self.sections = get_sections(row)
        self.grid = get_grid(row)
        self.duration = float(row.get("duration") or 0)

    def usable(self) -> bool:
        return bool(self.sections and self.grid and self.bpm)

    def on_beat(self, seconds: float) -> bool:
        """Whether a moment is the first beat of a bar."""
        beat = beatgrid.beat_at(self.grid, seconds)
        return abs(beat - 4 * round(beat / 4)) < 0.1

    def bar_length(self) -> float:
        return 240.0 / self.bpm

    def exits(self, after: float) -> list[tuple[float, dict]]:
        """(moment, section that starts there) from `after` on."""
        return [(s["start"], s) for s in self.sections
                if s["start"] >= after and self.on_beat(s["start"])]

    def section_at(self, seconds: float) -> dict | None:
        return next((s for s in self.sections
                     if s["start"] <= seconds < s["end"]), None)

    def bars_to_drop(self, section: dict) -> int:
        """Bars from the start of a section to the next drop, 0 if none."""
        drop = next((s["start"] for s in self.sections
                     if s["label"] == "drop" and s["start"] > section["start"]
                     and self.on_beat(s["start"])), None)
        return 0 if drop is None else round(
            (drop - section["start"]) / self.bar_length())

    def bars_left(self, seconds: float) -> int:
        """Bars before the part playing at `seconds` gives way to another."""
        section = self.section_at(seconds + 0.05)
        return 0 if section is None else round(
            (section["end"] - seconds) / self.bar_length())

    def relays(self, after: float, to_drop: int) -> list[tuple[float, dict]]:
        """Moments a whole number of phrases into a part, `to_drop` bars
        before it ends."""
        found = []
        for s in self.sections:
            into = s["bars"] - to_drop
            moment = s["end"] - to_drop * self.bar_length()
            if (to_drop and into > 0 and into % _PHRASE_BARS == 0
                    and moment >= after and self.on_beat(moment)):
                found.append((moment, s))
        return found

    def entries(self, cues: dict[int, float] | None = None) -> list[dict]:
        """Starts of parts, and the DJ's own hot cues that fall on a bar."""
        found = [{**s, "cue": None, "off_phrase": False} for s in self.sections
                 if self.on_beat(s["start"]) and s["label"] != "outro"]
        for pad, moment in sorted((cues or {}).items()):
            if pad not in _ENTRY_PADS or not self.on_beat(moment):
                continue
            same = next((e for e in found
                         if abs(e["start"] - moment) <= _SAME_PLACE_S), None)
            if same:
                same["cue"] = same["cue"] or pad
                continue
            part = self.section_at(moment + 0.05)
            if part and part["label"] != "outro":
                found.append({**part, "start": moment, "cue": pad,
                              "bars": self.bars_left(moment),
                              "off_phrase": bool(self.bars_left(moment)
                                                 % _PHRASE_BARS)})
        return found

    def ready_loops(self, cues: dict[int, float] | None) -> list[dict]:
        """Hot cues saved as loops of whole bars, with a drop not too far."""
        found = []
        for pad, cue in sorted((cues or {}).items()):
            beats = round(getattr(cue, "loop", 0.0) * self.bpm / 60)
            part = self.section_at(cue + 0.05)
            if beats < 4 or beats % 4 or not part or not self.on_beat(cue):
                continue
            let_go = cue + beats * 60 / self.bpm
            drop = next((s["start"] for s in self.sections
                         if s["label"] == "drop" and self.on_beat(s["start"])
                         and s["start"] > let_go - 0.1), None)
            after = (None if drop is None
                     else round((drop - let_go) / self.bar_length()))
            if after is not None and after <= _AFTER_BARS:
                waits = -(-_WAIT_BARS * 4 // beats) * beats // 4
                found.append({**part, "start": float(cue), "cue": pad,
                              "off_phrase": False, "loop": beats,
                              "waits": waits, "after": after})
        return found

    def endings(self, bars: int, after: float) -> list[tuple[float, dict]]:
        """Moments `bars` before a part gives way to another."""
        found = []
        for s in self.sections[:-1]:
            moment = s["end"] - bars * self.bar_length()
            if moment >= after and self.on_beat(moment):
                found.append((moment, s))
        return found


def _overlap(section_b: dict, left_a: float, bar: float) -> int:
    """Bars both tracks can share, in whole phrases."""
    room = min(section_b["bars"], int(left_a / bar))
    return max(0, min(32, room // _PHRASE_BARS * _PHRASE_BARS))


def _wanted_step(goal: str) -> float:
    """Energy change each goal asks for."""
    return {"lift": 1.5, "rest": -2.5, "shock": 1.0, "tease": -1.0,
            "end": -1.5}.get(goal, 0.0)


# Techniques during which both tracks are heard at length
_LAYERED = ("mélange long", "échange de basses", HOLD_LOOP, RELAY, READY_LOOP)

# goal -> sections of B that serve it, best first
_ENTER_ON = {
    "lift": ("drop", "build", "groove"),
    "hold": ("intro", "groove", "drop"),
    "rest": ("break", "intro", "groove"),
    "tease": ("build", "break", "drop"),
    "shock": ("drop", "groove", "break"),
    "style": ("intro", "groove", "break"),
    "tempo": ("groove", "intro", "drop"),
    "end": ("break", "intro", "groove"),
}


def _technique(goal: str, link: Bridge, leaving: dict | None, enter: dict,
               bars: int, keys_fit: bool, to_drop: int = 0,
               a_left: int = 0) -> tuple[str, str]:
    """(technique, reason)"""
    if link.loop_a:
        way = "accélérer" if link.ratio > 1 else "ralentir"
        return (link.name, f"{way} sans casser la danse : "
                f"{link.loop_a} temps de A durent {link.beats_b} temps de B")
    if link.ratio != 1:
        return link.name, "changer d'univers en gardant la pulsation"
    waits = (goal in _HOLD_GOALS
             and _HOLD_BARS[0] <= to_drop <= _HOLD_BARS[1])
    if waits and a_left == to_drop:
        return RELAY, ("la partie de A s'arrête là où le drop de B commence : "
                        "pas de trou, pas de drops qui s'écrasent")
    if waits and leaving and a_left < to_drop:
        return HOLD_LOOP, ("A changerait avant le drop de B : la boucle le "
                            "tient en place, puis il disparaît sur le drop")
    if goal == "shock":
        return "coupe franche", "surprendre sur le premier temps d'une phrase"
    if bars < _PHRASE_BARS:
        return "écho puis coupe", "peu de place commune : cacher le changement"
    out = leaving["label"] if leaving else ""
    if enter["label"] == "drop" and out == "drop":
        return "drop sur drop", "deux moments forts qui tombent ensemble"
    if out == "break" and enter["label"] in ("groove", "drop"):
        return "sortie sur break", "le kick de B relance pendant que A se vide"
    if bars >= 16 and keys_fit:
        return "mélange long", "garder l'élan, les deux clés s'accordent"
    return ("échange de basses",
            "un seul grave à la fois, le changement s'entend net")


def _steps(technique: str, link: Bridge, bars: int, stretch: float,
           goal: str = "hold", after: int = 0) -> tuple[str, ...]:
    """`after`: bars from the end of B's waiting loop to its drop."""
    steps = []
    if abs(stretch) >= 0.001:
        steps.append(f"régler B à {100 * stretch:+.1f} % de tempo")
    if link.loop_a:
        steps += [f"sur A, au début de la phrase : Loop In, puis Loop Out "
                  f"{link.loop_a} temps plus tard",
                  "lancer B, son premier temps sur celui de la boucle",
                  *(() if link.beats_b % 4 == 0 else
                    (f"les premiers temps se retrouvent toutes les "
                     f"{link.beats_b} mesures de B",)),
                  "attendre 4 mesures de B, puis couper le grave de A",
                  "sortir A : le nouveau tempo est installé"]
    elif technique == HOLD_LOOP:
        steps += ["sur A, au début de la phrase : 4 BEAT/EXIT, boucle de "
                  "4 temps",
                  "lancer B, grave coupé",
                  *(("2 mesures avant le drop : réduire la boucle de moitié, "
                     "deux fois, pour tendre",)
                    if goal in ("lift", "tease") else ()),
                  f"{bars} mesures plus tard, le drop de B tombe : sortir A "
                  "et rendre le grave à B"]
    elif technique == READY_LOOP:
        steps += ["lancer B, grave coupé : il tourne dans sa boucle, prêt",
                  f"{bars - after} mesures plus tard, sortir B de la boucle",
                  (f"{after} mesures plus tard, son drop tombe : " if after
                   else "aussitôt, son drop tombe : ")
                  + "rendre le grave à B, sortir A"]
    elif technique == RELAY:
        steps += [f"lancer B, grave coupé, {bars} mesures avant la fin de la "
                  "partie de A",
                  "sur le drop de B : couper le grave de A, rendre celui de B",
                  "sortir A"]
    elif technique == "coupe franche":
        steps.append("couper A et lancer B sur le premier temps")
    elif technique == "écho puis coupe":
        steps += ["écho sur A au dernier temps de la phrase",
                  "couper A, lancer B sur le temps suivant"]
    else:
        steps += [f"lancer B, grave coupé, pour {bars} mesures",
                  f"échanger les graves à la mesure {max(1, bars // 2)}",
                  "sortir A à la fin de la phrase"]
    return tuple(steps)


def leave_verb(plan: Plan) -> str:
    """What the DJ does at `leave_at`."""
    return {HOLD_LOOP: "boucler", READY_LOOP: "lancer B"}.get(
        plan.technique, "sortir")


def _with_cue(steps: tuple[str, ...], enter: dict) -> tuple[str, ...]:
    """Name the pad that starts B, or say where to set one first."""
    if enter["cue"]:
        return tuple(s.replace("lancer B", f"lancer B au hot cue "
                               f"{enter['cue']}", 1) for s in steps)
    if enter["start"] < 1:
        return steps
    at = int(enter["start"])
    return (f"poser un hot cue sur B à {at // 60}:{at % 60:02d}", *steps)


def _keys_fit(a: dict, b: dict) -> bool:
    from app.config import to_camelot
    x, y = to_camelot(a.get("camelot") or ""), to_camelot(
        b.get("camelot") or "")
    if "?" in (x, y):
        return False
    gap = (int(x[:-1]) - int(y[:-1])) % 12
    return min(gap, 12 - gap) + (x[-1] != y[-1]) <= 1


def plans(a: dict, b: dict, goal: str = "hold", now: float = 0.0,
          limit: int = 3, cues: dict[int, float] | None = None
          ) -> list[Plan]:
    """Ways to bring B in while A plays at `now` seconds: different ideas,
    best first. `cues`: the hot cues of B, {pad: seconds}."""
    kept: list[Plan] = []
    for plan in every_plan(a, b, goal, now, cues):
        if all((plan.technique, plan.enters_on) != (k.technique, k.enters_on)
               for k in kept):
            kept.append(plan)
        if len(kept) == limit:
            break
    return kept


def every_plan(a: dict, b: dict, goal: str, now: float,
               cues: dict[int, float] | None) -> list[Plan]:
    """Every exit of A with every way into B, best first."""
    if goal not in GOALS:
        raise ValueError(f"unknown goal: {goal}")
    left, right = _Track(a), _Track(b)
    link = bridge(left.bpm, right.bpm)
    if link is None or not left.usable() or not right.usable():
        return []
    bar = left.bar_length()
    fit = _keys_fit(a, b)
    step = right.energy - left.energy
    mood_fit = max(0.0, 1 - abs(step - _wanted_step(goal)) / 4)
    found: list[Plan] = []
    ready = now + _LEAD_BARS * bar

    def add(technique: str, reason: str, moment: float, enter: dict,
            bars: int, lands_on: str, waits: int = 0) -> None:
        if technique in _LAYERED and left.vocal >= 75 and right.vocal >= 75:
            return                                   # two singers at once
        wanted = _ENTER_ON[goal]
        place = max(worth * (1 - wanted.index(label) / len(wanted))
                    if label in wanted else 0.0
                    for label, worth in ((enter["label"], 1.0),
                                         (lands_on, _LATER)))
        wait = (moment - now) / bar
        soon = max(0.0, 1 - max(0.0, wait - 32) / 96)
        comfort = 1 - max(0.0, abs(link.stretch) - _COMFORT) / 0.05
        score = 100 * (0.35 * place + 0.25 * mood_fit + 0.15 * soon
                       + 0.15 * max(0.0, comfort) + 0.10 * fit)
        score = min(100.0, score + (_OWN_CUE if enter["cue"] else 0))
        steps = _steps(technique, link, bars, link.stretch, goal,
                       enter.get("after", 0))
        found.append(Plan(
            technique, moment, enter["start"], bars, link, enter["label"],
            round(score, 1), reason, _with_cue(steps, enter), enter["cue"],
            waits, enter["loop"] if waits else 0))

    for enter in right.entries(cues):
        to_drop = right.bars_to_drop(enter)
        for moment, starting in (left.exits(ready)
                                 + left.relays(ready, to_drop)):
            bars = _overlap(enter, left.duration - moment, bar)
            # The section of A heard during the overlap is the one starting.
            technique, reason = _technique(goal, link, starting, enter, bars,
                                           fit, to_drop,
                                           left.bars_left(moment))
            if enter["off_phrase"] and technique != HOLD_LOOP:
                continue       # only a looping A has no phrase to respect
            if technique in (HOLD_LOOP, RELAY):
                add(technique, reason, moment, enter, to_drop, "drop")
            else:
                add(technique, reason, moment, enter, bars, enter["label"])
    if goal in _HOLD_GOALS and link.ratio == 1:
        for enter in right.ready_loops(cues):
            bars = enter["waits"] + enter["after"]
            for moment, _ in left.endings(bars, ready):
                add(READY_LOOP, "B attend dans sa boucle, et son drop tombe "
                    "là où la partie de A s'arrête", moment, enter, bars,
                    "drop", enter["waits"])
    found.sort(key=lambda p: (-p.score, p.leave_at, p.enter_at))
    return found
