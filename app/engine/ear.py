"""
Hear what is playing: which track of the library, and where in it.

    learn_missing(conn)          -> describe the tracks not known yet
    Ear().recognise(sound, rate) -> Heard, or None when it is not sure

Rekordbox names a track about a minute late and never says where the needle
is. Twelve seconds of sound say both. The sound is compared, ten times a
second, with the shape of every track's spectrum (engine.sets.align): volume,
EQ and tempo matter little.

Nothing is recorded here: the caller brings the sound. Tracks are only read.
"""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np

from app.config import DATA_DIR
from app.engine.sets import align
from app.logger import log_info, log_warning

SECONDS = 12                 # enough to name a track nearly every time
_RATE = 22050
_FPS = 10
_FOLDER = DATA_DIR / "ear"
_SCALE = 127.0               # prints are unit vectors, kept as int8
_PITCH = 0.10                # how far a DJ moves the tempo
# Lead over the second best track. A track that was never learned got wrong
# names with leads up to 0.12; known ones usually lead by 0.3.
_SURE = 0.13
_TEMPO_SLACK = (0.985, 1.0, 1.015)       # the tempo is read on a short sound
_SAME_PLACE = 0.03           # two places this alike: a loop, place unsure
_ROUGH_STEP = 4              # first pass: one frame in four, every track
_SHORTLIST = 8


class Heard(NamedTuple):
    path: str
    position: float | None   # seconds in the track at the END of the sound,
    speed: float             # None when two places sound the same
    lead: float


def _file(path: str) -> Path:
    name = hashlib.sha1(path.lower().encode("utf-8")).hexdigest()[:20]
    return _FOLDER / f"{name}.npy"


def _listen(path: str) -> np.ndarray:
    import soundfile as sf
    import soxr
    sound, rate = sf.read(path, dtype="float32", always_2d=True)
    return align._print(soxr.resample(sound.mean(axis=1), rate, _RATE), _RATE)


def learn_missing(conn: sqlite3.Connection,
                  should_stop: Callable[[], bool] = lambda: False) -> int:
    """Describe the tracks that have no print yet; about half a second each.
    Returns how many were added."""
    from app.engine.library import all_tracks
    _FOLDER.mkdir(parents=True, exist_ok=True)
    added = 0
    for track in all_tracks(conn):
        target = _file(track["path"])
        if target.exists():
            continue
        if should_stop():
            break
        try:
            prints = _listen(track["path"])
        except Exception as e:
            log_warning(f"ear: {track['title']}: unreadable, {e}")
            continue
        half = target.with_suffix(".part")
        with open(half, "wb") as file:
            np.save(file, np.round(prints * _SCALE).astype(np.int8))
        half.replace(target)
        added += 1
    if added:
        log_info(f"ear: {added} tracks learned")
    return added


class Ear:
    """The prints of a library, ready to be searched."""

    def __init__(self, tracks: list[dict]) -> None:
        self._tracks = [t for t in tracks
                        if t.get("bpm") and _file(t["path"]).exists()]
        self._prints = [np.load(_file(t["path"])) for t in self._tracks]

    def __len__(self) -> int:
        return len(self._tracks)

    def recognise(self, sound: np.ndarray, rate: int, bpm: float = 0.0,
                  among: set[str] | None = None) -> Heard | None:
        """Name a few seconds of mono sound. `bpm`: its tempo when known,
        measured otherwise; `among`: only these paths."""
        import soxr
        if rate != _RATE:
            sound = soxr.resample(sound, rate, _RATE)
        slack = (1.0,) if bpm else _TEMPO_SLACK
        if not bpm:
            from app.engine.analyzer import detect_bpm
            bpm = detect_bpm(sound, _RATE)
        frames = int(len(sound) / _RATE * _FPS) - 1    # the last is cut short
        if not bpm or frames < 4 * _FPS:
            return None
        asked = align._print(sound.astype(np.float32), _RATE)[:frames]
        rough = []
        for k, (track, prints) in enumerate(zip(self._tracks, self._prints)):
            if among is not None and track["path"] not in among:
                continue
            speed = _speed(bpm, float(track["bpm"]))
            if speed is not None:
                rough += [(_search(asked, prints, speed * s, _ROUGH_STEP)[0],
                           k, speed * s) for s in slack]
        if not rough:
            return None
        rough.sort(reverse=True)
        found = [(*_search(asked, self._prints[k], speed),
                  self._tracks[k]["path"])
                 for _, k, speed in rough[:_SHORTLIST * len(slack)]]
        found.sort(key=lambda m: -m[0])
        score, second_place, at, speed, path = found[0]
        other = next((f[0] for f in found[1:] if f[4] != path), 0.0)
        if score - other < _SURE:
            return None
        heard = len(sound) / _RATE * speed
        position = (None if score - second_place < _SAME_PLACE
                    else round(at / _FPS + heard, 1))
        return Heard(path, position, round(speed, 4), round(score - other, 2))


def _speed(heard: float, own: float) -> float | None:
    """How fast a track runs, tempos read at half or double included."""
    for octave in (1.0, 0.5, 2.0):
        speed = heard * octave / own
        if abs(speed - 1) <= _PITCH:
            return speed
    return None


def _search(asked: np.ndarray, prints: np.ndarray, speed: float,
            step: int = 1) -> tuple[float, float, float, float]:
    """(best match, best match elsewhere, frame, speed) in one track.
    `step`: only compare one frame of the sound in so many."""
    played = align._resample(asked, 1 / speed)
    room = len(prints) - len(played) + 1
    if room < 1:
        return 0.0, 0.0, 0.0, speed
    at = np.arange(0, len(played), step)
    played = played[at]
    played = played / (np.linalg.norm(played, axis=1, keepdims=True) + 1e-6)
    alike = prints.astype(np.float32) @ played.T / _SCALE
    # A track heard from frame k on lies on one diagonal of `alike`.
    match = sum(alike[a:a + room, n] for n, a in enumerate(at)) / len(at)
    best = int(np.argmax(match))
    elsewhere = np.concatenate([match[:max(0, best - _FPS)],
                                match[best + _FPS:]])
    return (float(match[best]),
            float(elsewhere.max()) if len(elsewhere) else 0.0,
            float(best), speed)
