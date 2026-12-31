"""
Track structure: what a DJ sees when looking at a track.

The track is read bar by bar. Dance music states its own structure with
energy: it runs, it empties (break, or a thinner groove), it slams back
(drop). Every level is compared with the track's OWN loud passages, so a
techno tool, a two-drop festival track and a song with no drop at all each
get the description that fits them. Zero drops is a valid answer.

Hard techno and tribe hardly ever empty out: they stop for a beat or two and
restart one step higher. Those stops, unusual for the track's own pattern and
landing on a phrase, split a long passage into parts.

    detect_structure(path, grid=None, bpm=0) -> dict
        intro_end, outro_start   seconds
        drops                    [seconds] - as many as there really are
        sections                 [{start, end, label, bars, energy, part,
                                 trend}] covering the whole track. label is
                                 one of LABELS; part counts the pieces of one
                                 passage; trend compares a piece with the one
                                 before: "up", "down" or "same"
        grid                     beat grid used (see engine.beatgrid)
        levels                   int8 array (beats, 4), see pack_levels
        sound                    engine.mood.Sound of the fullest passages
        duration                 seconds

Pure signal analysis, read-only on the audio file.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from app.engine import beatgrid, mood, waveform
from app.engine.embeddings import _decode_audio
from app.logger import log_warning

LABELS = ("intro", "groove", "break", "build", "drop", "outro")

_SR = 22050
_FFT = 2048
_HOP = 512
_BANDS_HZ = ((20, 120), (120, 1000), (1000, 4000), (4000, 11025))
_KICK, _LOW_MID, _HIGH_MID, _HIGH = range(4)
_FLOOR_DB = -40.0

_MIN_DURATION_S = 30.0
_KICK_OFF_DB = -5.0        # a bar this far under the track's kick level has none
_MIN_BREAK_BARS = 4        # shorter kick gaps are fills, not breaks
_MIN_PLAY_BARS = 4         # the kick must stay this long for a real return
_DROP_RISE_DB = 6.0        # the kick must jump this much out of a break
_FULL_DB = -5.0            # mids and highs this close to full = arrangement is in
_BUILD_RISE_DB = 3.0       # a break that climbs this much ends in a build
_LAYER_DB = 5.0            # change of highs/mids that splits a groove
_LAYER_BARS = 8
_STOP_DB = -8.0            # a beat this far under its usual level is a stop
_STOP_MAX_BEATS = 8        # longer silences are breaks
_PART_BARS = 16            # shortest part of a passage split by stops
_PART_STRENGTH = 0.6       # stop length and change of sound needed to split
_LONG_PART_BARS = 40      # beyond this, even a discreet stop splits
_TREND_DB = 0.7
_LOUDNESS_WEIGHTS = (0.25, 0.3, 0.3, 0.15)   # per band, highs alone say little
_LOUDNESS_FLOOR_DB = -12.0
_LIFT_DB = 3.5             # rise from a thinner passage that makes a drop
_PEAK_DB = -1.5            # ... provided it lands at the track's full level


def detect_structure(path: str, grid: list | None = None,
                     bpm: float = 0.0) -> dict:
    """Describe the structure of an audio file (see module docstring).
    `grid` and `bpm` save re-measuring what is already known."""
    out = {"intro_end": 0.0, "outro_start": 0.0, "drops": [],
           "sections": [], "grid": grid or [], "duration": 0.0,
           "levels": None, "sound": None}
    try:
        y, _ = _decode_audio(path, target_sr=_SR, max_seconds=None)
    except Exception as e:
        log_warning(f"segmentation: decode failed for {Path(path).name}: {e}")
        return out
    duration = len(y) / _SR
    out["duration"] = out["outro_start"] = round(duration, 2)
    waveform.store(path, y)
    if duration < _MIN_DURATION_S:
        return out
    grid = grid or beatgrid.fit(y, _SR, bpm)
    if not grid:
        return out
    beats = beatgrid.beat_times(grid, duration)
    levels = beat_levels(band_energy(y), _SR / _HOP, beats)
    found = describe(levels, beats, duration)
    return {**out, "grid": grid, "levels": pack_levels(levels), **found,
            "sound": mood.measure(y, _SR, found["sections"])}


def band_energy(y: np.ndarray) -> np.ndarray:
    """(frames, 4) power per band of _BANDS_HZ, one frame every _HOP."""
    if len(y) < _FFT:
        return np.zeros((0, len(_BANDS_HZ)), dtype=np.float32)
    freqs = np.fft.rfftfreq(_FFT, 1.0 / _SR)
    picks = [(freqs >= lo) & (freqs < hi) for lo, hi in _BANDS_HZ]
    window = np.hanning(_FFT).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(y, _FFT)[::_HOP]
    out = np.empty((len(frames), len(picks)), dtype=np.float32)
    for i in range(0, len(frames), 2048):
        power = np.abs(np.fft.rfft(frames[i:i + 2048] * window, axis=1)) ** 2
        for band, pick in enumerate(picks):
            out[i:i + 2048, band] = power[:, pick].sum(axis=1)
    return out


def pack_levels(levels: np.ndarray) -> np.ndarray:
    """Beat levels in half decibels, small enough to keep for every track."""
    return np.round(levels * 2).astype(np.int8)


def unpack_levels(packed: np.ndarray) -> np.ndarray:
    return packed.astype(np.float64) / 2


def beat_levels(bands: np.ndarray, fps: float,
                beats: np.ndarray) -> np.ndarray:
    """(beats, 4) level per band in dB, 0 dB = the track's own loud beats."""
    # A frame is centred half an FFT window after its first sample.
    frames = np.round(np.asarray(beats) * fps - _FFT / _HOP / 2)
    frames = np.maximum(frames.astype(int), 0)
    frames = frames[frames < len(bands)]
    if len(frames) < 2:
        return np.zeros((0, len(_BANDS_HZ)))
    totals = np.vstack([np.zeros(bands.shape[1]),
                        np.cumsum(bands, axis=0, dtype=np.float64)])
    ends = np.append(frames[1:], min(len(bands), 2 * frames[-1] - frames[-2]))
    power = ((totals[ends] - totals[frames])
             / np.maximum(1, ends - frames)[:, None])
    return _to_db(power)


