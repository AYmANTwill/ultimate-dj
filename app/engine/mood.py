"""
The feel of a track: how much energy, and what mood.

    energy(sound, bpm, aggressive)   0-10, comparable between tracks
    MOODS                            dark, aggressive, hypnotic, vocal, melodic
                                     each 0-100
    vector                           512 numbers; close vectors sound alike

Energy comes from the fullest passages: distortion, movement, brightness,
density and loudness, plus tempo. Moods come from CLAP, a model that places
sounds and words in one space: "dark" is how much closer a track is to
descriptions of dark music than to descriptions of bright music.

Values are ranks against a fixed reference of 1 549 club tracks
(mood_reference), so they do not move when the library grows.

    describe_in_background()         fills tracks that have no mood yet
    words(track)                     "sombre, hypnotique"

Read-only on audio files.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np

from app.config import DATA_DIR
from app.engine.mood_reference import MOOD_QUANTILES, SOUND_QUANTILES
from app.logger import log_info, log_warning

_PROMPTS = {
    "dark": (("dark sinister techno music",
              "a gloomy menacing electronic track",
              "ominous underground rave music"),
             ("bright happy dance music",
              "a joyful sunny uplifting house track",
              "cheerful feel-good party music")),
    "aggressive": (("aggressive distorted hard techno with pounding kick",
                    "violent industrial hardcore music",
                    "harsh loud intense rave"),
                   ("soft gentle smooth music",
                    "a mellow relaxed electronic track",
                    "calm warm deep house")),
    "hypnotic": (("hypnotic repetitive minimal techno loop",
                  "a monotonous trance-inducing groove",
                  "steady repetitive percussion loop"),
                 ("a song with verses, chorus and changing melodies",
                  "varied melodic pop music",
                  "an eventful song with many different parts")),
    "vocal": (("a song with a singer",
               "music with clear vocals and lyrics",
               "rap vocals over a beat"),
              ("instrumental music without vocals",
               "an instrumental techno track",
               "music with no voice")),
    "melodic": (("melodic emotional music with chords",
                 "a beautiful synth melody",
                 "harmonic melodic trance"),
                ("percussive music without melody",
                 "drums only",
                 "atonal noisy techno")),
}
MOODS = tuple(_PROMPTS)

# mood -> (word when high, word when low)
_WORDS = {"dark": ("sombre", "lumineux"), "aggressive": ("agressif", "doux"),
          "hypnotic": ("hypnotique", ""), "vocal": ("avec voix", ""),
          "melodic": ("mélodique", "percussif")}
_HIGH, _LOW = 75, 20

_SOUND_WEIGHTS = {"loudness": 0.30, "density": 0.15, "distortion": 0.25,
                  "movement": 0.15, "brightness": 0.15}
_ENERGY_WEIGHTS = {"sound": 0.40, "tempo": 0.25, "aggressive": 0.35}

_RATE = 22050
_FFT, _HOP = 2048, 512
_LISTEN_S, _PASSAGE_S = 60, 20
_CLAP_RATE, _CLAP_S = 48000, 10
_CLAP_PLACES = (0.3, 0.5, 0.7)
_VECTOR = 512


class Sound(NamedTuple):
    loudness: float      # dB
    density: float       # dB, minus the peak-to-level gap
    distortion: float    # how noise-like the mids are
    movement: float      # change from one instant to the next
    brightness: float    # share of 2-6 kHz, dB


def measure(y: np.ndarray, rate: int, sections: list[dict]) -> Sound:
    """Measure the fullest passages of a decoded mono track."""
    seconds = len(y) / rate
    full = [s for s in sections if s["label"] in ("drop", "groove")
            and s["end"] <= seconds] or [
        {"start": 0.25 * seconds, "end": 0.75 * seconds, "energy": 0}]
    pieces, total = [], 0.0
    for s in sorted(full, key=lambda s: -s.get("energy", 0)):
        length = min(_PASSAGE_S, s["end"] - s["start"])
        pieces.append(y[int(s["start"] * rate):
                        int((s["start"] + length) * rate)])
        total += length
        if total >= _LISTEN_S:
            break
    x = np.concatenate(pieces)
    if len(x) < _FFT:
        x = np.pad(x, (0, _FFT - len(x)))
    freqs = np.fft.rfftfreq(_FFT, 1.0 / rate)
    frames = np.lib.stride_tricks.sliding_window_view(x, _FFT)[::_HOP]
    spectrum = np.abs(np.fft.rfft(
        frames * np.hanning(_FFT).astype(np.float32), axis=1)
    ).astype(np.float32)
    power = spectrum ** 2
    level = float(np.sqrt((x ** 2).mean()))
    mids = power[:, (freqs > 300) & (freqs < 2500)] + 1e-9
    high = power[:, (freqs >= 2000) & (freqs < 6000)].sum(axis=1).mean()
    shape = np.log1p(100 * spectrum / (float(spectrum.max()) + 1e-9))
    return Sound(
        loudness=20 * float(np.log10(level + 1e-9)),
        density=-20 * float(np.log10(float(np.abs(x).max())
                                     / (level + 1e-12) + 1e-9)),
        distortion=float((np.exp(np.log(mids).mean(axis=1))
                          / mids.mean(axis=1)).mean()),
        movement=float(np.maximum(np.diff(shape, axis=0), 0).mean())
        if len(shape) > 1 else 0.0,
        brightness=10 * float(np.log10(
            high / (power.sum(axis=1).mean() + 1e-9) + 1e-9)))


def _rank(value: float, quantiles: tuple[float, ...]) -> float:
    """Position 0-1 of a value in the reference library."""
    return float(np.interp(value, quantiles,
                           np.linspace(0, 1, len(quantiles))))


def energy(sound: Sound, bpm: float, aggressive: float | None = None
           ) -> float:
    """0-10. `aggressive` (0-100) sharpens it when CLAP is available."""
    parts = {"sound": _rank(sum(
        weight * _rank(getattr(sound, name), SOUND_QUANTILES[name])
        for name, weight in _SOUND_WEIGHTS.items()),
        SOUND_QUANTILES["sound"])}
    if bpm > 0:
        parts["tempo"] = _rank(bpm * 2 if bpm < 95 else bpm,
                               SOUND_QUANTILES["tempo"])
    if aggressive is not None:
        parts["aggressive"] = aggressive / 100
    total = sum(_ENERGY_WEIGHTS[name] for name in parts)
    return round(10 * sum(_ENERGY_WEIGHTS[name] * value
                          for name, value in parts.items()) / total, 1)


# ── CLAP ─────────────────────────────────────────────────────────

_directions: np.ndarray | None = None
_lock = threading.Lock()


def _features(output) -> np.ndarray:
    import torch
    output = getattr(output, "pooler_output", output)
    return torch.nn.functional.normalize(output, dim=-1).numpy()


def _mood_directions() -> np.ndarray:
    """(moods, 512): from the low description of each mood to the high one."""
    global _directions
    if _directions is None:
        _directions = _saved_directions()
    if _directions is None:
        import torch
        from app.engine.embeddings import _ensure_clap
        model, processor = _ensure_clap()

        def read(texts: tuple[str, ...]) -> np.ndarray:
            with torch.no_grad():
                return _features(model.get_text_features(**processor(
                    text=list(texts), return_tensors="pt",
                    padding=True))).mean(axis=0)
        _directions = np.stack([read(high) - read(low)
                                for high, low in _PROMPTS.values()])
        _save_directions(_directions)
    return _directions


def _directions_file() -> Path:
    """Named after the descriptions: changing one makes a new file."""
    key = hashlib.sha1(json.dumps(_PROMPTS).encode()).hexdigest()[:12]
    return DATA_DIR / f"mood_directions_{key}.npy"


def _saved_directions() -> np.ndarray | None:
    """Loading the model only to read ten sentences takes up to 90 s."""
    try:
        found = np.load(_directions_file())
    except (OSError, ValueError):
        return None
    return found if found.shape == (len(MOODS), _VECTOR) else None


def _save_directions(directions: np.ndarray) -> None:
    target = _directions_file()
    draft = target.with_suffix(f".{os.getpid()}.tmp")
    try:
        with open(draft, "wb") as f:
            np.save(f, directions)
        os.replace(draft, target)
    except OSError as e:
        log_warning(f"mood: repères non enregistrés: {e}")


def listen(path: str) -> np.ndarray:
    """The 512-number vector of a file, from three ten-second extracts."""
    import soundfile as sf
    import soxr
    import torch
    from app.engine.embeddings import _ensure_clap
    extracts = []
    with sf.SoundFile(path) as f:
        length = _CLAP_S * f.samplerate
        for place in _CLAP_PLACES:
            f.seek(int(max(0, min(len(f) - length, len(f) * place))))
            y = f.read(length, dtype="float32", always_2d=True).mean(axis=1)
            extracts.append(soxr.resample(y, f.samplerate, _CLAP_RATE))
    model, processor = _ensure_clap()
    with torch.no_grad():
        heard = _features(model.get_audio_features(**processor(
            audio=extracts, sampling_rate=_CLAP_RATE, return_tensors="pt")))
    vector = heard.mean(axis=0)
    return vector / (np.linalg.norm(vector) + 1e-9)


def moods(vector: np.ndarray) -> dict[str, int]:
    """{mood: 0-100} for one vector."""
    raw = _mood_directions() @ vector
    return {name: round(100 * _rank(float(value), MOOD_QUANTILES[name]))
            for name, value in zip(MOODS, raw)}


# ── Library ──────────────────────────────────────────────────────

def pack(vector: np.ndarray) -> bytes:
    return vector.astype(np.float16).tobytes()


def unpack(blob: bytes | None) -> np.ndarray | None:
    if not blob or len(blob) != 2 * _VECTOR:
        return None
    return np.frombuffer(blob, dtype=np.float16).astype(np.float32)


def of(track: dict) -> dict[str, int]:
    """Moods stored for a library row, {} when never described."""
    try:
        return json.loads(track.get("mood") or "{}")
    except ValueError:
        return {}


def words(track: dict, limit: int = 3) -> str:
    """The most telling moods, strongest first."""
    found = []
    for name, value in of(track).items():
        high, low = _WORDS.get(name, ("", ""))
        if value >= _HIGH and high:
            found.append((value - _HIGH, high))
        elif value <= _LOW and low:
            found.append((_LOW - value, low))
    return ", ".join(w for _, w in sorted(found, reverse=True)[:limit])


def store(conn: sqlite3.Connection, path: str, vector: np.ndarray,
          sound: Sound, bpm: float) -> None:
    felt = moods(vector)
    with conn:
        conn.execute(
            "UPDATE tracks SET mood = ?, mood_vec = ?, energy = ? "
            "WHERE path = ?",
            (json.dumps(felt), pack(vector),
             energy(sound, bpm, felt["aggressive"]), path))


def describe_missing(conn: sqlite3.Connection,
                     on_progress: Callable[[int, int], None] | None = None,
                     stop: Callable[[], bool] = lambda: False) -> int:
    """Give a mood to every user track that has none. Loads the model only
    when there is work; does nothing when CLAP is not installed."""
    from app.engine import embeddings
    from app.engine.library import get_sections
    if "clap" not in embeddings.list_backends():
        return 0
    if not _lock.acquire(blocking=False):
        return 0                       # already running in another thread
    try:
        todo = [dict(r) for r in conn.execute(
            "SELECT * FROM tracks WHERE mood_vec IS NULL "
            "AND COALESCE(source, 'user') = 'user' "
            "AND COALESCE(corrupt, 0) = 0")]
        done = 0
        for i, track in enumerate(todo, 1):
            if stop():
                break
            try:
                y, rate = embeddings._decode_audio(
                    track["path"], target_sr=_RATE, max_seconds=720)
                store(conn, track["path"], listen(track["path"]),
                      measure(y, rate, get_sections(track)),
                      float(track["bpm"] or 0))
                done += 1
            except Exception as e:
                log_warning(f"mood failed for {Path(track['path']).name}: "
                            f"{e}")
            if on_progress:
                on_progress(i, len(todo))
        if todo:
            log_info(f"mood: {done}/{len(todo)} tracks described")
        return done
    finally:
        _lock.release()


def describe_in_background() -> None:
    """describe_missing in a thread, shown in the activity tray when there is
    something to do. Called after each scan."""
    from app.engine import tasks
    from app.engine.library import get_connection

    def work() -> None:
        task = None

        def progress(done: int, total: int) -> None:
            nonlocal task
            if task is None:
                task = tasks.register("Écoute de l'ambiance", message="")
            tasks.update(task.id, progress=done / total,
                         message=f"{done}/{total} morceaux")
        try:
            count = describe_missing(
                get_connection(), progress,
                stop=lambda: task is not None and task.cancel_requested())
            if task is not None:
                tasks.complete(task.id, success=True,
                               message=f"{count} morceaux décrits")
        except Exception as e:
            log_warning(f"mood: background pass failed: {e}")
            if task is not None:
                tasks.complete(task.id, success=False, message=str(e)[:80])

    threading.Thread(target=work, daemon=True, name="mood").start()
