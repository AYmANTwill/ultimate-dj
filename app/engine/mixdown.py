"""
The sound of a prepared set, written to a new file so that a DJ can listen
and criticise. See docs/JARVIS_DJ.md, step 8.

    schedule(passages)        -> [Turn], what is heard when, to the sample
    render(passages, target)  -> seconds written

Every track joins at the tempo of the one playing, pitch kept, then goes back
to its own tempo bar after bar. Gestures follow the steps of the plan: loop,
one bass at a time, cut, echo.

Tracks are only read. An existing file is never replaced.
"""
from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

import numpy as np

from app.engine import beatgrid, planner, player
from app.engine.library import get_grid
from app.engine.rehearsal import Passage

RATE = 44100
_FADE = player.CHUNK_FADE
_CHUNK_S = 15.0              # stretched at most this long at a time
_RETURN_BARS = 16            # back to its own tempo over this many bars
_BRIDGE_BARS = 8             # bars of B during which A keeps looping
_LAST_S = 90.0               # the last track, heard after its entrance
_LAST_FADE_S = 12.0
_CUT_S = 0.005
_LEAD_IN_S = 0.1             # silence put before each track: a first bar can
                             # fall a hair before the file begins
_BASS_HZ = 180.0
_LOUDNESS = 0.2              # RMS of the loud parts, same for every track
_PEAK = 0.97
_ECHOES = 6
_ECHO_KEEPS = 0.6
_CUTS = ("coupe franche", "écho puis coupe")
_WAITS = (planner.HOLD_LOOP, planner.RELAY, planner.READY_LOOP)


class Piece(NamedTuple):
    start: float             # seconds in the track
    end: float
    speed: float             # seconds of track per second of set

    @property
    def lasts(self) -> float:
        return (self.end - self.start) / self.speed


class Turn(NamedTuple):
    track: dict
    starts: float            # seconds since the set began
    pieces: tuple[Piece, ...]
    shared_in: float         # seconds shared with the previous track
    shared_out: float        # and with the next one
    way_in: str              # technique
    way_out: str

    @property
    def ends(self) -> float:
        return self.starts + sum(p.lasts for p in self.pieces)


def _on_bar(grid: list, seconds: float) -> float:
    """The bar nearest to a moment: sections are stored rounded."""
    bar = round(beatgrid.beat_at(grid, seconds) / 4)
    return beatgrid.time_of(grid, 4 * bar)


def _shared(plan: planner.Plan, bpm_a: float) -> float:
    """Seconds during which both tracks are heard."""
    if plan.technique in _CUTS:
        return 0.0
    if plan.bridge.loop_a:
        loops = _BRIDGE_BARS * 4 / plan.bridge.beats_b
        return loops * plan.bridge.loop_a * 60 / bpm_a
    return plan.bars * 240 / bpm_a


def _loop(start: float, beat: float, beats: int, lasts: float,
          tighten: bool = False, speed: float = 1.0) -> list[Piece]:
    """`beats` beats turning for `lasts` seconds of the track; tightened, the
    loop is halved twice over the last two bars."""
    pieces, left = [], lasts
    while left > 1e-6:
        size = beats * beat
        if tighten and left <= 4 * beat + 1e-6:
            size = beat
        elif tighten and left <= 8 * beat + 1e-6:
            size = 2 * beat
        size = min(size, left)
        pieces.append(Piece(start, start + size, speed))
        left -= size
    return pieces


def _back_to_tempo(grid: list, start: float, until: float,
                   speed: float) -> list[Piece]:
    """One piece per bar, from `speed` to the track's own tempo."""
    if abs(speed - 1) < 1e-5:
        return []
    bar = 240 / beatgrid.bpm_at(grid, start)
    bars = min(_RETURN_BARS, max(0, int((until - start) / bar + 1e-3)))
    return [Piece(start + i * bar, start + (i + 1) * bar,
                  speed + (1 - speed) * (i + 1) / (bars + 1))
            for i in range(bars)]


