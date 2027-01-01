"""
What a recorded set tells: for each track, where it was entered, where it was
left, and on which part of the track every move fell.

    read(gestures, tracks) -> [Play], in order

The controller never says where the needle is. It is worked out from the hot
cues (their place is known exactly), then carried forward by tempo, jumps and
loops. A position is None until the first hot cue of a track: nothing is
guessed. Read-only, no audio needed.
"""
from __future__ import annotations

import bisect
import os
import re
from dataclasses import dataclass, field
from typing import NamedTuple

from app.engine.deck_state import JUMP_BEATS, is_press, split_label

# Rekordbox writes a track in its history about 68 s after it was loaded.
_HISTORY_LAG_S = 68.0
_HISTORY_LAG_MAX_S = 180.0
_VOLUME_HEARD = 20           # of 127
_FADER_EDGE = 6              # crossfader this close to one side mutes the other
_HEARD_MIN_S = 4.0           # shorter is a scratch or a check, not a passage
_BASS_UP = 32                # of 127, 64 = untouched
_LOOP_BEATS = 4
# The button that starts a loop also ends it: one missed way out and every
# later press reads backwards. Past this, the place is in doubt until the next
# hot cue.
_LOOP_DOUBT_S = 30.0


class Move(NamedTuple):
    t: float                 # seconds in the set
    action: str
    position: float | None   # seconds in the track
    section: str | None
    heard: bool              # the room heard it
    alone: bool              # the other deck was silent


@dataclass
class Play:
    path: str
    title: str
    deck: int
    loaded: float
    moves: list[Move] = field(default_factory=list)
    heard_from: float | None = None
    heard_until: float | None = None
    enter_at: float | None = None      # seconds in the track
    leave_at: float | None = None
    enter_on: str | None = None
    leave_on: str | None = None


class _Deck:
    def __init__(self) -> None:
        self.track: dict | None = None
        self.play: Play | None = None
        self.playing = False
        self.position: float | None = None
        self.loop: tuple[float, float] | None = None     # start, length
        self.looped_s = 0.0
        self.doubt = False
        self.volume = 0
        self.tempo = 0.0                                 # BPM being played
        self.last = 0.0

    def advance(self, t: float) -> None:
        elapsed, self.last = t - self.last, t
        if not self.playing or self.position is None:
            return
        own = float((self.track or {}).get("bpm") or 0)
        self.position += elapsed * (self.tempo / own if own and self.tempo
                                    else 1.0)
        if self.loop and self.loop[1] > 0:
            self.looped_s += elapsed
            self.doubt = self.doubt or self.looped_s > _LOOP_DOUBT_S
            start, length = self.loop
            if self.position > start + length:
                self.position = start + (self.position - start) % length
        sections = (self.track or {}).get("sections")
        if sections and self.position >= sections[-1]["end"]:
            self.position, self.playing = None, False        # it ran out

    def section(self) -> str | None:
        if self.position is None or not self.track:
            return None
        return next((s["label"] for s in self.track.get("sections") or ()
                     if s["start"] <= self.position < s["end"]), None)


def _plain(title: str) -> str:
    """Letters and digits only, without the playlist number in front."""
    title = re.sub(r"^\s*\d+\s*[-_.]\s*", "", title.lower())
    return re.sub(r"\W", "", title)


def tracks_of(recording: dict, rows: list[dict],
              cues: dict[str, dict[int, float]]) -> list[dict]:
    """What `read` needs, for a saved recording. `rows`: the library, with
    sections as lists; `cues`: {path as the library writes it: {pad: s}}."""
    known: dict[str, dict] = {}
    for row in rows:
        stem = os.path.splitext(os.path.basename(row["path"]))[0]
        artist = row.get("artist") or ""
        for name in (stem, row.get("title") or "",
                     f"{artist}{row.get('title') or ''}"):
            known.setdefault(_plain(name), row)
    found = []
    for played in recording["tracks"]:
        title, artist = played["title"], played.get("artist") or ""
        row = known.get(_plain(title)) or known.get(
            _plain(f"{artist}{title}")) or {}
        found.append({
            "t": played["t_offset_s"], "path": row.get("path", ""),
            "title": title, "bpm": played.get("bpm") or row.get("bpm") or 0,
            "sections": row.get("sections") or [],
            "cues": cues.get(row.get("path", ""), {})})
    return found


