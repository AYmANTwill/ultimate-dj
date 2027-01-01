"""
Beat grids: where every beat and every bar of a track falls.

A grid is a short JSON-friendly list of constant-tempo segments
    [[start_seconds, bpm, beat_number], ...]      beat_number 1-4, 1 = downbeat
The first beat of a segment is at start_seconds and beats run at that tempo
until the next segment. Nearly every produced track needs exactly one.

Grids come from Rekordbox when it knows the track (`from_beats`), otherwise
from the audio itself (`fit`).
"""
from __future__ import annotations

import numpy as np

_BEATS_PER_BAR = 4
_SPLIT_TOLERANCE_S = 0.012   # Rekordbox stores beats rounded to 1 ms
_ONSET_FPS = 441
_PHASE_BINS = 200
_CLEAR_CLICK, _CLEAR_LOW = 4.0, 2.5     # peak over average
_AGREE = 0.12                # of a beat, between the two
_TEMPO_SPAN = 0.003          # search +/-0.3 % around the first estimate


def from_beats(times: np.ndarray, numbers: np.ndarray) -> list[list[float]]:
    """Compress explicit beat times into constant-tempo segments."""
    times = np.asarray(times, dtype=float)

    def steady(start: int, end: int) -> bool:
        line = np.linspace(times[start], times[end - 1], end - start)
        return bool(np.abs(times[start:end] - line).max()
                    <= _SPLIT_TOLERANCE_S)

    grid: list[list[float]] = []
    start = 0
    while start < len(times) - 1:
        # Longest steady run from here: double its length, then bisect.
        good, bad = start + 2, len(times) + 1
        reach = 4
        while good < len(times):
            end = min(start + reach, len(times))
            if not steady(start, end):
                bad = end
                break
            good, reach = end, reach * 2
        while bad - good > 1 and good < len(times):
            middle = (good + bad) // 2
            if steady(start, middle):
                good = middle
            else:
                bad = middle
        step = (times[good - 1] - times[start]) / (good - 1 - start)
        if step <= 0:
            return []
        grid.append([round(float(times[start]), 4),
                     round(60.0 / float(step), 4), int(numbers[start])])
        start = good - 1
    return grid


def _segments(grid: list) -> list[tuple[float, float, int]]:
    """[(start, seconds_per_beat, index_of_first_beat)]. Indexes count from
    the bar holding the first beat, so index % 4 == 0 is always a downbeat."""
    out: list[tuple[float, float, int]] = []
    for start, bpm, number in grid:
        index = int(number) - 1
        if out:
            prev_start, prev_step, prev_index = out[-1]
            reached = prev_index + (start - prev_start) / prev_step
            index += _BEATS_PER_BAR * round(
                (reached - index) / _BEATS_PER_BAR)
        out.append((float(start), 60.0 / float(bpm), index))
    return out


def beat_at(grid: list, seconds: float) -> float:
    """Fractional beat index playing at `seconds`."""
    segments = _segments(grid)
    start, step, index = segments[0]
    for segment in segments[1:]:
        if seconds < segment[0]:
            break
        start, step, index = segment
    return index + (seconds - start) / step


def time_of(grid: list, beat: float) -> float:
    """Inverse of beat_at."""
    segments = _segments(grid)
    start, step, index = segments[0]
    for segment in segments[1:]:
        if beat < segment[2]:
            break
        start, step, index = segment
    return start + (beat - index) * step


def bpm_at(grid: list, seconds: float) -> float:
    bpm = grid[0][1]
    for start, value, _ in grid[1:]:
        if seconds < start:
            break
        bpm = value
    return float(bpm)


def beat_times(grid: list, duration: float) -> np.ndarray:
    """Every beat from the first downbeat to the end of the track."""
    if not grid:
        return np.zeros(0)
    first = 4 * int(np.ceil(beat_at(grid, 0.0) / _BEATS_PER_BAR - 1e-6))
    last = int(np.floor(beat_at(grid, duration)))
    return np.array([time_of(grid, beat) for beat in range(first, last + 1)])


def downbeats(grid: list, duration: float) -> np.ndarray:
    """Start time of every bar inside the track."""
    if not grid:
        return np.zeros(0)
    first = int(np.ceil(beat_at(grid, 0.0) / _BEATS_PER_BAR - 1e-6))
    last = int(np.floor(beat_at(grid, duration) / _BEATS_PER_BAR))
    return np.array([time_of(grid, bar * _BEATS_PER_BAR)
                     for bar in range(first, last + 1)])