def _to_db(power: np.ndarray) -> np.ndarray:
    loud = np.maximum(np.percentile(power, 80, axis=0), 1e-12)
    return np.maximum(10 * np.log10(power / loud + 1e-12), _FLOOR_DB)


def describe(beats_db: np.ndarray, beats: np.ndarray,
             duration: float) -> dict:
    """Turn beat levels into labelled sections. `beats` starts on a downbeat."""
    empty = {"intro_end": 0.0, "outro_start": round(duration, 2),
             "drops": [], "sections": []}
    n = len(beats_db) // 4
    if n < 2 * _MIN_BREAK_BARS:
        return empty
    beats_db = beats_db[:n * 4]
    levels = _to_db((10 ** (beats_db / 10)).reshape(n, 4, -1).mean(axis=1))

    kick = levels[:, _KICK] > _KICK_OFF_DB
    kick = _drop_short_runs(kick, False, _MIN_BREAK_BARS)
    kick = _drop_short_runs(kick, True, _MIN_PLAY_BARS)
    if not kick.any():
        return empty

    stops = _stops(beats_db[:, _HIGH])       # hats cutting out: a hint
    stops = {bar: 1 for bar in stops} | _stops(beats_db[:, _KICK])
    spans = _label(levels, kick, stops)
    edges = np.append(np.asarray(beats)[:n * 4:4], duration)
    tone = levels.mean(axis=1)
    sections: list[dict] = []
    for a, b, label in spans:
        before = sections[-1] if sections else None
        same = before is not None and before["label"] == label
        change = tone[a:b].mean() - tone[a - before["bars"]:a].mean() \
            if same else 0.0
        sections.append({
            "start": round(float(edges[a]), 2) if a else 0.0,
            "end": round(float(edges[b]), 2),
            "label": label,
            "bars": int(b - a),
            "energy": round(float(np.clip(
                1.0 + tone[a:b].mean() / 20.0, 0.0, 1.0)), 2),
            "part": before["part"] + 1 if same else 1,
            "trend": ("up" if change >= _TREND_DB
                      else "down" if change <= -_TREND_DB else "same"),
        })
    first, last = sections[0], sections[-1]
    return {"intro_end": first["end"] if first["label"] == "intro" else 0.0,
            "outro_start": (last["start"] if last["label"] == "outro"
                            else round(duration, 2)),
            "drops": [s["start"] for s in sections
                      if s["label"] == "drop" and s["part"] == 1],
            "sections": sections}


