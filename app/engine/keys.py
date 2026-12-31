"""
Musical key of a track, by a detector taught with the keys Rekordbox gives to
1 439 club tracks.

    chroma(y, rate)     24 shares: the twelve notes in the mids, then the bass
    detect(shares)      ("A minor", probability)

One template per mode, moved over the twelve tonics. In dance music the bass
line says as much about the key as the chords, so both are read. On tracks it
had never seen, from thirty seconds of sound: 54 % exact, 74 % exact or
compatible, against 21 % and 47 % for the classic Krumhansl profiles.
"""
from __future__ import annotations

import numpy as np

_NOTES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_FFT = 8192

# Weight of each note (from the tonic up) in the mids, then in the bass.
_MAJOR = np.array([
    1.166, -0.741, -0.026, -0.766, 1.153, -0.185, -0.441, 0.808,
    -0.905, -0.126, -0.466, 0.385, 1.492, 0.328, -0.518, -0.220,
    -0.077, -0.049, -0.318, 0.258, -0.318, -0.702, -0.723, -0.086,
])
_MINOR = np.array([
    4.053, -1.729, 0.425, 0.732, -0.951, 0.393, -1.505, 3.340,
    -2.242, -2.342, 1.093, -1.123, 2.605, 0.605, -0.771, 0.401,
    -0.436, -1.216, -0.024, 1.025, 0.495, -0.853, -1.397, 0.500,
])
_BIAS = (-0.755, 0.755)


def chroma(y: np.ndarray, rate: int) -> np.ndarray:
    """How much each note is heard, for detect() and to compare tracks."""
    if len(y) < _FFT:
        y = np.pad(y, (0, _FFT - len(y)))
    frames = np.lib.stride_tricks.sliding_window_view(y, _FFT)[::_FFT // 2]
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(_FFT), axis=1))
    # Each instant counts the same, loud or not.
    spectrum /= spectrum.sum(axis=1, keepdims=True) + 1e-9
    level = np.sqrt(spectrum).mean(axis=0)
    freqs = np.fft.rfftfreq(_FFT, 1.0 / rate)
    out = []
    for low, high in ((200, 2500), (40, 200)):
        bins = np.flatnonzero((freqs >= low) & (freqs < high))
        notes = np.round(12 * np.log2(freqs[bins] / 440.0)).astype(int) + 9
        share = np.bincount(notes % 12, level[bins], minlength=12)
        out.append(share / (share.sum() + 1e-9))
    return np.concatenate(out)


def detect(shares: np.ndarray) -> tuple[str, float]:
    """Most likely key and its probability, ("?", 0.0) for silence."""
    if not np.isfinite(shares).all() or shares.sum() < 1.0:
        return "?", 0.0
    heard = np.log(12 * shares.reshape(2, 12) + 0.05)
    fits = np.array([[weights @ np.roll(heard, -tonic, axis=1).ravel() + bias
                      for weights, bias in zip((_MAJOR, _MINOR), _BIAS)]
                     for tonic in range(12)])
    odds = np.exp(fits - fits.max())
    tonic, mode = np.unravel_index(int(np.argmax(odds)), odds.shape)
    return (f"{_NOTES[tonic]} {('major', 'minor')[mode]}",
            round(float(odds.max() / odds.sum()), 3))