def pair_loads(loads: list[float], entries: list[float]) -> dict[int, int]:
    """{load index: history entry index}; a load never confirmed by the
    history was only a look at a track."""
    paired: dict[int, int] = {}
    for k, entry in enumerate(entries):
        free = [i for i, t in enumerate(loads)
                if i not in paired and 0 < entry - t <= _HISTORY_LAG_MAX_S]
        if free:
            paired[min(free, key=lambda i: abs(
                entry - loads[i] - _HISTORY_LAG_S))] = k
    return paired


class Place(NamedTuple):
    """Where a deck is right now."""
    path: str
    deck: int
    position: float | None   # seconds in the track, None before a hot cue
    section: str | None
    looping: bool
    heard: bool
    sure: bool               # False once a loop has lasted beyond belief


class Keeper:
    """Keeps the few gestures a position depends on. The wheels, and faders
    that move without muting anything, send 99 % of the messages."""

    def __init__(self) -> None:
        self.kept: list[dict] = []
        self._level: dict[str, int] = {}

    def add(self, gesture: dict) -> None:
        name, deck = split_label(gesture)
        if name == "volume" and deck is not None:
            level = int(gesture["val"] > _VOLUME_HEARD)
        elif name == "crossfader":
            level = ((gesture["val"] > _FADER_EDGE)
                     + (gesture["val"] >= 127 - _FADER_EDGE))
        elif is_press(gesture):
            self.kept.append(gesture)
            return
        else:
            return
        if self._level.get(gesture["ctrl"]) != level:
            self._level[gesture["ctrl"]] = level
            self.kept.append(gesture)


def now(gestures: list[dict], tracks: list[dict], t: float) -> list[Place]:
    """Where both decks are at `t`, from the gestures so far. A track is known
    once the history names it, about a minute after its load; its position is
    then worked out from everything done since."""
    _, decks, heard = _follow(
        [*gestures, {"t": t, "kind": "clock", "val": 0, "ctrl": ""}], tracks)
    return [Place(deck.track["path"], n, deck.position, deck.section(),
                  deck.loop is not None, heard(n),
                  deck.position is not None and not deck.doubt)
            for n, deck in decks.items() if deck.track]


def read(gestures: list[dict], tracks: list[dict]) -> list[Play]:
    """`tracks`: the history in order, each {t, path, title, bpm, sections,
    cues: {pad: seconds}}."""
    plays, _, _ = _follow(gestures, tracks)
    return [p for p in plays if p.heard_from is not None
            and p.heard_until - p.heard_from >= _HEARD_MIN_S]


def double_bass(gestures: list[dict], plays: list[Play]
                ) -> list[tuple[float, float]]:
    """(start, seconds) of every stretch where the room heard two tracks with
    both basses up. Read from the faders and the low EQ knobs."""
    volume, low, fader = {1: 0, 2: 0}, {1: 64, 2: 64}, 64
    found: list[tuple[float, float]] = []
    since: float | None = None

    def full(n: int, t: float) -> bool:
        open_side = (fader < 127 - _FADER_EDGE if n == 1
                     else fader > _FADER_EDGE)
        return (volume[n] > _VOLUME_HEARD and open_side
                and low[n] >= _BASS_UP
                and any(p.deck == n and p.heard_from <= t < p.heard_until
                        for p in plays))

    # A track that starts or stops changes the answer without any gesture.
    edges = [{"t": t, "ctrl": "", "kind": "", "val": 0} for p in plays
             for t in (p.heard_from, p.heard_until)]
    for g in sorted([*gestures, *edges], key=lambda g: float(g["t"])):
        name, number = split_label(g)
        if name == "crossfader":
            fader = g["val"]
        elif number in low and name == "volume":
            volume[number] = g["val"]
        elif number in low and name == "EQ low":
            low[number] = g["val"]
        elif g["ctrl"]:
            continue
        t = float(g["t"])
        if full(1, t) and full(2, t):
            since = t if since is None else since
        elif since is not None:
            found.append((since, t - since))
            since = None
    return found