def schedule(passages: list[Passage]) -> list[Turn]:
    turns: list[Turn] = []
    starts, speed, shared_in, way_in = 0.0, 1.0, 0.0, ""
    came: planner.Plan | None = None         # the plan that brought it in
    for passage in passages:
        track, plan = passage.track, passage.plan
        grid = get_grid(track)
        if not grid:
            raise ValueError(f"no beat grid: {track['title']}")
        at = _on_bar(grid, passage.enter_at) if turns else 0.0
        length = float(track["duration"])
        beat = 60 / beatgrid.bpm_at(grid, at)
        turning = (_loop(at, beat, came.loop_b, came.waits * 4 * beat,
                         speed=speed) if came and came.waits else [])
        let_go = at + (came.loop_b * beat if turning else 0.0)
        joined = (let_go + shared_in * speed
                  - sum(p.end - p.start for p in turning))
        leave = (_on_bar(grid, plan.leave_at) if plan
                 else min(length, joined + _LAST_S))
        pieces = turning
        if joined - let_go > 1e-6:
            pieces.append(Piece(let_go, joined, speed))
        pieces += _back_to_tempo(grid, joined, leave, speed)
        here = pieces[-1].end if pieces else let_go
        if leave > here:
            pieces.append(Piece(here, leave, 1.0))
        next_starts = starts + sum(p.lasts for p in pieces)
        shared_out, way_out = 0.0, ""
        if plan:
            bpm = beatgrid.bpm_at(grid, leave)
            shared_out, way_out = _shared(plan, bpm), plan.technique
            if plan.bridge.loop_a or way_out == planner.HOLD_LOOP:
                pieces += _loop(leave, 60 / bpm, plan.bridge.loop_a or 4,
                                shared_out, way_out == planner.HOLD_LOOP
                                and _tightens(plan))
            elif shared_out:
                pieces.append(Piece(leave, min(length, leave + shared_out),
                                    1.0))
        turns.append(Turn(track, starts, tuple(pieces), shared_in,
                          shared_out, way_in, way_out))
        if plan:
            speed, came = 1 + plan.bridge.stretch, plan
            starts, shared_in, way_in = next_starts, shared_out, way_out
    return turns


def _tightens(plan: planner.Plan) -> bool:
    """Whether the plan asks to halve the loop before the drop."""
    return any("réduire la boucle" in step for step in plan.steps)


# ── Sound ────────────────────────────────────────────────────────

def _lay(source: np.ndarray, pieces: tuple[Piece, ...]) -> np.ndarray:
    """The pieces end to end, joints crossfaded."""
    total = sum(p.lasts for p in pieces)
    out = np.zeros((round(total * RATE) + _FADE, 2), dtype=np.float32)
    fade = np.linspace(0, 1, _FADE, dtype=np.float32)[:, None]
    at = 0.0
    for piece in pieces:
        parts = (1 if abs(piece.speed - 1) < 1e-5 else
                 max(1, int(np.ceil((piece.end - piece.start) / _CHUNK_S))))
        edges = np.linspace(piece.start, piece.end, parts + 1)
        for start, end in zip(edges, edges[1:]):
            a = round((start + _LEAD_IN_S) * RATE)
            b = round((end + _LEAD_IN_S) * RATE)
            sound = (source[a:b + _FADE].copy() if parts == 1
                     and abs(piece.speed - 1) < 1e-5
                     else player.stretch_chunk(source, a, b,
                                               piece.speed).copy())
            if at and len(sound) > _FADE:
                sound[:_FADE] *= fade
            if len(sound) > _FADE:
                sound[-_FADE:] *= 1 - fade
            room = out[round(at * RATE):][:len(sound)]
            room += sound[:len(room)]
            at += (end - start) / piece.speed
    return out