def fit(y: np.ndarray, sr: int, bpm: float = 0.0) -> list[list[float]]:
    """Fit a constant-tempo grid on the kick. [] when there is no beat."""
    if not bpm:
        from app.engine.analyzer import detect_bpm
        body = y[int(min(60 * sr, len(y) // 4)):][:120 * sr]
        bpm = detect_bpm(body, sr)
    if not bpm:
        return []
    onsets, level = _kick_onsets(y, sr)
    if onsets.sum() <= 0:
        return []
    bpm, phase = _fold(onsets, bpm)
    step = 60.0 / bpm
    beats = np.arange(phase, len(onsets) / _ONSET_FPS, step)
    return [[round(float(phase), 4), round(bpm, 4),
             _downbeat_number(level, beats, step)]]


def kick_offset(y: np.ndarray, sr: int, bpm: float) -> float | None:
    """Seconds from the grid to the kick, for mono sound that starts on a
    beat of the grid. None when the kick is not clear enough to judge.

    The kick is heard twice, by its click and by its low end: off-beat hats
    fool the first and a rolling bass the second, seldom both the same way.
    """
    beat = 60.0 / bpm
    click, sure = _phase(_kick_onsets(y, sr)[0], bpm)
    low, low_sure = _phase(_low_onsets(y, sr), bpm)
    if sure < _CLEAR_CLICK or low_sure < _CLEAR_LOW:
        return None
    if abs((click - low + beat / 2) % beat - beat / 2) > _AGREE * beat:
        return None
    return (click + beat / 2) % beat - beat / 2


def _phase(onsets: np.ndarray, bpm: float) -> tuple[float, float]:
    """(seconds after the beat where attacks pile up, how clearly)."""
    bins = 400
    at = np.arange(len(onsets)) / _ONSET_FPS * bpm / 60.0 % 1.0
    hist = np.bincount((at * bins).astype(int), onsets, minlength=bins)[:bins]
    hist = np.convolve(np.concatenate([hist[-8:], hist, hist[:8]]),
                       np.hanning(17), mode="valid")
    return (float(np.argmax(hist)) / bins * 60.0 / bpm,
            float(hist.max() / max(hist.mean(), 1e-12)))


def _low_onsets(y: np.ndarray, sr: int) -> np.ndarray:
    from scipy.signal import butter, sosfilt
    hop = sr // _ONSET_FPS
    band = sosfilt(butter(2, (40, 110), "bandpass", fs=sr, output="sos"), y)
    n = len(band) // hop
    rms = np.sqrt((band[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    rms = np.convolve(rms, np.ones(7) / 7, mode="same")
    return np.maximum(np.diff(rms, prepend=rms[:1]), 0.0)


def _kick_onsets(y: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    """(attacks, low-end level) at _ONSET_FPS.

    Attacks are read between 150 Hz and 2 kHz, where the kick clicks. Lower
    down an off-beat bass line hits harder than the kick and wins.
    """
    from scipy.signal import butter, sosfilt
    hop = sr // _ONSET_FPS

    def level(low: float, high: float) -> np.ndarray:
        band = sosfilt(butter(2, (low, high), "bandpass", fs=sr,
                              output="sos"), y)
        n = len(band) // hop
        rms = np.sqrt((band[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
        return np.convolve(rms, np.ones(5) / 5, mode="same")

    attacks = 0.0
    for band in ((150, 400), (400, 2000)):
        curve = level(*band)
        rise = np.maximum(np.diff(curve, prepend=curve[:1]), 0.0)
        attacks = attacks + rise / max(float(rise.sum()), 1e-12)
    return attacks, level(35, 150)


def _fold(onsets: np.ndarray, bpm: float) -> tuple[float, float]:
    """Tempo and phase for which onsets pile up at one point of the beat."""
    times = np.arange(len(onsets)) / _ONSET_FPS
    kernel = np.hanning(9)

    def histogram(tempo: float) -> np.ndarray:
        bins = (times * tempo / 60.0 % 1.0 * _PHASE_BINS).astype(int)
        hist = np.bincount(bins, onsets, minlength=_PHASE_BINS)[:_PHASE_BINS]
        padded = np.concatenate([hist[-4:], hist, hist[:4]])
        return np.convolve(padded, kernel, mode="valid")

    best = max(bpm * (1 + np.linspace(-_TEMPO_SPAN, _TEMPO_SPAN, 121)),
               key=lambda tempo: histogram(tempo).max())
    if (histogram(round(best)).max() >= 0.97 * histogram(best).max()
            and abs(best - round(best)) < 0.05):
        best = float(round(best))
    peak = (int(np.argmax(histogram(best))) + 0.5) / _PHASE_BINS
    return float(best), peak * 60.0 / best


def _downbeat_number(level: np.ndarray, beats: np.ndarray, step: float) -> int:
    """1-4 for the first beat: sections change on downbeats, so the right
    count is the one where the low end changes most between 4-beat groups."""
    frames = np.minimum((beats * _ONSET_FPS).astype(int), len(level) - 1)
    width = max(1, int(step * _ONSET_FPS))
    power = np.array([level[f:f + width].mean() for f in frames])
    if len(power) < 4 * _BEATS_PER_BAR:
        return 1
    power = np.log(power + 0.05 * power.max() + 1e-9)
    change = np.zeros(len(power))
    span = 2 * _BEATS_PER_BAR
    for i in range(_BEATS_PER_BAR, len(power) - _BEATS_PER_BAR):
        change[i] = abs(power[i:i + span].mean()
                        - power[max(0, i - span):i].mean()) ** 4
    offset = int(np.argmax([change[k::_BEATS_PER_BAR].sum()
                            for k in range(_BEATS_PER_BAR)]))
    return (-offset) % _BEATS_PER_BAR + 1