def _stops(kick: np.ndarray) -> dict[int, int]:
    """{bar where the music restarts: beats of silence before it}.

    A beat is silent when it falls well under what the SAME beat of the bar
    usually does around it, so a broken-beat pattern is not a chain of stops.
    """
    usual = np.empty(len(kick))
    for beat in range(4):
        line = kick[beat::4]
        padded = np.pad(line, 8, mode="reflect") if len(line) > 8 else line
        width = 17 if len(line) > 8 else len(line)
        usual[beat::4] = np.median(np.lib.stride_tricks.sliding_window_view(
            padded, width), axis=1)[:len(line)] if len(line) > 8 \
            else np.median(line)
    out = {}
    for a, b, silent in _runs(kick < usual + _STOP_DB):
        bar = round(b / 4)
        if silent and b - a <= _STOP_MAX_BEATS and abs(b - bar * 4) <= 1:
            out[bar] = b - a
    return out


def _runs(mask: np.ndarray) -> list[tuple[int, int, bool]]:
    """[(start, end, value)] of equal consecutive values."""
    cuts = [0, *(np.flatnonzero(np.diff(mask.astype(int))) + 1), len(mask)]
    return [(int(a), int(b), bool(mask[a])) for a, b in zip(cuts, cuts[1:])]


def _drop_short_runs(mask: np.ndarray, value: bool, minimum: int) -> np.ndarray:
    """Flip runs of `value` shorter than `minimum`, except at the edges."""
    out = mask.copy()
    for a, b, v in _runs(mask):
        if v == value and b - a < minimum and a > 0 and b < len(mask):
            out[a:b] = not value
    return out


def _fullness(levels: np.ndarray) -> float:
    return float(levels[:, _LOW_MID:].mean())


def _is_full(levels: np.ndarray, kick: np.ndarray, window: slice,
             edge: int) -> bool:
    """The whole window plays at full arrangement, its `edge` bar included."""
    return bool(kick[window].all()
                and _fullness(levels[window]) >= _FULL_DB
                and _fullness(levels[edge:edge + 1]) >= _FULL_DB)


def _find_drops(levels: np.ndarray, kick: np.ndarray) -> list[int]:
    """Bars where the kick slams in: with the full arrangement the first
    time, simply after a break once the track is running."""
    drops: list[int] = []
    running, silent_from = False, 0
    for a, b, playing in _runs(kick):
        if not playing:
            silent_from = a
            continue
        after = levels[a:a + _MIN_PLAY_BARS]
        rise = 0.0
        if a - silent_from >= _MIN_BREAK_BARS:
            # Median: stray kicks at the end of a break don't hide it.
            rise = (after[:, _KICK].mean()
                    - np.median(levels[silent_from:a, _KICK]))
        # A bare kick entering over nothing opens a DJ intro: not a drop.
        if (rise >= _DROP_RISE_DB
                and (running or _fullness(after) >= _FULL_DB)):
            drops.append(a)
        running = running or any(
            _fullness(levels[i:i + _MIN_PLAY_BARS]) >= _FULL_DB
            for i in range(a, b - _MIN_PLAY_BARS + 1))
        silent_from = b
    return drops


def _loudness(levels: np.ndarray) -> np.ndarray:
    """One level per bar, 0 dB = the track at full strength."""
    return np.maximum(levels, _LOUDNESS_FLOOR_DB) @ _LOUDNESS_WEIGHTS


def _label(levels: np.ndarray, kick: np.ndarray,
           stops: dict[int, int]) -> list[tuple[int, int, str]]:
    returns = _find_drops(levels, kick)
    intro = _intro_end(levels, kick, returns)
    outro = _outro_start(levels, kick, intro)
    spans: list[tuple[int, int, str]] = []
    if intro:
        spans.append((0, intro, "intro"))
    for start, end, playing in _runs(kick):
        a, b = max(start, intro), min(end, outro)
        if a >= b:
            continue
        if playing:
            spans += _passages(levels, a, b, a in returns, stops)
        else:
            build = _build_start(levels, a, b) if b in returns else b
            spans += [s for s in ((a, build, "break"), (build, b, "build"))
                      if s[0] < s[1]]
    if outro < len(kick):
        spans.append((outro, len(kick), "outro"))
    return spans


