"""
Which part of a track did the DJ use, and when? Read from the sound alone.

No website writes this down, so the recording of a set is compared with each
track of its tracklist:

    mix = MixPrint(audio, rate)
    use = mix.locate(track_audio, rate, bpm)     -> Use or None

A Use says when the track is heard in the mix, which stretch of the track that
is, and how much it was sped up. The start is when the track becomes clearly
audible: a long, bass-less fade-in is noticed a little late, while `offset`
(mix time minus track time) stays exact.

Method: ten times a second, the shape of the spectrum in 40 bands, without
its level nor its slow colour, so that volume and EQ matter little. Pieces of
the track are searched in the mix by correlation; pieces that agree on one
alignment prove the track is there.
"""
from __future__ import annotations

from typing import NamedTuple

import numpy as np

_FPS = 10
_FFT = 4096
_BANDS = 40
_COLOUR_S = 10              # slower changes are EQ, not music
_PIECE_S = 20
_AGREE_S = 0.4              # two pieces on the same alignment
_MIN_PIECES = 2
_MIN_SCORE = 0.45           # unrelated techno tracks reach about 0.4
_HEARD_S = 5
# Hard techno shares kicks and noise: short or faint matches are chance. On
# three real sets, what passed was almost only the DJ's own music.
_MIN_HEARD_S = 60
_MIN_MEAN = 0.5
_TEMPO_WINDOW_S = 60
_TEMPO_PROBES = 16          # tempo readings spread over the mix


class Use(NamedTuple):
    mix_start: float
    mix_end: float
    track_start: float
    track_end: float
    speed: float            # 1.03 = played 3 % faster than the original
    score: float            # 0-1

    @property
    def offset(self) -> float:
        """Mix time at which the track's own start would fall."""
        return self.mix_start - self.track_start / self.speed


def _print(audio: np.ndarray, rate: int) -> np.ndarray:
    """(frames, bands) unit vectors describing the sound."""
    hop = rate // _FPS
    padded = np.pad(audio.astype(np.float32), (0, _FFT))
    frames = np.lib.stride_tricks.sliding_window_view(padded, _FFT)[::hop]
    freqs = np.fft.rfftfreq(_FFT, 1.0 / rate)
    edges = np.searchsorted(freqs, np.geomspace(60, min(10_000, rate / 2.2),
                                                _BANDS + 1))
    window = np.hanning(_FFT).astype(np.float32)
    out = np.empty((len(frames), _BANDS), dtype=np.float32)
    for i in range(0, len(frames), 1024):
        spectrum = np.abs(np.fft.rfft(frames[i:i + 1024] * window, axis=1))
        for band in range(_BANDS):
            low = edges[band]
            out[i:i + 1024, band] = spectrum[
                :, low:max(edges[band + 1], low + 1)].sum(axis=1)
    out = np.log(out + 1e-3)
    out -= out.mean(axis=1, keepdims=True)
    width = min(_COLOUR_S * _FPS, len(out))
    kernel = np.ones(width) / width
    for band in range(_BANDS):
        out[:, band] -= np.convolve(out[:, band], kernel, mode="same")
    return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-6)


def _resample(prints: np.ndarray, speed: float) -> np.ndarray:
    at = np.arange(0, len(prints) - 1, speed)
    low = at.astype(int)
    part = (at - low)[:, None].astype(np.float32)
    return prints[low] * (1 - part) + prints[low + 1] * part


class MixPrint:
    """A recorded set, ready to be searched for many tracks."""

    def __init__(self, audio: np.ndarray, rate: int) -> None:
        self.prints = _print(audio, rate)
        self.tempos = self._tempos(audio, rate)
        size = len(self.prints) + _PIECE_S * _FPS
        self._size = 1 << int(np.ceil(np.log2(size)))
        self._spectrum = np.fft.rfft(self.prints, self._size, axis=0)

    @staticmethod
    def _tempos(audio: np.ndarray, rate: int) -> list[float]:
        from app.engine.analyzer import detect_bpm
        width = _TEMPO_WINDOW_S * rate
        room = max(0, len(audio) - width)
        probes = min(_TEMPO_PROBES, 1 + room // width)
        found = [detect_bpm(audio[int(at):int(at) + width], rate)
                 for at in np.linspace(0, room, probes)]
        return sorted({round(b * 2) / 2 for b in found if b})

    def _speeds(self, bpm: float) -> list[float]:
        """Plausible speeds given the tempos heard in the mix."""
        speeds = {1.0}
        for tempo in self.tempos:
            for ratio in (tempo / bpm, tempo / bpm / 2, tempo / bpm * 2):
                if 0.84 <= ratio <= 1.19:
                    speeds.add(round(ratio, 4))
        return sorted(speeds)

    def locate(self, audio: np.ndarray, rate: int,
               bpm: float) -> Use | None:
        """Where this track is used in the mix, None when it is not."""
        track = _print(audio, rate)
        best: tuple[float, float, np.ndarray, float] | None = None
        for speed in self._speeds(bpm):
            played = _resample(track, speed)
            found = self._vote(played)
            if found and (best is None or found[0] > best[0]):
                best = (found[0], speed, played, found[1])
        if best is None:
            return None
        return self._extent(best[2], int(round(best[3])), best[1])

    def _vote(self, played: np.ndarray) -> tuple[float, float] | None:
        """(strength, offset in frames) most pieces of the track agree on."""
        length = _PIECE_S * _FPS
        votes = []
        for start in range(0, len(played) - length + 1, length):
            piece = np.fft.rfft(played[start:start + length], self._size,
                                axis=0)
            match = np.fft.irfft((self._spectrum * piece.conj()).sum(axis=1),
                                 self._size)[:len(self.prints)] / length
            for _ in range(3):
                peak = int(np.argmax(match))
                votes.append((float(match[peak]), peak - start))
                match[max(0, peak - _FPS):peak + _FPS] = -1.0
        best = None
        for score, offset in votes:
            if score < _MIN_SCORE:
                continue
            allies = [s for s, o in votes if s >= _MIN_SCORE
                      and abs(o - offset) <= _AGREE_S * _FPS]
            if len(allies) >= _MIN_PIECES and (
                    best is None or sum(allies) > best[0]):
                best = (sum(allies), offset)
        return best

    def _extent(self, played: np.ndarray, offset: int,
                speed: float) -> Use | None:
        """Follow the alignment both ways for as long as the track is heard."""
        first = max(0, offset)
        last = min(len(self.prints), offset + len(played))
        match = (self.prints[first:last]
                 * played[first - offset:last - offset]).sum(axis=1)
        width = _HEARD_S * _FPS
        if len(match) < 2 * width:
            return None
        smooth = np.convolve(match, np.ones(width) / width, mode="same")
        peak = int(np.argmax(smooth))
        heard = smooth > 0.35 * smooth[peak]
        # Breaks can hide a track for a moment; 15 s without it is the end.
        gap, start, end = 15 * _FPS, peak, peak
        for i in range(peak, -1, -1):
            if heard[i]:
                start = i
            elif start - i > gap:
                break
        for i in range(peak, len(heard)):
            if heard[i]:
                end = i
            elif i - end > gap:
                break
        score = float(match[start:end + 1].mean())
        if end - start < _MIN_HEARD_S * _FPS or score < _MIN_MEAN:
            return None
        to_track = speed / _FPS
        return Use(round((first + start) / _FPS, 1),
                   round((first + end) / _FPS, 1),
                   round((first + start - offset) * to_track, 1),
                   round((first + end - offset) * to_track, 1),
                   speed, round(score, 2))