def _split(sound: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(bass, the rest); their sum is the sound itself."""
    from scipy.signal import butter, sosfiltfilt
    if len(sound) < 64:
        return np.zeros_like(sound), sound
    bass = sosfiltfilt(butter(2, _BASS_HZ, fs=RATE, output="sos"), sound,
                       axis=0).astype(np.float32)
    return bass, sound - bass


def _curve(n: int, *points: tuple[float, float]) -> np.ndarray:
    times, gains = zip(*points)
    return np.interp(np.arange(n) / RATE, times, gains
                     ).astype(np.float32)[:, None]


def _come_in(sound: np.ndarray, technique: str, shared: float) -> None:
    """Bring a track in, its bass held back until the other one's leaves."""
    n = round(shared * RATE)
    if not n:
        return
    bass, rest = _split(sound[:n])
    swap = shared if technique in _WAITS else shared / 2
    rise = shared / 2 if technique in _WAITS else shared / 4
    sound[:n] = (rest * _curve(n, (0, 0), (rise, 1))
                 + bass * _curve(n, (swap - _CUT_S, 0), (swap, 1)))


def _go_out(sound: np.ndarray, technique: str, shared: float) -> None:
    n = round(shared * RATE)
    if not n:
        cut = sound[-_FADE:]
        cut *= np.linspace(1, 0, len(cut), dtype=np.float32)[:, None]
        return
    last = sound[len(sound) - _FADE - n:]
    if technique in _WAITS:              # gone on the drop, not before
        last *= _curve(len(last), (shared - _CUT_S, 1), (shared, 0))
        return
    bass, rest = _split(last)
    last[:] = (rest * _curve(len(last), (shared / 2, 1), (shared, 0))
               + bass * _curve(len(last), (shared / 2 - _CUT_S, 1),
                               (shared / 2, 0)))


def _echo(sound: np.ndarray, beat: float) -> np.ndarray:
    """What is left of the last beat, repeated and dying away."""
    size = round(beat * RATE)
    end = len(sound) - _FADE
    _, rest = _split(sound[max(0, end - size):end].copy())
    edge = min(_FADE, len(rest) // 2)
    rest[:edge] *= np.linspace(0, 1, edge, dtype=np.float32)[:, None]
    rest[len(rest) - edge:] *= np.linspace(1, 0, edge,
                                           dtype=np.float32)[:, None]
    return np.concatenate([rest * _ECHO_KEEPS ** (i + 1)
                           for i in range(_ECHOES)])


def _level(source: np.ndarray) -> float:
    """Gain that brings the loud parts of a track to the common loudness."""
    size = RATE * 2 // 5
    n = len(source) // size
    if not n:
        return 1.0
    power = (source[:n * size].reshape(n, -1) ** 2).mean(axis=1)
    loud = float(np.sqrt(np.percentile(power, 95)))
    return float(np.clip(_LOUDNESS / max(loud, 1e-6), 0.25, 4.0))


def _limit(mix: np.ndarray) -> None:
    """Hold the peaks under full scale, turning down before they come."""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    hop = 64
    n = -(-len(mix) // hop)
    peaks = np.array([np.abs(mix[i * hop:(i + 1) * hop]).max()
                      for i in range(n)])
    gain = np.minimum(1.0, _PEAK / np.maximum(peaks, 1e-9))
    gain = uniform_filter1d(minimum_filter1d(gain, 31), 15)
    for a in range(0, len(mix), RATE * 10):
        part = mix[a:a + RATE * 10]
        part *= np.interp(np.arange(a, a + len(part)) / hop,
                          np.arange(n) + 0.5, gain
                          ).astype(np.float32)[:, None]


def mix(passages: list[Passage]) -> np.ndarray:
    """The set as sound, (samples, 2)."""
    turns = schedule(passages)
    tail = _ECHOES * 2.0
    out = np.zeros((round((max(t.ends for t in turns) + tail) * RATE), 2),
                   dtype=np.float32)
    heard = 0

    def add(sound: np.ndarray, at: int) -> None:
        nonlocal heard
        out[at:at + len(sound)] += sound
        heard = max(heard, at + len(sound))

    for turn in turns:
        source = player.read_audio(turn.track["path"])
        level = _level(source)
        source = np.pad(source, ((round(_LEAD_IN_S * RATE), 0), (0, 0)))
        sound = _lay(source, turn.pieces) * level
        del source
        at = round(turn.starts * RATE)
        if turn.way_out == "écho puis coupe":
            beat = 60 / beatgrid.bpm_at(get_grid(turn.track),
                                        turn.pieces[-1].end)
            add(_echo(sound, beat), at + len(sound) - _FADE)
        _come_in(sound, turn.way_in, turn.shared_in)
        if turn.way_out:
            _go_out(sound, turn.way_out, turn.shared_out)
        else:
            n = min(len(sound), round(_LAST_FADE_S * RATE))
            sound[-n:] *= np.linspace(1, 0, n, dtype=np.float32)[:, None]
        add(sound, at)
    out = out[:heard]
    _limit(out)
    return out


def render(passages: list[Passage], target: Path | str) -> float:
    """Write the set as a new WAV file and say how long it lasts."""
    import soundfile as sf
    target = Path(target)
    if target.suffix.lower() != ".wav":
        raise ValueError("the mix is a .wav file")
    if target.exists():
        raise FileExistsError(f"already there, not replaced: {target}")
    sound = mix(passages)
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "xb") as file:
        sf.write(file, sound, RATE, format="WAV", subtype="PCM_16")
    return len(sound) / RATE