def _passages(levels: np.ndarray, a: int, b: int, is_return: bool,
              stops: dict[int, int]) -> list[tuple[int, int, str]]:
    """Label a stretch where the kick never leaves for long. It starts with a
    drop when the kick just came back; inside, falling back to a thinner
    groove and then rising to full strength is a drop too."""
    loud = _loudness(levels)
    out, thinnest = [], np.inf
    for p, q in _parts(levels, a, b, stops):
        opening = float(loud[p:min(q, p + _LAYER_BARS)].mean())
        if not out:
            label = "drop" if is_return else "groove"
        elif opening >= _PEAK_DB and opening - thinnest >= _LIFT_DB:
            label = "drop"
        elif out[-1][2] == "drop" and (
                float(loud[p:q].mean())
                >= float(loud[out[-1][0]:p].mean()) - _LIFT_DB / 2):
            label = "drop"                  # same energy: the drop goes on
        else:
            label = "groove"
        thinnest = (np.inf if label == "drop"
                    else min(thinnest, _quietest(loud[p:q])))
        out.append((p, q, label))
    return out


def _quietest(loud: np.ndarray) -> float:
    """Level of the calmest _MIN_BREAK_BARS bars in a row."""
    if len(loud) < _MIN_BREAK_BARS:
        return float(loud.mean())
    window = np.ones(_MIN_BREAK_BARS) / _MIN_BREAK_BARS
    return float(np.convolve(loud, window, mode="valid").min())


def _intro_end(levels: np.ndarray, kick: np.ndarray, drops: list[int]) -> int:
    """First bar where the track is really running."""
    n = len(kick)
    for bar in range(drops[0] if drops else n // 2):
        if _is_full(levels, kick, slice(bar, bar + _LAYER_BARS), bar):
            return bar if bar > 1 else 0
    if drops:
        return drops[0]
    playing = int(np.flatnonzero(kick)[0])
    return playing if playing < n // 2 else 0


def _outro_start(levels: np.ndarray, kick: np.ndarray, intro: int) -> int:
    """Bar after the last full passage."""
    n = len(kick)
    for bar in range(n, max(intro + _MIN_PLAY_BARS, n // 2) - 1, -1):
        if _is_full(levels, kick, slice(bar - _MIN_PLAY_BARS, bar), bar - 1):
            return bar
    return n


def _build_start(levels: np.ndarray, a: int, b: int) -> int:
    """Where the tension starts climbing at the end of a break."""
    tension = levels[a:b, _LOW_MID:].mean(axis=1)
    best, start = _BUILD_RISE_DB, b
    for bars in (16, 8, 4):
        if 2 * bars > b - a:       # a build is the end of a break, not all
            continue
        half = bars // 2
        rise = tension[-half:].mean() - tension[-bars:-half].mean()
        if rise >= best:
            best, start = rise, b - bars
    return start


def _parts(levels: np.ndarray, a: int, b: int,
           stops: dict[int, int]) -> list[tuple[int, int]]:
    """Split a playing passage where the DJ would: where mids or highs clearly
    change, and where the music stops for a moment to restart differently."""
    def change(bar: int, bands: slice) -> np.ndarray:
        after = levels[bar:min(b, bar + _LAYER_BARS), bands]
        before = levels[max(a, bar - _LAYER_BARS):bar, bands]
        return np.abs(after.mean(axis=0) - before.mean(axis=0))

    strength: dict[int, float] = {}
    for bar in range(a + _LAYER_BARS, b - _LAYER_BARS + 1):
        layer = float(change(bar, slice(_LOW_MID, None)).max())
        if layer >= _LAYER_DB:
            strength[bar] = layer / _LAYER_DB
    for bar, beats in stops.items():
        if a + _LAYER_BARS <= bar <= b - _LAYER_BARS:
            value = (min(beats, 4) / 4
                     + float(change(bar, slice(None)).mean()) / 4)
            if value >= _PART_STRENGTH and (bar - a) % 4 == 0:
                # The stop is the exact place: it wins over a nearby change.
                strength[bar] = strength.get(bar, 0.0) + 1.0 + value
    cuts: list[int] = []
    for bar in sorted(strength, key=strength.get, reverse=True):
        apart = _PART_BARS if strength[bar] < 2.0 or bar in stops \
            else _LAYER_BARS
        if all(abs(bar - c) >= apart for c in cuts):
            cuts.append(bar)
    points = [a, *sorted(cuts), b]
    while (gap := max(range(len(points) - 1),
                      key=lambda i: points[i + 1] - points[i])) is not None:
        p, q = points[gap], points[gap + 1]
        inside = [bar for bar in stops if p + _PART_BARS <= bar
                  <= q - _PART_BARS and (bar - a) % 8 == 0]
        if q - p <= _LONG_PART_BARS or not inside:
            break
        middle = (p + q) / 2
        points.insert(gap + 1, max(
            inside, key=lambda bar: (stops[bar], -abs(bar - middle))))
    return list(zip(points, points[1:]))