def _follow(gestures: list[dict], tracks: list[dict]) -> tuple:
    """(plays, decks, heard) once every gesture has been played back."""
    loads = [float(g["t"]) for g in gestures if is_press(g)
             and split_label(g)[0] == "LOAD"]
    paired = pair_loads(loads, [t["t"] for t in tracks])
    decks = {1: _Deck(), 2: _Deck()}
    fader, plays = 64, []

    def heard(number: int) -> bool:
        deck = decks[number]
        open_side = (fader < 127 - _FADER_EDGE if number == 1
                     else fader > _FADER_EDGE)
        return deck.playing and deck.volume > _VOLUME_HEARD and open_side

    def run(number: int, t: float) -> None:
        """Move a deck to `t`, keeping the first and last place heard."""
        deck = decks[number]
        play = deck.play
        known = (play is not None and deck.position is not None
                 and t > deck.last and heard(number))
        if known and play.heard_from is None:
            play.heard_from = deck.last
            play.enter_at, play.enter_on = deck.position, deck.section()
        deck.advance(t)
        if known:
            play.heard_until = t
            play.leave_at, play.leave_on = deck.position, deck.section()

    for g in gestures:
        t = float(g["t"])
        name, number = split_label(g)
        for n in decks:
            run(n, t)
        if name == "crossfader":
            fader = g["val"]
        if number is None:
            continue
        deck, other = decks[number], decks[3 - number]
        if name == "volume":
            deck.volume = g["val"]
        if not is_press(g):
            continue
        if name == "LOAD":
            k = paired.get(bisect.bisect_left(loads, t))
            volume = deck.volume
            deck = decks[number] = _Deck()
            deck.volume, deck.last = volume, t
            if k is not None:
                deck.track = tracks[k]
                deck.tempo = float(tracks[k].get("bpm") or 0)
                deck.play = Play(tracks[k]["path"], tracks[k]["title"],
                                 number, t)
                plays.append(deck.play)
            continue
        action = _apply(name, deck, other)
        if action and deck.play is not None:
            deck.play.moves.append(Move(
                t, action, deck.position, deck.section(), heard(number),
                not heard(3 - number)))
    return plays, decks, heard


def _apply(name: str, deck: _Deck, other: _Deck) -> str | None:
    """Play one button on a deck; the name of the move, None if it is none."""
    beat = 60.0 / deck.tempo if deck.tempo else 0.0
    own = float((deck.track or {}).get("bpm") or 0)
    beat = 60.0 / own if own else beat
    if name == "PLAY":
        deck.playing = not deck.playing
        return "play" if deck.playing else "pause"
    if name == "CUE":
        deck.playing = False
        return "cue"
    if name == "SYNC":
        if other.tempo and other.playing:
            deck.tempo = _nearest_octave(other.tempo, own or other.tempo)
        return "sync"
    if name.startswith("pad hotcue"):
        place = ((deck.track or {}).get("cues") or {}).get(int(name[-1]))
        deck.playing, deck.loop = True, None
        if place is not None:
            deck.position, deck.doubt = float(place), False
            # Most of Twill's cues are saved loops: the track turns there,
            # ready, and the button that looks like a start is the way out.
            if length := getattr(place, "loop", 0.0):
                deck.loop, deck.looped_s = (float(place), length), 0.0
        return "hot cue " + name[-1]
    if name.startswith("pad beatjump"):
        beats = JUMP_BEATS[int(name[-1])]
        if deck.position is not None:
            deck.position = max(0.0, deck.position + beats * beat)
            if deck.loop:
                deck.loop = (max(0.0, deck.loop[0] + beats * beat),
                             deck.loop[1])
        return f"jump {beats:+d}"
    if name == "RELOOP":                          # the 4 BEAT/EXIT button
        if deck.loop:
            deck.loop = None
            return "loop exit"
        if deck.position is not None:
            deck.loop = (deck.position, _LOOP_BEATS * beat)
            deck.looped_s = 0.0
        return "loop 4"
    if name in ("cue-call<", "cue-call>") and deck.loop:
        factor = 0.5 if name.endswith("<") else 2.0
        deck.loop = (deck.loop[0], deck.loop[1] * factor)
        return "loop half" if factor < 1 else "loop double"
    if name == "FX on":
        return "fx"
    return None


def _nearest_octave(tempo: float, own: float) -> float:
    """Sync matches 75 with 150 by halving, as Rekordbox does."""
    return min((tempo, tempo / 2, tempo * 2), key=lambda x: abs(x - own))
