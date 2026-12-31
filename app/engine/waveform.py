"""
Waveform overviews: the peaks drawn on the decks, cached on disk.

They are saved whenever a track is decoded for another reason (analysis,
playback), so drawing one never costs a decode of its own.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from app.config import DATA_DIR
from app.logger import log_warning

BUCKETS = 1200

_CACHE_DIR = DATA_DIR / "waveforms"


def cache_path(path: str) -> Path:
    key = hashlib.sha1(f"{path}|{BUCKETS}".encode("utf-8")).hexdigest()[:16]
    return _CACHE_DIR / f"{key}_{BUCKETS}.npy"


def cached(path: str) -> np.ndarray | None:
    """Peaks in [0, 1], None when never computed."""
    file = cache_path(path)
    try:
        return np.load(file) if file.exists() else None
    except (OSError, ValueError) as e:
        log_warning(f"waveform cache unreadable for {Path(path).name}: {e}")
        return None


def store(path: str, audio: np.ndarray) -> np.ndarray:
    """Compute the peaks of decoded audio, (n,) or (n, channels), and
    cache them."""
    mono = audio if audio.ndim == 1 else audio[:, 0]
    size = len(mono) // BUCKETS
    if size == 0:
        return np.zeros(BUCKETS, dtype=np.float32)
    table = mono[:size * BUCKETS].reshape(BUCKETS, size)
    peaks = np.maximum(table.max(axis=1), -table.min(axis=1))
    peaks = (peaks / (float(peaks.max()) or 1.0)).astype(np.float32)
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        np.save(cache_path(path), peaks)
    except OSError as e:
        log_warning(f"waveform not cached for {Path(path).name}: {e}")
    return peaks
